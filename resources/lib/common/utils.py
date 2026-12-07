# -*- coding: utf-8 -*-
"""Core utilities, VFS JSON I/O, artwork tinting, and JSON-RPC helpers for Kanso AutoWidget."""

import contextlib
import datetime
import io
import json
import os
import re
import string
import threading
import time
import unicodedata
from urllib.parse import unquote

import xbmc
import xbmcgui
import xbmcvfs

try:
    from PIL import Image
except ImportError:
    Image = None

from resources.lib.common import settings

_JSON_LOCK = threading.RLock()
_INFO_KEYS_CACHE = None

LEGACY_ADDON_ID = "plugin.program.autowidget"
ADDON_NAME = settings.ADDON_NAME


def translatePath(path):
    return xbmcvfs.translatePath(str(path or ""))


def get_addon_id():
    return settings.get_addon_info("id") or settings.ADDON_ID


def get_addon_data():
    return settings.get_addon_info("profile") or f"special://profile/addon_data/{get_addon_id()}/"


def get_addon_root():
    return translatePath(settings.get_addon_info("path"))


def get_art_path():
    return os.path.join(get_addon_root(), "resources", "media")


def get_home_path():
    return translatePath("special://home/")


def get_plugin_url(query=""):
    base = f"plugin://{get_addon_id()}/"
    if not query:
        return base
    q = str(query).lstrip("?")
    return f"{base}?{q}"


# Backward-compatible module attributes (lazily refreshed via getters where mutable)
_addon_id = get_addon_id()
_addon_data = get_addon_data()
_addon_root = get_addon_root()
_art_path = get_art_path()
_home = get_home_path()

windows = {
    "programs": ["program", "script", "autowidget"],
    "addonbrowser": ["addon", "addons"],
    "music": ["audio", "music"],
    "pictures": ["image", "picture"],
    "videos": ["video", "videos"],
}

art_types = [
    "banner",
    "clearart",
    "clearlogo",
    "fanart",
    "icon",
    "landscape",
    "poster",
    "thumb",
]

# Standard CSS colors (from rapidtables.com/web/css/css-color.html)
colors = [
    "lightsalmon", "salmon", "darksalmon", "lightcoral", "indianred", "crimson", "firebrick", "red", "darkred",
    "coral", "tomato", "orangered", "gold", "orange", "darkorange",
    "lightyellow", "lemonchiffon", "lightgoldenrodyellow", "papayawhip", "moccasin", "peachpuff", "palegoldenrod", "khaki", "darkkhaki", "yellow",
    "lawngreen", "chartreuse", "limegreen", "lime", "forestgreen", "green", "darkgreen", "greenyellow", "yellowgreen", "springgreen",
    "mediumspringgreen", "lightgreen", "palegreen", "darkseagreen", "mediumseagreen", "seagreen", "olive", "darkolivegreen", "olivedrab",
    "lightcyan", "cyan", "aqua", "aquamarine", "mediumaquamarine", "paleturquoise", "turquoise", "mediumturquoise", "darkturquoise",
    "lightseagreen", "cadetblue", "darkcyan", "teal",
    "powderblue", "lightblue", "lightskyblue", "skyblue", "deepskyblue", "lightsteelblue", "dodgerblue", "cornflowerblue", "steelblue",
    "royalblue", "blue", "mediumblue", "darkblue", "navy", "midnightblue", "mediumslateblue", "slateblue", "darkslateblue",
    "lavender", "thistle", "plum", "violet", "orchid", "fuchsia", "magenta", "mediumorchid", "mediumpurple", "blueviolet",
    "darkviolet", "darkorchid", "darkmagenta", "purple", "indigo",
    "pink", "lightpink", "hotpink", "deeppink", "palevioletred", "mediumvioletred",
    "white", "snow", "honeydew", "mintcream", "azure", "aliceblue", "ghostwhite", "whitesmoke", "seashell", "beige",
    "oldlace", "floralwhite", "ivory", "antiquewhite", "linen", "lavenderblush", "mistyrose",
    "gainsboro", "lightgray", "silver", "darkgray", "gray", "dimgray", "lightslategray", "slategray", "darkslategray", "black",
    "cornsilk", "blanchedalmond", "bisque", "navajowhite", "wheat", "burlywood", "tan", "rosybrown", "sandybrown",
    "goldenrod", "peru", "chocolate", "saddlebrown", "sienna", "brown", "maroon",
]

