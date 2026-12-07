# -*- coding: utf-8 -*-
"""Menu directory builders, dedup-first even-quota merged widget rendering, and shortcuts for Kanso AutoWidget."""

from collections import Counter
import random
import re
import uuid

import xbmcgui

from resources.lib import manage
from resources.lib import refresh
from resources.lib.common import cache
from resources.lib.common import directory
from resources.lib.common import settings
from resources.lib.common import utils

_PAGE_REGEX_CACHE = {}
_MERGE_ORDER_MAP = {0: "interleaved", 1: "sequential", 2: "random"}
SORT_OPTIONS = (
    "default",
    "title_asc",
    "title_desc",
    "year_desc",
    "year_asc",
    "rating_desc",
    "date_desc",
    "random",
)


def _safe_int(val, default=0):
    try:
        return int(str(val).replace(",", "").strip())
    except (ValueError, TypeError):
        return default


def _safe_float(val, default=0.0):
    try:
        return float(str(val).replace(",", "").strip())
    except (ValueError, TypeError):
        return default


def _quote_builtin_arg(value):
    escaped = str(value or "").replace('"', '\\"')
    return f'"{escaped}"'


def _widget_sort_seed(widget_id, widget_def):
    seed_val = widget_def.get("sort_seed", 0) if isinstance(widget_def, dict) else 0
    return f"{widget_id}:{seed_val}"


def _resolve_sort_by(widget_def, widget_path=None):
    w_sort = str((widget_def or {}).get("sort_by") or "default").strip().lower()
    if w_sort in SORT_OPTIONS and w_sort != "default":
        return w_sort
    p_sort = str((widget_path or {}).get("sort_by") or "default").strip().lower()
    if p_sort in SORT_OPTIONS and p_sort != "default":
        return p_sort
    return "default"


def _resolve_show_next(widget_def):
    override = widget_def.get("show_next") if isinstance(widget_def, dict) else None
    if override is not None:
        try:
            ov = int(override)
            if ov in (0, 1, 2):
                return ov
        except (ValueError, TypeError):
            pass
    return settings.get_setting_int("widgets.show_next", default=1)


def _resolve_paged(widget_def):
    override = str((widget_def or {}).get("paged") or "default").strip().lower()
    if override == "true":
        return True
    if override == "false":
        return False
    return settings.get_setting_bool("widgets.paged", default=True)


def _resolve_hide_watched(group_def=None):
    """Resolve Hide Watched Items (per-group override > global widgets.hide_watched setting)."""
    if isinstance(group_def, dict):
        override = group_def.get("hide_watched")
        if isinstance(override, bool):
            return override
        val = str(override or "default").strip().lower()
        if val == "true":
            return True
        if val == "false":
            return False
    return settings.get_setting_bool("widgets.hide_watched", default=False)


def _resolve_show_refresh_time(group_def=None):
    """Resolve Show Last Refresh Time (per-group override > global widgets.show_refresh_time setting)."""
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


def _format_title_with_refresh(title, ts):
    """Append localized last-refresh timestamp to a group/widget title when available."""
    base = str(title or "")
    formatted = utils.format_refresh_time(ts)
    if not formatted:
        return base, ""
    template = utils.get_string(30256) or "{} - Updated {}"
    return template.format(base, formatted), formatted


def _resolve_page_size(widget_def):
    override = widget_def.get("page_size") if isinstance(widget_def, dict) else None
    if override is not None:
        try:
            ov = int(override)
            if ov >= 0:
                return ov
        except (ValueError, TypeError):
            pass
    return max(0, settings.get_setting_int("widgets.virtual_page_size", default=0))


def sort_items(items, sort_by="default", seed=None, item_getter=None):
    """Sort list items deterministically (seeded random stays stable across page navigation)."""
    mode = str(sort_by or "default").strip().lower()
    if not items or mode not in SORT_OPTIONS or mode == "default":
        return list(items)

    result = list(items)
    getter = item_getter or (lambda x: x)

    if mode == "random":
        rng = random.Random(seed) if seed is not None else random.Random()
        rng.shuffle(result)
        return result
    if mode == "title_asc":
        result.sort(
            key=lambda x: utils.strip_formatting(
                getter(x).get("sorttitle") or getter(x).get("title") or getter(x).get("label") or ""
            ).lower()
        )
        return result
    if mode == "title_desc":
        result.sort(
            key=lambda x: utils.strip_formatting(
                getter(x).get("sorttitle") or getter(x).get("title") or getter(x).get("label") or ""
            ).lower(),
            reverse=True,
        )
        return result
    if mode == "year_desc":
        result.sort(key=lambda x: _safe_int(getter(x).get("year"), 0), reverse=True)
        return result
    if mode == "year_asc":
        result.sort(key=lambda x: _safe_int(getter(x).get("year"), 9999))
        return result
    if mode == "rating_desc":
        result.sort(key=lambda x: _safe_float(getter(x).get("rating"), 0.0), reverse=True)
        return result
    if mode == "date_desc":
        result.sort(
            key=lambda x: str(
                getter(x).get("dateadded")
                or getter(x).get("premiered")
                or getter(x).get("firstaired")
                or ""
            ),
            reverse=True,
        )
        return result
    return result


def _plugin_prefix():
    return f"plugin://{utils.get_addon_id()}/"


def root_menu():
    directory.add_menu_item(
        title=30007,
        params={"mode": "group"},
        art=utils.get_art("folder"),
        isFolder=True,
    )
    directory.add_menu_item(
        title=30051,
        params={"mode": "widget"},
        art=utils.get_art("folder"),
        isFolder=True,
    )
    directory.add_menu_item(
        title=30008,
        params={"mode": "tools"},
        art=utils.get_art("tools"),
        isFolder=True,
    )
    return True, utils.ADDON_NAME, None


