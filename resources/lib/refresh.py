# -*- coding: utf-8 -*-
"""Background widget refresh daemon, player monitor, and directory cache loader for Kanso AutoWidget."""

import json
import os
import queue
import random
import threading
import time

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


class RefreshService(xbmc.Monitor):
    def __init__(self, start_loop=True):
        """Initialize Kanso AutoWidget background service (Kodi 21/22 abort-safe daemon threads)."""
        super().__init__()
        mem_free_mb = utils.parse_free_memory_mb(default=512.0)
        self.low_end = mem_free_mb < 500.0
        utils.log(
            f"+++++ STARTING KANSO AUTOWIDGET SERVICE Free Ram: {mem_free_mb:.1f} MB, Low End: {self.low_end} +++++",
            "info",
        )

        self.refresh_enabled = 0
        self.refresh_duration = 2.0
        self.refresh_notification = 1
        self.refresh_sound = False

        self.player = Player(monitor=self)
        utils.ensure_addon_data()
        self._update_properties()
        self._clean_widgets()
        self.queue = OrderedSetQueue()
        self._workers = []
        for _ in range(1 if self.low_end else 4):
            thread = threading.Thread(target=self._processQueue, daemon=True)
            thread.start()
            self._workers.append(thread)
        if start_loop:
            self._update_widgets()

    def onSettingsChanged(self):
        self._update_properties()

    def _update_properties(self):
        for setting_id, prop_name in _PROPERTY_MAP:
            val = settings.get_setting(setting_id)
            utils.log(f"{setting_id}: {val}")
            if val:
                utils.set_property(prop_name, val)
            else:
                utils.clear_property(prop_name)
        self._reload_settings()

    def _reload_settings(self):
        self.refresh_enabled = settings.get_setting_int("service.refresh_enabled", default=0)
        self.refresh_duration = max(0.25, settings.get_setting_float("service.refresh_duration", default=2.0))
        self.refresh_notification = settings.get_setting_int("service.refresh_notification", default=1)
        self.refresh_sound = settings.get_setting_bool("service.refresh_sound", default=False)
        utils.update_container(True)

    def _clean_widgets(self):
        for widget_def in manage.find_defined_widgets():
            wid = widget_def.get("id")
            if wid and not manage.clean(wid):
                utils.log(f"Resetting {wid}")
                update_path(wid, "reset")

    def tick(self, step, max_secs, abort_check=None):
        """Yield every `step` seconds up to `max_secs`, aborting immediately on Kodi shutdown."""
        elapsed = 0.0
        while elapsed < max_secs and not (abort_check and abort_check()):
            if self.waitForAbort(step):
                break
            elapsed += step
            yield elapsed

    def _update_widgets(self):
        if self.low_end and self.waitForAbort(30):
            return

        startup = True
        while not self.abortRequested():
            self._refresh(startup)
            startup = False

            wait_secs = max(60.0, 3600.0 * self.refresh_duration)
            utils.log(f"Time till refresh: {wait_secs:.0f}s", "info")
            for _ in self.tick(step=5, max_secs=wait_secs):
                if self.abortRequested():
                    break

    def onNotification(self, sender, method, data):
        if sender == cache.NOTIFY_SENDER:
            try:
                parsed = json.loads(data) if isinstance(data, str) else data
                if isinstance(parsed, (list, tuple)) and len(parsed) == 3:
                    utils.log(f"Added to queue: {parsed[0]} {parsed[1]} {parsed[2]}", "info")
                    self.queue.put(tuple(parsed))
                    return True
            except Exception as e:
                utils.log(f"Invalid notification payload: {e}", "debug")
        return False

    def _processQueue(self):
        if self.low_end and self.waitForAbort(70):
            return
        utils.log("Starting processing queue", "info")

        addon_data = utils.get_addon_data()
        while not self.abortRequested():
            if self.player.isPlayingVideo():
                if self.waitForAbort(0.5):
                    break
                continue
            try:
                path_hash, path, widget_id = self.queue.get(timeout=1.0)
            except queue.Empty:
                continue

            history_path = os.path.join(addon_data, f"{path_hash}.history")
            cache_data = utils.read_json(history_path) if xbmcvfs.exists(history_path) else None
            utils.log(f"Dequeued cache update: {str(path_hash)[:5]} {path}", "info")

            try:
                affected_widgets = set(cache.cache_and_update(path, widget_id, cache_data))
            except Exception as e:
                utils.log(f"Queue cache update error for {path}: {e}", "error")
                affected_widgets = set()

            if self.abortRequested():
                break
            if self.player.isPlayingVideo():
                continue

            for wid in affected_widgets:
                widget_def = manage.get_widget_by_id(wid)
                if widget_def:
                    _update_strings(widget_def)
            if (
                xbmcvfs.exists(os.path.join(addon_data, "refresh.time"))
                and utils.get_active_window() == "home"
            ):
                utils.update_container(True)

        utils.log("Stop processing queue", "info")

    def _refresh(self, startup=False):
        if self.refresh_enabled in (0, 1) and manage.find_defined_widgets():
            notification = False
            if self.refresh_enabled == 1 and self.player.isPlayingVideo():
                utils.log("+++++ PLAYBACK DETECTED, SKIPPING AUTOWIDGET REFRESH +++++", "info")
                return
            if self.refresh_notification == 0:
                notification = True
            elif self.refresh_notification == 1 and not self.player.isPlayingVideo():
                notification = True

            utils.log("+++++ REFRESHING AUTOWIDGETS +++++", "info")
            refresh_paths(notify=notification and not startup)
        else:
            utils.log("+++++ AUTOWIDGET REFRESHING NOT ENABLED +++++", "info")

        if not startup:
            return
        utils.log("+++++ Refreshing widgets changed after playback in case of crash +++++", "info")
        for _, path in cache.widgets_changed_by_watching(None):
            cache.push_cache_queue(path)


