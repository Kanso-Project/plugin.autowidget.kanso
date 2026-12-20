# -*- coding: utf-8 -*-
"""Background widget refresh daemon, O(1) canonical dedup, and SWR directory loader for Kanso AutoWidget."""

import json
import os
import queue
import random
import re
import threading
import time
import urllib.parse

import xbmc
import xbmcgui
import xbmcvfs

from resources.lib import manage
from resources.lib.common import cache
from resources.lib.common import settings
from resources.lib.common import utils

skin_string_pattern = "kanso.autowidget-{}-{}"
_PROPERTY_MAP = (
    ("context.autowidget", "kanso.context.autowidget"),
)
_WHITESPACE_RE = re.compile(r"\s+")
_EXT_ID_KEYS = ("imdb", "tmdb", "tvdb", "mal", "anilist", "kitsu")


def _norm_text(value):
    cleaned = utils.strip_formatting(value)
    if not cleaned:
        return ""
    return _WHITESPACE_RE.sub(" ", cleaned).strip().lower()


def _path_plugin_host(path):
    """Return lowercase addon ID for `plugin://<addon_id>/...` URLs, else empty string."""
    if not path or not isinstance(path, str):
        return ""
    parsed = urllib.parse.urlparse(path.strip())
    if (parsed.scheme or "").lower() != "plugin":
        return ""
    return (parsed.hostname or parsed.netloc or "").strip().lower()


def _extract_external_ids(item):
    """Extract normalized non-empty (provider, id) pairs from uniqueid / imdbnumber."""
    ids = []
    uid = item.get("uniqueid")
    if isinstance(uid, dict):
        for key in _EXT_ID_KEYS:
            val = str(uid.get(key) or "").strip().lower()
            if val and val not in ("0", "none", "null"):
                ids.append((key, val))
        for key, raw in uid.items():
            if key in _EXT_ID_KEYS:
                continue
            val = str(raw or "").strip().lower()
            if key and val and val not in ("0", "none", "null"):
                ids.append((str(key).lower(), val))
    imdb_num = str(item.get("imdbnumber") or "").strip().lower()
    if imdb_num and imdb_num not in ("0", "none", "null"):
        pair = ("imdb", imdb_num)
        if pair not in ids:
            ids.append(pair)
    return ids


def _canonical_show_keys(item):
    """Build non-empty canonical identity keys for a TV show (never matching empty string)."""
    keys = []
    for k, v in _extract_external_ids(item):
        keys.append(("show_id", k, v))
    show_name = _norm_text(
        item.get("showtitle")
        or item.get("tvshowtitle")
        or item.get("title")
        or item.get("label")
    )
    if show_name:
        keys.append(("show_title", show_name))
    return keys


class DedupeTracker:
    """O(1) canonical deduplicator supporting movies, TV shows, episodes, and prefer_episodes."""

    def __init__(self, enabled=True, prefer_episodes=True, episode_show_keys=None):
        self.enabled = bool(enabled)
        self.prefer_episodes = bool(prefer_episodes)
        self._seen_movies = set()
        self._seen_shows = set()
        self._seen_episodes = set()
        self._seen_episode_shows = set(episode_show_keys or ())
        self._seen_other = set()

    @classmethod
    def from_settings(cls, episode_show_keys=None):
        return cls(
            enabled=settings.get_setting_bool("widgets.hide_duplicates", default=True),
            prefer_episodes=settings.get_setting_bool("widgets.prefer_episodes", default=True),
            episode_show_keys=episode_show_keys,
        )

    def is_duplicate(self, item):
        if not self.enabled or not isinstance(item, dict):
            return False

        mtype = str(item.get("type") or item.get("mediatype") or "").strip().lower()
        ext_ids = _extract_external_ids(item)

        if mtype == "movie":
            keys = [("movie_id", k, v) for k, v in ext_ids]
            norm_title = _norm_text(item.get("title") or item.get("label"))
            year = str(item.get("year") or "").strip()
            if norm_title:
                keys.append(("movie_title", norm_title, year))
            if not keys:
                return False
            if any(k in self._seen_movies for k in keys):
                return True
            self._seen_movies.update(keys)
            return False

        if mtype == "tvshow":
            keys = _canonical_show_keys(item)
            if not keys:
                return False
            if self.prefer_episodes and any(k in self._seen_episode_shows for k in keys):
                return True
            if any(k in self._seen_shows for k in keys):
                return True
            self._seen_shows.update(keys)
            return False

        if mtype == "episode":
            show_name = _norm_text(item.get("showtitle") or item.get("tvshowtitle"))
            show_keys = [("show_title", show_name)] if show_name else []
            for k, v in ext_ids:
                show_keys.append(("show_id", k, v))

            if not self.prefer_episodes and show_keys:
                if any(k in self._seen_shows for k in show_keys):
                    return True

            season = str(item.get("season") if item.get("season") is not None else "")
            episode = str(item.get("episode") if item.get("episode") is not None else "")
            ep_title = _norm_text(item.get("title") or item.get("label"))
            ep_keys = []
            if show_name and (season or episode):
                ep_keys.append(("ep_se", show_name, season, episode))
            elif ep_title:
                ep_keys.append(("ep_title", show_name, ep_title))
            file_url = str(item.get("file") or "").strip()
            if not ep_keys and file_url:
                ep_keys.append(("ep_file", file_url))
            if not ep_keys:
                return False
            if any(k in self._seen_episodes for k in ep_keys):
                return True
            self._seen_episodes.update(ep_keys)
            if show_keys:
                self._seen_episode_shows.update(show_keys)
            return False

        # Generic / music / unknown items
        file_url = str(item.get("file") or "").strip()
        norm_label = _norm_text(item.get("title") or item.get("label"))
        other_key = (mtype, norm_label, file_url) if (norm_label or file_url) else None
        if not other_key:
            return False
        if other_key in self._seen_other:
            return True
        self._seen_other.add(other_key)
        return False