def my_groups_menu():
    _window = utils.get_active_window()
    groups = manage.find_defined_groups()
    if groups:
        for idx, group in enumerate(groups):
            group_name = str(group.get("label") or "")
            group_id = group["id"]
            group_type = group.get("type", "widget")
            path_count = len(group.get("paths") or [])
            display_title = f"{group_name} ({path_count})" if path_count else group_name
            props = {"autoGroup": group_id}
            # Never bake static refresh timestamps into Skin Settings picker dialogs
            if _window != "dialog" and _resolve_show_refresh_time(group):
                ts = cache.get_group_last_refresh(group)
                display_title, fmt_ts = _format_title_with_refresh(display_title, ts)
                if fmt_ts:
                    props["autoLastRefresh"] = fmt_ts
            cm = _create_group_context_items(group_id, group_type, idx, len(groups))

            directory.add_menu_item(
                title=display_title,
                params={"mode": "group", "group": group_id},
                info=group.get("info", {}),
                art=group.get("art")
                or utils.get_art("folder-shortcut" if group_type == "shortcut" else "folder-sync"),
                cm=cm,
                isFolder=True,
                props=props,
            )
    else:
        directory.add_menu_item(
            title=30045,
            art=utils.get_art("alert"),
            isFolder=False,
            props={"specialsort": "bottom"},
        )

    directory.add_menu_item(
        title=30011,
        params={"mode": "manage", "action": "add_group", "target": "shortcut"},
        art=utils.get_art("folder-shortcut"),
        props={"specialsort": "bottom"},
    )
    directory.add_menu_item(
        title=30010,
        params={"mode": "manage", "action": "add_group", "target": "widget"},
        art=utils.get_art("folder-sync"),
        props={"specialsort": "bottom"},
    )
    return True, utils.get_string(30007), None


def group_menu(group_id):
    _window = utils.get_active_window()
    _id = uuid.uuid4()

    group_def = manage.get_group_by_id(group_id)
    if not group_def:
        utils.log(f'"{group_id}" is missing, please repoint the widget to fix it.', "error")
        return False, utils.ADDON_NAME, None

    group_name = str(group_def.get("label") or "")
    group_type = group_def.get("type", "widget")
    paths = group_def.get("paths", [])
    content = group_def.get("content")

    if paths:
        utils.log(f"Showing {group_type} group: {group_name}", "debug")
        default_art = utils.get_art("folder-shortcut" if group_type == "shortcut" else "folder-sync")
        rendered_any = False

        for idx, path_def in enumerate(paths):
            is_hidden = bool(path_def.get("hidden", False))
            if is_hidden and _window == "home":
                continue

            cm = []
            if _window == "media":
                cm = _create_path_context_items(
                    group_id, path_def["id"], idx, len(paths), group_type, is_hidden=is_hidden
                )
            file_info = path_def.get("file") or {}
            raw_label = str(path_def.get("label") or "")
            display_title = (
                f"{raw_label} [COLOR firebrick]({utils.get_string(30195)})[/COLOR]"
                if is_hidden
                else raw_label
            )

            if path_def.get("target") == "subgroup":
                sub_id = str(path_def.get("subgroup_id") or "")
                sub_group = manage.get_group_by_id(sub_id)
                sub_art = (
                    file_info.get("art")
                    or (sub_group.get("art") if isinstance(sub_group, dict) else None)
                    or utils.get_art("folder-shortcut")
                )
                directory.add_menu_item(
                    title=display_title,
                    params={"mode": "group", "group": sub_id},
                    info=file_info,
                    art=sub_art,
                    cm=cm,
                    isFolder=True,
                    props={"autoGroup": group_id},
                )
            else:
                directory.add_menu_item(
                    title=display_title,
                    params={"mode": "path", "group": group_id, "path_id": path_def["id"]},
                    info=file_info,
                    art=file_info.get("art", default_art),
                    cm=cm,
                    isFolder=False,
                    props={"autoGroup": group_id},
                )
            rendered_any = True

        if not rendered_any:
            directory.add_menu_item(
                title=30018,
                art=utils.get_art("alert"),
                isFolder=False,
                props={"specialsort": "bottom"},
            )
    else:
        directory.add_menu_item(
            title=30018,
            art=utils.get_art("alert"),
            isFolder=False,
            props={"specialsort": "bottom"},
        )

    if _window != "home" and (paths or group_type == "shortcut"):
        _create_action_items(group_def, _id)

    category_title = group_name
    if _resolve_show_refresh_time(group_def):
        category_title, _ = _format_title_with_refresh(
            group_name, cache.get_group_last_refresh(group_def)
        )
    return True, category_title, content


