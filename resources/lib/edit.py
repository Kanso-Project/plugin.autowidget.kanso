# -*- coding: utf-8 -*-
"""Interactive group, path, and widget editor dialogs for Kanso AutoWidget."""

import os
import re

import xbmcgui

from resources.lib import manage
from resources.lib.common import cache
from resources.lib.common import settings
from resources.lib.common import utils

edit_filter = {
    "include": ["label", "file", "art", "color", "cache_ttl"] + utils.art_types,
    "exclude": ["paths", "version", "type", "sort_order"],
}
widget_filter = {
    "include": ["action", "refresh", "path", "merge_order", "item_limit"],
    "exclude": ["stack", "version", "label", "current", "updated"],
}
color_tag = re.compile(r"\[\w+(?: \w+)*\](?:\[\w+(?: \w+)*\])?(\w+)(?:\[/\w+\])?\[/\w+\]")

_CONTENT_OPTIONS = [
    "none", "files", "movies", "tvshows", "episodes", "videos",
    "artists", "albums", "songs", "musicvideos", "images", "games",
    "genres", "years", "actors", "playlists", "plugins", "studios",
    "directors", "sets", "tags", "countries", "roles", "addons", "livetv",
]

_CACHE_TTL_PRESETS = [
    (0, None),   # Inherit global cache.min_ttl_minutes
    (5, "5m"),
    (10, "10m"),
    (15, "15m"),
    (30, "30m"),
    (60, "1h"),
    (120, "2h"),
    (240, "4h"),
    (360, "6h"),
    (720, "12h"),
    (1440, "24h"),
]

_MERGE_ORDER_OPTIONS = ("default", "interleaved", "sequential", "random")
_ITEM_LIMIT_PRESETS = (-1, 0, 20, 40, 60, 100, 150, 200)


def _format_ttl(minutes):
    try:
        mins = int(float(minutes or 0))
    except (ValueError, TypeError):
        mins = 0
    if mins <= 0:
        global_mins = settings.get_setting_int("cache.min_ttl_minutes", default=cache.DEFAULT_CACHE_MINUTES)
        return f"{utils.get_string(30180)} ({global_mins}m)"
    if mins >= 60 and mins % 60 == 0:
        return f"{mins // 60}h"
    return f"{mins}m"


def _is_advanced():
    return settings.get_setting_bool("context.advanced", default=False)


def _is_warning_shown():
    return settings.get_setting_bool("context.warning", default=False)


def shift_group(group_id, target):
    groups = manage.find_defined_groups()
    group_def = None

    for idx, group in enumerate(groups):
        if group.get("id") == group_id:
            group_def = group
            if target == "up" and idx >= 0:
                if idx > 0:
                    swap_def = groups[idx - 1]
                    order = group.get("sort_order", "0")
                    new_order = swap_def.get("sort_order", "0")
                    swap_def["sort_order"] = order
                    group["sort_order"] = new_order
                    manage.write_path(swap_def)
                else:
                    new_order = int(groups[-1].get("sort_order", "0")) + 1
                    group["sort_order"] = str(new_order)
            elif target == "down" and idx <= len(groups) - 1:
                if idx < len(groups) - 1:
                    swap_def = groups[idx + 1]
                    order = group.get("sort_order", "0")
                    new_order = swap_def.get("sort_order", "0")
                    swap_def["sort_order"] = order
                    group["sort_order"] = new_order
                    manage.write_path(swap_def)
                else:
                    new_order = int(groups[0].get("sort_order", "0")) - 1
                    group["sort_order"] = str(new_order)
            break

    if group_def:
        manage.write_path(group_def)
        utils.update_container()


def shift_path(group_id, path_id, target):
    group_def = manage.get_group_by_id(group_id)
    if not group_def:
        return
    paths = group_def.get("paths", [])
    for idx, path_def in enumerate(paths):
        if path_def.get("id") == path_id:
            if target == "up" and idx >= 0:
                if idx > 0:
                    paths[idx - 1], paths[idx] = path_def, paths[idx - 1]
                else:
                    paths.append(paths.pop(idx))
            elif target == "down" and idx <= len(paths) - 1:
                if idx < len(paths) - 1:
                    paths[idx + 1], paths[idx] = path_def, paths[idx + 1]
                else:
                    paths.insert(0, paths.pop())
            break
    group_def["paths"] = paths
    manage.write_path(group_def)
    utils.update_container(group_def.get("type") == "shortcut")


