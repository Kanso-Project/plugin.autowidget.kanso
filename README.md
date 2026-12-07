# Kanso AutoWidget (`plugin.autowidget.kanso`)

**Kanso AutoWidget** dynamically cycles, merges, and caches Kodi home-screen widgets and shortcut groups. It is the **Kanso Project** adoption and Kodi 21 (Omega) / Kodi 22 (Piers) modernization of [`drinfernoo/plugin.program.autowidget`](https://github.com/drinfernoo/plugin.program.autowidget) (`v3.7.0`).

## Highlights

- **Full Kodi 21 (Omega) & Kodi 22 (Piers) Compatibility**: 100% migrated to `ListItem.getVideoInfoTag()` (`InfoTagVideo`) and `ListItem.getMusicInfoTag()` (`InfoTagMusic`), `xbmc.Actor`, `xbmc.VideoStreamDetail`, `xbmc.AudioStreamDetail`, `xbmc.SubtitleStreamDetail`, `setResumePoint()`, and `setDateTime()`. Zero calls to deprecated/removed `setInfo()`, `setCast()`, `setUniqueIDs()`, or `addStreamInfo()`.
- **Pure Python 3**: Zero `script.module.six` dependency; clean under Python 3.12–3.14 with `-W default`.
- **Modern Settings Schema**: Uses Kodi `<settings version="1">` XML with contextual help tooltips and `resource.images.studios.kanso.white` default for Studio Icons.
- **Abort-Safe Background Service**: Daemonized refresh workers and player monitor using `xbmc.Monitor.waitForAbort()` for instant, leak-free Kodi shutdowns and resilient `System.FreeMemory` parsing.
- **Safe Backup/Restore & Legacy Migration**: Pure-Python `zipfile` backup/restore with Zip-Slip path sanitization and a one-click **Tools → Import from Legacy AutoWidget** tool that copies `.group`/`.widget` files from `plugin.program.autowidget` and rewrites `plugin://` URLs automatically.
- **Standalone Ecosystem Design**: Zero dependency on `plugin.video.kanso` — works with any Kodi add-on or library path.

## Installation

Install from the **Kanso Project Repository** (`repository.kanso`) via `https://kanso-project.github.io/` on Kodi 21 (Omega) or Kodi 22 (Piers).

## Migrating from Legacy `plugin.program.autowidget`

1. Open **Kanso AutoWidget → Tools → Import from Legacy AutoWidget** (or restore any legacy AutoWidget `.zip` backup via Settings → Tools → Restore from Backup).
2. Existing `.group` and `.widget` definitions are copied into `plugin.autowidget.kanso` userdata with internal `plugin://plugin.program.autowidget/` links automatically rewritten to `plugin://plugin.autowidget.kanso/`.
3. Repoint skin widget paths from `plugin://plugin.program.autowidget/` to `plugin://plugin.autowidget.kanso/` (or recreate widgets from **My Groups**).

## Credits & License

- **Upstream Author**: [drinfernoo](https://github.com/drinfernoo) — original creator of `plugin.program.autowidget` (and contributors including `@djay`, `@roliverosc`, `@Sandmann79`, and Kodi translators).
- **License**: GNU Lesser General Public License v3.0 or later (`LGPL-3.0-or-later`). See [LICENSE](LICENSE).