def collect_episode_show_keys(item_lists):
    """Pre-scan candidate lists so prefer_episodes works regardless of list order."""
    ep_show_keys = set()
    for items in item_lists or ():
        for item in items or ():
            if not isinstance(item, dict):
                continue
            mtype = str(item.get("type") or item.get("mediatype") or "").strip().lower()
            if mtype != "episode":
                continue
            show_name = _norm_text(item.get("showtitle") or item.get("tvshowtitle"))
            if show_name:
                ep_show_keys.add(("show_title", show_name))
            for k, v in _extract_external_ids(item):
                ep_show_keys.add(("show_id", k, v))
    return ep_show_keys


def is_duplicate(title, titles):
    """Backward-compatible wrapper around DedupeTracker (fixes empty-showtitle collision bug)."""
    if not settings.get_setting_bool("widgets.hide_duplicates", default=True):
        return False
    prefer_eps = settings.get_setting_bool("widgets.prefer_episodes", default=True)
    ep_keys = collect_episode_show_keys([titles, [title]]) if prefer_eps else set()
    tracker = DedupeTracker(enabled=True, prefer_episodes=prefer_eps, episode_show_keys=ep_keys)
    for existing in titles or ():
        tracker.is_duplicate(existing)
    return tracker.is_duplicate(title)