def _remove_group(group_id, over=False):
    group_def = manage.get_group_by_id(group_id)
    if not group_def:
        return
    group_name = str(group_def.get("label") or group_id)
    dialog = xbmcgui.Dialog()
    try:
        choice = True if over else bool(dialog.yesno(utils.ADDON_NAME, utils.get_string(30024)))
        if choice:
            file_path = os.path.join(utils.get_addon_data(), f"{group_id}.group")
            utils.remove_file(file_path)
            dialog.notification(utils.ADDON_NAME, utils.get_string(30029).format(group_name))
    finally:
        del dialog


def _remove_path(path_id, group_id, over=False):
    dialog = xbmcgui.Dialog()
    try:
        choice = True if over else bool(dialog.yesno(utils.ADDON_NAME, utils.get_string(30021)))
        if choice:
            group_def = manage.get_group_by_id(group_id)
            if not group_def:
                return
            paths = list(group_def.get("paths", []))
            for path_def in paths:
                if path_def.get("id") == path_id:
                    path_name = str(path_def.get("label") or path_id)
                    group_def["paths"].remove(path_def)
                    dialog.notification(utils.ADDON_NAME, utils.get_string(30029).format(path_name))
            manage.write_path(group_def)
    finally:
        del dialog


def remove_widget(widget_id, over=False):
    dialog = xbmcgui.Dialog()
    try:
        choice = True if over else bool(dialog.yesno(utils.ADDON_NAME, utils.get_string(30024)))
        if choice:
            file_path = os.path.join(utils.get_addon_data(), f"{widget_id}.widget")
            utils.remove_file(file_path)
            dialog.notification(utils.ADDON_NAME, utils.get_string(30029).format(widget_id))
    finally:
        del dialog


def _warn():
    dialog = xbmcgui.Dialog()
    try:
        choice = dialog.yesno(
            utils.ADDON_NAME,
            utils.get_string(30038),
            yeslabel=utils.get_string(30039),
            nolabel=utils.get_string(30040),
        )
    finally:
        del dialog
    if not choice:
        settings.set_setting_bool("context.advanced", False)
    settings.set_setting_bool("context.warning", True)


def _show_options(group_def, path_def=None, type=""):
    edit_def = path_def if path_def else group_def
    if not path_def and "cache_ttl" not in edit_def:
        edit_def["cache_ttl"] = 0
    options = _get_options(edit_def)
    remove_label = utils.get_string(30013) if path_def else utils.get_string(30012)
    options.append(f"[COLOR firebrick]{remove_label}[/COLOR]")
    if not type:
        target = path_def.get("target") if path_def else group_def.get("type")
        if target not in ("shortcut", "widget", "settings"):
            main_action = utils.get_string(30047)
        else:
            main_action = (
                utils.get_string(30030)
                if target in ("shortcut", "settings")
                else utils.get_string(30113)
            )
    else:
        main_action = utils.get_string(30041)

    dialog = xbmcgui.Dialog()
    try:
        idx = dialog.select(main_action, options)
    finally:
        del dialog

    if idx < 0:
        return None
    if idx == len(options) - 1:
        if path_def:
            _remove_path(path_def["id"], group_def["id"])
        else:
            _remove_group(group_def["id"])
        utils.update_container(group_def.get("type") == "shortcut")
        return None

    key = _clean_key(options[idx])
    return _get_value(edit_def, key)


def _show_widget_options(edit_def):
    if edit_def.get("action") == "merged":
        edit_def.setdefault("merge_order", "default")
        edit_def.setdefault("item_limit", -1)
    options = _get_widget_options(edit_def)
    options.append(f"[COLOR firebrick]{utils.get_string(30089)}[/COLOR]")

    dialog = xbmcgui.Dialog()
    try:
        idx = dialog.select(utils.get_string(30047), options)
    finally:
        del dialog

    if idx < 0:
        return None
    if idx == len(options) - 1:
        remove_widget(edit_def["id"])
        utils.update_container()
        return None

    key = _clean_key(options[idx])
    return _get_widget_value(edit_def, key)


