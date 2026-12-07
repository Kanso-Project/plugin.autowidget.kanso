# -*- coding: utf-8 -*-
"""Thread-safe Stale-While-Revalidate predictive widget cache and playback tracker for Kanso AutoWidget."""

import hashlib
import json
import math
import os
import random
import time

import xbmcgui
import xbmcvfs

from resources.lib import manage
from resources.lib.common import settings
from resources.lib.common import utils

_startup_time = time.time()
DEFAULT_CACHE_MINUTES = 15
DEFAULT_CACHE_TIME = 60 * DEFAULT_CACHE_MINUTES
MAX_HISTORY_ENTRIES = 100
NOTIFY_SENDER = "KansoAutoWidget"


def _playback_history_path():
    return os.path.join(utils.get_addon_data(), "cache.history")


def get_effective_ttl_seconds(group_ttl_minutes=None):
    """Resolve effective cache TTL in seconds (per-group override > global setting > 15m default)."""
    if group_ttl_minutes is not None:
        try:
            g_mins = int(float(group_ttl_minutes))
            if g_mins > 0:
                return max(60, g_mins * 60)
        except (ValueError, TypeError):
            pass
    global_mins = settings.get_setting_int("cache.min_ttl_minutes", default=DEFAULT_CACHE_MINUTES)
    if global_mins <= 0:
        global_mins = DEFAULT_CACHE_MINUTES
    return max(60, global_mins * 60)


def clean_directory_files(files):
    """Normalize and clean artwork/cast URLs once (called at cache-write time to keep reads O(1))."""
    cleaned = []
    for file_item in files or []:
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
        cleaned.append(new_file)
    return cleaned


def clear_cache(target=None, widget_id=None):
    addon_data = utils.get_addon_data()
    if not target and not widget_id:
        dialog = xbmcgui.Dialog()
        try:
            choice = dialog.yesno(utils.ADDON_NAME, utils.get_string(30117))
        finally:
            del dialog

        if choice:
            try:
                listing = xbmcvfs.listdir(addon_data)
            except Exception:
                listing = ([], [])
            for fn in [
                i
                for j in listing
                for i in j
                if i.endswith((".cache", ".history", ".queue", ".time"))
            ]:
                utils.remove_file(os.path.join(addon_data, fn))
            utils.update_container(True)
        return

    hashes_to_clear = set()
    if target:
        hashes_to_clear.add(str(target))

    if widget_id:
        widget_def = manage.get_widget_by_id(widget_id)
        if isinstance(widget_def, dict) and widget_def:
            group_id = widget_def.get("group")
            path_ids = widget_def.get("path")
            if isinstance(path_ids, str):
                path_ids = [path_ids]
            elif not isinstance(path_ids, list):
                path_ids = []
            group_def = manage.get_group_by_id(group_id) if group_id else {}
            path_map = {p.get("id"): p for p in group_def.get("paths", []) if isinstance(p, dict)}
            for pid in path_ids:
                pdef = path_map.get(pid)
                if isinstance(pdef, dict):
                    raw_url = (pdef.get("file") or {}).get("file", "")
                    if raw_url:
                        hashes_to_clear.add(path2hash(raw_url))

    for h in hashes_to_clear:
        if h:
            utils.remove_file(os.path.join(addon_data, f"{h}.cache"))

    if widget_id:
        utils.update_container(True, widget_ids=[widget_id])
    else:
        utils.update_container(True)


def hash_from_cache_path(path):
    base = os.path.basename(str(path or ""))
    return os.path.splitext(base)[0]


def path2hash(path):
    if path is not None:
        return hashlib.sha1(str(path).encode("utf-8")).hexdigest()
    return None


def read_history(path, create_if_missing=True):
    path_hash = path2hash(path)
    if not path_hash:
        return None
    history_path = os.path.join(utils.get_addon_data(), f"{path_hash}.history")
    if not xbmcvfs.exists(history_path):
        if create_if_missing:
            cache_data = {"history": [], "widgets": []}
            utils.write_json(history_path, cache_data, compact=True)
            return cache_data
        return None
    return utils.read_json(history_path, default={"history": [], "widgets": []})