class RefreshService(xbmc.Monitor):
    def __init__(self, start_loop=True):
        """Initialize Kanso AutoWidget background service (Kodi 21/22 abort-safe daemon threads)."""
        super().__init__()
        mem_free_mb = utils.parse_free_memory_mb(default=512.0)
        self.low_end = mem_free_mb < 500.0
        worker_count = 1 if self.low_end else 2
        utils.log(
            f"+++++ STARTING KANSO AUTOWIDGET SERVICE Free Ram: {mem_free_mb:.1f} MB, "
            f"Low End: {self.low_end}, Workers: {worker_count} +++++",
            "info",
        )

        self.refresh_enabled = 0
        self.refresh_duration = 2.0
        self.refresh_notification = 1
        self.refresh_sound = False
        self.sweep_enabled = True
        self.sweep_minutes = 5

        self._refresh_lock = threading.Lock()
        self._pending_refresh_widgets = set()
        self._pending_widget_since = {}
        self._queue_lock = threading.Lock()
        self._playback_lock = threading.Lock()
        self._in_flight_hashes = set()
        self._in_flight_widgets = {}
        self._in_flight_hosts = set()
        self._host_last_done_mono = {}
        self._recent_writes = {}

        # Home-load settling grace period, Reload Skin burst quiet window,
        # post-playback grace window, and per-plugin-host stagger so background
        # refreshes never starve initial cached widget display, binge handoffs,
        # or spawn concurrent cold invokers against the same plugin addon.
        self._service_start_mono = time.monotonic()
        self._startup_settle_secs = 30.0 if self.low_end else 8.0
        self._burst_quiet_secs = 3.0
        self._burst_max_wait_secs = 8.0
        self._widget_coalesce_cap_secs = 20.0
        self._post_playback_grace_secs = 15.0
        self._same_host_stagger_secs = 1.5
        self._burst_start_mono = None
        self._last_queue_push_mono = None
        self._was_playing_video = False
        self._last_playback_end_mono = None

        self.player = Player(monitor=self)
        utils.ensure_addon_data()
        self._update_properties(trigger_reload=False)
        self._clean_widgets()
        sync_all_widget_title_properties()
        self.queue = OrderedSetQueue()
        self._workers = []
        for _ in range(worker_count):
            thread = threading.Thread(target=self._processQueue, daemon=True)
            thread.start()
            self._workers.append(thread)
        if start_loop:
            self._update_widgets()

    def onSettingsChanged(self):
        settings.clear_cache()
        self._update_properties(trigger_reload=True)
        sync_all_widget_title_properties()

    def _update_properties(self, trigger_reload=True):
        for setting_id, prop_name in _PROPERTY_MAP:
            val = settings.get_setting(setting_id)
            utils.log(f"{setting_id}: {val}")
            if val:
                utils.set_property(prop_name, val)
            else:
                utils.clear_property(prop_name)
        self._reload_settings(trigger_reload=trigger_reload)

    def _reload_settings(self, trigger_reload=True):
        self.refresh_enabled = settings.get_setting_int("service.refresh_enabled", default=0)
        self.refresh_duration = max(0.25, settings.get_setting_float("service.refresh_duration", default=2.0))
        self.refresh_notification = settings.get_setting_int("service.refresh_notification", default=1)
        self.refresh_sound = settings.get_setting_bool("service.refresh_sound", default=False)
        self.sweep_enabled = settings.get_setting_bool("cache.background_sweep_enabled", default=True)
        self.sweep_minutes = max(5, settings.get_setting_int("cache.background_sweep_minutes", default=5))
        utils.refresh_debug_logging()
        if trigger_reload:
            utils.update_container(True)

    def _clean_widgets(self):
        """Reset transient paging stacks and virtual pages on startup without ever deleting .widget files."""
        for widget_def in manage.find_defined_widgets():
            wid = widget_def.get("id")
            if wid and (widget_def.get("stack") or widget_def.get("virtual_page")):
                utils.log(f"Resetting paging state for {wid}")
                update_path(wid, "reset")

    def cleanup(self):
        """Break Monitor <-> Player reference cycle so Kodi CPythonInvoker frees C++ handles cleanly."""
        if getattr(self, "player", None) is not None:
            self.player._monitor = None
            self.player = None

    def tick(self, step, max_secs, abort_check=None):
        """Yield every `step` seconds up to `max_secs`, aborting immediately on Kodi shutdown."""
        elapsed = 0.0
        while elapsed < max_secs and not (abort_check and abort_check()):
            if self.waitForAbort(step):
                break
            elapsed += step
            yield elapsed

    def _is_playing_video(self):
        """Shutdown-safe check whether video playback is active (player may be None during cleanup)."""
        player = getattr(self, "player", None)
        if player is None:
            return False
        try:
            return bool(player.isPlayingVideo())
        except Exception:
            return False

    def _note_playback_started(self):
        """Record active playback so True -> False polling transitions arm the grace window."""
        lock = getattr(self, "_playback_lock", None)
        if lock is not None:
            with lock:
                self._was_playing_video = True
        else:
            self._was_playing_video = True

    def _note_playback_ended(self):
        """Record playback end time to hold background widget refreshes during binge transitions."""
        now = time.monotonic()
        grace = float(getattr(self, "_post_playback_grace_secs", 15.0) or 0.0)
        lock = getattr(self, "_playback_lock", None)
        if lock is not None:
            with lock:
                self._was_playing_video = False
                existing = getattr(self, "_last_playback_end_mono", None)
                if existing is None or grace <= 0.0 or (now - existing) >= grace:
                    self._last_playback_end_mono = now
        else:
            self._was_playing_video = False
            existing = getattr(self, "_last_playback_end_mono", None)
            if existing is None or grace <= 0.0 or (now - existing) >= grace:
                self._last_playback_end_mono = now

    def _in_post_playback_grace(self):
        """Return True while inside the post-playback quiet grace window."""
        end_mono = getattr(self, "_last_playback_end_mono", None)
        if end_mono is None:
            return False
        grace = float(getattr(self, "_post_playback_grace_secs", 15.0) or 0.0)
        if grace <= 0.0:
            self._last_playback_end_mono = None
            return False
        if (time.monotonic() - end_mono) < grace:
            return True
        self._last_playback_end_mono = None
        return False

    def _should_defer_for_playback(self):
        """Return True while video is playing or within the post-playback quiet grace window.

        Detects `isPlayingVideo()` True -> False transitions directly so worker threads arm
        the grace window the instant CVideoPlayer exits, without racing Kodi's delayed
        Player.onPlayBackEnded / onPlayBackStopped callbacks (which can lag 2-11s).
        """
        if self._is_playing_video():
            self._note_playback_started()
            return True

        edge_ended = False
        lock = getattr(self, "_playback_lock", None)
        if lock is not None:
            with lock:
                if getattr(self, "_was_playing_video", False):
                    self._was_playing_video = False
                    self._last_playback_end_mono = time.monotonic()
                    edge_ended = True
        elif getattr(self, "_was_playing_video", False):
            self._was_playing_video = False
            self._last_playback_end_mono = time.monotonic()
            edge_ended = True

        if edge_ended:
            utils.log(
                "Playback exit detected; holding background widget refreshes during post-playback grace",
                "debug",
            )
        return self._in_post_playback_grace()

    def _sweep_expired_caches(self, max_items=4):
        """Proactively enqueue expired active widget caches while Kodi is idle."""
        if not self.sweep_enabled or self.abortRequested():
            return 0
        if self._should_defer_for_playback():
            return 0
        if not self.queue.empty():
            return 0

        expired = cache.get_expired_active_paths(max_items=max_items)
        queued = 0
        for path_hash, path, wid in expired:
            if self.abortRequested():
                break
            with self._queue_lock:
                if path_hash in self._in_flight_hashes:
                    continue
            utils.log(f"Proactive expiry sweep queuing: {str(path_hash)[:5]} {path}", "debug")
            self.queue.put((path_hash, path, wid))
            queued += 1
        return queued

    def _update_widgets(self):
        if self.low_end and self.waitForAbort(30):
            return

        startup = True
        last_sweep = time.time()
        while not self.abortRequested():
            self._refresh(startup)
            startup = False

            wait_secs = max(60.0, 3600.0 * self.refresh_duration)
            utils.log(f"Time till refresh: {wait_secs:.0f}s", "info")
            for _ in self.tick(step=5, max_secs=wait_secs):
                if self.abortRequested():
                    break
                now = time.time()
                if self.sweep_enabled and (now - last_sweep) >= (self.sweep_minutes * 60.0):
                    last_sweep = now
                    self._sweep_expired_caches()

    def onNotification(self, sender, method, data):
        if sender == cache.NOTIFY_SENDER:
            try:
                parsed = json.loads(data) if isinstance(data, str) else data
                if isinstance(parsed, (list, tuple)) and len(parsed) == 3:
                    path_hash, path, widget_id = parsed
                    now_mono = time.monotonic()
                    with self._queue_lock:
                        if path_hash in self._in_flight_hashes:
                            utils.log(
                                f"Skipping duplicate in-flight queue request: {str(path_hash)[:5]} {path}",
                                "debug",
                            )
                            return True
                        last_written = self._recent_writes.get(path_hash, 0.0)
                        if last_written and (now_mono - last_written) < 15.0:
                            utils.log(
                                f"Skipping recently-written cache request: {str(path_hash)[:5]} {path}",
                                "debug",
                            )
                            return True
                        if self._burst_start_mono is None:
                            self._burst_start_mono = now_mono
                        self._last_queue_push_mono = now_mono
                    utils.log(f"Added to queue: {path_hash} {path} {widget_id}", "info")
                    self.queue.put((path_hash, path, widget_id))
                    return True
            except Exception as e:
                utils.log(f"Invalid notification payload: {e}", "debug")
        return False

    def _active_widget_ids(self):
        """Return widget IDs that still have queued or currently in-flight cache updates."""
        active = self.queue.pending_widget_ids()
        with self._queue_lock:
            for wids in self._in_flight_widgets.values():
                active.update(wids)
        return active

    def _wait_for_home_settle(self):
        """Pause briefly during cold boot and Reload Skin bursts so Home widgets paint caches first."""
        while not self.abortRequested():
            now = time.monotonic()
            startup_rem = self._startup_settle_secs - (now - self._service_start_mono)
            with self._queue_lock:
                last_push = self._last_queue_push_mono
                burst_start = self._burst_start_mono

            burst_rem = 0.0
            if last_push is not None:
                since_last = now - last_push
                since_first = now - (last_push if burst_start is None else burst_start)
                if since_last < self._burst_quiet_secs and since_first < self._burst_max_wait_secs:
                    burst_rem = min(
                        self._burst_quiet_secs - since_last,
                        self._burst_max_wait_secs - since_first,
                    )
                else:
                    with self._queue_lock:
                        if self._last_queue_push_mono == last_push:
                            self._burst_start_mono = None
                            self._last_queue_push_mono = None

            wait_s = max(startup_rem, burst_rem)
            if wait_s <= 0.0:
                return True
            if self.waitForAbort(min(0.25, wait_s)):
                return False
        return False

    def _flush_pending_refreshes(self, force=False):
        """Coalesce targeted widget refreshes per widget until all queued/in-flight paths drain."""
        if self.abortRequested():
            return []
        busy_widgets = set() if force else self._active_widget_ids()
        now = time.monotonic()
        with self._refresh_lock:
            if not self._pending_refresh_widgets:
                return []
            batch = []
            for wid in list(self._pending_refresh_widgets):
                since = self._pending_widget_since.get(wid, now)
                if force or (wid not in busy_widgets) or ((now - since) >= self._widget_coalesce_cap_secs):
                    batch.append(wid)
            for wid in batch:
                self._pending_refresh_widgets.discard(wid)
                self._pending_widget_since.pop(wid, None)

        if batch and not self.abortRequested() and not self._is_playing_video() and utils.get_active_window() == "home":
            utils.update_container(True, widget_ids=batch)
        return batch

    def _try_claim_next_item(self):
        """Atomically claim the first queued job whose plugin host is not busy or cooling down.

        Preserves strict single lock order (`_queue_lock` -> `queue.mutex`) so worker
        threads can never deadlock or double-claim two paths for the same `plugin://<addon_id>`,
        while still allowing distinct plugins and non-plugin paths to run in parallel.
        """
        with self._queue_lock:
            now = time.monotonic()
            stagger = max(0.0, float(getattr(self, "_same_host_stagger_secs", 0.0) or 0.0))
            min_wait = None

            def _eligible(item):
                nonlocal min_wait
                if not isinstance(item, tuple) or len(item) < 3:
                    return True
                p_hash, p_url, _ = item
                if p_hash in self._in_flight_hashes:
                    min_wait = 0.25 if min_wait is None else min(min_wait, 0.25)
                    return False
                host = _path_plugin_host(p_url)
                if host:
                    if host in self._in_flight_hosts:
                        min_wait = 0.25 if min_wait is None else min(min_wait, 0.25)
                        return False
                    if stagger > 0.0:
                        last_done = self._host_last_done_mono.get(host)
                        if last_done is not None:
                            rem = stagger - (now - last_done)
                            if rem > 0.0:
                                wait_step = min(0.25, max(0.02, rem))
                                min_wait = wait_step if min_wait is None else min(min_wait, wait_step)
                                return False
                return True

            claimed = self.queue.pop_first_matching(_eligible)
            if claimed is None:
                return None, (min_wait if min_wait is not None else 0.5)

            path_hash, path, widget_id = claimed
            host = _path_plugin_host(path)
            self._in_flight_hashes.add(path_hash)
            self._in_flight_widgets[path_hash] = {widget_id} if widget_id else set()
            if host:
                self._in_flight_hosts.add(host)
            return (path_hash, path, widget_id, host), 0.0

    def _processQueue(self):
        utils.log("Starting processing queue", "info")

        addon_data = utils.get_addon_data()
        while not self.abortRequested():
            if self._should_defer_for_playback():
                if self.waitForAbort(0.5):
                    break
                continue
            if not self.queue.empty():
                if not self._wait_for_home_settle():
                    break
                if self._should_defer_for_playback():
                    continue

            claimed, wait_secs = self._try_claim_next_item()
            if claimed is None:
                self._flush_pending_refreshes(force=False)
                if self.waitForAbort(wait_secs):
                    break
                continue

            path_hash, path, widget_id, host = claimed
            try:
                extra_widgets = set(cache.widgets_for_path(path))
                if extra_widgets:
                    with self._queue_lock:
                        if path_hash in self._in_flight_widgets:
                            self._in_flight_widgets[path_hash].update(extra_widgets)

                history_path = os.path.join(addon_data, f"{path_hash}.history")
                cache_data = utils.read_json(history_path) if xbmcvfs.exists(history_path) else None
                utils.log(f"Dequeued cache update: {str(path_hash)[:5]} {path}", "info")

                try:
                    affected_widgets = set(cache.cache_and_update(path, widget_id, cache_data))
                except Exception as e:
                    utils.log(f"Queue cache update failed for {path}: {e}", "error")
                    affected_widgets = set()
            finally:
                with self._queue_lock:
                    self._in_flight_hashes.discard(path_hash)
                    self._in_flight_widgets.pop(path_hash, None)
                    now_mono = time.monotonic()
                    if host:
                        self._in_flight_hosts.discard(host)
                        self._host_last_done_mono[host] = now_mono
                        if len(self._host_last_done_mono) > 128:
                            cutoff = now_mono - max(60.0, self._same_host_stagger_secs * 4.0)
                            self._host_last_done_mono = {
                                k: ts for k, ts in self._host_last_done_mono.items() if ts >= cutoff
                            }
                    self._recent_writes[path_hash] = now_mono
                    if len(self._recent_writes) > 256:
                        cutoff = now_mono - 30.0
                        self._recent_writes = {
                            k: ts for k, ts in self._recent_writes.items() if ts >= cutoff
                        }

            if self.abortRequested():
                break

            # Always update live Home widget title/refresh-time properties in place (zero flicker)
            bound_widgets = set(cache.widgets_for_path(path))
            if widget_id:
                bound_widgets.add(widget_id)
            bound_widgets.update(affected_widgets)
            for bwid in bound_widgets:
                sync_widget_title_property(bwid)

            should_flush = bool(affected_widgets)
            if affected_widgets:
                now_mono = time.monotonic()
                with self._refresh_lock:
                    for awid in affected_widgets:
                        self._pending_refresh_widgets.add(awid)
                        self._pending_widget_since.setdefault(awid, now_mono)
            else:
                with self._refresh_lock:
                    should_flush = bool(self._pending_refresh_widgets)
            if should_flush:
                self._flush_pending_refreshes(force=False)

        utils.log("Stop processing queue", "info")

    def _refresh(self, startup=False):
        if self.refresh_enabled in (0, 1) and manage.find_defined_widgets():
            notification = False
            if self.refresh_enabled == 1 and self._is_playing_video():
                utils.log("+++++ PLAYBACK DETECTED, SKIPPING AUTOWIDGET REFRESH +++++", "info")
                return
            if self.refresh_notification == 0:
                notification = True
            elif self.refresh_notification == 1 and not self._is_playing_video():
                notification = True

            utils.log("+++++ REFRESHING AUTOWIDGETS +++++", "info")
            refresh_paths(notify=notification and not startup)
        else:
            utils.log("+++++ AUTOWIDGET REFRESHING NOT ENABLED +++++", "info")

        if not startup:
            if not (self.refresh_enabled == 1 and self._is_playing_video()):
                for g in manage.find_defined_groups():
                    if g.get("synced") and g.get("source_path"):
                        sync_exploded_group(g.get("id"))
            return
        utils.log("+++++ Refreshing widgets changed after playback in case of crash +++++", "info")
        for _, path in cache.widgets_changed_by_watching(None):
            cache.push_cache_queue(path)


