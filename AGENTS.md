# `plugin.autowidget.kanso` Agent Rules (`AGENTS.md`)

> **Master Rules:** Follow [`../development.kanso/AGENTS.md`](../development.kanso/AGENTS.md) ([GitHub](https://github.com/Kanso-Project/development.kanso/blob/main/AGENTS.md)). Place optional machine-local notes in gitignored `AGENTS.local.md`.

## 1. Standalone Verification & Test Commands

```bash
ruff check --select E9,F63,F7,F82,F811,F405,F541 .
python3 -W default -m pytest -W default -v tests/
python3 -m compileall -q .
kodi-addon-checker --branch=omega --skip-dependency-checks .  # optional if installed
```

## 2. Purpose & Extension Points (`addon.xml`)

- **Add-on ID:** `plugin.autowidget.kanso` (*Kanso AutoWidget*, published to `omega/` and `piers/`).
- **Upstream Attribution & License:** Adopted and modernized for Kodi 21/22 from [`drinfernoo/plugin.program.autowidget`](https://github.com/drinfernoo/plugin.program.autowidget) (`v3.7.0`), licensed strictly under **LGPL-3.0-or-later** (preserve `LICENSE` and upstream notices).
- **Extensions:** `xbmc.python.pluginsource` (`main.py`), `xbmc.service` (`service.py`), and `kodi.context.item` (`context_add.py`, `context_refresh.py`, `context_refresh_single.py`, `clear_cache_single.py`).

## 3. Dependency (`C-27`) & IPC Contracts

- **`<requires>`:** Strictly `xbmc.python` (`3.0.1`) and `script.module.pil` (`5.1.0`).
- **Don't** add any dependency on `plugin.video.kanso`, `service.kanso`, or `service.scraper.kanso`.
- **Do** scope window properties under `kanso.context.autowidget` and `kanso.autowidget-{id}-refresh` (zero collision with legacy `plugin.program.autowidget`).

## 4. Key Entrypoints

- `main.py` — plugin router (`resources.lib.common.router.dispatch`, `reuselanguageinvoker` thread-safe sessions, batched `offscreen=True` `addDirectoryItems`).
- `service.py` — background refresh daemon (`resources.lib.refresh.RefreshService`, Home-load settle window, post-playback quiet grace window, addon-agnostic per-plugin-host serialization + 1.5s inter-item stagger, coalescing queue).
- `context_add.py`, `context_refresh.py`, `context_refresh_single.py`, `clear_cache_single.py` — Kodi context menu hooks.

## 5. Repository Invariants (Don't / Do)

- **Kodi 21/22 `InfoTag` Parity:** **Don't** reintroduce `ListItem.setInfo()`, `setCast()`, `setUniqueIDs()`, `addStreamInfo()`, or `script.module.six`. **Do** populate all metadata in `resources/lib/common/directory.py` via `getVideoInfoTag()` / `getMusicInfoTag()`, `xbmc.Actor`, `xbmc.VideoStreamDetail`, `xbmc.AudioStreamDetail`, `xbmc.SubtitleStreamDetail`, `setResumePoint()`, and `setDateTime()`.
- **Concurrency & Shutdown Safety:** **Don't** block shutdown with long sleeps or unguarded JSON writes. **Do** mark all background threads `daemon=True`, sleep only via `monitor.waitForAbort(<=0.5)` / `tick()`, and serialize JSON I/O with `utils._JSON_LOCK`.
- **Zip-Slip & Legacy Migration:** **Don't** extract backup archives without path-traversal checks. **Do** keep pure-Python `zipfile` with `_safe_zip_member_name()` in `resources/lib/backup.py` and rewrite `plugin://plugin.program.autowidget` -> `plugin://plugin.autowidget.kanso` on restore and `import_from_legacy()`.
- **Multi-Channel Release Flow:** `main` (`X.Y.Z`) -> `omega` (`X.Y.Z.omega.N`) & `piers` (`X.Y.Z.piers.N`). Never reuse published tags. Pass `--no-gpg-sign` / `--no-sign` in automated environments without GPG access.

See [README.md](README.md) for user features and skin integration.