_FALLBACK_INFO_KEYS = [
    "title", "artist", "albumartist", "genre", "year", "rating", "album", "track",
    "duration", "comment", "lyrics", "musicbrainztrackid", "musicbrainzartistid",
    "musicbrainzalbumid", "musicbrainzalbumartistid", "playcount", "fanart", "director",
    "trailer", "tagline", "plot", "plotoutline", "originaltitle", "lastplayed", "writer",
    "studio", "mpaa", "cast", "country", "imdbnumber", "premiered", "productioncode",
    "runtime", "set", "showlink", "streamdetails", "top250", "votes", "firstaired",
    "season", "episode", "showtitle", "thumbnail", "file", "resume", "artistid", "albumid",
    "tvshowid", "setid", "watchedepisodes", "disc", "tag", "art", "genreid", "displayartist",
    "albumartistid", "description", "theme", "mood", "style", "albumlabel", "sorttitle",
    "episodeguide", "uniqueid", "dateadded", "size", "lastmodified", "mimetype",
    "specialsortseason", "specialsortepisode", "sortepisode", "sortseason", "userrating",
    "customproperties",
]


def make_holding_path(label, art, hash=None):
    plugin_base = get_plugin_url()
    file_url = (
        f"{plugin_base}?mode=clear_cache&target={hash}&refresh=&reload="
        if hash
        else f"{plugin_base}?mode=force&refresh=&reload="
    )
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {
            "files": [
                {
                    "title": str(label or ""),
                    "label": str(label or ""),
                    "file": file_url,
                    "art": get_art(art),
                    "filetype": "file",
                }
            ]
        },
    }


def ft(seconds):
    try:
        return str(datetime.timedelta(seconds=int(seconds)))
    except Exception:
        return "0:00:00"


def log(msg, level="debug"):
    lvl = str(level or "debug").lower()
    if lvl == "debug":
        _level = xbmc.LOGDEBUG
    elif lvl in ("notice", "info"):
        _level = getattr(xbmc, "LOGINFO", 1)
    elif lvl == "warning":
        _level = getattr(xbmc, "LOGWARNING", 2)
    elif lvl == "error":
        _level = getattr(xbmc, "LOGERROR", 3)
    else:
        _level = xbmc.LOGDEBUG

    addon_id = get_addon_id()
    raw_msg = str(msg)
    full_msg = f"{addon_id}: {raw_msg}"
    try:
        xbmc.log(full_msg, _level)
    except Exception:
        pass

    if settings.get_setting_bool("logging.debug", default=False):
        try:
            addon_data = get_addon_data()
            logpath = os.path.join(addon_data, "aw_debug.log")
            debug_size = xbmcvfs.Stat(logpath).st_size() if xbmcvfs.exists(logpath) else 0
            debug_msg = f"{time.ctime()}  {lvl.upper()}: {raw_msg}\n"
            write_file(logpath, debug_msg, mode="a" if debug_size < 1048576 else "w")
        except Exception:
            pass


def ensure_addon_data():
    addon_data = get_addon_data()
    if not xbmcvfs.exists(addon_data):
        xbmcvfs.mkdirs(addon_data)


def wipe(folder=None, over=False):
    target_folder = folder if folder is not None else get_addon_data()
    choice = False
    if not over:
        dialog = xbmcgui.Dialog()
        try:
            choice = bool(dialog.yesno(ADDON_NAME, get_string(30043)))
        finally:
            del dialog

    if choice or over:
        try:
            dirs, files = xbmcvfs.listdir(target_folder)
        except Exception:
            return

        for f in files:
            remove_file(os.path.join(target_folder, f))
        for d in dirs:
            path = os.path.join(target_folder, d)
            wipe(path, True)
            try:
                xbmcvfs.rmdir(path, True)
            except Exception:
                pass


def get_art(filename, color=None):
    art = {}
    if not color:
        color = settings.get_setting_string("ui.color", default="white") or "white"

    addon_data = get_addon_data()
    art_root = get_art_path()
    safe_color = re.sub(r"[^a-zA-Z0-9#_-]+", "", str(color)) or "white"
    themed_path = os.path.join(addon_data, safe_color)
    if not xbmcvfs.exists(themed_path):
        xbmcvfs.mkdirs(themed_path)

    for i in art_types:
        _i = "icon" if i == "thumb" else i
        path = os.path.join(art_root, _i, f"{filename}.png")
        new_path = ""

        if xbmcvfs.exists(path):
            if safe_color.lower() not in ("white", "#ffffff") and Image is not None:
                new_path = os.path.join(themed_path, f"{filename}-{_i}.png")
                if not xbmcvfs.exists(new_path):
                    try:
                        new_bytes = io.BytesIO()
                        with Image.open(path) as raw_icon:
                            icon = raw_icon.convert("RGBA")
                            overlay = Image.new("RGBA", icon.size, safe_color)
                            Image.composite(overlay, icon, icon).save(new_bytes, format="PNG")
                        write_file(new_path, new_bytes.getvalue())
                    except Exception as e:
                        log(f"Could not tint icon {path} with color {safe_color}: {e}", "warning")
                        new_path = ""
            art[i] = clean_artwork_url(new_path if (new_path and xbmcvfs.exists(new_path)) else path)

    return art


