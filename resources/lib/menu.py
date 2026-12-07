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
    groups = manage.find_defined_groups()
    if groups:
        for idx, group in enumerate(groups):
            group_name = str(group.get("label") or "")
            group_id = group["id"]
            group_type = group.get("type", "widget")
            path_count = len(group.get("paths") or [])
            display_title = f"{group_name} ({path_count})" if path_count else group_name
            cm = _create_group_context_items(group_id, group_type, idx, len(groups))

            directory.add_menu_item(
                title=display_title,
                params={"mode": "group", "group": group_id},
                info=group.get("info", {}),
                art=group.get("art")
                or utils.get_art("folder-shortcut" if group_type == "shortcut" else "folder-sync"),
                cm=cm,
                isFolder=True,
                props={"autoGroup": group_id},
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
        cm = []
        default_art = utils.get_art("folder-shortcut" if group_type == "shortcut" else "folder-sync")

        for idx, path_def in enumerate(paths):
            if _window == "media":
                cm = _create_path_context_items(
                    group_id, path_def["id"], idx, len(paths), group_type
                )
            file_info = path_def.get("file") or {}
            directory.add_menu_item(
                title=str(path_def.get("label") or ""),
                params={"mode": "path", "group": group_id, "path_id": path_def["id"]},
                info=file_info,
                art=file_info.get("art", default_art),
                cm=cm,
                isFolder=False,
                props={"autoGroup": group_id},
            )

        if _window != "home":
            _create_action_items(group_def, _id)
    else:
        directory.add_menu_item(
            title=30018,
            art=utils.get_art("alert"),
            isFolder=False,
            props={"specialsort": "bottom"},
        )

    return True, group_name, content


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
):
    hide_watched = settings.get_setting_bool("widgets.hide_watched", default=False)
    show_next = settings.get_setting_int("widgets.show_next", default=1)
    paged_widgets = settings.get_setting_bool("widgets.paged", default=True)
    default_color = settings.get_setting_string("ui.color", default="white") or "white"

    widget_def = manage.get_widget_by_id(widget_id)
    if not widget_def or not isinstance(widget_path, dict):
        return (titles or []), utils.ADDON_NAME, None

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

    for pos, file_item in enumerate(files):
        properties = {
            "autoLabel": path_label,
            "autoID": widget_id,
            "autoAction": action,
            "autoCache": path_hash,
            "autoGroup": group_id,
        }
        next_item = False
        prev_item = False
        is_folder = file_item.get("filetype") == "directory"

        if pos == len(files) - 1 and is_folder:
            next_item = _is_page_item(file_item.get("label", ""))
        elif pos == 0 and is_folder:
            prev_item = _is_page_item(file_item.get("label", ""), next=False)

        if (prev_item and stack) or (next_item and show_next == 0):
            continue
        if next_item and show_next > 0:
            label = utils.get_string(30132)
            properties["specialsort"] = "bottom"

            if num > 1:
                if show_next == 1:
                    continue
                label = f"{label} - {path_label}"

            update_params = {
                "mode": "path",
                "action": "update",
                "id": widget_id,
                "path": file_item.get("file", ""),
                "target": "next",
            }
            directory.add_menu_item(
                title=label,
                params=update_params if paged_widgets and not merged else None,
                path=file_item.get("file", "") if not paged_widgets or merged else None,
                art=utils.get_art("next_page", color),
                info=file_item,
                isFolder=not paged_widgets or merged,
                props=properties,
            )
            cache.cache_expiry(
                file_item.get("file", ""),
                widget_id,
                group_ttl_minutes=group_ttl_minutes,
            )
        else:
            if (hide_watched and int(file_item.get("playcount") or 0) > 0) or tracker.is_duplicate(file_item):
                continue

            _render_file_item(file_item, path, properties)
            titles.append(file_item)

    return titles, path_label, content