def active_widgets_menu():
    widgets = sorted(
        manage.find_defined_widgets(), key=lambda x: x.get("updated", 0), reverse=True
    )
    plugin_base = _plugin_prefix()

    if widgets:
        group_cache = {}
        for widget_def in widgets:
            widget_id = widget_def.get("id", "")
            action = widget_def.get("action", "")
            group = widget_def.get("group", "")
            path_id = widget_def.get("path", "")

            if group not in group_cache:
                group_cache[group] = manage.get_group_by_id(group)
            group_def = group_cache[group]
            path_map = {
                p.get("id"): p
                for p in (group_def.get("paths", []) if isinstance(group_def, dict) else [])
                if isinstance(p, dict)
            }
            path_def = path_map.get(path_id) if isinstance(path_id, str) else None

            title = ""
            group_label = str(group_def.get("label") or "")
            if group_def and (path_def or action == "merged"):
                if action != "merged" and isinstance(path_def, dict):
                    label = str(path_def.get("label") or "")
                else:
                    merged_len = len(path_id) if isinstance(path_id, list) else 0
                    label = utils.get_string(30101).format(merged_len)
                title = f"{label} - {group_label}"
            elif group_def:
                title = group_label

            art = {}
            cm = []
            if not action:
                art = utils.get_art("folder-shortcut")
                title = utils.get_string(30017).format(title)
            else:
                if action in ("random", "next"):
                    art = utils.get_art("shuffle")
                elif action == "merged":
                    art = utils.get_art("merge")
                elif action == "static":
                    art = utils.get_art("folder")
                cm.append(
                    (
                        utils.get_string(30046),
                        f"RunPlugin({plugin_base}?mode=refresh&id={widget_id})",
                    )
                )

            cm.append(
                (
                    utils.get_string(30047),
                    f"RunPlugin({plugin_base}?mode=manage&action=edit_widget&id={widget_id})",
                )
            )

            if not group_def:
                title = f"{widget_id} - [COLOR firebrick]{utils.get_string(30048)}[/COLOR]"
            elif _resolve_show_refresh_time(group_def):
                p_ids = (
                    [p.get("id", "") if isinstance(p, dict) else p for p in path_id]
                    if isinstance(path_id, list)
                    else ([path_id] if isinstance(path_id, str) and path_id else None)
                )
                ts = cache.get_group_last_refresh(group_def, path_ids=p_ids)
                title, _ = _format_title_with_refresh(title, ts)

            directory.add_menu_item(
                title=title,
                art=art,
                params={"mode": "group", "group": group},
                cm=cm[1:] if not action else cm,
                isFolder=True,
                props={"autoGroup": group, "autoID": widget_id, "autoAction": action},
            )
    else:
        directory.add_menu_item(
            title=30049,
            art=utils.get_art("alert"),
            isFolder=False,
            props={"specialsort": "bottom"},
        )

    return True, utils.get_string(30051), None


def tools_menu():
    directory.add_menu_item(
        title=30006,
        params={"mode": "force"},
        art=utils.get_art("refresh"),
        isFolder=False,
    )
    directory.add_menu_item(
        title=30171,
        params={"mode": "refresh_group"},
        art=utils.get_art("sync"),
        isFolder=False,
    )
    directory.add_menu_item(
        title=30102,
        params={"mode": "clean"},
        art=utils.get_art("spray-bottle"),
        isFolder=False,
    )
    directory.add_menu_item(
        title=30042,
        params={"mode": "wipe"},
        art=utils.get_art("remove"),
        isFolder=False,
    )
    directory.add_menu_item(
        title=30100,
        params={"mode": "skindebug"},
        art=utils.get_art("bug-outline"),
        isFolder=False,
    )
    directory.add_menu_item(
        title=30116,
        params={"mode": "clear_cache"},
        art=utils.get_art("cache"),
        isFolder=False,
    )
    directory.add_menu_item(
        title=30167,
        params={"mode": "import_legacy"},
        art=utils.get_art("unpack"),
        isFolder=False,
    )
    directory.add_menu_item(
        title=30173,
        params={"mode": "status"},
        art=utils.get_art("information-outline"),
        isFolder=False,
    )
    directory.add_menu_item(
        title=30174,
        params={"mode": "settings"},
        art=utils.get_art("folder-settings"),
        isFolder=False,
    )
    return True, utils.get_string(30008), None


def show_cache_status():
    """Display concise Kanso AutoWidget cache, group, and widget diagnostics."""
    stats = cache.get_cache_stats()
    size_mb = stats["total_bytes"] / (1024.0 * 1024.0)
    ttl_mins = settings.get_setting_int("cache.min_ttl_minutes", default=cache.DEFAULT_CACHE_MINUTES)
    limit = settings.get_setting_int("widgets.merged_limit", default=60)
    order_idx = settings.get_setting_int("widgets.merge_order", default=0)
    order_name = _MERGE_ORDER_MAP.get(order_idx, "interleaved").capitalize()
    limit_str = utils.get_string(30179) if limit <= 0 else str(limit)

    msg = utils.get_string(30175).format(
        stats["groups"],
        stats["widgets"],
        stats["cached_paths"],
        f"{size_mb:.2f} MB",
        f"{ttl_mins}m",
        order_name,
        limit_str,
    )
    dialog = xbmcgui.Dialog()
    try:
        dialog.ok(utils.get_string(30173), msg)
    finally:
        del dialog


def _render_file_item(file_item, path, properties):
    is_folder = file_item.get("filetype") == "directory"
    filetype = file_item.get("type", "")
    filepath = ""
    info_type = directory.info_types.get(filetype, "video")
    if (
        path.startswith(f"library://{info_type}/")
        or path.startswith(f"{info_type}db://")
        or path.endswith(".xsp")
    ) and is_folder:
        filepath = directory.make_library_path(
            info_type, filetype, file_item.get("id", -1)
        )

    directory.add_menu_item(
        title=str(file_item.get("label") or ""),
        path=filepath or file_item.get("file", ""),
        info=file_item,
        isFolder=is_folder,
        props=properties,
    )


