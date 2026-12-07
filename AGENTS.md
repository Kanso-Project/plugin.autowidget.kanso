# Kanso AutoWidget (`plugin.autowidget.kanso`) — Agent Guide

Standalone Kodi 21 (Omega) & Kodi 22 (Piers) dynamic widget rotator, merger, and shortcut manager for the **Kanso Project** (adopted and modernized from `drinfernoo/plugin.program.autowidget` v3.7.0, `LGPL-3.0-or-later`).

## Architecture & Invariants

- **Acyclic Standalone Add-on**: Must NEVER depend on `plugin.video.kanso` or `service.scraper.kanso`. Only depends on `xbmc.python` and `script.module.pil`.
- **Entrypoints**:
  - `main.py` — plugin router (`resources.lib.common.router.dispatch`)
  - `service.py` — background daemon (`resources.lib.refresh.RefreshService`)
  - `context_add.py`, `context_refresh.py`, `context_refresh_single.py`, `clear_cache_single.py` — Kodi context menu hooks
- **Kodi 21/22 InfoTag Contract**: All item metadata in `resources/lib/common/directory.py` MUST go through `getVideoInfoTag()` / `getMusicInfoTag()`, `xbmc.Actor`, `xbmc.VideoStreamDetail`, `xbmc.AudioStreamDetail`, `xbmc.SubtitleStreamDetail`, `setResumePoint()`, and `setDateTime()`. Never reintroduce `ListItem.setInfo()`, `setCast()`, `setUniqueIDs()`, `addStreamInfo()`, or `script.module.six`.
- **Window Property Namespace**: Uses `kanso.context.autowidget` and `kanso.autowidget-{id}-refresh` (never collides with legacy `plugin.program.autowidget`).
- **Concurrency & Shutdown Safety**: All background threads MUST be `daemon=True`, sleep only via `monitor.waitForAbort(<=0.5)` / `tick()`, and serialize JSON reads/writes through `utils._JSON_LOCK`.
- **Zip-Slip & Legacy Migration**: `resources/lib/backup.py` uses pure-Python `zipfile` with `_safe_zip_member_name()` path traversal checks and rewrites `plugin://plugin.program.autowidget` -> `plugin://plugin.autowidget.kanso` on both restore and `import_from_legacy()`.

## Local Verification

```bash
pytest -W default -v tests/
ruff check --select E9,F63,F7,F82,F811,F405,F541 .
python3 -m compileall -q .
kodi-addon-checker --branch=omega .
```

## Multi-Channel Release Flow

- `main`: un-suffixed development version (`1.0.0`).
- `omega`: Kodi 21 branch (`1.0.0.omega.N`, tag `v1.0.0.omega.N`).
- `piers`: Kodi 22 branch (`1.0.0.piers.N`, tag `v1.0.0.piers.N`).
- Always commit with `--no-gpg-sign` and tag with `--no-sign`. Never reuse a release tag.
