# -*- coding: utf-8 -*-
"""Group & path creation, cloning, and exploding workflows for Kanso AutoWidget."""

import os
from urllib.parse import parse_qsl

import xbmcgui

from resources.lib import manage
from resources.lib import refresh
from resources.lib.common import cache
from resources.lib.common import settings
from resources.lib.common import utils

shortcut_types = [
    30032,
    30033,
    30059,
    30060,
    30034,
]

type_labels = [
    30144,
    30145,
    30146,
    30147,
    30148,
]


def _folder_art(name):
    return utils.get_art(name)


def add(labels):
    _type = _add_as(labels["file"])
    if not _type:
        return

    if _type not in ("clone", "explode"):
        labels["target"] = _type
        group_def = _group_dialog(_type)
        if group_def:
            _add_path(group_def, labels)
    else:
        labels["target"] = "shortcut" if _type == "clone" else "widget"
        _copy_path(labels, copy_type=_type)

    utils.update_container(_type == "shortcut")


def build_labels(source, path_def=None, target=""):
    labels = {"label": "", "content": "videos"}
    if source == "context" and not path_def and not target:
        content = utils.get_infolabel("Container.Content")
        labels = {
            "label": utils.get_infolabel("ListItem.Label"),
            "content": content if content else "videos",
        }

        path_def = {
            "file": utils.get_infolabel("ListItem.FolderPath"),
            "filetype": (
                "directory"
                if utils.get_condition("Container.ListItem.IsFolder")
                else "file"
            ),
            "art": {},
        }

        for i in utils.get_info_keys() + ["DBType"]:
            info = utils.get_infolabel(f"ListItem.{i.capitalize()}")
            if info and not info.startswith("ListItem"):
                path_def[i if i != "DBType" else "type"] = info

        for i in utils.art_types:
            art = utils.get_infolabel(f"ListItem.Art({i})")
            if art:
                path_def["art"][i] = utils.clean_artwork_url(art)
        for i in ("icon", "thumb"):
            art = utils.clean_artwork_url(utils.get_infolabel(f"ListItem.{i}"))
            if art:
                path_def["art"][i] = art
    elif source == "json" and isinstance(path_def, dict) and target:
        labels = {"label": path_def.get("label", ""), "content": "videos", "target": target}

    clean_def = dict(path_def) if isinstance(path_def, dict) else {"file": "", "filetype": "file", "art": {}}
    labels["file"] = clean_def
    path = str(clean_def.get("file") or "")

    if path != "addons://user/":
        path = path.replace("addons://user/", "plugin://")
        path = path.replace("addons://dependencies/", "dependency://")
    if "plugin://plugin.video.themoviedb.helper" in path and "&widget=True" not in path:
        path += "&widget=True"
    labels["file"]["file"] = path

    labels["color"] = settings.get_setting_string("ui.color", default="white") or "white"

    for _key, tokens in utils.windows.items():
        if any(i in path for i in tokens):
            labels["window"] = _key

    return labels


def _add_as(path_def):
    art = [
        _folder_art("folder-shortcut"),
        _folder_art("folder-sync"),
        _folder_art("folder-clone"),
        _folder_art("folder-explode"),
        _folder_art("folder-settings"),
    ]

    path = str(path_def.get("file") or "")
    types = list(zip(shortcut_types[:], type_labels[:]))
    if path_def.get("filetype") == "directory" and utils.get_active_window() != "home":
        types = list(zip(shortcut_types[:4], type_labels[:4]))
    else:
        if any(i in path for i in ("addons://user", "plugin://", "script://")) and not parse_qsl(path):
            pass
        elif "dependency://" in path:
            types = [(shortcut_types[4], type_labels[4])]
        else:
            types = [(shortcut_types[0], type_labels[0])]

    options = []
    for idx, t in enumerate(types):
        li = xbmcgui.ListItem(utils.get_string(t[0]), utils.get_string(t[1]))
        if idx < len(art) and art[idx]:
            li.setArt(art[idx])
        options.append(li)

    dialog = xbmcgui.Dialog()
    try:
        idx = dialog.select(utils.get_string(30061), options, useDetails=True)
    finally:
        del dialog

    if idx < 0:
        return None

    chosen = types[idx][0]
    if chosen == shortcut_types[0]:
        return "shortcut"
    if chosen == shortcut_types[1]:
        return "widget"
    if chosen == shortcut_types[2]:
        return "clone"
    if chosen == shortcut_types[3]:
        return "explode"
    if chosen == shortcut_types[4]:
        return "settings"
    return None