def push_cache_queue(path, widget_id=None, group_ttl_minutes=None):
    path_hash = path2hash(path)
    if not path_hash:
        return
    history = read_history(path, create_if_missing=True) or {"history": [], "widgets": []}
    changed = False
    widgets = history.setdefault("widgets", [])
    if widget_id is not None and widget_id not in widgets:
        widgets.append(widget_id)
        changed = True
    if history.get("path", "") != path:
        history["path"] = path
        changed = True
    if group_ttl_minutes is not None:
        try:
            g_mins = int(float(group_ttl_minutes))
        except (ValueError, TypeError):
            g_mins = 0
        if history.get("ttl_minutes") != g_mins:
            history["ttl_minutes"] = g_mins
            changed = True
    if changed:
        history_path = os.path.join(utils.get_addon_data(), f"{path_hash}.history")
        utils.write_json(history_path, history, compact=True)

    command = {
        "jsonrpc": "2.0",
        "method": "JSONRPC.NotifyAll",
        "params": {
            "sender": NOTIFY_SENDER,
            "message": "queue",
            "data": [path_hash, path, widget_id],
        },
        "id": 1,
    }
    # In-process C++ JSON-RPC notify (< 1ms); synchronous avoids CPythonInvoker thread waits
    utils.call_jsonrpc(command)


def widgets_for_path(path):
    path_hash = path2hash(path)
    if not path_hash:
        return set()
    history_path = os.path.join(utils.get_addon_data(), f"{path_hash}.history")
    cache_data = utils.read_json(history_path) if xbmcvfs.exists(history_path) else {}
    if not isinstance(cache_data, dict):
        cache_data = {}
    return set(cache_data.get("widgets") or [])


def _widget_shows_refresh_time(widget_id):
    """Return True if the widget's group resolves show_refresh_time to True."""
    wdef = manage.get_widget_by_id(widget_id)
    if not isinstance(wdef, dict) or not wdef:
        return False
    gdef = manage.get_group_by_id(wdef.get("group"))
    if isinstance(gdef, dict):
        override = gdef.get("show_refresh_time")
        if isinstance(override, bool):
            return override
        val = str(override or "default").strip().lower()
        if val == "true":
            return True
        if val == "false":
            return False
    return settings.get_setting_bool("widgets.show_refresh_time", default=False)


def cache_and_update(path, widget_id, cache_data, notify=None):
    """Fetch fresh directory listing for `path` and return affected widget IDs if content changed."""
    if not path:
        return []
    if not isinstance(cache_data, dict):
        cache_data = read_history(path, create_if_missing=True) or {"history": [], "widgets": []}
    widgets = list(cache_data.get("widgets") or [])
    if widget_id and widget_id not in widgets:
        widgets.append(widget_id)

    if notify is not None and widget_id:
        widget_def = manage.get_widget_by_id(widget_id)
        if widget_def is not None:
            notify(widget_def.get("label", ""), path)

    group_ttl = cache_data.get("ttl_minutes")
    _, files_changed = cache_files(path, widget_id, group_ttl_minutes=group_ttl)
    # Re-read history so widgets bound while this fetch was in-flight are also notified
    latest_widgets = list(widgets)
    for wid in widgets_for_path(path):
        if wid and wid not in latest_widgets:
            latest_widgets.append(wid)
    if files_changed:
        return latest_widgets
    # Even when list items are identical, refresh widgets displaying Last Refresh Time in their title
    return [wid for wid in latest_widgets if _widget_shows_refresh_time(wid)]


def cache_files(path, widget_id, group_ttl_minutes=None):
    info_keys = utils.get_info_keys()
    params = {
        "jsonrpc": "2.0",
        "method": "Files.GetDirectory",
        "params": {
            "properties": info_keys,
            "directory": path,
        },
        "id": 1,
    }
    files = utils.call_jsonrpc(params)
    _, _, changed = cache_expiry(
        path, widget_id, add=files, group_ttl_minutes=group_ttl_minutes
    )
    return files, changed


