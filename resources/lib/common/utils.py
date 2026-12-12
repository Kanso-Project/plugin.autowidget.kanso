# -*- coding: utf-8 -*-
"""Core utilities, atomic VFS JSON I/O, artwork tinting, and JSON-RPC helpers for Kanso AutoWidget."""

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

from resources.lib.common import settings

_PIL_IMAGE = None
_PIL_CHECKED = False


def _get_pil_image():
    """Lazy-import PIL.Image only when non-white icon tinting is requested."""
    global _PIL_IMAGE, _PIL_CHECKED
    if not _PIL_CHECKED:
        with _JSON_LOCK:
            if not _PIL_CHECKED:
                try:
                    from PIL import Image as _Image

                    _PIL_IMAGE = _Image
                except ImportError:
                    _PIL_IMAGE = None
                _PIL_CHECKED = True
    return _PIL_IMAGE

_JSON_LOCK = threading.RLock()
_INFO_KEYS_CACHE = None
_HOME_PATH_CACHE = None
_DEBUG_LOGGING_CACHE = None
_BBCODE_RE = re.compile(r"\[/?[A-Za-z]+(?: [^\]]+)?\]")


def refresh_debug_logging():
    global _DEBUG_LOGGING_CACHE
    _DEBUG_LOGGING_CACHE = settings.get_setting_bool("logging.debug", default=False)
    return _DEBUG_LOGGING_CACHE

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
    global _HOME_PATH_CACHE
    if _HOME_PATH_CACHE is None:
        _HOME_PATH_CACHE = translatePath("special://home/")
    return _HOME_PATH_CACHE


def get_plugin_url(query=""):
    base = f"plugin://{get_addon_id()}/"
    if not query:
        return base
    q = str(query).lstrip("?")
    return f"{base}?{q}"


# Backward-compatible module attributes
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
    "tvguide": ["pvr://guide/tv"],
    "radioguide": ["pvr://guide/radio"],
    "tvchannels": ["pvr://channels/tv"],
    "radiochannels": ["pvr://channels/radio"],
    "tvrecordings": ["pvr://recordings/tv"],
    "radiorecordings": ["pvr://recordings/radio"],
    "tvtimers": ["pvr://timers/tv"],
    "radiotimers": ["pvr://timers/radio"],
    "tvsearch": ["pvr://search/tv"],
    "radiosearch": ["pvr://search/radio"],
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


def strip_formatting(text):
    """Strip Kodi BBCode tags ([B], [COLOR ...], etc.) and normalize whitespace."""
    return _BBCODE_RE.sub("", str(text or "")).strip()


def make_holding_path(label, art, path=None, hash=None):
    return {
        "result": {
            "files": [
                {
                    "type": "unknown",
                    "label": str(label or ""),
                    "title": str(label or ""),
                    "art": get_art(art),
                    "filetype": "file",
                    "file": (
                        f"{get_plugin_url()}?mode=clear_cache&target={hash}"
                        if hash is not None
                        else (path or "")
                    ),
                    "_holding": True,
                }
            ]
        }
    }


def ft(seconds):
    try:
        secs = int(seconds)
        if secs < 0:
            return f"-{datetime.timedelta(seconds=abs(secs))}"
        return str(datetime.timedelta(seconds=secs))
    except Exception:
        return "0:00:00"