def _get_options(edit_def, useThumbs=None):
    options = []
    advanced = _is_advanced()
    all_keys = sorted(edit_def.keys())
    base_keys = [i for i in all_keys if i in edit_filter["include"]]
    option_keys = [
        i for i in (all_keys if advanced else base_keys) if i not in edit_filter["exclude"]
    ]

    for key in option_keys:
        val = edit_def.get(key)
        if val is None:
            continue
        if key in utils.art_types:
            li = xbmcgui.ListItem(f"[B]{key}[/B]: {val}")
            li.setArt({"icon": str(val)})
            options.append(li)
        elif key == "color":
            options.append(f"[B]{key}[/B]: [COLOR {val}]{val}[/COLOR]")
        elif key == "cache_ttl":
            options.append(f"[B]{key}[/B]: {_format_ttl(val)}")
        else:
            formatted_key = (
                f"[COLOR goldenrod]{key}[/COLOR]"
                if key not in edit_filter["include"]
                else key
            )
            if isinstance(val, dict):
                label = ", ".join(str(k) for k in val.keys())
                options.append(f"[B]{formatted_key}[/B]: {label}")
            else:
                options.append(f"[B]{formatted_key}[/B]: {val}")

    if useThumbs is not None:
        new_item = xbmcgui.ListItem(
            utils.get_string(30054) if not useThumbs else utils.get_string(30055)
        )
        new_item.setArt(utils.get_art("plus"))
        options.append(new_item)

    return options


def _get_widget_options(edit_def):
    options = []
    advanced = _is_advanced()
    all_keys = sorted(edit_def.keys())
    base_keys = [i for i in all_keys if i in widget_filter["include"]]
    option_keys = [
        i for i in (all_keys if advanced else base_keys) if i not in widget_filter["exclude"]
    ]

    group_paths = manage.find_defined_paths(edit_def.get("group"))
    path_labels = {p.get("id"): str(p.get("label") or p.get("id")) for p in group_paths if isinstance(p, dict)}

    for key in option_keys:
        if key not in edit_def:
            continue
        _def = edit_def[key]
        if key not in ("item_limit", "merge_order") and (not _def or _def == -1):
            continue
        formatted_key = (
            f"[COLOR goldenrod]{key}[/COLOR]"
            if key not in widget_filter["include"]
            else key
        )
        label = _def

        if key == "action":
            if label == "random":
                label = utils.get_string(30056)
            elif label == "next":
                label = utils.get_string(30057)
            elif label in ("merged", "static"):
                continue
        elif key == "refresh":
            if edit_def.get("action") in ("static", "merged"):
                continue
            hh = int(_def)
            mm = int((float(_def) * 60) % 60)
            if hh and mm:
                label = f"{hh}h {mm}m"
            elif not mm:
                label = f"{hh}h"
            else:
                label = f"{mm}m"
        elif key == "path":
            if edit_def.get("action") not in ("static", "merged"):
                continue
            if isinstance(_def, list):
                resolved = []
                for entry in _def:
                    pid = entry.get("id", "") if isinstance(entry, dict) else str(entry)
                    resolved.append(path_labels.get(pid, pid))
                label = ", ".join(resolved)
            else:
                label = path_labels.get(str(_def), str(_def))
        elif key == "merge_order":
            if edit_def.get("action") != "merged":
                continue
            label = str(_def or "default").capitalize()
        elif key == "item_limit":
            if edit_def.get("action") != "merged":
                continue
            try:
                lim = int(_def)
            except (ValueError, TypeError):
                lim = -1
            if lim < 0:
                g_lim = settings.get_setting_int("widgets.merged_limit", default=60)
                g_str = utils.get_string(30179) if g_lim <= 0 else str(g_lim)
                label = f"{utils.get_string(30180)} ({g_str})"
            elif lim == 0:
                label = utils.get_string(30179)
            else:
                label = str(lim)

        options.append(f"[B]{formatted_key}[/B]: {label}")

    return options


