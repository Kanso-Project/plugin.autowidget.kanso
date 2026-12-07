# -*- coding: utf-8 -*-
"""Menu directory builders, widget rendering, and shortcut execution for Kanso AutoWidget."""

import re
import uuid

import xbmcgui

from resources.lib import manage
from resources.lib import refresh
from resources.lib.common import cache
from resources.lib.common import directory
from resources.lib.common import settings
from resources.lib.common import utils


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
            cm = _create_group_context_items(group_id, group_type, idx, len(groups))

            directory.add_menu_item(
                title=group_name,
                params={"mode": "group", "group": group_id},
                info=group.get("info", {}),
                art=group.get("art")
                or utils.get_art("folder-shortcut" if group_type == "shortcut" else "folder-sync"),
                cm=cm,
                isFolder=True,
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
        manage.clean(all=True), key=lambda x: x.get("updated", 0), reverse=True
    )
    plugin_base = _plugin_prefix()

    if widgets:
        for widget_def in widgets:
            widget_id = widget_def.get("id", "")
            action = widget_def.get("action", "")
            group = widget_def.get("group", "")
            path_id = widget_def.get("path", "")

            group_def = manage.get_group_by_id(group)
            path_def = manage.get_path_by_id(path_id, group) if isinstance(path_id, str) else None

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
                    cm.append(
                        (
                            utils.get_string(30046),
                            f"RunPlugin({plugin_base}?mode=refresh&id={widget_id})",
                        )
                    )
                elif action == "merged":
                    art = utils.get_art("merge")
                elif action == "static":
                    art = utils.get_art("folder")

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
    return True, utils.get_string(30008), None


def show_path(
    group_id,
    path_label,
    widget_id,
    widget_path,
    idx=0,
    titles=None,
    num=1,
    merged=False,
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
    files, path_hash = refresh.get_files_list(path, path_label, widget_id)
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
            props={"specialsort": "top", "autoLabel": path_label},
        )

    for pos, file_item in enumerate(files):
        properties = {
            "autoLabel": path_label,
            "autoID": widget_id,
            "autoAction": action,
            "autoCache": path_hash,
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
            cache.cache_expiry(file_item.get("file", ""), widget_id)
        else:
            filetype = file_item.get("type", "")
            title_rec = {
                "type": filetype,
                "label": file_item.get("label"),
                "imdbnumber": file_item.get("imdbnumber"),
                "showtitle": file_item.get("showtitle"),
            }
            dupe = refresh.is_duplicate(title_rec, titles)
            if (hide_watched and int(file_item.get("playcount") or 0) > 0) or dupe:
                continue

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
            titles.append(title_rec)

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

        resolved_path = manage.get_path_by_id(widget_path, group_id)
        if not isinstance(resolved_path, dict):
            return show_error(widget_id)

        _label = str(resolved_path.get("label") or "")
        utils.log(f"Showing widget {widget_id}", "debug")
        titles, cat, content_type = show_path(group_id, _label, widget_id, resolved_path)
        return bool(titles) or True, cat, content_type

    directory.add_menu_item(title=30044, art=utils.get_art("information-outline"), isFolder=True)
    return True, group_name, None


def merged_path(group_id, widget_id):
    _window = utils.get_active_window()
    group_def = manage.get_group_by_id(group_id)
    if not group_def:
        return show_error(widget_id)

    group_name = str(group_def.get("label") or "")
    paths = group_def.get("paths", [])
    if not paths:
        directory.add_menu_item(title=30018, art=utils.get_art("alert"), isFolder=False)
        return True, group_name, None

    widget_def = manage.get_widget_by_id(widget_id, group_id)
    if widget_def and _window != "dialog":
        paths = widget_def.get("path", [])
    elif not widget_def:
        idxs = manage.choose_paths(utils.get_string(30088), paths, 5)
        if idxs:
            widget_def = manage.initialize(group_def, "merged", widget_id, keep=idxs)
            paths = widget_def.get("path", [])

    if widget_def and paths:
        titles = []
        cat = group_name
        content_type = None
        for idx, p in enumerate(paths):
            if isinstance(p, dict):
                p = p.get("id", "")
                paths[idx] = p
                widget_def["path"] = paths
                manage.save_path_details(widget_def)
            path_def = manage.get_path_by_id(p, group_id)
            if not isinstance(path_def, dict):
                continue
            titles, cat, content_type = show_path(
                group_id,
                str(path_def.get("label") or ""),
                widget_id,
                path_def,
                idx=idx,
                titles=titles,
                num=len(paths),
                merged=True,
            )
        return True, cat, content_type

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


def _is_page_item(label, next=True):
    tag_pattern = r"(\[[^\]]*\])"
    page_count_pattern = r"(?:\W*(?:(?:\d+\D*\d*))\W*)?"
    base_pattern_prefix = r"^(?:(?:.+)?(?:"
    word_pattern = r"(?:\b{}\b)"
    base_pattern_suffix = r"){{1,2}}{}){{1}}(?:\W+)?$"

    cleaned_title = re.sub(tag_pattern, "", str(label or "").lower()).strip()
    next_page_str = utils.get_string(30132) or "Next Page"
    prev_page_str = utils.get_string(30134) or "Previous Page"
    next_page_words = [re.escape(i.lower()) for i in re.split(r"\s+", next_page_str) if i]
    prev_page_words = [re.escape(i.lower()) for i in re.split(r"\s+", prev_page_str) if i]

    next_page_pattern = (
        base_pattern_prefix
        + "|".join(word_pattern.format(i) for i in next_page_words)
        + base_pattern_suffix.format(page_count_pattern)
    )
    prev_page_pattern = (
        base_pattern_prefix
        + "|".join(word_pattern.format(i) for i in prev_page_words)
        + base_pattern_suffix.format(page_count_pattern)
    )

    return re.search(next_page_pattern if next else prev_page_pattern, cleaned_title) is not None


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
