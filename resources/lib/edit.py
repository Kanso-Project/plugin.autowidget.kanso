# -*- coding: utf-8 -*-
"""Interactive group, path, and widget editor dialogs for Kanso AutoWidget."""

import os
import re

import xbmcgui

from resources.lib import manage
from resources.lib import refresh
from resources.lib.common import cache
from resources.lib.common import settings
from resources.lib.common import utils

edit_filter = {
    "include": [
        "label",
        "file",
        "art",
        "color",
        "cache_ttl",
        "hide_watched",
        "show_refresh_time",
        "sort_by",
        "hidden",
        "synced",
    ]
    + utils.art_types,
    "exclude": ["paths", "version", "type", "sort_order", "_synced"],
}
widget_filter = {
    "include": [
        "action",
        "refresh",
        "path",
        "merge_order",
        "item_limit",
        "sort_by",
        "show_next",
        "paged",
        "page_size",
    ],
    "exclude": ["stack", "version", "label", "current", "updated", "sort_seed", "virtual_page"],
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
_PAGE_SIZE_PRESETS = (-1, 0, 10, 15, 20, 25, 30, 40, 50, 75, 100)
_SORT_CHOICES = (
    ("default", 30180),
    ("title_asc", 30187),
    ("title_desc", 30188),
    ("year_desc", 30189),
    ("year_asc", 30190),
    ("rating_desc", 30191),
    ("date_desc", 30192),
    ("random", 30178),
)
_SHOW_NEXT_CHOICES = (
    (-1, 30180),
    (0, 30064),
    (1, 30083),
    (2, 30062),
)
_PAGED_CHOICES = (
    ("default", 30180),
    ("true", 30245),
    ("false", 30246),
)

# Curated common Kodi paths & built-ins (#20)
COMMON_PATH_PRESETS = (
    ("Movies Library", "videodb://movies/titles/", "directory", "videos"),
    ("TV Shows Library", "videodb://tvshows/titles/", "directory", "videos"),
    ("Music Library", "musicdb://", "directory", "music"),
    ("Video Add-ons", "addons://sources/video/", "directory", "videos"),
    ("Program Add-ons", "addons://sources/executable/", "directory", "programs"),
    ("Favourites", "favourites://", "directory", "videos"),
    ("Settings", "ActivateWindow(Settings)", "file", "settings"),
    ("Live TV Guide", "pvr://guide/tv/", "directory", "tvguide"),
    ("Live TV Channels", "pvr://channels/tv/", "directory", "tvchannels"),
    ("Live TV Recordings", "pvr://recordings/tv/", "directory", "tvrecordings"),
    ("Live TV Timers", "pvr://timers/tv/", "directory", "tvtimers"),
    ("Radio Guide", "pvr://guide/radio/", "directory", "radioguide"),
    ("Radio Channels", "pvr://channels/radio/", "directory", "radiochannels"),
    ("Update Video Library", "UpdateLibrary(video)", "file", "videos"),
    ("Clean Video Library", "CleanLibrary(video)", "file", "videos"),
    ("Reload Skin", "ReloadSkin()", "file", "programs"),
    ("Quit Kodi", "Quit", "file", "programs"),
)


def apply_path_preset(path_def, preset_index):
    """Apply one of COMMON_PATH_PRESETS onto a path_def dict (updating file, filetype, window)."""
    if not isinstance(path_def, dict):
        return None
    if preset_index < 0 or preset_index >= len(COMMON_PATH_PRESETS):
        return None
    _name, url, filetype, window = COMMON_PATH_PRESETS[preset_index]
    file_dict = path_def.setdefault("file", {})
    if not isinstance(file_dict, dict):
        file_dict = {}
        path_def["file"] = file_dict
    file_dict["file"] = url
    file_dict["filetype"] = filetype
    path_def["window"] = window
    return file_dict


def _format_sort_by(sort_key):
    key = str(sort_key or "default").strip().lower()
    for val, sid in _SORT_CHOICES:
        if val == key:
            return utils.get_string(sid)
    return utils.get_string(30180)


def _format_bool_flag(val):
    return utils.get_string(30245) if bool(val) else utils.get_string(30246)


def _format_hide_watched(val):
    if isinstance(val, bool):
        return _format_bool_flag(val)
    mode = str(val or "default").strip().lower()
    if mode == "true":
        return utils.get_string(30245)
    if mode == "false":
        return utils.get_string(30246)
    g_hw = settings.get_setting_bool("widgets.hide_watched", default=False)
    return f"{utils.get_string(30180)} ({_format_bool_flag(g_hw)})"


def _format_show_refresh_time(val):
    if isinstance(val, bool):
        return _format_bool_flag(val)
    mode = str(val or "default").strip().lower()
    if mode == "true":
        return utils.get_string(30245)
    if mode == "false":
        return utils.get_string(30246)
    g_sr = settings.get_setting_bool("widgets.show_refresh_time", default=False)
    return f"{utils.get_string(30180)} ({_format_bool_flag(g_sr)})"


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
    if path_def:
        edit_def.setdefault("hidden", False)
        if path_def.get("target") == "widget":
            edit_def.setdefault("sort_by", "default")
    else:
        if "cache_ttl" not in edit_def:
            edit_def["cache_ttl"] = 0
        if "hide_watched" not in edit_def:
            edit_def["hide_watched"] = "default"
        if "show_refresh_time" not in edit_def:
            edit_def["show_refresh_time"] = "default"
        if edit_def.get("source_path") and "synced" not in edit_def:
            edit_def["synced"] = False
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
    edit_def.setdefault("sort_by", "default")
    edit_def.setdefault("show_next", -1)
    edit_def.setdefault("paged", "default")
    if edit_def.get("action") == "merged":
        edit_def.setdefault("merge_order", "default")
        edit_def.setdefault("item_limit", -1)
    else:
        edit_def.setdefault("page_size", -1)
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
        if key == "synced" and not edit_def.get("source_path"):
            continue
        if key in utils.art_types:
            li = xbmcgui.ListItem(f"[B]{key}[/B]: {val}")
            li.setArt({"icon": str(val)})
            options.append(li)
        elif key == "color":
            options.append(f"[B]{key}[/B]: [COLOR {val}]{val}[/COLOR]")
        elif key == "cache_ttl":
            options.append(f"[B]{key}[/B]: {_format_ttl(val)}")
        elif key == "hide_watched":
            options.append(f"[B]{key}[/B]: {_format_hide_watched(val)}")
        elif key == "show_refresh_time":
            options.append(f"[B]{key}[/B]: {_format_show_refresh_time(val)}")
        elif key == "sort_by":
            options.append(f"[B]{key}[/B]: {_format_sort_by(val)}")
        elif key in ("hidden", "synced"):
            options.append(f"[B]{key}[/B]: {_format_bool_flag(val)}")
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
        if key not in (
            "item_limit",
            "merge_order",
            "sort_by",
            "show_next",
            "paged",
            "page_size",
        ) and (not _def or _def == -1):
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
        elif key == "sort_by":
            label = _format_sort_by(_def)
        elif key == "show_next":
            try:
                sn = int(_def)
            except (ValueError, TypeError):
                sn = -1
            if sn < 0:
                g_sn = settings.get_setting_int("widgets.show_next", default=1)
                g_lbl = dict(_SHOW_NEXT_CHOICES).get(g_sn, 30083)
                label = f"{utils.get_string(30180)} ({utils.get_string(g_lbl)})"
            else:
                label = utils.get_string(dict(_SHOW_NEXT_CHOICES).get(sn, 30083))
        elif key == "paged":
            p_val = str(_def or "default").strip().lower()
            if p_val == "default":
                g_paged = settings.get_setting_bool("widgets.paged", default=True)
                label = f"{utils.get_string(30180)} ({_format_bool_flag(g_paged)})"
            else:
                label = _format_bool_flag(p_val == "true")
        elif key == "page_size":
            if edit_def.get("action") == "merged":
                continue
            try:
                ps = int(_def)
            except (ValueError, TypeError):
                ps = -1
            if ps < 0:
                g_ps = settings.get_setting_int("widgets.virtual_page_size", default=0)
                g_str = utils.get_string(30246) if g_ps <= 0 else str(g_ps)
                label = f"{utils.get_string(30180)} ({g_str})"
            elif ps == 0:
                label = utils.get_string(30246)
            else:
                label = str(ps)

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
            if clean == "file" and subkey == "file":
                method = dialog.select(
                    utils.get_string(30237),
                    [utils.get_string(30238), utils.get_string(30239)],
                )
                if method < 0:
                    return None
                if method == 1:
                    preset_labels = [f"{name} ({url})" for name, url, _, _ in COMMON_PATH_PRESETS]
                    p_idx = dialog.select(utils.get_string(30239), preset_labels)
                    if p_idx < 0:
                        return None
                    return apply_path_preset(edit_def, p_idx)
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
        if clean in ("hide_watched", "show_refresh_time"):
            heading = utils.get_string(30080) if clean == "hide_watched" else utils.get_string(30254)
            tri_labels = [utils.get_string(sid) for _, sid in _PAGED_CHOICES]
            tri_vals = [val for val, _ in _PAGED_CHOICES]
            if isinstance(default, bool):
                cur = "true" if default else "false"
            else:
                cur = str(default or "default").strip().lower()
            pre = tri_vals.index(cur) if cur in tri_vals else 0
            sel = dialog.select(heading, tri_labels, preselect=pre)
            if sel < 0:
                return None
            edit_def[clean] = tri_vals[sel]
            return edit_def[clean]
        if clean == "sort_by":
            sort_labels = [utils.get_string(sid) for _, sid in _SORT_CHOICES]
            sort_vals = [val for val, _ in _SORT_CHOICES]
            cur = str(default or "default").strip().lower()
            pre = sort_vals.index(cur) if cur in sort_vals else 0
            sel = dialog.select(utils.get_string(30186), sort_labels, preselect=pre)
            if sel < 0:
                return None
            edit_def[clean] = sort_vals[sel]
            return edit_def[clean]
        if clean in ("hidden", "synced"):
            heading = utils.get_string(30195) if clean == "hidden" else utils.get_string(30241)
            bool_labels = [utils.get_string(30246), utils.get_string(30245)]
            sel = dialog.select(heading, bool_labels, preselect=1 if bool(default) else 0)
            if sel < 0:
                return None
            edit_def[clean] = bool(sel == 1)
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
        elif key == "sort_by":
            sort_labels = [utils.get_string(sid) for _, sid in _SORT_CHOICES]
            sort_vals = [val for val, _ in _SORT_CHOICES]
            cur = str(edit_def.get("sort_by") or "default").strip().lower()
            pre = sort_vals.index(cur) if cur in sort_vals else 0
            choice = dialog.select(utils.get_string(30186), sort_labels, preselect=pre)
            if choice < 0:
                return None
            value = sort_vals[choice]
            updated = True
        elif key == "show_next":
            sn_labels = [utils.get_string(sid) for _, sid in _SHOW_NEXT_CHOICES]
            sn_vals = [val for val, _ in _SHOW_NEXT_CHOICES]
            try:
                cur_sn = int(edit_def.get("show_next", -1))
            except (ValueError, TypeError):
                cur_sn = -1
            pre = sn_vals.index(cur_sn) if cur_sn in sn_vals else 0
            choice = dialog.select(utils.get_string(30250), sn_labels, preselect=pre)
            if choice < 0:
                return None
            value = sn_vals[choice]
            updated = True
        elif key == "paged":
            p_labels = [utils.get_string(sid) for _, sid in _PAGED_CHOICES]
            p_vals = [val for val, _ in _PAGED_CHOICES]
            cur_p = str(edit_def.get("paged") or "default").strip().lower()
            pre = p_vals.index(cur_p) if cur_p in p_vals else 0
            choice = dialog.select(utils.get_string(30249), p_labels, preselect=pre)
            if choice < 0:
                return None
            value = p_vals[choice]
            updated = True
        elif key == "page_size":
            ps_labels = [
                utils.get_string(30180)
                if v < 0
                else (utils.get_string(30246) if v == 0 else str(v))
                for v in _PAGE_SIZE_PRESETS
            ]
            try:
                cur_ps = int(edit_def.get("page_size", -1))
            except (ValueError, TypeError):
                cur_ps = -1
            pre = _PAGE_SIZE_PRESETS.index(cur_ps) if cur_ps in _PAGE_SIZE_PRESETS else 0
            choice = dialog.select(utils.get_string(30242), ps_labels, preselect=pre)
            if choice < 0:
                return None
            value = _PAGE_SIZE_PRESETS[choice]
            edit_def["virtual_page"] = 0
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
        refresh.sync_all_widget_title_properties(group_id)
        group_widgets = [w.get("id") for w in manage.find_defined_widgets(group_id) if w.get("id")]
        utils.update_container(
            group_def.get("type") == "shortcut" or bool(group_widgets),
            widget_ids=group_widgets or None,
        )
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
        refresh.sync_widget_title_property(widget_id, widget_def=widget_def)
        utils.update_container(True, widget_ids=[widget_id])
        edit_widget_dialog(widget_id)