def show_path(
    group_id,
    path_label,
    widget_id,
    widget_path,
    idx=0,
    titles=None,
    num=1,
    merged=False,
    group_ttl_minutes=None,
    group_def=None,
):
    resolved_group = group_def if isinstance(group_def, dict) else manage.get_group_by_id(group_id)
    hide_watched = _resolve_hide_watched(resolved_group)
    default_color = settings.get_setting_string("ui.color", default="white") or "white"

    widget_def = manage.get_widget_by_id(widget_id)
    if not widget_def or not isinstance(widget_path, dict):
        return (titles or []), utils.ADDON_NAME, None

    show_next = _resolve_show_next(widget_def)
    paged_widgets = _resolve_paged(widget_def)
    page_size = _resolve_page_size(widget_def)
    sort_by = _resolve_sort_by(widget_def, widget_path)

    content = widget_path.get("content")
    action = widget_def.get("action", "")
    if titles is None:
        titles = []

    stack = widget_def.get("stack", [])
    path = widget_path.get("file", {}).get("file", "") if not stack else stack[-1]

    utils.log(f"Loading items from {path}", "debug")
    files, path_hash = refresh.get_files_list(
        path, path_label, widget_id, group_ttl_minutes=group_ttl_minutes
    )
    color = widget_path.get("color", default_color)

    if stack:
        directory.add_menu_item(
            title=utils.get_string(30133),
            params={
                "mode": "path",
                "action": "update",
                "id": widget_id,
                "path": "",
                "target": "back",
            },
            art=utils.get_art("back", color),
            isFolder=num > 1,
            props={"specialsort": "top", "autoLabel": path_label, "autoGroup": group_id},
        )

    tracker = refresh.DedupeTracker.from_settings()
    for existing in titles:
        tracker.is_duplicate(existing)

    real_items = []
    native_next_item = None
    for pos, file_item in enumerate(files):
        if not isinstance(file_item, dict):
            continue
        is_folder = file_item.get("filetype") == "directory"
        next_item = pos == len(files) - 1 and is_folder and _is_page_item(file_item.get("label", ""))
        prev_item = pos == 0 and is_folder and _is_page_item(file_item.get("label", ""), next=False)

        if (prev_item and stack) or (next_item and show_next == 0):
            continue
        if next_item:
            native_next_item = file_item
            continue
        if (hide_watched and int(file_item.get("playcount") or 0) > 0) or tracker.is_duplicate(file_item):
            continue
        real_items.append(file_item)

    is_holding_only = len(real_items) == 1 and bool(real_items[0].get("_holding"))
    if real_items and not is_holding_only and sort_by != "default":
        real_items = sort_items(
            real_items,
            sort_by=sort_by,
            seed=_widget_sort_seed(widget_id, widget_def),
        )

    display_label, formatted_refresh = refresh.sync_widget_title_property(
        widget_id, widget_def=widget_def, group_def=resolved_group
    )
    if not display_label:
        show_refresh_time = _resolve_show_refresh_time(resolved_group)
        last_refresh_ts = cache.get_path_last_refresh(path) or cache.get_group_last_refresh(resolved_group)
        formatted_refresh = utils.format_refresh_time(last_refresh_ts)
        display_label = (
            _format_title_with_refresh(path_label, last_refresh_ts)[0]
            if show_refresh_time and formatted_refresh
            else path_label
        )
        if formatted_refresh:
            utils.set_property(f"kanso.autowidget-{widget_id}-last_refresh", formatted_refresh)

    def _base_props():
        props = {
            "autoLabel": display_label,
            "autoID": widget_id,
            "autoAction": action,
            "autoCache": path_hash,
            "autoGroup": group_id,
        }
        if formatted_refresh:
            props["autoLastRefresh"] = formatted_refresh
        return props

    # Local Virtual Paging (#133) for unpaged lists when page_size > 0
    use_virtual_paging = (
        page_size > 0
        and not merged
        and not stack
        and native_next_item is None
        and not is_holding_only
        and len(real_items) > page_size
    )

    if use_virtual_paging:
        total_pages = (len(real_items) + page_size - 1) // page_size
        vpage = max(0, min(int(widget_def.get("virtual_page", 0) or 0), total_pages - 1))
        start = vpage * page_size
        page_slice = real_items[start : start + page_size]

        if vpage > 0:
            prev_props = _base_props()
            prev_props["specialsort"] = "top"
            directory.add_menu_item(
                title=utils.get_string(30134),
                params={
                    "mode": "path",
                    "action": "update",
                    "id": widget_id,
                    "path": "",
                    "target": "virtual_prev",
                },
                art=utils.get_art("back", color),
                isFolder=False,
                props=prev_props,
            )

        for file_item in page_slice:
            _render_file_item(file_item, path, _base_props())
            titles.append(file_item)

        if start + page_size < len(real_items) and show_next > 0:
            next_props = _base_props()
            next_props["specialsort"] = "bottom"
            directory.add_menu_item(
                title=utils.get_string(30132),
                params={
                    "mode": "path",
                    "action": "update",
                    "id": widget_id,
                    "path": "",
                    "target": "virtual_next",
                },
                art=utils.get_art("next_page", color),
                isFolder=False,
                props=next_props,
            )
    else:
        for file_item in real_items:
            _render_file_item(file_item, path, _base_props())
            titles.append(file_item)

        if native_next_item and show_next > 0:
            if not (num > 1 and show_next == 1):
                properties = _base_props()
                properties["specialsort"] = "bottom"
                label = utils.get_string(30132)
                if num > 1:
                    label = f"{label} - {path_label}"

                update_params = {
                    "mode": "path",
                    "action": "update",
                    "id": widget_id,
                    "path": native_next_item.get("file", ""),
                    "target": "next",
                }
                directory.add_menu_item(
                    title=label,
                    params=update_params if paged_widgets and not merged else None,
                    path=native_next_item.get("file", "") if not paged_widgets or merged else None,
                    art=utils.get_art("next_page", color),
                    info=native_next_item,
                    isFolder=not paged_widgets or merged,
                    props=properties,
                )
                cache.cache_expiry(
                    native_next_item.get("file", ""),
                    widget_id,
                    group_ttl_minutes=group_ttl_minutes,
                )

    return titles, display_label, content