def set_color(setting=False):
    color = settings.get_setting_string("ui.color", default="white") or "white"
    dialog = xbmcgui.Dialog()
    value = -1
    try:
        choice = dialog.yesno(
            ADDON_NAME,
            get_string(30106),
            yeslabel=get_string(30107),
            nolabel=get_string(30108),
        )

        if choice:
            raw_val = dialog.input(get_string(30109))
            value = str(raw_val or "").strip().lower()
            if not value:
                return None
        else:
            sel = dialog.select(
                get_string(30110),
                [f"[COLOR {c}]{c}[/COLOR]" for c in colors],
                preselect=colors.index(color) if color in colors else -1,
            )
            if sel < 0:
                return None
            value = colors[sel]

        if value not in colors:
            hex_clean = value.lstrip("#")
            if not re.fullmatch(r"[0-9a-f]{6}", hex_clean):
                dialog.notification(ADDON_NAME, get_string(30111))
                return None
            value = f"#{hex_clean}"

        if setting:
            settings.set_setting_string("ui.color", value)
        return value
    finally:
        del dialog


def get_active_window():
    xml_raw = get_infolabel("Window.Property(xmlfile)").lower()
    xml_file = os.path.basename(xml_raw)[:-4] if xml_raw.endswith(".xml") else os.path.basename(xml_raw)

    if xbmc.getCondVisibility("Window.IsMedia()"):
        return "media"
    if "dialog" in xml_file:
        return "dialog"
    if xbmc.getCondVisibility("Window.IsActive(home)"):
        return "home"
    return ""


def update_container(reload=False):
    addon_data = get_addon_data()
    addon_id = get_addon_id()
    refresh_time = os.path.join(addon_data, "refresh.time")
    in_media = get_active_window() == "media"
    in_plugin = in_media and get_infolabel("Container.PluginName") == addon_id
    is_scanning = get_condition("Library.IsScanningVideo") or get_condition("Library.IsScanningMusic")
    if is_scanning:
        return

    if reload:
        if in_media:
            write_file(refresh_time, str(time.time()))
        else:
            log("Triggering library update to reload widgets", "debug")
            xbmc.executebuiltin(f"UpdateLibrary(video, {ADDON_NAME})")
            if xbmcvfs.exists(refresh_time):
                remove_file(refresh_time)
    if in_plugin:
        xbmc.executebuiltin("Container.Refresh()")


def get_valid_filename(filename):
    whitelist = f"-_.() {string.ascii_letters}{string.digits}"
    char_limit = 255

    raw = str(filename or "").replace(" ", "_")
    cleaned = unicodedata.normalize("NFKD", raw).encode("ASCII", "ignore").decode("ASCII")
    cleaned = "".join(c for c in cleaned if c in whitelist)
    if len(cleaned) > char_limit:
        log(f"Filename truncated to {char_limit} characters", "warning")
    return cleaned[:char_limit] or "item"


def get_unique_id(key):
    return f"{get_valid_filename(str(key or 'item'))}-{time.time()}".lower()


def convert(data):
    """Ensure clean Python 3 str keys/values recursively."""
    if isinstance(data, dict):
        return {convert(k): convert(v) for k, v in data.items()}
    if isinstance(data, list):
        return [convert(el) for el in data]
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace")
    return data


def remove_file(file):
    if file and xbmcvfs.exists(file):
        try:
            xbmcvfs.delete(file)
        except OSError as e:
            log(f"Could not remove {file}: {e}", level="error")


def read_file(file):
    content = None
    if file and xbmcvfs.exists(file):
        with contextlib.closing(xbmcvfs.File(file)) as f:
            try:
                raw = f.read()
                content = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
            except Exception as e:
                log(f"Could not read from {file}: {e}", level="error")
    else:
        log(f"{file} does not exist.", level="debug")
    return content


def write_file(file, content, mode="w"):
    if not file:
        return False
    with _JSON_LOCK:
        with contextlib.closing(xbmcvfs.File(file, mode)) as f:
            try:
                if isinstance(content, (bytes, bytearray)):
                    f.write(bytearray(content))
                else:
                    f.write(str(content))
                return True
            except Exception as e:
                log(f"Could not write to {file}: {e}", level="error")
    return False


def read_json(file, log_file=False, default=None):
    fallback = {} if default is None else default
    if not file:
        return fallback
    path = translatePath(file)
    with _JSON_LOCK:
        if not xbmcvfs.exists(file) and not os.path.exists(path):
            log(f"{file} does not exist.", level="debug")
            return fallback
        content = ""
        with contextlib.closing(xbmcvfs.File(file, "r")) as f:
            try:
                raw = f.read()
                content = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
                data = json.loads(content)
            except (ValueError, TypeError, UnicodeDecodeError, OSError) as e:
                log(f"Could not read JSON from {file}: {e}", level="error")
                if log_file and content:
                    log(content[:512], level="info")
                try:
                    if xbmcvfs.exists(file):
                        xbmcvfs.delete(file)
                    elif os.path.exists(path):
                        os.remove(path)
                except OSError:
                    pass
                return fallback
    return convert(data)