def cache_expiry(path, widget_id, add=None, background=True, group_ttl_minutes=None):
    addon_data = utils.get_addon_data()
    path_hash = path2hash(path)
    if not path_hash:
        return time.time(), None, False
    cache_path = os.path.join(addon_data, f"{path_hash}.cache")
    history_path = os.path.join(addon_data, f"{path_hash}.history")

    hist_exists = xbmcvfs.exists(history_path)
    cache_data = utils.read_json(history_path) if hist_exists else None
    if not isinstance(cache_data, dict):
        cache_data = {}
        since_read = 0
        hist_dirty = True
    else:
        since_read = time.time() - last_read(path_hash)
        hist_dirty = False

    history = cache_data.setdefault("history", [])
    widgets = cache_data.setdefault("widgets", [])
    if widget_id and widget_id not in widgets:
        widgets.append(widget_id)
        hist_dirty = True
    if path and cache_data.get("path") != path:
        cache_data["path"] = path
        hist_dirty = True
    if group_ttl_minutes is not None:
        try:
            g_mins = int(float(group_ttl_minutes))
        except (ValueError, TypeError):
            g_mins = 0
        if cache_data.get("ttl_minutes") != g_mins:
            cache_data["ttl_minutes"] = g_mins
            hist_dirty = True

    effective_ttl = get_effective_ttl_seconds(cache_data.get("ttl_minutes"))
    expiry = time.time() - 20
    contents = None
    changed = False
    size = 0

    if add is not None:
        raw_files = add.get("result", {}).get("files") if isinstance(add, dict) else None
        if not isinstance(add, dict) or not add:
            result = "Invalid Write (preserved existing cache)"
        elif "error" in add or not raw_files:
            # Stale-While-Revalidate guard: NEVER wipe a good existing cache on transient upstream failure
            result = "Error (preserved existing cache)"
        else:
            cleaned_payload = {
                "result": {"files": clean_directory_files(raw_files)},
                "_cleaned": True,
            }
            cache_json = json.dumps(cleaned_payload, separators=(",", ":"), ensure_ascii=False)
            utils.write_json(cache_path, cleaned_payload, compact=True)
            contents = cleaned_payload
            size = len(cache_json.encode("utf-8"))
            content_hash = path2hash(cache_json)
            changed = history[-1][1] != content_hash if history else True
            history.append((time.time(), content_hash))
            if len(history) > MAX_HISTORY_ENTRIES:
                cache_data["history"] = history[-MAX_HISTORY_ENTRIES:]
                history = cache_data["history"]
            utils.write_json(history_path, cache_data, compact=True)
            pred_dur = predict_update_frequency(history, min_ttl=effective_ttl)
            expiry = history[-1][0] + pred_dur * 0.75
            result = "Wrote"
    else:
        if hist_dirty or not hist_exists:
            utils.write_json(history_path, cache_data, compact=True)

        if not xbmcvfs.exists(cache_path):
            result = "Empty"
            if background:
                contents = utils.make_holding_path(utils.get_string(30143), "refresh")
                push_cache_queue(
                    path, widget_id=widget_id, group_ttl_minutes=cache_data.get("ttl_minutes")
                )
        else:
            contents = utils.read_json(cache_path, log_file=True, default=None)
            if not contents:
                result = "Invalid Read"
                if background:
                    contents = utils.make_holding_path(
                        utils.get_string(30137).format(path_hash), "alert"
                    )
                    push_cache_queue(
                        path, widget_id=widget_id, group_ttl_minutes=cache_data.get("ttl_minutes")
                    )
            else:
                size = utils.get_file_size(cache_path)
                if history:
                    expiry = history[-1][0] + predict_update_frequency(history, min_ttl=effective_ttl)
                if expiry > time.time():
                    result = "Read"
                elif not background:
                    result = "Skip already updated"
                else:
                    # Stale-While-Revalidate: serve cached items immediately while revalidating
                    push_cache_queue(
                        path, widget_id=widget_id, group_ttl_minutes=cache_data.get("ttl_minutes")
                    )
                    result = "Read and queue"

    utils.log(
        f"{result} cache {size}B (exp:{utils.ft(expiry - time.time())}, last:{utils.ft(since_read)}): {path_hash[:5]} {widgets}",
        "info",
    )
    return expiry, contents, changed


def last_read(path_hash):
    path = os.path.join(utils.get_addon_data(), f"{path_hash}.history")
    translated = utils.translatePath(path)
    try:
        if os.path.exists(translated):
            return os.path.getmtime(translated)
    except OSError:
        pass
    try:
        return xbmcvfs.Stat(path).st_mtime()
    except Exception:
        return 0


def get_path_last_refresh(path):
    """Return Unix timestamp of the last successful cache write for `path` via O(1) stat."""
    path_hash = path2hash(path)
    if not path_hash:
        return 0.0
    cache_path = os.path.join(utils.get_addon_data(), f"{path_hash}.cache")
    translated = utils.translatePath(cache_path)
    try:
        if os.path.exists(translated):
            return float(os.path.getmtime(translated))
    except OSError:
        pass
    try:
        if xbmcvfs.exists(cache_path):
            return float(xbmcvfs.Stat(cache_path).st_mtime() or 0.0)
    except Exception:
        pass
    return 0.0


