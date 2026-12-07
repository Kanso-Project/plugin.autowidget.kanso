# -*- coding: utf-8 -*-
"""Pure-Python ZIP backup, Zip-Slip-safe restore, and legacy AutoWidget migration for Kanso AutoWidget."""

import contextlib
import io
import os
import posixpath
import zipfile

import xbmcgui
import xbmcvfs

from resources.lib.common import settings
from resources.lib.common import utils

_BACKUP_EXTS = (".group", ".widget", ".history", ".cache", ".log", ".xml")
_MIGRATE_EXTS = (".group", ".widget")


def _get_backup_location():
    loc = settings.get_setting_string("backup.location")
    if loc:
        return loc
    return os.path.join(utils.get_addon_data(), "backups")


def _get_choices():
    return [
        (".group", utils.get_string(30153), utils.get_string(30154)),
        (".widget", utils.get_string(30155), utils.get_string(30156)),
        (
            (".cache", ".history", ".queue", ".time"),
            utils.get_string(30157),
            utils.get_string(30158),
        ),
        (".xml", utils.get_string(30159), utils.get_string(30160)),
    ]


def _safe_zip_member_name(member_name):
    """Sanitize a ZIP member name, rejecting absolute paths and '..' traversal (Zip-Slip guard)."""
    raw = str(member_name or "").replace("\\", "/").strip()
    if not raw or raw.endswith("/"):
        return None
    if raw.startswith("/") or (len(raw) >= 2 and raw[1] == ":"):
        return None
    norm = posixpath.normpath(raw)
    if norm in (".", "..") or norm.startswith("../") or "/../" in norm:
        return None
    base = posixpath.basename(norm)
    if not base or base in (".", ".."):
        return None
    return base


def _rewrite_legacy_refs(raw_bytes, filename):
    """Rewrite legacy plugin://plugin.program.autowidget/ references inside restored/migrated JSON files."""
    if not filename.endswith((".group", ".widget")):
        return raw_bytes
    try:
        text = raw_bytes.decode("utf-8")
        legacy_prefix = f"plugin://{utils.LEGACY_ADDON_ID}"
        current_prefix = f"plugin://{utils.get_addon_id()}"
        if legacy_prefix in text and legacy_prefix != current_prefix:
            text = text.replace(legacy_prefix, current_prefix)
            return text.encode("utf-8")
    except Exception:
        pass
    return raw_bytes


def location():
    dialog = xbmcgui.Dialog()
    try:
        folder = dialog.browse(
            0, utils.get_string(30067), "files", defaultt=_get_backup_location()
        )
    finally:
        del dialog

    if folder:
        settings.set_setting_string("backup.location", folder)


def backup():
    addon_data = utils.get_addon_data()
    backup_loc = _get_backup_location()
    dialog = xbmcgui.Dialog()
    try:
        choice = dialog.yesno(utils.ADDON_NAME, utils.get_string(30070))
        if not choice:
            return

        filename = dialog.input(utils.get_string(30071))
        if not filename:
            dialog.notification(utils.ADDON_NAME, utils.get_string(30072))
            return

        if not xbmcvfs.exists(backup_loc):
            try:
                xbmcvfs.mkdirs(backup_loc)
            except Exception as e:
                utils.log(str(e), "error")
                dialog.notification(utils.ADDON_NAME, utils.get_string(30073))
                return

        try:
            all_files = xbmcvfs.listdir(addon_data)[1]
        except Exception:
            all_files = []

        files = [x for x in all_files if x.endswith(_BACKUP_EXTS)]
        if not files:
            dialog.notification(utils.ADDON_NAME, utils.get_string(30045))
            return

        safe_name = utils.get_valid_filename(filename.replace(".zip", ""))
        path = os.path.join(backup_loc, f"{safe_name}.zip")

        backup_dialog = xbmcgui.DialogProgress()
        content = io.BytesIO()
        try:
            backup_dialog.create(utils.get_string(30068), utils.get_string(30165))
            with zipfile.ZipFile(content, "w", zipfile.ZIP_DEFLATED) as z:
                total = len(files)
                for idx, file_name in enumerate(files):
                    backup_dialog.update(int(idx / total * 100))
                    with contextlib.closing(xbmcvfs.File(os.path.join(addon_data, file_name))) as f:
                        raw = f.readBytes() if hasattr(f, "readBytes") else f.read().encode("utf-8")
                        z.writestr(file_name, bytes(raw))
        finally:
            backup_dialog.close()
            del backup_dialog

        with contextlib.closing(xbmcvfs.File(path, "w")) as f:
            f.write(bytearray(content.getvalue()))

        dialog.notification(utils.ADDON_NAME, utils.get_string(30166))
    finally:
        del dialog