def _group_dialog(_type, group_id=None):
    _type = "shortcut" if _type == "settings" else _type
    groups = manage.find_defined_groups(_type)
    ids = [group["id"] for group in groups]

    index = -1
    options = []
    offset = 1
    folder_sync = _folder_art("folder-sync")
    folder_shortcut = _folder_art("folder-shortcut")

    if _type == "widget":
        new_widget = xbmcgui.ListItem(utils.get_string(30010))
        new_widget.setArt(folder_sync)
        options.append(new_widget)
    else:
        new_shortcut = xbmcgui.ListItem(utils.get_string(30011))
        new_shortcut.setArt(folder_shortcut)
        options.append(new_shortcut)

    if group_id and group_id in ids:
        index = ids.index(group_id) + 1

    for group in groups:
        item = xbmcgui.ListItem(str(group.get("label") or ""))
        item.setArt(folder_sync if group.get("type") == "widget" else folder_shortcut)
        options.append(item)

    dialog = xbmcgui.Dialog()
    try:
        choice = dialog.select(
            utils.get_string(30035), options, preselect=index, useDetails=True
        )
        if choice < 0:
            dialog.notification(utils.ADDON_NAME, utils.get_string(30020))
            return None
    finally:
        del dialog

    if (choice, _type) == (0, "widget"):
        new_id = add_group("widget")
        return _group_dialog(_type, new_id) if new_id else None
    if choice == 0:
        new_id = add_group("shortcut")
        return _group_dialog(_type, new_id) if new_id else None
    return groups[choice - offset]


def add_group(target, group_name=""):
    dialog = xbmcgui.Dialog()
    group_id = ""
    try:
        group_name = dialog.input(heading=utils.get_string(30022), defaultt=str(group_name or ""))
        if group_name:
            group_id = utils.get_unique_id(group_name)
            filename = os.path.join(utils.get_addon_data(), f"{group_id}.group")
            group_def = {
                "label": group_name,
                "type": target,
                "paths": [],
                "id": group_id,
                "art": _folder_art("folder-sync" if target == "widget" else "folder-shortcut"),
                "version": settings.get_addon_info("version"),
                "content": "",
                "cache_ttl": 0,
                "hide_watched": "default",
                "show_refresh_time": "default",
                "sort_order": str(int(manage.highest_group_sort_order()) + 1),
            }
            utils.write_json(filename, group_def)
        else:
            dialog.notification(utils.ADDON_NAME, utils.get_string(30023))
    finally:
        del dialog
    return group_id


def add_path(group_id, target):
    """Compatibility helper for router action=add_path."""
    group_def = manage.get_group_by_id(group_id)
    if not group_def:
        return
    labels = build_labels("context")
    labels["target"] = target
    _add_path(group_def, labels)
    utils.update_container(target == "shortcut")


def copy_group(group_id, group_type):
    old_group_def = manage.get_group_by_id(group_id)
    if not old_group_def:
        return

    new_group_id = add_group(group_type, old_group_def.get("label", ""))
    if not new_group_id:
        return
    new_group_def = manage.get_group_by_id(new_group_id)
    if not new_group_def:
        return
    new_group_def["art"] = old_group_def.get("art", {})
    new_group_def["content"] = old_group_def.get("content", new_group_def.get("content", "files"))

    paths = old_group_def.get("paths", [])
    chosen = manage.choose_paths(utils.get_string(30120), paths, indices=False)
    new_group_def["paths"] = chosen if isinstance(chosen, list) else []
    manage.write_path(new_group_def)

    utils.update_container()


def _add_path(group_def, labels, over=False):
    if not over:
        heading = (
            utils.get_string(30027)
            if group_def.get("type") == "shortcut"
            else utils.get_string(30028)
        )
        dialog = xbmcgui.Dialog()
        try:
            labels["label"] = dialog.input(heading=heading, defaultt=str(labels.get("label") or ""))
        finally:
            del dialog

    labels["id"] = utils.get_unique_id(labels.get("label") or "path")
    labels["version"] = settings.get_addon_info("version")

    if labels.get("target") == "settings":
        labels["file"]["filetype"] = "file"
        labels["file"]["file"] = str(labels["file"].get("file") or "").split("&")[0]
    elif labels.get("target") == "shortcut" and labels["file"].get("filetype") == "file":
        labels["content"] = None

    manage.write_path(group_def, path_def=labels)

    # Proactively pre-warm cache in background so widgets load instantly when bound
    raw_url = (labels.get("file") or {}).get("file", "")
    if labels.get("target") == "widget" and raw_url:
        cache.push_cache_queue(
            raw_url, group_ttl_minutes=group_def.get("cache_ttl", 0)
        )