def resolve_show_refresh_time(group_def=None):
    """Resolve Show Last Refresh Time (per-group override > global widgets.show_refresh_time)."""
    if isinstance(group_def, dict):
        override = group_def.get("show_refresh_time")
        if isinstance(override, bool):
            return override
        val = str(override or "default").strip().lower()
        if val == "true":
            return True
        if val == "false":
            return False
    return settings.get_setting_bool("widgets.show_refresh_time", default=False)


def format_title_with_refresh(title, ts):
    """Append localized last-refresh timestamp to a group/widget title when available."""
    base = str(title or "")
    formatted = utils.format_refresh_time(ts)
    if not formatted:
        return base, ""
    template = utils.get_string(30256) or "{} - Updated {}"
    return template.format(base, formatted), formatted


def sync_widget_title_property(widget_id, widget_def=None, group_def=None):
    """Update live Window(10000) title & last_refresh properties for a widget on the Home screen."""
    if not widget_id:
        return "", ""
    wdef = widget_def if isinstance(widget_def, dict) else manage.get_widget_by_id(widget_id)
    if not isinstance(wdef, dict) or not wdef:
        return "", ""

    gid = wdef.get("group")
    gdef = group_def if isinstance(group_def, dict) else (manage.get_group_by_id(gid) if gid else {})
    if not isinstance(gdef, dict) or not gdef:
        return "", ""

    action = str(wdef.get("action") or "")
    group_name = str(gdef.get("label") or "")
    paths = gdef.get("paths") or []
    path_map = {p.get("id"): p for p in paths if isinstance(p, dict)}

    if action == "merged":
        base_title = group_name
        raw_pids = wdef.get("path") if isinstance(wdef.get("path"), list) else []
        pids = [p.get("id", "") if isinstance(p, dict) else p for p in raw_pids]
        ts = cache.get_group_last_refresh(gdef, path_ids=pids or None)
    else:
        pid = wdef.get("path")
        if isinstance(pid, dict):
            pid = pid.get("id", "")
        pdef = path_map.get(pid)
        base_title = str(pdef.get("label") or group_name) if isinstance(pdef, dict) else group_name
        raw_url = (pdef.get("file") or {}).get("file", "") if isinstance(pdef, dict) else ""
        ts = (cache.get_path_last_refresh(raw_url) if raw_url else 0.0) or cache.get_group_last_refresh(gdef)

    show_rt = resolve_show_refresh_time(gdef)
    formatted_time = utils.format_refresh_time(ts)
    display_title = (
        format_title_with_refresh(base_title, ts)[0]
        if show_rt and formatted_time
        else base_title
    )

    utils.set_property(skin_string_pattern.format(widget_id, "title"), display_title)
    if formatted_time:
        utils.set_property(skin_string_pattern.format(widget_id, "last_refresh"), formatted_time)
    else:
        utils.clear_property(skin_string_pattern.format(widget_id, "last_refresh"))

    if gid:
        if show_rt:
            visible_ids = {
                p.get("id")
                for p in paths
                if isinstance(p, dict) and not p.get("hidden") and p.get("id")
            }
            if action == "merged" and (not pids or visible_ids.issubset(set(pids))):
                grp_ts = ts
            else:
                grp_ts = cache.get_group_last_refresh(gdef)
            grp_title = format_title_with_refresh(group_name, grp_ts)[0] if grp_ts > 0 else group_name
        else:
            grp_title = group_name
        utils.set_property(f"kanso.autowidget-group-{gid}-title", grp_title)

    return display_title, formatted_time


