# -*- coding: utf-8 -*-
"""Group, path, and widget persistence & O(1) orphan cleanup for Kanso AutoWidget."""

import os
import random
import time

import xbmcgui
import xbmcvfs

from resources.lib.common import settings
from resources.lib.common import utils


def _get_skin_shortcuts_dir():
    return settings.get_addon_info("profile", addon="script.skinshortcuts")


def _collect_skin_reference_files():
    files = []
    params = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "Addons.GetAddons",
        "params": {"type": "xbmc.gui.skin"},
    }
    addons = utils.call_jsonrpc(params)
    if isinstance(addons, dict) and "error" not in addons:
        for addon in addons.get("result", {}).get("addons", []):
            aid = addon.get("addonid")
            profile = settings.get_addon_info("profile", addon=aid)
            if profile:
                path = os.path.join(profile, "settings.xml")
                if xbmcvfs.exists(path):
                    files.append(path)
            skin_root = settings.get_addon_info("path", addon=aid)
            if skin_root:
                for sub in ("1080i", "xml", "720p"):
                    inc = os.path.join(skin_root, sub, "script-skinshortcuts-includes.xml")
                    if xbmcvfs.exists(inc):
                        files.append(inc)

    # Also check active skin's script-skinshortcuts-includes.xml via special://skin/
    for sub in ("1080i", "xml", "720p"):
        inc = f"special://skin/{sub}/script-skinshortcuts-includes.xml"
        if xbmcvfs.exists(inc) and inc not in files:
            files.append(inc)

    # Scan script.skinshortcuts userdata (root and subdirectories)
    skin_shortcuts = _get_skin_shortcuts_dir() or "special://profile/addon_data/script.skinshortcuts/"
    if skin_shortcuts and xbmcvfs.exists(skin_shortcuts):
        try:
            dirs, shortcut_files = xbmcvfs.listdir(skin_shortcuts)
        except Exception:
            dirs, shortcut_files = [], []
        for xml in shortcut_files:
            if xml.endswith((".xml", ".properties")):
                files.append(os.path.join(skin_shortcuts, xml))
        for subdir in dirs:
            sub_path = os.path.join(skin_shortcuts, subdir)
            try:
                sub_files = xbmcvfs.listdir(sub_path)[1]
            except Exception:
                sub_files = []
            for xml in sub_files:
                if xml.endswith((".xml", ".properties")):
                    files.append(os.path.join(sub_path, xml))

    guisettings = "special://profile/guisettings.xml"
    if xbmcvfs.exists(guisettings):
        files.append(guisettings)

    return files


def _load_skin_references_blob():
    """Read all skin/skinshortcuts XML files ONCE per clean() pass instead of O(W * F)."""
    chunks = []
    for file_path in _collect_skin_reference_files():
        body = utils.read_file(file_path)
        if body:
            chunks.append(body)
    return "\n".join(chunks)


def clean(widget_id=None, notify=False, all=False):
    addon_data = utils.get_addon_data()
    skin_blob = _load_skin_references_blob()

    # Fail-safe: if no skin reference files could be read at all, NEVER wipe user widgets
    if not skin_blob.strip():
        utils.log("No skin reference files readable; skipping destructive widget clean", "warning")
        if notify:
            dialog = xbmcgui.Dialog()
            try:
                dialog.notification(utils.ADDON_NAME, utils.get_string(30105).format("No"))
            finally:
                del dialog
        if all:
            return find_defined_widgets()
        return False if widget_id else 0

    if widget_id and not all:
        if widget_id in skin_blob:
            utils.log(f"{widget_id} found in skin references; not cleaning")
            return False
        utils.log(f"{widget_id} not found; cleaning")
        utils.remove_file(os.path.join(addon_data, f"{widget_id}.widget"))
        return True

    removed = 0
    surviving_ids = []
    for widget in find_defined_widgets():
        wid = widget.get("id", "")
        if not wid:
            continue
        if all:
            found = wid in skin_blob
        else:
            found = bool(get_group_by_id(widget.get("group"))) or (wid in skin_blob)

        if found:
            surviving_ids.append(wid)
        else:
            utils.log(f"{wid} not found; cleaning")
            utils.remove_file(os.path.join(addon_data, f"{wid}.widget"))
            removed += 1

    # Also prune old orphaned .cache/.history files
    try:
        from resources.lib.common import cache as _cache

        _cache.prune_orphan_caches(surviving_ids)
    except Exception:
        pass

    if notify:
        dialog = xbmcgui.Dialog()
        try:
            dialog.notification(
                utils.ADDON_NAME,
                utils.get_string(30105).format("No" if removed == 0 else removed),
            )
        finally:
            del dialog

    if all:
        return find_defined_widgets()
    return removed