def link_subgroup(parent_group_id, child_group_id):
    """Link child_group_id as a nested subgroup folder inside parent_group_id (cycle-safe)."""
    parent_group = manage.get_group_by_id(parent_group_id)
    child_group = manage.get_group_by_id(child_group_id)
    if not isinstance(parent_group, dict) or not parent_group:
        return None
    if not isinstance(child_group, dict) or not child_group:
        return None
    if manage.would_create_cycle(parent_group_id, child_group_id):
        dialog = xbmcgui.Dialog()
        try:
            dialog.notification(utils.ADDON_NAME, utils.get_string(30199))
        finally:
            del dialog
        return None

    label = str(child_group.get("label") or child_group_id)
    sub_entry = {
        "label": label,
        "content": child_group.get("content", ""),
        "target": "subgroup",
        "subgroup_id": child_group_id,
        "hidden": False,
        "file": {
            "file": utils.get_plugin_url(f"mode=group&group={child_group_id}"),
            "filetype": "directory",
            "art": child_group.get("art") or _folder_art("folder-shortcut"),
        },
        "id": utils.get_unique_id(label or "subgroup"),
        "version": settings.get_addon_info("version"),
    }
    manage.write_path(parent_group, path_def=sub_entry)
    utils.update_container(True)
    return sub_entry


def add_subgroup(parent_group_id):
    """Create a new subgroup or link an existing shortcut group inside parent_group_id."""
    parent_group = manage.get_group_by_id(parent_group_id)
    if not isinstance(parent_group, dict) or not parent_group:
        return None

    dialog = xbmcgui.Dialog()
    try:
        mode = dialog.select(
            utils.get_string(30196),
            [utils.get_string(30197), utils.get_string(30198)],
        )
    finally:
        del dialog

    if mode < 0:
        return None

    child_id = ""
    if mode == 0:
        child_id = add_group("shortcut")
    elif mode == 1:
        candidates = [
            g
            for g in manage.find_defined_groups("shortcut")
            if g.get("id") and not manage.would_create_cycle(parent_group_id, g.get("id"))
        ]
        if not candidates:
            dialog = xbmcgui.Dialog()
            try:
                dialog.notification(utils.ADDON_NAME, utils.get_string(30247))
            finally:
                del dialog
            return None
        labels = [str(g.get("label") or g.get("id") or "") for g in candidates]
        dialog = xbmcgui.Dialog()
        try:
            sel = dialog.select(utils.get_string(30198), labels)
        finally:
            del dialog
        if sel < 0 or sel >= len(candidates):
            return None
        child_id = candidates[sel]["id"]

    if not child_id:
        return None

    entry = link_subgroup(parent_group_id, child_id)
    if entry:
        dialog = xbmcgui.Dialog()
        try:
            dialog.notification(
                utils.ADDON_NAME, utils.get_string(30248).format(entry.get("label", ""))
            )
        finally:
            del dialog
    return entry


def _copy_path(path_def, copy_type=None):
    group_def = _group_dialog(path_def["target"])
    if not group_def:
        return 0

    is_explode = (
        copy_type == "explode"
        if copy_type is not None
        else path_def.get("target") == "widget"
    )
    source_url = str((path_def.get("file") or {}).get("file") or "")

    progress = xbmcgui.DialogProgressBG()
    files = []
    copied = 0
    try:
        progress.create(utils.ADDON_NAME, utils.get_string(30141))
        progress.update(1, utils.ADDON_NAME, utils.get_string(30142))

        files, _ = refresh.get_files_list(source_url, background=False)
        if not files:
            return 0
        total = float(len(files))
        for done, file_item in enumerate(files, 1):
            if not isinstance(file_item, dict) or file_item.get("_holding"):
                continue
            if file_item.get("type") in ("movie", "episode", "musicvideo", "song"):
                continue
            progress.update(
                int(done / total * 100),
                heading=utils.get_string(30141),
                message=str(file_item.get("label") or ""),
            )
            labels = build_labels("json", file_item, path_def["target"])
            if is_explode:
                labels["_synced"] = True
            _add_path(group_def, labels, over=True)
            copied += 1
    finally:
        progress.close()
        del progress

    dialog = xbmcgui.Dialog()
    try:
        if is_explode and source_url and copied > 0:
            group_def["source_path"] = source_url
            group_def["synced"] = bool(dialog.yesno(utils.ADDON_NAME, utils.get_string(30240)))
            manage.write_path(group_def)

        dialog.notification(
            utils.ADDON_NAME,
            utils.get_string(30104).format(copied, group_def.get("label", "")),
        )
    finally:
        del dialog
    return copied