def _get_value(edit_def, key):
    clean = _clean_key(key)
    if clean not in edit_def:
        return None
    dialog = xbmcgui.Dialog()
    try:
        if isinstance(edit_def[clean], dict):
            is_art = clean == "art"
            label = utils.get_string(30090) if is_art else utils.get_string(30091)
            options = _get_options(edit_def[clean], useThumbs=is_art)

            idx = dialog.select(label, options, useDetails=is_art)
            if idx < 0:
                return None
            if idx == len(options) - 1:
                keys = utils.get_info_keys() if clean == "file" else utils.art_types
                add_options = [
                    i
                    for i in keys
                    if (i not in edit_def[clean] or edit_def[clean][i] in (None, "", -1))
                ]
                add_idx = dialog.select(
                    utils.get_string(30093) if clean == "file" else utils.get_string(30092),
                    add_options,
                )
                if add_idx < 0:
                    return None
                chosen_field = add_options[add_idx]
                if clean == "file":
                    value = dialog.input(utils.get_string(30094).format(chosen_field))
                    if value is not None:
                        edit_def[clean][chosen_field] = value
                        return edit_def[clean][chosen_field]
                elif clean == "art":
                    value = dialog.browse(
                        2,
                        utils.get_string(30031).format(chosen_field.capitalize()),
                        shares="files",
                        mask=".jpg|.png",
                        useThumbs=True,
                    )
                    if value:
                        edit_def[clean][chosen_field] = utils.clean_artwork_url(value)
                        return edit_def[clean]
                return None

            subkey = _clean_key(options[idx])
            value = _get_value(edit_def[clean], subkey)
            if value is not None:
                edit_def[clean][subkey] = value
                return edit_def[clean]
            return None

        default = edit_def[clean]
        if clean == "cache_ttl":
            preset_labels = [
                _format_ttl(0) if mins == 0 else lbl for mins, lbl in _CACHE_TTL_PRESETS
            ]
            preset_vals = [mins for mins, _ in _CACHE_TTL_PRESETS]
            pre = preset_vals.index(default) if default in preset_vals else 0
            sel = dialog.select(utils.get_string(30181), preset_labels, preselect=pre)
            if sel < 0:
                return None
            edit_def[clean] = preset_vals[sel]
            return edit_def[clean]

        if clean in utils.art_types:
            value = dialog.browse(
                2,
                utils.get_string(30031).format(clean.capitalize()),
                shares="files",
                mask=".jpg|.png",
                useThumbs=True,
                defaultt=str(default or ""),
            )
            if not value:
                return None
        elif clean == "filetype":
            options = ["file", "directory"]
            sel = dialog.select(
                utils.get_string(30095),
                options,
                preselect=options.index(default) if default in options else 0,
            )
            if sel < 0:
                return None
            value = options[sel]
        elif clean == "color":
            value = utils.set_color()
            if value is None:
                return None
        elif clean == "content":
            sel = dialog.select(
                utils.get_string(30118),
                _CONTENT_OPTIONS,
                preselect=_CONTENT_OPTIONS.index(default if default in _CONTENT_OPTIONS else "none"),
            )
            if sel < 0:
                return None
            value = _CONTENT_OPTIONS[sel]
        else:
            value = dialog.input(utils.get_string(30094).format(clean), defaultt=str(default or ""))

        if value == default:
            clear = dialog.yesno(
                utils.ADDON_NAME,
                utils.get_string(30096).format(
                    "art" if clean in utils.art_types else "value", clean, default
                ),
                yeslabel=utils.get_string(30097),
                nolabel=utils.get_string(30098),
            )
            if clear:
                value = ""

        if value is not None:
            edit_def[clean] = (
                utils.clean_artwork_url(value) if clean in utils.art_types else value
            )
            return edit_def[clean]
        return None
    finally:
        del dialog