def initialize(group_def, action, widget_id, save=True, keep=None):
    duration = settings.get_setting_float("service.refresh_duration", default=2.0)
    paths = group_def.get("paths", [])
    path_def = []
    cycle_paths = []

    path_idx = 0
    if action != "merged":
        if action == "static" and keep is not None and 0 <= keep < len(paths):
            path_def = paths[keep]["id"]
        elif action in ("random", "next") and paths:
            if keep is None:
                path_idx = random.randrange(len(paths)) if action == "random" else 0
            else:
                valid_keep = [idx for idx in keep if 0 <= idx < len(paths)]
                if valid_keep:
                    path_idx = (
                        valid_keep[random.randrange(len(valid_keep))]
                        if action == "random"
                        else valid_keep[0]
                    )
                    cycle_paths = [paths[idx]["id"] for idx in valid_keep]
            path_def = paths[path_idx]["id"]
    elif action == "merged" and keep:
        path_def = [paths[idx]["id"] for idx in keep if 0 <= idx < len(paths)]

    params = {
        "action": action,
        "id": widget_id,
        "group": group_def["id"],
        "refresh": duration,
        "path": path_def,
        "version": settings.get_addon_info("version"),
        "current": path_idx,
        "sort_by": "default",
        "sort_seed": int(time.time()),
        "show_next": -1,
        "paged": "default",
        "page_size": -1,
        "virtual_page": 0,
    }
    if cycle_paths:
        params["cycle_paths"] = cycle_paths
    if action == "merged":
        params["merge_order"] = "default"
        params["item_limit"] = -1

    if save:
        save_path_details(params)

    return params


def would_create_cycle(parent_group_id, child_group_id):
    """Return True if linking child_group_id under parent_group_id creates a circular subgroup graph."""
    if not parent_group_id or not child_group_id:
        return True
    if parent_group_id == child_group_id:
        return True

    visited = set()
    frontier = [child_group_id]
    while frontier:
        current_id = frontier.pop(0)
        if current_id in visited:
            continue
        visited.add(current_id)
        gdef = get_group_by_id(current_id)
        if not isinstance(gdef, dict):
            continue
        for p in gdef.get("paths", []) or []:
            if not isinstance(p, dict) or p.get("target") != "subgroup":
                continue
            sub_id = str(p.get("subgroup_id") or "")
            if sub_id == parent_group_id:
                return True
            if sub_id and sub_id not in visited:
                frontier.append(sub_id)
    return False


def toggle_path_hidden(group_id, path_id):
    """Toggle hidden visibility state on a path inside a group and refresh container."""
    group_def = get_group_by_id(group_id)
    if not isinstance(group_def, dict) or not group_def:
        return None
    for p in group_def.get("paths", []):
        if isinstance(p, dict) and p.get("id") == path_id:
            new_state = not bool(p.get("hidden", False))
            p["hidden"] = new_state
            write_path(group_def)
            utils.update_container(group_def.get("type") == "shortcut")
            return new_state
    return None


def write_path(group_def, path_def=None, update=""):
    filename = os.path.join(utils.get_addon_data(), f"{group_def['id']}.group")

    if path_def:
        paths = group_def.setdefault("paths", [])
        if update:
            for idx, existing in enumerate(paths):
                if existing.get("id") == update:
                    path_def["version"] = settings.get_addon_info("version")
                    paths[idx] = path_def
                    break
        else:
            paths.append(path_def)

    group_def.setdefault("cache_ttl", 0)
    group_def.setdefault("hide_watched", "default")
    group_def.setdefault("show_refresh_time", "default")
    group_def["version"] = settings.get_addon_info("version")
    utils.write_json(filename, group_def)