def get_group_last_refresh(group_def, path_ids=None):
    """Return the most recent cache refresh timestamp across a group's (or subset's) paths."""
    if not isinstance(group_def, dict):
        return 0.0
    paths = group_def.get("paths") or []
    allowed = set(path_ids) if path_ids is not None else None
    latest = 0.0
    for p in paths:
        if not isinstance(p, dict) or p.get("hidden"):
            continue
        if allowed is not None and p.get("id") not in allowed:
            continue
        url = (p.get("file") or {}).get("file", "")
        if not url:
            continue
        ts = get_path_last_refresh(url)
        if ts > latest:
            latest = ts
    return latest


def predict_update_frequency(history, min_ttl=None):
    base_ttl = float(min_ttl if min_ttl is not None else get_effective_ttl_seconds())
    if not history:
        return base_ttl
    update_count = 0
    duration = 0
    changes = []
    last_when, last = history[0]
    for when, content in history[1:]:
        update_count += 1
        if content == last:
            duration += when - last_when
        else:
            duration = (when - last_when) / 2.0
            changes.append((duration, update_count))
            duration = 0
            update_count = 0
        last_when = when
        last = content
    if not changes and duration:
        changes.append((duration, update_count))

    durations = [d for d, count in changes if count > 1]
    if not durations:
        return base_ttl
    med_dur = sorted(durations)[max(0, int(math.floor(len(durations) / 2)) - 1)]
    avg_dur = sum(durations) / len(durations)
    total_counts = sum(c for _, c in changes) or 1
    weighted = sum(d * c for d, c in changes) / total_counts
    ones = len([c for _, c in changes if c == 1]) / float(len(changes))
    utils.log(
        f"avg_dur {avg_dur:0.0f}s, med_dur {med_dur:0.0f}s, weighted {weighted:0.0f}s, ones {ones:0.2f}",
        "debug",
    )
    if ones > 0.9 or base_ttl > avg_dur / 2.0:
        return base_ttl
    return avg_dur / 2.0


def get_cache_stats():
    """Return summary metrics for Tools -> Cache & Widget Status."""
    addon_data = utils.get_addon_data()
    try:
        files = xbmcvfs.listdir(addon_data)[1]
    except Exception:
        files = []
    groups = [f for f in files if f.endswith(".group")]
    widgets = [f for f in files if f.endswith(".widget")]
    caches = [f for f in files if f.endswith(".cache")]
    total_bytes = sum(utils.get_file_size(os.path.join(addon_data, f)) for f in caches)
    return {
        "groups": len(groups),
        "widgets": len(widgets),
        "cached_paths": len(caches),
        "total_bytes": total_bytes,
    }


def get_expired_active_paths(max_items=4):
    """Return expired (path_hash, path, widget_id) entries for active widgets, oldest-expired first."""
    active_wids = {
        w.get("id") for w in manage.find_defined_widgets() if isinstance(w, dict) and w.get("id")
    }
    if not active_wids:
        return []

    addon_data = utils.get_addon_data()
    try:
        files = xbmcvfs.listdir(addon_data)[1]
    except Exception:
        return []

    now = time.time()
    expired = []
    for fn in files:
        if not fn.endswith(".history") or fn == "cache.history":
            continue
        hist_path = os.path.join(addon_data, fn)
        path_hash = os.path.splitext(fn)[0]
        hist_data = utils.read_json(hist_path, default={})
        if not isinstance(hist_data, dict):
            continue
        path = str(hist_data.get("path") or "")
        history = hist_data.get("history") or []
        if not path or not history or "page=" in path:
            continue
        matched_wid = None
        for wid in hist_data.get("widgets") or []:
            if wid in active_wids:
                matched_wid = wid
                break
        if not matched_wid:
            continue
        try:
            last_ts = float(history[-1][0])
        except (ValueError, TypeError, IndexError):
            continue
        effective_ttl = get_effective_ttl_seconds(hist_data.get("ttl_minutes"))
        expiry = last_ts + predict_update_frequency(history, min_ttl=effective_ttl)
        if expiry <= now:
            expired.append((expiry, path_hash, path, matched_wid))

    expired.sort(key=lambda entry: entry[0])
    limit = int(max_items or 0)
    sliced = expired[:limit] if limit > 0 else expired
    return [(h, p, wid) for _, h, p, wid in sliced]