def _resolve_pvr_action(raw_file, filetype=""):
    """Map Kodi pvr:// section paths to native PVR windows and playable .pvr channels to PlayMedia."""
    lower = str(raw_file or "").strip().lower()
    if not lower.startswith("pvr://"):
        return ""
    escaped = _quote_builtin_arg(raw_file)
    if lower.endswith(".pvr") or (filetype == "file" and lower.startswith("pvr://channels/")):
        return f"PlayMedia({escaped})"
    is_radio = "/radio" in lower
    if lower.startswith("pvr://guide"):
        return f"ActivateWindow({'RadioGuide' if is_radio else 'TVGuide'})"
    if lower.startswith("pvr://channels"):
        win = "RadioChannels" if is_radio else "TVChannels"
        return f"ActivateWindow({win},{escaped},return)"
    if lower.startswith("pvr://recordings"):
        win = "RadioRecordings" if is_radio else "TVRecordings"
        return f"ActivateWindow({win},{escaped},return)"
    if lower.startswith("pvr://timers"):
        win = "RadioTimers" if is_radio else "TVTimers"
        return f"ActivateWindow({win},{escaped},return)"
    if lower.startswith("pvr://search"):
        return f"ActivateWindow({'RadioSearch' if is_radio else 'TVSearch'})"
    if filetype == "file":
        return f"PlayMedia({escaped})"
    return f"ActivateWindow({'RadioChannels' if is_radio else 'TVChannels'},{escaped},return)"


def call_path(path_id):
    path_def = manage.get_path_by_id(path_id)
    if not path_def:
        return

    utils.call_builtin("Dialog.Close(busydialog)", 500)
    final_path = ""
    file_dict = path_def.get("file") or {}
    raw_file = str(file_dict.get("file") or "")
    filetype = str(file_dict.get("filetype") or "")
    target = path_def.get("target")
    content = path_def.get("content")

    if target == "settings":
        addon_target = (
            raw_file.replace("plugin://", "")
            .replace("script://", "")
            .replace("dependency://", "")
            .split("/")[0]
        )
        final_path = f"Addon.OpenSettings({addon_target})"
    elif raw_file.lower().startswith("pvr://"):
        final_path = _resolve_pvr_action(raw_file, filetype)
    elif target == "shortcut" and filetype == "file" and content != "addons":
        if raw_file == "addons://install/":
            final_path = "InstallFromZip"
        elif all(i in raw_file for i in ("(", ")")) and "://" not in raw_file:
            final_path = raw_file
        elif not content or content == "files":
            if raw_file.startswith("androidapp://sources/apps/"):
                pkg = raw_file.replace("androidapp://sources/apps/", "")
                final_path = f"StartAndroidActivity({pkg})"
            elif file_dict.get("type") in (
                "video", "movie", "episode", "musicvideo", "music", "song"
            ):
                final_path = f"PlayMedia({_quote_builtin_arg(raw_file)})"
            else:
                final_path = f"RunPlugin({raw_file})"
        else:
            final_path = f"PlayMedia({_quote_builtin_arg(raw_file)})"
    elif target == "widget" or filetype == "directory" or content == "addons":
        window = path_def.get("window", "Videos")
        final_path = f"ActivateWindow({window},{raw_file},return)"

    if final_path:
        utils.log(f"Calling path from {path_id} using {final_path}", "debug")
        utils.call_builtin(final_path)


def path_menu(group_id, action, widget_id):
    _window = utils.get_active_window()
    group_def = manage.get_group_by_id(group_id)
    if not group_def:
        directory.add_menu_item(
            title=30050,
            info={"plot": utils.get_string(30052)},
            art=utils.get_art("alert"),
            isFolder=True,
        )
        return True, utils.ADDON_NAME, None

    group_name = str(group_def.get("label") or "")
    group_ttl = group_def.get("cache_ttl", 0)
    paths = group_def.get("paths", [])
    visible_pairs = [
        (idx, p) for idx, p in enumerate(paths) if isinstance(p, dict) and not p.get("hidden")
    ]
    if not visible_pairs:
        directory.add_menu_item(title=30018, art=utils.get_art("alert"), isFolder=True)
        return True, group_name, None

    widget_def = manage.get_widget_by_id(widget_id, group_id)
    if not widget_def:
        visible_indices = [idx for idx, _ in visible_pairs]
        visible_paths = [p for _, p in visible_pairs]
        if action == "static":
            if _window == "home":
                # Never pop a modal picker on Home screen (#157)
                keep_idx = visible_indices[0]
            else:
                sel = manage.choose_paths(
                    utils.get_string(30087), visible_paths, indices=True, single=True
                )
                if sel == -1:
                    return True, utils.ADDON_NAME, None
                keep_idx = visible_indices[sel]
            widget_def = manage.initialize(group_def, action, widget_id, keep=keep_idx)
        elif action == "cycling":
            if _window == "home":
                # Never pop a modal picker on Home screen (#157)
                widget_def = manage.initialize(
                    group_def, "next", widget_id, keep=visible_indices
                )
            else:
                dialog = xbmcgui.Dialog()
                try:
                    idx = dialog.select(
                        utils.get_string(30058),
                        [utils.get_string(30056), utils.get_string(30057)],
                    )
                finally:
                    del dialog
                if idx == -1:
                    return True, utils.ADDON_NAME, None
                _action = "random" if idx == 0 else "next"
                selected_vis = manage.choose_paths(
                    utils.get_string(30122), visible_paths, threshold=-1, indices=True
                )
                cycle_indices = [
                    visible_indices[i] for i in selected_vis if 0 <= i < len(visible_indices)
                ]
                widget_def = manage.initialize(group_def, _action, widget_id, keep=cycle_indices)

    if widget_def:
        widget_path = widget_def.get("path", "")
        if isinstance(widget_path, dict):
            widget_path = widget_path.get("id", "")
            widget_def["path"] = widget_path
            manage.save_path_details(widget_def)

        path_map = {p.get("id"): p for _, p in visible_pairs}
        resolved_path = path_map.get(widget_path)
        if not isinstance(resolved_path, dict):
            # If the previously selected path was hidden, fall back to the first visible path
            all_ids = {p.get("id") for p in paths if isinstance(p, dict)}
            if widget_path in all_ids:
                resolved_path = visible_pairs[0][1]
            else:
                return show_error(widget_id)

        _label = str(resolved_path.get("label") or "")
        utils.log(f"Showing widget {widget_id}", "debug")
        titles, cat, content_type = show_path(
            group_id,
            _label,
            widget_id,
            resolved_path,
            group_ttl_minutes=group_ttl,
            group_def=group_def,
        )
        return bool(titles) or True, cat, content_type

    directory.add_menu_item(title=30044, art=utils.get_art("information-outline"), isFolder=True)
    return True, group_name, None


