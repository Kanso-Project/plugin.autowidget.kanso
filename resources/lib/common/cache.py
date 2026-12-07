# -*- coding: utf-8 -*-
"""Thread-safe predictive widget cache and playback-history tracker for Kanso AutoWidget."""

import hashlib
import json
import math
import os
import random
import threading
import time

import xbmc
import xbmcgui
import xbmcvfs

from resources.lib import manage
from resources.lib.common import utils

_startup_time = time.time()
DEFAULT_CACHE_TIME = 60 * 5
NOTIFY_SENDER = "KansoAutoWidget"


def _playback_history_path():
    return os.path.join(utils.get_addon_data(), "cache.history")


def clear_cache(target=None):
    addon_data = utils.get_addon_data()
    if not target:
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
            for file in [
                i
                for j in listing
                for i in j
                if i.endswith((".cache", ".history", ".queue", ".time"))
            ]:
                utils.remove_file(os.path.join(addon_data, file))
    else:
        utils.remove_file(os.path.join(addon_data, f"{target}.cache"))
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
            utils.write_json(history_path, cache_data)
            return cache_data
        return None
    return utils.read_json(history_path, default={"history": [], "widgets": []})


def push_cache_queue(path, widget_id=None):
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
    if changed:
        history_path = os.path.join(utils.get_addon_data(), f"{path_hash}.history")
        utils.write_json(history_path, history)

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

    def send():
        monitor = xbmc.Monitor()
        try:
            for _ in range(10):
                if monitor.abortRequested():
                    return
                if utils.call_jsonrpc(command):
                    return
                if monitor.waitForAbort(0.5):
                    return
        finally:
            del monitor

    threading.Thread(target=send, daemon=True).start()


def widgets_for_path(path):
    path_hash = path2hash(path)
    if not path_hash:
        return set()
    history_path = os.path.join(utils.get_addon_data(), f"{path_hash}.history")
    cache_data = utils.read_json(history_path) if xbmcvfs.exists(history_path) else {}
    if not isinstance(cache_data, dict):
        cache_data = {}
    return set(cache_data.get("widgets") or [])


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

    _, files_changed = cache_files(path, widget_id)
    return widgets if files_changed else []


def cache_files(path, widget_id):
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
    _, _, changed = cache_expiry(path, widget_id, add=files)
    return files, changed


def cache_expiry(path, widget_id, add=None, background=True):
    addon_data = utils.get_addon_data()
    path_hash = path2hash(path)
    if not path_hash:
        return time.time(), None, False
    cache_path = os.path.join(addon_data, f"{path_hash}.cache")
    history_path = os.path.join(addon_data, f"{path_hash}.history")

    cache_data = utils.read_json(history_path) if xbmcvfs.exists(history_path) else None
    if not isinstance(cache_data, dict):
        cache_data = {}
        since_read = 0
    else:
        since_read = time.time() - last_read(path_hash)

    history = cache_data.setdefault("history", [])
    widgets = cache_data.setdefault("widgets", [])
    if widget_id and widget_id not in widgets:
        widgets.append(widget_id)

    expiry = time.time() - 20
    contents = None
    changed = True
    size = 0

    if add is not None:
        cache_json = json.dumps(add) if isinstance(add, dict) else ""
        if not add or not cache_json.strip():
            result = "Invalid Write"
        elif "error" in add or not add.get("result", {}).get("files"):
            result = "Error"
        else:
            utils.write_json(cache_path, add)
            contents = add
            size = len(cache_json)
            content_hash = path2hash(cache_json)
            changed = history[-1][1] != content_hash if history else True
            history.append((time.time(), content_hash))
            if cache_data.get("path") != path:
                cache_data["path"] = path
            utils.write_json(history_path, cache_data)
            pred_dur = predict_update_frequency(history)
            expiry = history[-1][0] + pred_dur * 0.75
            result = "Wrote"
    else:
        utils.write_json(history_path, cache_data)
        if not xbmcvfs.exists(cache_path):
            result = "Empty"
            if background:
                contents = utils.make_holding_path(utils.get_string(30143), "refresh")
                push_cache_queue(path, widget_id=widget_id)
        else:
            contents = utils.read_json(cache_path, log_file=True, default=None)
            if not contents:
                result = "Invalid Read"
                if background:
                    contents = utils.make_holding_path(
                        utils.get_string(30137).format(path_hash), "alert"
                    )
                    push_cache_queue(path, widget_id=widget_id)
            else:
                size = len(json.dumps(contents))
                if history:
                    expiry = history[-1][0] + predict_update_frequency(history)
                if expiry > time.time():
                    result = "Read"
                elif not background:
                    result = "Skip already updated"
                else:
                    push_cache_queue(path, widget_id=widget_id)
                    result = "Read and queue"

    utils.log(
        f"{result} cache {size}B (exp:{utils.ft(expiry - time.time())}, last:{utils.ft(since_read)}): {path_hash[:5]} {widgets}",
        "info",
    )
    return expiry, contents, changed


def last_read(path_hash):
    path = os.path.join(utils.get_addon_data(), f"{path_hash}.history")
    try:
        return xbmcvfs.Stat(path).st_mtime()
    except Exception:
        return 0


def predict_update_frequency(history):
    if not history:
        return DEFAULT_CACHE_TIME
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
        return DEFAULT_CACHE_TIME
    med_dur = sorted(durations)[max(0, int(math.floor(len(durations) / 2)) - 1)]
    avg_dur = sum(durations) / len(durations)
    total_counts = sum(c for _, c in changes) or 1
    weighted = sum(d * c for d, c in changes) / total_counts
    ones = len([c for _, c in changes if c == 1]) / float(len(changes))
    utils.log(
        f"avg_dur {avg_dur:0.0f}s, med_dur {med_dur:0.0f}s, weighted {weighted:0.0f}s, ones {ones:0.2f}",
        "debug",
    )
    if ones > 0.9 or DEFAULT_CACHE_TIME > avg_dur / 2.0:
        return DEFAULT_CACHE_TIME
    return avg_dur / 2.0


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
        if (xbmcvfs.Stat(hist_path).st_mtime() - _startup_time) >= 0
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
    utils.write_json(hist_path, history)