def save_path_details(params):
    path_to_saved = os.path.join(utils.get_addon_data(), f"{params['id']}.widget")
    params["version"] = settings.get_addon_info("version")
    utils.write_json(path_to_saved, params)
    return params


def get_group_by_id(group_id):
    if not group_id:
        return {}
    path = os.path.join(utils.get_addon_data(), f"{group_id}.group")
    group_def = utils.read_json(path, default={})
    return group_def if isinstance(group_def, dict) else {}


def get_path_by_id(path_id, group_id=None):
    if not path_id:
        return {}
    for defined in find_defined_paths(group_id):
        if defined.get("id", "") == path_id:
            return defined
    return None


def get_widget_by_id(widget_id, group_id=None):
    """O(1) direct lookup of {widget_id}.widget instead of scanning addon_data."""
    if not widget_id:
        return {}
    path = os.path.join(utils.get_addon_data(), f"{widget_id}.widget")
    widget_def = utils.read_json(path, default={})
    if isinstance(widget_def, dict) and widget_def:
        if not group_id or widget_def.get("group") == group_id:
            return widget_def
    return None


def highest_group_sort_order():
    groups = find_defined_groups()
    return int(groups[-1].get("sort_order", 0)) if groups else 0


def find_defined_groups(_type=""):
    addon_data = utils.get_addon_data()
    groups = []
    sort_order = 0

    try:
        files = [x for x in xbmcvfs.listdir(addon_data)[1] if x.endswith(".group")]
    except Exception:
        files = []

    for filename in files:
        path = os.path.join(addon_data, filename)
        group_def = utils.read_json(path, default={})
        if isinstance(group_def, dict) and group_def:
            changed = False
            if not group_def.get("sort_order"):
                group_def["sort_order"] = str(sort_order)
                changed = True
            if group_def.get("content") is None:
                group_def["content"] = ""
                changed = True
            if "cache_ttl" not in group_def:
                group_def["cache_ttl"] = 0
                changed = True
            if "hide_watched" not in group_def:
                group_def["hide_watched"] = "default"
                changed = True
            if "show_refresh_time" not in group_def:
                group_def["show_refresh_time"] = "default"
                changed = True
            if changed:
                utils.write_json(path, group_def)

            if not _type or group_def.get("type") == _type:
                groups.append(group_def)
        sort_order += 1

    return sorted(groups, key=lambda x: int(x.get("sort_order", 0)))


def find_defined_paths(group_id=None):
    if group_id:
        path = os.path.join(utils.get_addon_data(), f"{group_id}.group")
        group_def = utils.read_json(path, default={})
        return group_def.get("paths", []) if isinstance(group_def, dict) else []

    paths = []
    for group in find_defined_groups():
        paths.extend(group.get("paths", []))
    return paths


def find_defined_widgets(group_id=None):
    addon_data = utils.get_addon_data()
    widgets = []
    try:
        addon_files = xbmcvfs.listdir(addon_data)[1]
    except Exception:
        addon_files = []

    for widget_file in [x for x in addon_files if x.endswith(".widget")]:
        widget_def = utils.read_json(os.path.join(addon_data, widget_file), default={})
        if isinstance(widget_def, dict) and widget_def:
            if not group_id or group_id == widget_def.get("group"):
                widgets.append(widget_def)
    return widgets


def choose_paths(label=None, paths=None, threshold=None, indices=True, single=False):
    if paths is None or len(paths) == 0:
        return -1 if (single and indices) else (None if single else [])

    if len(paths) == 1:
        if indices:
            return 0 if single else [0]
        return paths[0] if single else [paths[0]]

    heading = label if label is not None else utils.get_string(30121)
    labels = [str(i.get("label") or "") for i in paths]
    dialog = xbmcgui.Dialog()
    try:
        if single:
            idx = dialog.select(heading, labels)
            if idx < 0:
                return -1 if indices else None
            return idx if indices else paths[idx]

        preselect = (
            list(range(len(paths)))
            if (threshold is None or threshold == -1 or len(paths) <= threshold)
            else []
        )
        idxs = dialog.multiselect(heading, labels, preselect=preselect)
        if not idxs:
            return []
        return idxs if indices else [paths[i] for i in idxs if 0 <= i < len(paths)]
    finally:
        del dialog