def format_refresh_time(ts):
    """Format a Unix timestamp as a clean local clock string for widget/group titles."""
    try:
        ts_val = float(ts or 0)
    except (ValueError, TypeError):
        return ""
    if ts_val <= 0:
        return ""
    dt = datetime.datetime.fromtimestamp(ts_val)
    now = datetime.datetime.now()
    use_24h = False
    try:
        region_fmt = str(xbmc.getRegion("time") or "")
        if "%H" in region_fmt:
            use_24h = True
    except Exception:
        pass
    if use_24h:
        time_str = dt.strftime("%H:%M")
    else:
        hour = dt.hour % 12 or 12
        ampm = "AM" if dt.hour < 12 else "PM"
        time_str = f"{hour}:{dt.minute:02d} {ampm}"
    if dt.date() == now.date():
        return time_str
    return f"{dt.strftime('%b')} {dt.day}, {time_str}"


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

    global _DEBUG_LOGGING_CACHE
    if _DEBUG_LOGGING_CACHE is None:
        _DEBUG_LOGGING_CACHE = settings.get_setting_bool("logging.debug", default=False)
    if _DEBUG_LOGGING_CACHE:
        try:
            addon_data = get_addon_data()
            logpath = os.path.join(addon_data, "aw_debug.log")
            debug_size = get_file_size(logpath)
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

    art_root = get_art_path()
    safe_color = re.sub(r"[^a-zA-Z0-9#_-]+", "", str(color)) or "white"
    needs_tint = safe_color.lower() not in ("white", "#ffffff")
    themed_path = ""
    pil_image = None
    if needs_tint:
        pil_image = _get_pil_image()
        if pil_image is not None:
            themed_path = os.path.join(get_addon_data(), safe_color)
            if not xbmcvfs.exists(themed_path):
                xbmcvfs.mkdirs(themed_path)

    for i in art_types:
        _i = "icon" if i == "thumb" else i
        path = os.path.join(art_root, _i, f"{filename}.png")
        new_path = ""

        if xbmcvfs.exists(path):
            if needs_tint and pil_image is not None and themed_path:
                new_path = os.path.join(themed_path, f"{filename}-{_i}.png")
                if not xbmcvfs.exists(new_path):
                    try:
                        new_bytes = io.BytesIO()
                        with pil_image.open(path) as raw_icon:
                            icon = raw_icon.convert("RGBA")
                            overlay = pil_image.new("RGBA", icon.size, safe_color)
                            pil_image.composite(overlay, icon, icon).save(new_bytes, format="PNG")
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
            value = raw_val.lower() if raw_val else ""
        else:
            color_list = [f"[COLOR {i}]{i}[/COLOR]" for i in colors]
            preselect = colors.index(color) if color in colors else 0
            sel = dialog.select(
                get_string(30110),
                color_list,
                preselect=preselect,
            )
            if sel > -1:
                value = colors[sel]

        if value == -1:
            return None

        if isinstance(value, str) and (
            value in colors or re.match(r"^#(?:[0-9a-fA-F]{3}){1,2}$", value)
        ):
            if setting:
                settings.set_setting_string("ui.color", value)
            return value

        dialog.notification(ADDON_NAME, get_string(30111))
    finally:
        del dialog
    return None


def get_active_window():
    xml_file = get_infolabel("Window.Property(xmlfile)").lower()
    if get_condition("Window.IsMedia"):
        return "media"
    if "dialog" in xml_file:
        return "dialog"
    if get_condition("Window.IsVisible(home)"):
        return "home"
    return "other"


def bump_widget_refresh(widget_ids):
    """Trigger targeted skin reloads for specific widget IDs without invoking VideoInfoScanner."""
    if not widget_ids:
        return 0
    ts = str(time.time())
    count = 0
    for wid in widget_ids:
        if wid:
            set_property(f"kanso.autowidget-{wid}-refresh", ts)
            count += 1
    return count


def _list_all_widget_ids():
    addon_data = get_addon_data()
    try:
        files = xbmcvfs.listdir(addon_data)[1]
    except Exception:
        return []
    return [os.path.splitext(fn)[0] for fn in files if fn.endswith(".widget")]