def _get_widget_value(edit_def, key):
    dialog = xbmcgui.Dialog()
    value = None
    updated = False
    try:
        if key == "action":
            actions = [utils.get_string(30056), utils.get_string(30057)]
            choice = dialog.select(utils.get_string(30058), actions)
            if choice < 0:
                return None
            value = "random" if choice == 0 else "next"
            updated = True
        elif key == "refresh":
            durations = []
            d = 0.25
            while d <= 12:
                hh = int(d)
                mm = int((d * 60) % 60)
                if hh and mm:
                    lbl = f"{hh}h {mm}m"
                elif not mm:
                    lbl = f"{hh}h"
                else:
                    lbl = f"{mm}m"
                durations.append(lbl)
                d += 0.25

            choice = dialog.select(utils.get_string(30099), durations)
            if choice < 0:
                return None
            duration = durations[choice].split(" ")
            if len(duration) > 1:
                value = float(duration[0][:-1]) + (float(duration[1][:-1]) / 60.0)
            elif "m" in duration[0]:
                value = float(duration[0][:-1]) / 60.0
            else:
                value = float(duration[0][:-1])
            updated = True
        elif key == "path":
            groups = manage.find_defined_paths(edit_def.get("group"))
            labels = [str(i.get("label") or "") for i in groups]
            if isinstance(edit_def.get(key), list):
                current_ids = {
                    (p.get("id", "") if isinstance(p, dict) else str(p))
                    for p in edit_def.get(key, [])
                }
                preselect = [i for i, p in enumerate(groups) if p.get("id") in current_ids]
                choice = dialog.multiselect(utils.get_string(30088), labels, preselect=preselect)
                if choice:
                    value = [groups[i]["id"] for i in choice if 0 <= i < len(groups)]
                    updated = True
            else:
                choice = dialog.select(utils.get_string(30087), labels)
                if choice < 0:
                    return None
                value = groups[choice]["id"]
                updated = True
        elif key == "merge_order":
            order_labels = [
                utils.get_string(30180),
                utils.get_string(30176),
                utils.get_string(30177),
                utils.get_string(30178),
            ]
            cur = str(edit_def.get("merge_order") or "default").lower()
            pre = _MERGE_ORDER_OPTIONS.index(cur) if cur in _MERGE_ORDER_OPTIONS else 0
            choice = dialog.select(utils.get_string(30182), order_labels, preselect=pre)
            if choice < 0:
                return None
            value = _MERGE_ORDER_OPTIONS[choice]
            updated = True
        elif key == "item_limit":
            lim_labels = [
                utils.get_string(30180) if v < 0 else (utils.get_string(30179) if v == 0 else str(v))
                for v in _ITEM_LIMIT_PRESETS
            ]
            try:
                cur_lim = int(edit_def.get("item_limit", -1))
            except (ValueError, TypeError):
                cur_lim = -1
            pre = _ITEM_LIMIT_PRESETS.index(cur_lim) if cur_lim in _ITEM_LIMIT_PRESETS else 0
            choice = dialog.select(utils.get_string(30183), lim_labels, preselect=pre)
            if choice < 0:
                return None
            value = _ITEM_LIMIT_PRESETS[choice]
            updated = True
        else:
            default = edit_def.get(key, "")
            value = dialog.input(utils.get_string(30094).format(key), defaultt=str(default or ""))
            if value:
                updated = True
    finally:
        del dialog

    if updated:
        edit_def[key] = value
        return value
    return None


def _clean_key(key):
    if isinstance(key, xbmcgui.ListItem):
        key = key.getLabel()
    split = str(key or "").split(": ")[0]
    match = color_tag.match(split)
    if match:
        return match.group(1)
    return split


def edit_dialog(group_id, path_id=None, base_key=None, type=""):
    if _is_advanced() and not _is_warning_shown():
        _warn()

    group_def = manage.get_group_by_id(group_id)
    path_def = manage.get_path_by_id(path_id, group_id) if path_id else None
    if not group_def or (path_id and not path_def):
        return

    updated = _show_options(group_def, path_def, type=type)
    if updated is not None:
        manage.write_path(group_def, path_def=path_def, update=path_id or "")
        utils.update_container(group_def.get("type") == "shortcut")
        edit_dialog(group_id, path_id, type=type)


def edit_widget_dialog(widget_id):
    if _is_advanced() and not _is_warning_shown():
        _warn()

    widget_def = manage.get_widget_by_id(widget_id)
    if not widget_def:
        return

    updated = _show_widget_options(widget_def)
    if updated is not None:
        manage.save_path_details(widget_def)
        utils.update_container(True, widget_ids=[widget_id])
        edit_widget_dialog(widget_id)