def _resolve_merge_order(widget_def):
    override = str(widget_def.get("merge_order") or "").strip().lower()
    if override in ("interleaved", "sequential", "random"):
        return override
    global_idx = settings.get_setting_int("widgets.merge_order", default=0)
    return _MERGE_ORDER_MAP.get(global_idx, "interleaved")


def _resolve_merged_limit(widget_def):
    override = widget_def.get("item_limit")
    if override is not None:
        try:
            ov = int(override)
            if ov >= 0:
                return ov
        except (ValueError, TypeError):
            pass
    return max(0, settings.get_setting_int("widgets.merged_limit", default=60))


def merge_path_candidates(
    path_entries,
    limit=60,
    merge_order="interleaved",
    hide_watched=False,
    hide_duplicates=True,
    prefer_episodes=True,
    seed=None,
):
    """Deduplicate FIRST across lists, then select top unique items evenly up to `limit`."""
    cleaned_lists = []
    holding_entries = []
    next_page_entries = []

    for entry in path_entries:
        files = entry["files"]
        real_items = []
        for pos, file_item in enumerate(files):
            if not isinstance(file_item, dict):
                continue
            if file_item.get("_holding"):
                holding_entries.append((entry, file_item))
                continue
            is_folder = file_item.get("filetype") == "directory"
            if pos == len(files) - 1 and is_folder and _is_page_item(file_item.get("label", "")):
                next_page_entries.append((entry, file_item))
                continue
            if pos == 0 and is_folder and _is_page_item(file_item.get("label", ""), next=False):
                continue
            if hide_watched and int(file_item.get("playcount") or 0) > 0:
                continue
            real_items.append((entry, file_item))
        cleaned_lists.append(real_items)

    # Pre-scan episodes so prefer_episodes works regardless of list order
    ep_keys = (
        refresh.collect_episode_show_keys([[fi for _, fi in lst] for lst in cleaned_lists])
        if (hide_duplicates and prefer_episodes)
        else set()
    )
    tracker = refresh.DedupeTracker(
        enabled=hide_duplicates,
        prefer_episodes=prefer_episodes,
        episode_show_keys=ep_keys,
    )

    # Round-robin unique selection: deduplicates BEFORE enforcing `limit`,
    # taking top unique items evenly from every list with automatic rollover
    cursors = [0] * len(cleaned_lists)
    per_list_selected = [[] for _ in cleaned_lists]
    interleaved_selected = []
    active = [i for i, lst in enumerate(cleaned_lists) if lst]

    while active and (limit <= 0 or len(interleaved_selected) < limit):
        next_active = []
        for list_idx in active:
            if limit > 0 and len(interleaved_selected) >= limit:
                break
            items = cleaned_lists[list_idx]
            picked = None
            while cursors[list_idx] < len(items):
                cand = items[cursors[list_idx]]
                cursors[list_idx] += 1
                if not tracker.is_duplicate(cand[1]):
                    picked = cand
                    break
            if picked is not None:
                per_list_selected[list_idx].append(picked)
                interleaved_selected.append(picked)
                if cursors[list_idx] < len(items):
                    next_active.append(list_idx)
        active = next_active

    if merge_order == "sequential":
        selected = [item for bucket in per_list_selected for item in bucket]
    elif merge_order == "random":
        selected = list(interleaved_selected)
        rng = random.Random(seed) if seed is not None else random.Random()
        rng.shuffle(selected)
    else:
        selected = interleaved_selected

    return selected, holding_entries, next_page_entries