def call_path(path_id):
    path_def = manage.get_path_by_id(path_id)
    if not path_def:
        return

    utils.call_builtin("Dialog.Close(busydialog)", 500)
    final_path = ""
    file_dict = path_def.get("file") or {}
    raw_file = str(file_dict.get("file") or "")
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
    elif target == "shortcut" and file_dict.get("filetype") == "file" and content != "addons":
        if raw_file == "addons://install/":
            final_path = "InstallFromZip"
        elif not content or content == "files":
            if raw_file.startswith("androidapp://sources/apps/"):
                pkg = raw_file.replace("androidapp://sources/apps/", "")
                final_path = f"StartAndroidActivity({pkg})"
            elif raw_file.startswith("pvr://") or file_dict.get("type") in (
                "video", "movie", "episode", "musicvideo", "music", "song"
            ):
                final_path = f'PlayMedia("{raw_file}")'
            else:
                final_path = f"RunPlugin({raw_file})"
        elif all(i in raw_file for i in ("(", ")")) and "://" not in raw_file:
            final_path = raw_file
        else:
            final_path = f"PlayMedia({raw_file})"
    elif target == "widget" or file_dict.get("filetype") == "directory" or content == "addons":
        window = path_def.get("window", "Videos")
        final_path = f"ActivateWindow({window},{raw_file},return)"

    if final_path:
        utils.log(f"Calling path from {path_id} using {final_path}", "debug")
        utils.call_builtin(final_path)


def path_menu(group_id, action, widget_id):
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
    if not paths:
        directory.add_menu_item(title=30018, art=utils.get_art("alert"), isFolder=True)
        return True, group_name, None

    widget_def = manage.get_widget_by_id(widget_id, group_id)
    if not widget_def:
        if action == "static":
            idx = manage.choose_paths(
                utils.get_string(30087), paths, indices=True, single=True
            )
            if idx == -1:
                return True, utils.ADDON_NAME, None
            widget_def = manage.initialize(group_def, action, widget_id, keep=idx)
        elif action == "cycling":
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
            cycle_paths = manage.choose_paths(
                utils.get_string(30122), paths, threshold=-1, indices=True
            )
            widget_def = manage.initialize(group_def, _action, widget_id, keep=cycle_paths)

    if widget_def:
        widget_path = widget_def.get("path", "")
        if isinstance(widget_path, dict):
            widget_path = widget_path.get("id", "")
            widget_def["path"] = widget_path
            manage.save_path_details(widget_def)

        path_map = {p.get("id"): p for p in paths if isinstance(p, dict)}
        resolved_path = path_map.get(widget_path)
        if not isinstance(resolved_path, dict):
            return show_error(widget_id)

        _label = str(resolved_path.get("label") or "")
        utils.log(f"Showing widget {widget_id}", "debug")
        titles, cat, content_type = show_path(
            group_id,
            _label,
            widget_id,
            resolved_path,
            group_ttl_minutes=group_ttl,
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
        random.shuffle(selected)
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
    if not all_paths:
        directory.add_menu_item(title=30018, art=utils.get_art("alert"), isFolder=False)
        return True, group_name, None

    widget_def = manage.get_widget_by_id(widget_id, group_id)
    if widget_def and _window != "dialog":
        selected_path_ids = widget_def.get("path", [])
    elif not widget_def:
        if _window == "home":
            # Never hijack Home screen with a modal picker; auto-initialize with all group paths
            idxs = list(range(len(all_paths)))
        else:
            # Preselect all paths cleanly during widget creation in Skin Settings / dialogs
            idxs = manage.choose_paths(utils.get_string(30088), all_paths, threshold=None)
        if idxs:
            widget_def = manage.initialize(group_def, "merged", widget_id, keep=idxs)
            selected_path_ids = widget_def.get("path", [])
        else:
            selected_path_ids = []
    else:
        selected_path_ids = widget_def.get("path", [])

    if widget_def and selected_path_ids:
        path_map = {p.get("id"): p for p in all_paths if isinstance(p, dict)}
        migrated_ids = False
        resolved_ids = list(selected_path_ids)
        for idx, p in enumerate(resolved_ids):
            if isinstance(p, dict):
                resolved_ids[idx] = p.get("id", "")
                migrated_ids = True
        if migrated_ids:
            widget_def["path"] = resolved_ids
            manage.save_path_details(widget_def)

        hide_watched = settings.get_setting_bool("widgets.hide_watched", default=False)
        show_next = settings.get_setting_int("widgets.show_next", default=1)
        hide_duplicates = settings.get_setting_bool("widgets.hide_duplicates", default=True)
        prefer_episodes = settings.get_setting_bool("widgets.prefer_episodes", default=True)
        default_color = settings.get_setting_string("ui.color", default="white") or "white"
        merge_order = _resolve_merge_order(widget_def)
        merged_limit = _resolve_merged_limit(widget_def)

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
        )

        if selected:
            for entry, file_item in selected:
                properties = {
                    "autoLabel": entry["label"],
                    "autoID": widget_id,
                    "autoAction": "merged",
                    "autoCache": entry["path_hash"],
                    "autoGroup": group_id,
                }
                _render_file_item(file_item, entry["path"], properties)

            if show_next == 2:
                for entry, next_item in next_page_entries:
                    properties = {
                        "autoLabel": entry["label"],
                        "autoID": widget_id,
                        "autoAction": "merged",
                        "autoCache": entry["path_hash"],
                        "autoGroup": group_id,
                        "specialsort": "bottom",
                    }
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
                "autoLabel": entry["label"],
                "autoID": widget_id,
                "autoAction": "merged",
                "autoCache": entry["path_hash"],
                "autoGroup": group_id,
            }
            _render_file_item(hold_item, entry["path"], properties)

        # Preserve majority (or first valid) content type across merged lists
        content_type = Counter(content_votes).most_common(1)[0][0] if content_votes else None
        return True, group_name, content_type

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