def restore_from_zip_bytes(zip_bytes, selected_exts, overwrite=False, rewrite_legacy=True):
    """Pure-Python Zip-Slip-safe restore writing directly via xbmcvfs.File (testable & zero-sleep)."""
    addon_data = utils.get_addon_data()
    utils.ensure_addon_data()

    if overwrite:
        try:
            existing = [x for x in xbmcvfs.listdir(addon_data)[1] if not x.endswith(".log")]
        except Exception:
            existing = []
        for fn in existing:
            utils.remove_file(os.path.join(addon_data, fn))

    restored = 0
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as z:
        for info in z.infolist():
            safe_name = _safe_zip_member_name(info.filename)
            if not safe_name:
                utils.log(f"Skipping unsafe ZIP entry: {info.filename}", "warning")
                continue
            if not any(safe_name.endswith(ext) for ext in selected_exts):
                continue
            raw_data = z.read(info.filename)
            if rewrite_legacy:
                raw_data = _rewrite_legacy_refs(raw_data, safe_name)
            dest = os.path.join(addon_data, safe_name)
            with contextlib.closing(xbmcvfs.File(dest, "w")) as out_f:
                out_f.write(bytearray(raw_data))
            restored += 1
    return restored


def restore():
    backup_loc = _get_backup_location()
    dialog = xbmcgui.Dialog()
    try:
        backup_path = dialog.browse(
            1,
            utils.get_string(30074),
            "",
            mask=".zip",
            defaultt=utils.translatePath(backup_loc),
        )
        if not backup_path or not backup_path.endswith(".zip"):
            dialog.notification(utils.ADDON_NAME, utils.get_string(30077))
            return

        with contextlib.closing(xbmcvfs.File(backup_path)) as bf:
            zip_bytes = bytes(bf.readBytes())

        all_choices = _get_choices()
        choice_items = []
        choice_exts = []
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as z:
            valid_names = [n for n in (_safe_zip_member_name(i.filename) for i in z.infolist()) if n]
            for ext_spec, title, desc in all_choices:
                if any(name.endswith(ext_spec) for name in valid_names):
                    choice_items.append(xbmcgui.ListItem(title, label2=desc))
                    choice_exts.append(ext_spec)

        if not choice_items:
            dialog.notification(utils.ADDON_NAME, utils.get_string(30077))
            return

        selected_idxs = dialog.multiselect(
            utils.get_string(30075),
            choice_items,
            preselect=list(range(len(choice_items))),
            useDetails=True,
        )
        if not selected_idxs:
            dialog.notification(utils.ADDON_NAME, utils.get_string(30077))
            return

        overwrite = bool(dialog.yesno(utils.ADDON_NAME, utils.get_string(30076)))
        chosen_exts = [choice_exts[i] for i in selected_idxs if 0 <= i < len(choice_exts)]

        restore_progress = xbmcgui.DialogProgress()
        try:
            restore_progress.create(utils.get_string(30069), utils.get_string(30162))
            restore_from_zip_bytes(zip_bytes, chosen_exts, overwrite=overwrite, rewrite_legacy=True)
            restore_progress.update(100)
        finally:
            restore_progress.close()
            del restore_progress

        dialog.notification(utils.ADDON_NAME, utils.get_string(30164))
    finally:
        del dialog


def import_from_legacy(legacy_dir=None, confirm=True):
    """Import .group and .widget definitions from legacy plugin.program.autowidget userdata."""
    src_dir = legacy_dir or f"special://profile/addon_data/{utils.LEGACY_ADDON_ID}/"
    dst_dir = utils.get_addon_data()
    utils.ensure_addon_data()

    if not xbmcvfs.exists(src_dir):
        if confirm:
            dialog = xbmcgui.Dialog()
            try:
                dialog.notification(utils.ADDON_NAME, utils.get_string(30169))
            finally:
                del dialog
        return 0

    try:
        src_files = [x for x in xbmcvfs.listdir(src_dir)[1] if x.endswith(_MIGRATE_EXTS)]
    except Exception:
        src_files = []

    if not src_files:
        if confirm:
            dialog = xbmcgui.Dialog()
            try:
                dialog.notification(utils.ADDON_NAME, utils.get_string(30169))
            finally:
                del dialog
        return 0

    if confirm:
        dialog = xbmcgui.Dialog()
        try:
            ok = dialog.yesno(
                utils.ADDON_NAME,
                utils.get_string(30168).format(len(src_files)),
            )
        finally:
            del dialog
        if not ok:
            return 0

    imported = 0
    for fn in src_files:
        src_path = os.path.join(src_dir, fn)
        dst_path = os.path.join(dst_dir, fn)
        with contextlib.closing(xbmcvfs.File(src_path)) as sf:
            raw = sf.readBytes() if hasattr(sf, "readBytes") else sf.read().encode("utf-8")
        rewritten = _rewrite_legacy_refs(bytes(raw), fn)
        with contextlib.closing(xbmcvfs.File(dst_path, "w")) as df:
            df.write(bytearray(rewritten))
        imported += 1

    if confirm:
        dialog = xbmcgui.Dialog()
        try:
            dialog.notification(utils.ADDON_NAME, utils.get_string(30170).format(imported))
        finally:
            del dialog
    utils.update_container(True)
    return imported