def merged_path(group_id, widget_id):
    _window = utils.get_active_window()
    group_def = manage.get_group_by_id(group_id)
    if not group_def:
        return show_error(widget_id)

    group_name = str(group_def.get("label") or "")
    group_ttl = group_def.get("cache_ttl", 0)
    all_paths = group_def.get("paths", [])
    visible_pairs = [
        (idx, p) for idx, p in enumerate(all_paths) if isinstance(p, dict) and not p.get("hidden")
    ]
    if not visible_pairs:
        directory.add_menu_item(title=30018, art=utils.get_art("alert"), isFolder=False)
        return True, group_name, None

    widget_def = manage.get_widget_by_id(widget_id, group_id)
    if widget_def and _window != "dialog":
        selected_path_ids = widget_def.get("path", [])
    elif not widget_def:
        visible_indices = [idx for idx, _ in visible_pairs]
        visible_paths = [p for _, p in visible_pairs]
        if _window == "home":
            # Never hijack Home screen with a modal picker; auto-initialize with visible group paths
            idxs = visible_indices
        else:
            # Preselect all visible paths cleanly during widget creation in Skin Settings / dialogs
            sel = manage.choose_paths(utils.get_string(30088), visible_paths, threshold=None)
            idxs = [visible_indices[i] for i in sel if 0 <= i < len(visible_indices)]
        if idxs:
            widget_def = manage.initialize(group_def, "merged", widget_id, keep=idxs)
            selected_path_ids = widget_def.get("path", [])
        else:
            selected_path_ids = []
    else:
        selected_path_ids = widget_def.get("path", [])

    if widget_def and selected_path_ids:
        path_map = {p.get("id"): p for _, p in visible_pairs}
        migrated_ids = False
        resolved_ids = list(selected_path_ids)
        for idx, p in enumerate(resolved_ids):
            if isinstance(p, dict):
                resolved_ids[idx] = p.get("id", "")
                migrated_ids = True
        if migrated_ids:
            widget_def["path"] = resolved_ids
            manage.save_path_details(widget_def)

        hide_watched = _resolve_hide_watched(group_def)
        show_next = _resolve_show_next(widget_def)
        hide_duplicates = settings.get_setting_bool("widgets.hide_duplicates", default=True)
        prefer_episodes = settings.get_setting_bool("widgets.prefer_episodes", default=True)
        default_color = settings.get_setting_string("ui.color", default="white") or "white"
        merge_order = _resolve_merge_order(widget_def)
        merged_limit = _resolve_merged_limit(widget_def)
        sort_by = _resolve_sort_by(widget_def)
        sort_seed = _widget_sort_seed(widget_id, widget_def)

        path_entries = []
        content_votes = []
        for pid in resolved_ids:
            path_def = path_map.get(pid)
            if not isinstance(path_def, dict):
                continue
            raw_url = (path_def.get("file") or {}).get("file", "")
            path_label = str(path_def.get("label") or "")
            files, path_hash = refresh.get_files_list(
                raw_url, path_label, widget_id, group_ttl_minutes=group_ttl
            )
            c = path_def.get("content")
            if c and c != "none":
                content_votes.append(c)
            path_entries.append(
                {
                    "path_def": path_def,
                    "path": raw_url,
                    "label": path_label,
                    "files": files,
                    "path_hash": path_hash,
                    "color": path_def.get("color", default_color),
                }
            )

        selected, holding_entries, next_page_entries = merge_path_candidates(
            path_entries,
            limit=merged_limit,
            merge_order=merge_order,
            hide_watched=hide_watched,
            hide_duplicates=hide_duplicates,
            prefer_episodes=prefer_episodes,
            seed=sort_seed,
        )

        if selected and sort_by != "default":
            selected = sort_items(
                selected,
                sort_by=sort_by,
                seed=sort_seed,
                item_getter=lambda pair: pair[1],
            )

        show_refresh_time = _resolve_show_refresh_time(group_def)
        display_group_name, formatted_refresh = refresh.sync_widget_title_property(
            widget_id, widget_def=widget_def, group_def=group_def
        )
        if not display_group_name:
            last_refresh_ts = cache.get_group_last_refresh(group_def, path_ids=resolved_ids)
            formatted_refresh = utils.format_refresh_time(last_refresh_ts)
            display_group_name = (
                _format_title_with_refresh(group_name, last_refresh_ts)[0]
                if show_refresh_time and formatted_refresh
                else group_name
            )
            if formatted_refresh:
                utils.set_property(f"kanso.autowidget-{widget_id}-last_refresh", formatted_refresh)

        if selected:
            for entry, file_item in selected:
                properties = {
                    "autoLabel": (
                        display_group_name if (show_refresh_time and formatted_refresh) else entry["label"]
                    ),
                    "autoGroupLabel": display_group_name,
                    "autoID": widget_id,
                    "autoAction": "merged",
                    "autoCache": entry["path_hash"],
                    "autoGroup": group_id,
                }
                if formatted_refresh:
                    properties["autoLastRefresh"] = formatted_refresh
                _render_file_item(file_item, entry["path"], properties)

            if show_next == 2:
                for entry, next_item in next_page_entries:
                    properties = {
                        "autoLabel": (
                            display_group_name if (show_refresh_time and formatted_refresh) else entry["label"]
                        ),
                        "autoGroupLabel": display_group_name,
                        "autoID": widget_id,
                        "autoAction": "merged",
                        "autoCache": entry["path_hash"],
                        "autoGroup": group_id,
                        "specialsort": "bottom",
                    }
                    if formatted_refresh:
                        properties["autoLastRefresh"] = formatted_refresh
                    label = f"{utils.get_string(30132)} - {entry['label']}"
                    directory.add_menu_item(
                        title=label,
                        path=next_item.get("file", ""),
                        art=utils.get_art("next_page", entry["color"]),
                        info=next_item,
                        isFolder=True,
                        props=properties,
                    )
                    cache.cache_expiry(
                        next_item.get("file", ""),
                        widget_id,
                        group_ttl_minutes=group_ttl,
                    )
        elif holding_entries:
            # Cold-boot only: emit at most ONE clean loading/holding tile (never 5 duplicates)
            entry, hold_item = holding_entries[0]
            properties = {
                "autoLabel": (
                    display_group_name if (show_refresh_time and formatted_refresh) else entry["label"]
                ),
                "autoGroupLabel": display_group_name,
                "autoID": widget_id,
                "autoAction": "merged",
                "autoCache": entry["path_hash"],
                "autoGroup": group_id,
            }
            if formatted_refresh:
                properties["autoLastRefresh"] = formatted_refresh
            _render_file_item(hold_item, entry["path"], properties)

        # Preserve majority (or first valid) content type across merged lists
        content_type = Counter(content_votes).most_common(1)[0][0] if content_votes else None
        return True, display_group_name, content_type

    directory.add_menu_item(title=30044, art=utils.get_art("information-outline"), isFolder=True)
    return True, group_name, None