def update_container(reload=False, widget_ids=None):
    addon_id = get_addon_id()
    addon_data = get_addon_data()
    refresh_time = os.path.join(addon_data, "refresh.time")

    active_window = get_active_window()
    in_media = active_window == "media"
    in_plugin = in_media and get_infolabel("Container.PluginName") == addon_id
    is_scanning = get_condition("Library.IsScanningVideo") or get_condition("Library.IsScanningMusic")
    if is_scanning:
        return

    if reload:
        if in_media:
            write_file(refresh_time, str(time.time()))
        else:
            targets = list(widget_ids) if widget_ids else _list_all_widget_ids()
            if targets:
                log(f"Bumping targeted refresh property for {len(targets)} widget(s)", "debug")
                bump_widget_refresh(targets)
            if settings.get_setting_bool("service.legacy_library_reload", default=False):
                empty_dir = os.path.join(addon_data, "empty")
                if not xbmcvfs.exists(empty_dir):
                    xbmcvfs.mkdirs(empty_dir)
                empty_uri = empty_dir.rstrip("/\\") + "/"
                log("Triggering legacy library reload on empty dir", "debug")
                xbmc.executebuiltin(f"UpdateLibrary(video, {empty_uri}, false)")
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
    """Ensure clean Python 3 str keys/values recursively (legacy compatibility helper)."""
    if isinstance(data, dict):
        return {convert(k): convert(v) for k, v in data.items()}
    if isinstance(data, list):
        return [convert(el) for el in data]
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace")
    return data


def get_file_size(file_path):
    """Fast file size lookup without reading/re-serializing file contents."""
    if not file_path:
        return 0
    translated = translatePath(file_path)
    try:
        if os.path.exists(translated):
            return os.path.getsize(translated)
    except OSError:
        pass
    try:
        if xbmcvfs.exists(file_path):
            return int(xbmcvfs.Stat(file_path).st_size() or 0)
    except Exception:
        pass
    return 0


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


def _is_local_path(translated_path):
    return bool(translated_path) and "://" not in translated_path


def _atomic_write_bytes(file, payload):
    translated = translatePath(file)
    if _is_local_path(translated):
        parent = os.path.dirname(translated)
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp_path = f"{translated}.tmp.{os.getpid()}.{threading.get_ident()}"
        try:
            with open(tmp_path, "wb") as f:
                f.write(payload)
            os.replace(tmp_path, translated)
            return True
        except OSError as e:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass
            log(f"Atomic write fallback for {file}: {e}", level="debug")

    with contextlib.closing(xbmcvfs.File(file, "w")) as f:
        try:
            f.write(bytearray(payload))
            return True
        except Exception as e:
            log(f"Could not write to {file}: {e}", level="error")
            return False


def write_file(file, content, mode="w"):
    if not file:
        return False
    with _JSON_LOCK:
        if mode == "w":
            payload = (
                bytes(content)
                if isinstance(content, (bytes, bytearray))
                else str(content).encode("utf-8")
            )
            return _atomic_write_bytes(file, payload)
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
    if _is_local_path(path):
        # Local writes use atomic temp-file + os.replace(), so readers can safely
        # open and parse concurrently without holding _JSON_LOCK.
        content = ""
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            return json.loads(content)
        except FileNotFoundError:
            log(f"{file} does not exist.", level="debug")
            return fallback
        except (ValueError, TypeError, UnicodeDecodeError, OSError) as e:
            log(f"Could not read JSON from {file}: {e}", level="error")
            if log_file and content:
                log(content[:512], level="info")
            with _JSON_LOCK:
                try:
                    os.remove(path)
                except OSError:
                    pass
            return fallback

    with _JSON_LOCK:
        if not xbmcvfs.exists(file):
            log(f"{file} does not exist.", level="debug")
            return fallback
        content = ""
        with contextlib.closing(xbmcvfs.File(file, "r")) as f:
            try:
                raw = f.read()
                content = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
                return json.loads(content)
            except (ValueError, TypeError, UnicodeDecodeError, OSError) as e:
                log(f"Could not read JSON from {file}: {e}", level="error")
                if log_file and content:
                    log(content[:512], level="info")
                try:
                    if xbmcvfs.exists(file):
                        xbmcvfs.delete(file)
                except OSError:
                    pass
                return fallback


def write_json(file, content, compact=False):
    if not file:
        return False
    if compact:
        serialized = json.dumps(content, separators=(",", ":"), ensure_ascii=False)
    else:
        serialized = json.dumps(content, indent=2, ensure_ascii=False)
    payload = serialized.encode("utf-8")
    with _JSON_LOCK:
        return _atomic_write_bytes(file, payload)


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
    global _INFO_KEYS_CACHE, _HOME_PATH_CACHE
    _INFO_KEYS_CACHE = None
    _HOME_PATH_CACHE = None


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