def write_json(file, content):
    if not file:
        return False
    payload = bytearray(json.dumps(content, indent=4).encode("utf-8"))
    with _JSON_LOCK:
        with contextlib.closing(xbmcvfs.File(file, "w")) as f:
            try:
                f.write(payload)
                return True
            except Exception as e:
                log(f"Could not write JSON to {file}: {e}", level="error")
                return False


def get_string(_id, kodi=False):
    if kodi:
        return str(xbmc.getLocalizedString(int(_id)) or "")
    return settings.get_localized_string(_id)


def set_property(prop, value, window=10000):
    win = xbmcgui.Window(int(window))
    try:
        win.setProperty(str(prop), str(value if value is not None else ""))
    finally:
        del win


def get_property(prop, window=10000):
    win = xbmcgui.Window(int(window))
    try:
        return str(win.getProperty(str(prop)) or "")
    finally:
        del win


def clear_property(prop, window=10000):
    win = xbmcgui.Window(int(window))
    try:
        win.clearProperty(str(prop))
    finally:
        del win


def get_infolabel(label):
    try:
        return str(xbmc.getInfoLabel(str(label)) or "")
    except Exception:
        return ""


def get_condition(cond):
    try:
        return bool(xbmc.getCondVisibility(str(cond)))
    except Exception:
        return False


def clean_artwork_url(url):
    val = str(url or "")
    if not val:
        return ""
    home = get_home_path()
    if val.startswith("image://") and "@" in val:
        if home:
            val = val.replace(home, "special://home/")
        return val.rstrip("/")
    val = unquote(val)
    if home:
        val = val.replace(home, "special://home/")
    return val.replace("image://", "").rstrip("/")


def get_info_keys():
    global _INFO_KEYS_CACHE
    if _INFO_KEYS_CACHE is not None:
        return list(_INFO_KEYS_CACHE)
    params = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "JSONRPC.Introspect",
        "params": {
            "getmetadata": True,
            "filter": {
                "getreferences": True,
                "id": "List.Fields.Files",
                "type": "type",
            },
        },
    }
    try:
        resp = call_jsonrpc(params)
        keys = resp.get("result", {}).get("types", {}).get("List.Fields.Files", {}).get("items", {}).get("enums")
        if isinstance(keys, list) and keys:
            _INFO_KEYS_CACHE = list(keys)
            return list(_INFO_KEYS_CACHE)
    except Exception as e:
        log(f"JSONRPC.Introspect failed, using fallback info keys: {e}", "debug")
    return list(_FALLBACK_INFO_KEYS)


def clear_info_keys_cache():
    global _INFO_KEYS_CACHE
    _INFO_KEYS_CACHE = None


def wait_for_abort(seconds):
    """Non-blocking abort-aware sleep (never blocks Kodi shutdown)."""
    secs = float(seconds or 0.0)
    if secs <= 0:
        return False
    monitor = xbmc.Monitor()
    try:
        return bool(monitor.waitForAbort(secs))
    finally:
        del monitor


def call_builtin(action, delay=0):
    if delay:
        if wait_for_abort(float(delay) / 1000.0):
            return
    xbmc.executebuiltin(str(action or ""))


def call_jsonrpc(request):
    try:
        call = json.dumps(request)
        response = xbmc.executeJSONRPC(call)
        if not response:
            return {}
        return json.loads(response)
    except Exception as e:
        log(f"JSON-RPC error: {e}", "debug")
        return {}


def parse_free_memory_mb(raw_label=None, default=512.0):
    """Parse Kodi System.FreeMemory ('420 MB', '1.5 GB', '512000 KB', '') into MB float."""
    raw = str(raw_label if raw_label is not None else get_infolabel("System.FreeMemory")).strip()
    if not raw:
        return float(default)
    m = re.search(r"([\d.,]+)\s*([KMGT]?B)?", raw, flags=re.I)
    if not m:
        return float(default)
    try:
        val = float(m.group(1).replace(",", ""))
    except ValueError:
        return float(default)
    unit = (m.group(2) or "MB").upper()
    if unit == "KB":
        return val / 1024.0
    if unit == "GB":
        return val * 1024.0
    if unit == "TB":
        return val * 1024.0 * 1024.0
    if unit == "B":
        return val / (1024.0 * 1024.0)
    return val


@contextlib.contextmanager
def timing(description):
    start = time.time()
    yield
    elapsed = time.time() - start
    log(f"{description}: {ft(elapsed)}")