def _create_path_context_items(group_id, path_id, idx, length, target):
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
            utils.get_string(30014) if idx > 0 else utils.get_string(30086),
            f"RunPlugin({plugin_base}?mode=manage&action=shift_path&target=up&group={group_id}&path_id={path_id})",
        ),
        (
            utils.get_string(30015) if idx < length - 1 else utils.get_string(30085),
            f"RunPlugin({plugin_base}?mode=manage&action=shift_path&target=down&group={group_id}&path_id={path_id})",
        ),
    ]


def _create_action_items(group_def, _id):
    refresh_prop = f"$INFO[Window(10000).Property(kanso.autowidget-{_id}-refresh)]"
    props = {"specialsort": "bottom"}

    group_id = group_def["id"]
    group_name = str(group_def.get("label") or "")
    group_type = group_def.get("type")

    if group_type == "widget":
        directory.add_separator(title=30009, char="/", sort="bottom")
        directory.add_menu_item(
            title=utils.get_string(30053).format(group_name),
            params={
                "mode": "path",
                "action": "static",
                "group": group_id,
                "id": str(_id),
                "refresh": refresh_prop,
            },
            art=utils.get_art("folder"),
            isFolder=True,
            props=props,
        )
        directory.add_menu_item(
            title=utils.get_string(30016).format(group_name),
            params={
                "mode": "path",
                "action": "cycling",
                "group": group_id,
                "id": str(_id),
                "refresh": refresh_prop,
            },
            art=utils.get_art("shuffle"),
            isFolder=True,
            props=props,
        )
        directory.add_menu_item(
            title=utils.get_string(30065).format(group_name),
            params={
                "mode": "path",
                "action": "merged",
                "group": group_id,
                "id": str(_id),
                "refresh": refresh_prop,
            },
            art=utils.get_art("merge"),
            isFolder=True,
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