def sync_all_widget_title_properties(group_id=None):
    """Synchronize live Window(10000) title properties for all active widgets and groups."""
    groups = (
        [manage.get_group_by_id(group_id)]
        if group_id
        else manage.find_defined_groups()
    )
    group_map = {g["id"]: g for g in groups if isinstance(g, dict) and g.get("id")}

    for gid, gdef in group_map.items():
        group_name = str(gdef.get("label") or "")
        show_rt = resolve_show_refresh_time(gdef)
        grp_ts = cache.get_group_last_refresh(gdef)
        grp_title = (
            format_title_with_refresh(group_name, grp_ts)[0]
            if show_rt and grp_ts > 0
            else group_name
        )
        utils.set_property(f"kanso.autowidget-group-{gid}-title", grp_title)

    for wdef in manage.find_defined_widgets(group_id):
        wid = wdef.get("id")
        if wid:
            sync_widget_title_property(
                wid, widget_def=wdef, group_def=group_map.get(wdef.get("group"))
            )


def _update_strings(widget_def):
    refresh_prop = skin_string_pattern.format(widget_def["id"], "refresh")
    utils.set_property(refresh_prop, str(time.time()))
    sync_widget_title_property(widget_def["id"], widget_def=widget_def)
    utils.log(
        f"Refreshing widget {widget_def['id']} to display {widget_def.get('path')}",
        "debug",
    )