def _update_strings(widget_def):
    refresh_prop = skin_string_pattern.format(widget_def["id"], "refresh")
    utils.set_property(refresh_prop, str(time.time()))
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
    elif target == "reset":
        if stack and isinstance(stack[0], dict):
            widget_def["path"] = stack[0].get("id", "")
        widget_def["stack"] = []

    manage.save_path_details(widget_def)
    _update_strings(widget_def)
    utils.update_container(True)
    back_to_top(target)


def back_to_top(target):
    if target != "next":
        return
    for action in ("back", "firstpage", "right"):
        utils.call_builtin(f"Action({action})", 100)


def refresh(widget_id, widget_def=None, paths=None, force=False, single=False):
    if widget_id == "auto":
        widget_id = utils.get_infolabel("ListItem.Property(autoID)")

    if not widget_def:
        widget_def = manage.get_widget_by_id(widget_id)
    if not isinstance(widget_def, dict) or not widget_def:
        return paths

    if widget_def.get("action") in ("static", "merged"):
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

        if not paths:
            cycle_paths = widget_def.get("cycle_paths")
            if cycle_paths is None:
                cycle_paths = [p.get("id") for p in manage.find_defined_paths(group_id) if p.get("id")]
                widget_def["cycle_paths"] = cycle_paths
            paths = list(cycle_paths)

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
            utils.update_container(True)

    return paths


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

    for group_def in manage.find_defined_groups():
        paths = []
        widgets = manage.find_defined_widgets(group_def["id"])
        for widget_def in widgets:
            paths = refresh(
                widget_def["id"], widget_def=widget_def, paths=paths, force=force
            )

    utils.update_container(True)
    return True, utils.ADDON_NAME