def _create_group_context_items(group_id, target, idx, length):
    plugin_base = _plugin_prefix()
    return [
        (
            utils.get_string(30041),
            f"RunPlugin({plugin_base}?mode=manage&action=edit&group={group_id})",
        ),
        (
            utils.get_string(30171),
            f"RunPlugin({plugin_base}?mode=refresh_group&group={group_id})",
        ),
        (
            utils.get_string(30149) if idx > 0 else utils.get_string(30151),
            f"RunPlugin({plugin_base}?mode=manage&action=shift_group&target=up&group={group_id})",
        ),
        (
            utils.get_string(30150) if idx < length - 1 else utils.get_string(30152),
            f"RunPlugin({plugin_base}?mode=manage&action=shift_group&target=down&group={group_id})",
        ),
        (
            utils.get_string(30119),
            f"RunPlugin({plugin_base}?mode=manage&action=copy&group={group_id}&target={target})",
        ),
    ]


def _create_path_context_items(group_id, path_id, idx, length, target, is_hidden=False):
    plugin_base = _plugin_prefix()
    if target not in ("shortcut", "widget"):
        main_action = utils.get_string(30047)
    else:
        main_action = utils.get_string(30030) if target == "shortcut" else utils.get_string(30113)

    return [
        (
            main_action,
            f"RunPlugin({plugin_base}?mode=manage&action=edit_path&group={group_id}&path_id={path_id})",
        ),
        (
            utils.get_string(30194) if is_hidden else utils.get_string(30193),
            f"RunPlugin({plugin_base}?mode=manage&action=toggle_hide&group={group_id}&path_id={path_id})",
        ),
        (
            utils.get_string(30014) if idx > 0 else utils.get_string(30086),
            f"RunPlugin({plugin_base}?mode=manage&action=shift_path&target=up&group={group_id}&path_id={path_id})",
        ),
        (
            utils.get_string(30015) if idx < length - 1 else utils.get_string(30085),
            f"RunPlugin({plugin_base}?mode=manage&action=shift_path&target=down&group={group_id}&path_id={path_id})",
        ),
    ]


def _create_action_items(group_def, _id):
    props = {"specialsort": "bottom"}

    group_id = group_def["id"]
    group_name = str(group_def.get("label") or "")
    group_type = group_def.get("type")

    if group_type == "widget":
        directory.add_separator(title=30009, char="/", sort="bottom")
        action_specs = (
            ("static", str(_id), utils.get_string(30053).format(group_name), "folder"),
            ("cycling", str(uuid.uuid4()), utils.get_string(30016).format(group_name), "shuffle"),
            ("merged", str(uuid.uuid4()), utils.get_string(30065).format(group_name), "merge"),
        )
        for act_name, wid, picker_label, icon_name in action_specs:
            # Pre-populate the Window(10000) title property so Skin Settings renders the readable
            # label while saving the dynamic $INFO[...] token as the Home screen widget title.
            title_prop_key = f"kanso.autowidget-{wid}-title"
            utils.set_property(title_prop_key, picker_label)
            refresh_prop = f"$INFO[Window(10000).Property(kanso.autowidget-{wid}-refresh)]"
            directory.add_menu_item(
                title=f"$INFO[Window(10000).Property({title_prop_key})]",
                params={
                    "mode": "path",
                    "action": act_name,
                    "group": group_id,
                    "id": wid,
                    "refresh": refresh_prop,
                },
                art=utils.get_art(icon_name),
                isFolder=True,
                props=props,
            )
    elif group_type == "shortcut":
        directory.add_menu_item(
            title=30196,
            params={
                "mode": "manage",
                "action": "add_subgroup",
                "group": group_id,
            },
            art=utils.get_art("folder-shortcut"),
            isFolder=False,
            props=props,
        )


def _get_page_regexes():
    next_page_str = utils.get_string(30132) or "Next Page"
    prev_page_str = utils.get_string(30134) or "Previous Page"
    cache_key = (next_page_str, prev_page_str)
    compiled = _PAGE_REGEX_CACHE.get(cache_key)
    if compiled is not None:
        return compiled

    page_count_pattern = r"(?:\W*(?:(?:\d+\D*\d*))\W*)?"
    base_pattern_prefix = r"^(?:(?:.+)?(?:"
    word_pattern = r"(?:\b{}\b)"
    base_pattern_suffix = r"){{1,2}}{}){{1}}(?:\W+)?$"

    next_page_words = [re.escape(i.lower()) for i in re.split(r"\s+", next_page_str) if i]
    prev_page_words = [re.escape(i.lower()) for i in re.split(r"\s+", prev_page_str) if i]

    next_re = re.compile(
        base_pattern_prefix
        + "|".join(word_pattern.format(i) for i in next_page_words)
        + base_pattern_suffix.format(page_count_pattern)
    )
    prev_re = re.compile(
        base_pattern_prefix
        + "|".join(word_pattern.format(i) for i in prev_page_words)
        + base_pattern_suffix.format(page_count_pattern)
    )
    compiled = (next_re, prev_re)
    _PAGE_REGEX_CACHE[cache_key] = compiled
    return compiled


def _is_page_item(label, next=True):
    cleaned_title = utils.strip_formatting(label).lower()
    next_re, prev_re = _get_page_regexes()
    return (next_re if next else prev_re).search(cleaned_title) is not None


def show_error(widget_id, props=None):
    directory.add_menu_item(
        title=settings.get_localized_string(30137).format(widget_id),
        art=utils.get_art("alert"),
        props=props,
        isFolder=False,
    )
    return True, str(widget_id or utils.ADDON_NAME), None


def show_empty(widget_id, props=None):
    directory.add_menu_item(
        title=settings.get_localized_string(30138).format(widget_id),
        art=utils.get_art("information-outline"),
        props=props,
        isFolder=False,
    )
    return True, str(widget_id or utils.ADDON_NAME), None