def update_path(widget_id, target, path=None):
    widget_def = manage.get_widget_by_id(widget_id)
    if not widget_def:
        return

    stack = list(widget_def.get("stack", []))
    if target == "next" and path:
        utils.log(f"Next Page selected from {widget_id}", "debug")
        path_def = manage.get_path_by_id(widget_def.get("path"), widget_def.get("group"))
        if isinstance(path_def, dict):
            widget_def["label"] = path_def.get("label", "")
        stack.append(path)
        widget_def["stack"] = stack
    elif target == "back" and stack:
        utils.log(f"Previous Page selected from {widget_id}", "debug")
        widget_def["stack"] = stack[:-1]
    elif target == "virtual_next":
        utils.log(f"Virtual Next Page selected from {widget_id}", "debug")
        widget_def["virtual_page"] = int(widget_def.get("virtual_page", 0) or 0) + 1
    elif target == "virtual_prev":
        utils.log(f"Virtual Previous Page selected from {widget_id}", "debug")
        widget_def["virtual_page"] = max(0, int(widget_def.get("virtual_page", 0) or 0) - 1)
    elif target == "reset":
        if stack and isinstance(stack[0], dict):
            widget_def["path"] = stack[0].get("id", "")
        widget_def["stack"] = []
        widget_def["virtual_page"] = 0
        widget_def["sort_seed"] = int(time.time())

    manage.save_path_details(widget_def)
    _update_strings(widget_def)
    utils.update_container(True, widget_ids=[widget_id])
    back_to_top(target)


def back_to_top(target):
    if target not in ("next", "virtual_next"):
        return
    for action in ("back", "firstpage", "right"):
        utils.call_builtin(f"Action({action})", 100)


def _queue_widget_paths_swr(widget_def, notify=False):
    """Non-destructively queue fresh background cache updates for all paths of a static/merged widget."""
    wid = widget_def.get("id")
    group_id = widget_def.get("group")
    group_def = manage.get_group_by_id(group_id) if group_id else {}
    group_ttl = group_def.get("cache_ttl", 0) if isinstance(group_def, dict) else 0
    path_map = {
        p.get("id"): p
        for p in (group_def.get("paths", []) if isinstance(group_def, dict) else [])
        if isinstance(p, dict)
    }

    raw_paths = widget_def.get("path")
    path_ids = raw_paths if isinstance(raw_paths, list) else ([raw_paths] if raw_paths else [])
    queued = 0
    for pid in path_ids:
        p_key = pid.get("id", "") if isinstance(pid, dict) else pid
        pdef = path_map.get(p_key)
        if isinstance(pdef, dict):
            url = (pdef.get("file") or {}).get("file", "")
            if url:
                cache.push_cache_queue(url, widget_id=wid, group_ttl_minutes=group_ttl)
                queued += 1

    if notify and queued > 0:
        dialog = xbmcgui.Dialog()
        try:
            dialog.notification(
                utils.ADDON_NAME,
                utils.get_string(30019),
                sound=settings.get_setting_bool("service.refresh_sound", default=False),
            )
        finally:
            del dialog
    return queued


def refresh(widget_id, widget_def=None, paths=None, force=False, single=False):
    if widget_id == "auto":
        widget_id = utils.get_infolabel("ListItem.Property(autoID)")

    if not widget_def:
        widget_def = manage.get_widget_by_id(widget_id)
    if not isinstance(widget_def, dict) or not widget_def:
        return paths

    if widget_def.get("action") in ("static", "merged"):
        if force or single:
            widget_def["virtual_page"] = 0
            widget_def["sort_seed"] = int(time.time())
            manage.save_path_details(widget_def)
            _queue_widget_paths_swr(widget_def, notify=single)
            if single:
                _update_strings(widget_def)
                utils.update_container(True, widget_ids=[widget_id])
        return paths

    current_time = time.time()
    updated_at = float(widget_def.get("updated", 0) or 0)
    default_refresh = settings.get_setting_float("service.refresh_duration", default=2.0)
    refresh_duration = float(widget_def.get("refresh", default_refresh) or default_refresh)

    if updated_at <= current_time - (3600.0 * refresh_duration) or force:
        group_id = widget_def.get("group")
        action = widget_def.get("action")
        current = int(widget_def.get("current", 0) or 0)
        widget_def["stack"] = []
        widget_def["virtual_page"] = 0
        widget_def["sort_seed"] = int(current_time)

        if not paths:
            defined_paths = manage.find_defined_paths(group_id)
            hidden_ids = {
                p.get("id") for p in defined_paths if isinstance(p, dict) and p.get("hidden")
            }
            cycle_paths = widget_def.get("cycle_paths")
            if cycle_paths is None:
                cycle_paths = [
                    p.get("id")
                    for p in defined_paths
                    if isinstance(p, dict) and p.get("id") and not p.get("hidden")
                ]
                widget_def["cycle_paths"] = cycle_paths
            paths = [pid for pid in cycle_paths if pid not in hidden_ids]

        if action and paths:
            nxt = 0
            if action == "next":
                nxt = (current + 1) % len(paths)
            elif action == "random":
                random.shuffle(paths)
                nxt = random.randrange(len(paths))

            widget_def["current"] = nxt
            path_id = paths[nxt]
            paths.remove(path_id)

            widget_def["path"] = path_id
            if path_id:
                path_obj = manage.get_path_by_id(path_id, group_id)
                path_label = path_obj.get("label", "") if isinstance(path_obj, dict) else ""
                widget_def["label"] = path_label
                widget_def["updated"] = 0 if force else current_time
                manage.save_path_details(widget_def)
                _update_strings(widget_def)

        if single:
            utils.update_container(True, widget_ids=[widget_id])

    return paths