def get_files_list(path, label=None, widget_id=None, background=True):
    path_hash = cache.path2hash(path)
    _, files_resp, _ = cache.cache_expiry(path, widget_id, background=background)
    if files_resp is None:
        utils.log(f"Blocking cache path read: {str(path_hash)[:5]}", "info")
        files_resp, _ = cache.cache_files(path, widget_id)

    files = []
    if isinstance(files_resp, dict) and "result" in files_resp:
        files = files_resp.get("result", {}).get("files", []) or []
    elif isinstance(files_resp, dict) and "error" in files_resp:
        utils.log(f"Error processing {path_hash}", "error")
        error_tile = utils.make_holding_path(
            utils.get_string(30137).format(label), "alert", hash=path_hash
        )
        files = error_tile.get("result", {}).get("files", [])
        cache_path = os.path.join(utils.get_addon_data(), f"{path_hash}.cache")
        if xbmcvfs.exists(cache_path):
            utils.remove_file(cache_path)
        utils.log(f"Invalid cache file removed for {path_hash}")

    if not files:
        utils.log(f"No items found for {path_hash}")
        empty_tile = utils.make_holding_path(
            utils.get_string(30138).format(label), "information-outline", hash=path_hash
        )
        files = empty_tile.get("result", {}).get("files", [])

    new_files = []
    for file_item in files:
        if not isinstance(file_item, dict):
            continue
        new_file = {k: v for k, v in file_item.items() if v is not None}
        if isinstance(new_file.get("art"), dict):
            new_file["art"] = {
                art_k: utils.clean_artwork_url(art_v)
                for art_k, art_v in new_file["art"].items()
                if art_v is not None
            }
        if isinstance(new_file.get("cast"), list):
            clean_cast = []
            for entry in new_file["cast"]:
                if isinstance(entry, dict):
                    copy_entry = dict(entry)
                    copy_entry["thumbnail"] = utils.clean_artwork_url(entry.get("thumbnail", ""))
                    clean_cast.append(copy_entry)
                else:
                    clean_cast.append(entry)
            new_file["cast"] = clean_cast
        new_files.append(new_file)

    return new_files, path_hash


def is_duplicate(title, titles):
    if not settings.get_setting_bool("widgets.hide_duplicates", default=True):
        return False

    prefer_eps = settings.get_setting_bool("widgets.prefer_episodes", default=True)
    mtype = title.get("type")
    if mtype == "movie":
        return (title.get("label"), title.get("imdbnumber")) in [
            (t.get("label"), t.get("imdbnumber")) for t in titles
        ]
    if (mtype == "tvshow" and prefer_eps) or (mtype == "episode" and not prefer_eps):
        return title.get("showtitle") in [t.get("showtitle") for t in titles]
    return False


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
            if any(s in filename for s in substrings):
                is_movie = False
        if is_movie:
            return "movie"
        if xbmc.getCondVisibility("VideoPlayer.Content(episodes)"):
            if (
                xbmc.getInfoLabel("VideoPlayer.Season") != ""
                and xbmc.getInfoLabel("VideoPlayer.TVShowTitle") != ""
            ):
                return "episode"
        if xbmc.getCondVisibility("Player.IsInternetStream"):
            return "stream"
        return "unknown"

    def onPlayBackStarted(self):
        try:
            self.totalTime = float(self.getTotalTime())
        except RuntimeError:
            self.totalTime = -1.0
        if self.totalTime <= 0:
            self.totalTime = -1.0

        self.type = self.playing_type()
        try:
            self.path = self.getPlayingFile()
        except RuntimeError:
            self.path = ""

        def update_playback_time():
            mon = self._monitor or xbmc.Monitor()
            owns_mon = self._monitor is None
            try:
                while not mon.abortRequested() and self.isPlaying():
                    try:
                        self.playingTime = float(self.getTime())
                    except RuntimeError:
                        break
                    if mon.waitForAbort(0.5):
                        break
            finally:
                if owns_mon:
                    del mon

        threading.Thread(target=update_playback_time, daemon=True).start()

    def onPlayBackEnded(self):
        utils.log("Kanso AutoWidget onPlayBackEnded callback", "info")
        try:
            tt = float(self.totalTime)
            tp = float(self.playingTime)
            pp = int(100 * tp / tt) if tt > 0 else -1
        except (RuntimeError, OverflowError, ZeroDivisionError, ValueError):
            pp = -1

        media_type = getattr(self, "type", "unknown")
        played_path = getattr(self, "path", "")
        self.totalTime = -1.0
        self.playingTime = 0.0
        self.info = {}

        cache.save_playback_history(media_type, pp, played_path)
        utils.log(f"recorded playback of {pp}% {media_type}", "info")

        for _, path in cache.widgets_changed_by_watching(media_type):
            cache.push_cache_queue(path)
        utils.log("++ Finished queueing widget updates after playback ++", "info")

    def onPlayBackStopped(self):
        self.onPlayBackEnded()

    def onPlayBackSeek(self, seek_time, seekOffset):
        self.playingTime = seek_time


class OrderedSetQueue(queue.Queue):
    def _init(self, maxsize):
        self.queue = {}

    def _put(self, item):
        self.queue[item] = None

    def _get(self):
        val = next(iter(self.queue.keys()))
        del self.queue[val]
        return val