def prune_orphan_caches(active_widget_ids, max_age_days=7):
    """Remove orphaned .cache/.history files whose widgets no longer exist and are stale."""
    addon_data = utils.get_addon_data()
    active_set = set(active_widget_ids or [])
    cutoff = time.time() - (float(max_age_days) * 86400.0)
    pruned = 0
    try:
        files = xbmcvfs.listdir(addon_data)[1]
    except Exception:
        return 0

    for fn in files:
        if not fn.endswith(".history") or fn == "cache.history":
            continue
        hist_path = os.path.join(addon_data, fn)
        path_hash = os.path.splitext(fn)[0]
        hist = utils.read_json(hist_path, default={})
        if not isinstance(hist, dict):
            continue
        widgets = [w for w in (hist.get("widgets") or []) if w in active_set]
        mtime = last_read(path_hash)
        if not widgets and mtime > 0 and mtime < cutoff:
            utils.remove_file(hist_path)
            utils.remove_file(os.path.join(addon_data, f"{path_hash}.cache"))
            pruned += 1
    return pruned


def widgets_changed_by_watching(media_type):
    addon_data = utils.get_addon_data()
    try:
        files = xbmcvfs.listdir(addon_data)[1]
    except Exception:
        files = []

    all_hist = [
        os.path.join(addon_data, x)
        for x in files
        if x.endswith(".history") and x != "cache.history"
    ]
    all_hist = [
        hist_path
        for hist_path in all_hist
        if (last_read(os.path.splitext(os.path.basename(hist_path))[0]) - _startup_time) >= 0
    ]
    if not all_hist:
        return

    plays = utils.read_json(_playback_history_path(), default={}).get("plays", [])
    plays_for_type = [(ts, t) for ts, t in plays if t == media_type or media_type is None]
    priority = sorted(
        [
            (
                chance_playback_updates_widget(cache_data, plays_for_type),
                cache_data.get("path", ""),
                hist_path,
            )
            for hist_path, cache_data in [(p, utils.read_json(p, default={})) for p in all_hist]
            if isinstance(cache_data, dict) and cache_data.get("path")
        ],
        reverse=True,
    )
    if not priority:
        return

    count_prob_changed = 0
    randoms = 0
    for i, (chance, path, _) in enumerate(priority):
        path_hash = path2hash(path)
        if "page=" in path:
            continue
        if chance >= 0.3 or i < 7:
            utils.log(f"Queue {chance * 100:.2f}% {path_hash[:5]} {path}", "info")
            count_prob_changed += 1
            yield path_hash, path
        elif random.random() <= (1.0 / len(priority)):
            utils.log(f"Queue random {chance * 100:.2f}% {path_hash[:5]} {path}", "info")
            randoms += 1
            yield path_hash, path
        else:
            utils.log(f"Prob unchanged after playback {chance * 100:.2f}% {path_hash[:5]} {path}", "debug")
    utils.log(
        f"=== End Widget update: {count_prob_changed} prob changed after playback, {randoms} randoms",
        "info",
    )


def chance_playback_updates_widget(cache_data, plays, cutoff_time=60 * 60):
    history = list(cache_data.get("history") or [])
    hist_len = len(history)
    path = cache_data.get("path", "")

    changes = non_changes = unrelated_changes = too_late_changes = 0
    update = ""
    update_time = 0
    last_update = ""
    last_update_time = 0

    for play_time, _ in plays:
        while (update_time - play_time) <= 0:
            last_update = update
            last_update_time = update_time
            if not history:
                break
            update_time, update = history.pop(0)
            if (update_time - play_time) > 0:
                break
            if update != last_update:
                unrelated_changes += 1

        if not update_time:
            break
        if not last_update:
            continue
        if update == last_update:
            if update_time != last_update_time:
                non_changes += 1
        elif (update_time - play_time) <= cutoff_time:
            changes += 1
        else:
            too_late_changes += 1

    datapoints = float(changes + too_late_changes + non_changes)
    all_changes = float(datapoints + unrelated_changes)
    if all_changes == 0:
        prob = 1.0
    else:
        prob = changes / all_changes
        unknown_weight = 4.0
        prob = (prob * datapoints + 0.5 * unknown_weight) / (datapoints + unknown_weight)

    utils.log(
        f"prob:{prob * 100:.2f}% changes:{changes} non_changes:{non_changes} "
        f"non_play_changes:{unrelated_changes} too_late:{too_late_changes} plays:{len(plays)} hist:{hist_len}: {path}",
        "debug",
    )
    return prob


def save_playback_history(media_type, playback_percentage, path):
    hist_path = _playback_history_path()
    history = utils.read_json(hist_path, default={})
    if not isinstance(history, dict):
        history = {}
    plays = history.setdefault("plays", [])
    plays.append((time.time(), media_type))
    if len(plays) > 500:
        history["plays"] = plays[-500:]
    utils.write_json(hist_path, history, compact=True)