def sync_exploded_group(group_id):
    """Sync an exploded group against its source_path while preserving custom edits & manual paths."""
    group_def = manage.get_group_by_id(group_id)
    if not isinstance(group_def, dict) or not group_def:
        return 0, 0
    source_path = str(group_def.get("source_path") or "")
    if not group_def.get("synced") or not source_path:
        return 0, 0

    params = {
        "jsonrpc": "2.0",
        "method": "Files.GetDirectory",
        "params": {
            "properties": utils.get_info_keys(),
            "directory": source_path,
        },
        "id": 1,
    }
    resp = utils.call_jsonrpc(params)
    if not isinstance(resp, dict) or "error" in resp:
        return 0, 0
    raw_files = resp.get("result", {}).get("files")
    if not isinstance(raw_files, list) or not raw_files:
        return 0, 0

    from resources.lib import add as _add
    from resources.lib import menu as _menu

    cleaned_files = cache.clean_directory_files(raw_files)
    target = "shortcut" if group_def.get("type") == "shortcut" else "widget"
    upstream_entries = []
    upstream_urls = set()
    for pos, file_item in enumerate(cleaned_files):
        if not isinstance(file_item, dict) or file_item.get("_holding"):
            continue
        if file_item.get("type") in ("movie", "episode", "musicvideo", "song"):
            continue
        is_folder = file_item.get("filetype") == "directory"
        if is_folder and (
            (pos == len(cleaned_files) - 1 and _menu._is_page_item(file_item.get("label", ""), next=True))
            or (pos == 0 and _menu._is_page_item(file_item.get("label", ""), next=False))
        ):
            continue
        labels = _add.build_labels("json", file_item, target)
        url = str((labels.get("file") or {}).get("file") or "")
        if not url or url in upstream_urls:
            continue
        upstream_urls.add(url)
        upstream_entries.append((url, labels))

    if not upstream_entries:
        return 0, 0

    existing_paths = list(group_def.get("paths", []))
    kept_paths = []
    existing_urls = set()
    removed = 0
    for p in existing_paths:
        if not isinstance(p, dict):
            continue
        url = str((p.get("file") or {}).get("file") or "")
        if url in upstream_urls or not p.get("_synced"):
            kept_paths.append(p)
            if url:
                existing_urls.add(url)
        else:
            removed += 1

    added = 0
    version = settings.get_addon_info("version")
    for url, labels in upstream_entries:
        if url in existing_urls:
            continue
        labels["id"] = utils.get_unique_id(labels.get("label") or "path")
        labels["version"] = version
        labels["_synced"] = True
        kept_paths.append(labels)
        existing_urls.add(url)
        added += 1

    if added > 0 or removed > 0:
        group_def["paths"] = kept_paths
        manage.write_path(group_def)
        utils.log(
            f"Synced exploded group {group_id}: +{added} added, -{removed} removed",
            "info",
        )
    return added, removed


def refresh_group(group_id=None, notify=True):
    """Non-destructively refresh all paths & widgets belonging to an AutoWidget Group (SWR)."""
    if not group_id:
        groups = manage.find_defined_groups()
        if not groups:
            if notify:
                dialog = xbmcgui.Dialog()
                try:
                    dialog.notification(utils.ADDON_NAME, utils.get_string(30045))
                finally:
                    del dialog
            return 0
        labels = [str(g.get("label") or g.get("id") or "") for g in groups]
        dialog = xbmcgui.Dialog()
        try:
            idx = dialog.select(utils.get_string(30171), labels)
        finally:
            del dialog
        if idx < 0 or idx >= len(groups):
            return 0
        group_def = groups[idx]
        group_id = group_def.get("id")
    else:
        group_def = manage.get_group_by_id(group_id)

    if not isinstance(group_def, dict) or not group_def:
        return 0

    if group_def.get("synced") and group_def.get("source_path"):
        sync_exploded_group(group_id)
        group_def = manage.get_group_by_id(group_id) or group_def

    group_label = str(group_def.get("label") or group_id)
    group_ttl = group_def.get("cache_ttl", 0)
    widgets = manage.find_defined_widgets(group_id)
    cycling_paths = []
    for widget_def in widgets:
        if widget_def.get("action") in ("random", "next"):
            cycling_paths = refresh(
                widget_def["id"], widget_def=widget_def, paths=cycling_paths, force=True
            )
        elif widget_def.get("action") in ("static", "merged"):
            widget_def["virtual_page"] = 0
            widget_def["sort_seed"] = int(time.time())
            manage.save_path_details(widget_def)

    widget_ids = [w.get("id") for w in widgets if w.get("id")]
    primary_wid = widget_ids[0] if widget_ids else None
    queued = 0
    for path_def in group_def.get("paths", []):
        if not isinstance(path_def, dict) or path_def.get("hidden"):
            continue
        url = (path_def.get("file") or {}).get("file", "")
        if url:
            # Attach every widget in the group so any updated path notifies all bound widgets
            if widget_ids:
                for wid in widget_ids:
                    cache.push_cache_queue(url, widget_id=wid, group_ttl_minutes=group_ttl)
            else:
                cache.push_cache_queue(url, widget_id=primary_wid, group_ttl_minutes=group_ttl)
            queued += 1

    if notify:
        dialog = xbmcgui.Dialog()
        try:
            dialog.notification(
                utils.ADDON_NAME,
                utils.get_string(30172).format(group_label),
                sound=settings.get_setting_bool("service.refresh_sound", default=False),
            )
        finally:
            del dialog

    if widget_ids:
        utils.update_container(True, widget_ids=widget_ids)
    return queued


def refresh_paths(notify=False, force=False):
    if notify:
        dialog = xbmcgui.Dialog()
        try:
            dialog.notification(
                utils.ADDON_NAME,
                utils.get_string(30019),
                sound=settings.get_setting_bool("service.refresh_sound", default=False),
            )
        finally:
            del dialog

    touched_widgets = []
    for group_def in manage.find_defined_groups():
        paths = []
        widgets = manage.find_defined_widgets(group_def["id"])
        for widget_def in widgets:
            before_path = widget_def.get("path")
            before_updated = widget_def.get("updated")
            paths = refresh(
                widget_def["id"], widget_def=widget_def, paths=paths, force=force
            )
            wid = widget_def.get("id")
            if wid and (
                force
                or widget_def.get("path") != before_path
                or widget_def.get("updated") != before_updated
            ):
                touched_widgets.append(wid)

    if touched_widgets:
        utils.update_container(True, widget_ids=touched_widgets)
    return True, utils.ADDON_NAME


def get_files_list(path, label=None, widget_id=None, background=True, group_ttl_minutes=None):
    path_hash = cache.path2hash(path)
    _, files_resp, _ = cache.cache_expiry(
        path, widget_id, background=background, group_ttl_minutes=group_ttl_minutes
    )
    if files_resp is None:
        utils.log(f"Blocking cache path read: {str(path_hash)[:5]}", "info")
        files_resp, _ = cache.cache_files(
            path, widget_id, group_ttl_minutes=group_ttl_minutes
        )

    files = []
    already_cleaned = False
    if isinstance(files_resp, dict) and "result" in files_resp:
        files = files_resp.get("result", {}).get("files", []) or []
        already_cleaned = bool(files_resp.get("_cleaned"))
    elif isinstance(files_resp, dict) and "error" in files_resp:
        utils.log(f"Error processing {path_hash}", "error")
        error_tile = utils.make_holding_path(
            utils.get_string(30137).format(label), "alert", hash=path_hash
        )
        files = error_tile.get("result", {}).get("files", [])

    if not files:
        utils.log(f"No items found for {path_hash}")
        empty_tile = utils.make_holding_path(
            utils.get_string(30138).format(label), "information-outline", hash=path_hash
        )
        files = empty_tile.get("result", {}).get("files", [])

    if already_cleaned:
        return files, path_hash

    return cache.clean_directory_files(files), path_hash


class Player(xbmc.Player):
    def __init__(self, monitor=None):
        super().__init__()
        self._monitor = monitor
        self.publish = None
        self.totalTime = -1.0
        self.playingTime = 0.0
        self.info = {}
        self.path = None
        self.type = "unknown"

    def playing_type(self):
        substrings = ("-trailer", "http://")
        is_movie = False
        if self.isPlayingAudio():
            return "music"
        if xbmc.getCondVisibility("VideoPlayer.Content(movies)"):
            is_movie = True
        try:
            filename = self.getPlayingFile()
        except RuntimeError:
            filename = ""
        if filename and filename[:3] == "pvr":
            if xbmc.getCondVisibility("Pvr.IsPlayingTv"):
                return "liveTV"
            if xbmc.getCondVisibility("Pvr.IsPlayingRecording"):
                return "recordedTV"
            if xbmc.getCondVisibility("Pvr.IsPlayingRadio"):
                return "PVRradio"
        if xbmc.getCondVisibility("VideoPlayer.Content(episodes)"):
            if (
                xbmc.getInfoLabel("VideoPlayer.Season") != ""
                and xbmc.getInfoLabel("VideoPlayer.TVShowTitle") != ""
            ):
                return "episode"
        elif is_movie:
            if any(filename.find(s) > -1 for s in substrings):
                return "unknown"
            return "movie"
        return "unknown"

    def onPlayBackStarted(self):
        monitor = getattr(self, "_monitor", None)
        if monitor is not None and hasattr(monitor, "_note_playback_started"):
            monitor._note_playback_started()

    def onAVStarted(self):
        monitor = getattr(self, "_monitor", None)
        if monitor is not None and hasattr(monitor, "_note_playback_started"):
            monitor._note_playback_started()
        self.type = self.playing_type()
        try:
            self.totalTime = float(self.getTotalTime() or -1.0)
        except RuntimeError:
            self.totalTime = -1.0
        try:
            self.path = self.getPlayingFile()
        except RuntimeError:
            self.path = None

        utils.log(f"onAVStarted {self.type} {self.totalTime}", "debug")
        if self.totalTime > 0:
            threading.Thread(target=self.update_playback_time, daemon=True).start()

    def onPlayBackEnded(self):
        utils.log(f"onPlayBackEnded {self.type} {self.totalTime}", "debug")
        self.stopped()

    def onPlayBackStopped(self):
        utils.log(f"onPlayBackStopped {self.type} {self.totalTime}", "debug")
        self.stopped()

    def stopped(self):
        monitor = getattr(self, "_monitor", None)
        if monitor is not None and hasattr(monitor, "_note_playback_ended"):
            monitor._note_playback_ended()
        if self.totalTime > 0 and self.playingTime > 0:
            percent = self.playingTime / self.totalTime
            self.totalTime = -1.0
            self.playingTime = 0.0
            utils.log(f"Playback stopped {percent * 100:.2f}% {self.type}", "debug")
            cache.save_playback_history(self.type, percent, self.path)
            for _, path in cache.widgets_changed_by_watching(self.type):
                cache.push_cache_queue(path)
        else:
            utils.log("Playback stopped before totalTime/playingTime recorded", "debug")

    def update_playback_time(self):
        monitor = self._monitor
        while self.isPlaying():
            if monitor is not None and monitor.abortRequested():
                break
            try:
                self.playingTime = float(self.getTime() or 0.0)
            except RuntimeError:
                break
            if monitor is not None:
                if monitor.waitForAbort(0.5):
                    break
            else:
                if utils.wait_for_abort(0.5):
                    break


class OrderedSetQueue(queue.Queue):
    """Thread-safe FIFO queue preventing duplicate cache jobs."""

    def _init(self, maxsize):
        self.queue = []
        self._seen = set()

    def _put(self, item):
        if item not in self._seen:
            self._seen.add(item)
            self.queue.append(item)

    def _get(self):
        item = self.queue.pop(0)
        self._seen.discard(item)
        return item

    def pop_first_matching(self, predicate):
        """Atomically pop and return the first queued item matching predicate, or None."""
        with self.not_empty:
            for idx, item in enumerate(self.queue):
                if predicate(item):
                    self.queue.pop(idx)
                    self._seen.discard(item)
                    self.not_full.notify()
                    return item
            return None

    def pending_widget_ids(self):
        """Return set of widget IDs currently queued for background refresh."""
        with self.mutex:
            return {
                item[2]
                for item in self._seen
                if isinstance(item, tuple) and len(item) >= 3 and item[2]
            }
