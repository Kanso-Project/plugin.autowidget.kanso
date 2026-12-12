# -*- coding: utf-8 -*-
"""Kodi 20/21/22 ListItem builder using InfoTagVideo & InfoTagMusic (zero deprecated setInfo)."""

import contextlib
import sys
import threading
from urllib.parse import urlencode

import xbmc
import xbmcgui
import xbmcplugin

from resources.lib.common import settings
from resources.lib.common import utils

_BATCH_STATE = threading.local()

_sort_methods = [
    xbmcplugin.SORT_METHOD_UNSORTED,
    xbmcplugin.SORT_METHOD_LABEL,
    xbmcplugin.SORT_METHOD_LABEL_IGNORE_THE,
    xbmcplugin.SORT_METHOD_DATE,
    xbmcplugin.SORT_METHOD_TITLE,
    xbmcplugin.SORT_METHOD_TITLE_IGNORE_THE,
    xbmcplugin.SORT_METHOD_LASTPLAYED,
]

_exclude_params = ["refresh", "reload"]

info_types = {}
info_types.update(
    dict.fromkeys(
        ["video", "movie", "set", "tvshow", "season", "episode", "musicvideo"], "video"
    )
)
info_types.update(dict.fromkeys(["music", "song", "album", "artist"], "music"))


def _safe_int(val, default=0):
    if val is None or val == "":
        return default
    try:
        if isinstance(val, str):
            val = val.replace(",", "").strip()
        return int(float(val))
    except (ValueError, TypeError):
        return default


def _safe_float(val, default=0.0):
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def _safe_str_list(val):
    if val is None:
        return []
    if isinstance(val, (list, tuple)):
        return [str(x) for x in val if x is not None and str(x) != ""]
    s = str(val).strip()
    return [s] if s else []


def _apply_video_info(item, info, props):
    """Populate Kodi 20/21/22 InfoTagVideo via typed setters with zero ListItem.setInfo() calls."""
    vinfo = item.getVideoInfoTag()
    mediatype = str(info.get("type") or info.get("mediatype") or "")
    if mediatype and mediatype != "unknown":
        vinfo.setMediaType(mediatype)

    str_setters = (
        ("title", "setTitle"),
        ("originaltitle", "setOriginalTitle"),
        ("sorttitle", "setSortTitle"),
        ("plot", "setPlot"),
        ("plotoutline", "setPlotOutline"),
        ("tagline", "setTagLine"),
        ("showtitle", "setTvShowTitle"),
        ("tvshowtitle", "setTvShowTitle"),
        ("mpaa", "setMpaa"),
        ("trailer", "setTrailer"),
        ("imdbnumber", "setIMDBNumber"),
        ("premiered", "setPremiered"),
        ("firstaired", "setFirstAired"),
        ("lastplayed", "setLastPlayed"),
        ("dateadded", "setDateAdded"),
        ("status", "setTvShowStatus"),
        ("set", "setSet"),
        ("setoverview", "setSetOverview"),
        ("path", "setPath"),
        ("file", "setFilenameAndPath"),
        ("productioncode", "setProductionCode"),
        ("episodeguide", "setEpisodeGuide"),
        ("originallanguage", "setOriginalLanguage"),
        ("seasonplot", "setSeasonPlot"),
    )
    for key, method_name in str_setters:
        val = info.get(key)
        if val is not None and str(val) != "":
            setter = getattr(vinfo, method_name, None)
            if callable(setter):
                try:
                    setter(str(val))
                except Exception:
                    pass
            elif key in ("originallanguage", "tagline", "seasonplot"):
                props[key] = str(val)

    int_setters = (
        ("year", "setYear"),
        ("runtime", "setDuration"),
        ("duration", "setDuration"),
        ("season", "setSeason"),
        ("episode", "setEpisode"),
        ("specialsortseason", "setSortSeason"),
        ("sortseason", "setSortSeason"),
        ("specialsortepisode", "setSortEpisode"),
        ("sortepisode", "setSortEpisode"),
        ("playcount", "setPlaycount"),
        ("votes", "setVotes"),
        ("top250", "setTop250"),
        ("setid", "setSetId"),
        ("track", "setTrackNumber"),
        ("tracknumber", "setTrackNumber"),
    )
    for key, method_name in int_setters:
        val = info.get(key)
        if val is not None and val != "":
            iv = _safe_int(val, default=-1)
            if iv >= 0:
                setter = getattr(vinfo, method_name, None)
                if callable(setter):
                    try:
                        setter(iv)
                    except Exception:
                        pass

    # Database ID
    dbid = info.get("id") if info.get("id") is not None else info.get("dbid")
    if dbid is not None and _safe_int(dbid, -1) > 0:
        if hasattr(vinfo, "setDbId"):
            try:
                vinfo.setDbId(_safe_int(dbid))
            except Exception:
                pass

    # Ratings
    if info.get("rating") is not None and info.get("rating") != "":
        try:
            vinfo.setRating(_safe_float(info["rating"]))
        except Exception:
            pass
    if info.get("userrating") is not None and info.get("userrating") != "":
        try:
            vinfo.setUserRating(_safe_int(info["userrating"]))
        except Exception:
            pass

    # String-list setters
    list_setters = (
        ("genre", "setGenres"),
        ("country", "setCountries"),
        ("studio", "setStudios"),
        ("director", "setDirectors"),
        ("writer", "setWriters"),
        ("tag", "setTags"),
        ("showlink", "setShowLinks"),
        ("artist", "setArtists"),
    )
    for key, method_name in list_setters:
        val = info.get(key)
        if val is not None:
            items_list = _safe_str_list(val)
            if items_list:
                setter = getattr(vinfo, method_name, None)
                if callable(setter):
                    try:
                        setter(items_list)
                    except Exception:
                        pass

    # Cast -> xbmc.Actor list (Kodi 20/21/22 native)
    raw_cast = info.get("cast") or info.get("castandrole")
    if isinstance(raw_cast, list) and raw_cast and hasattr(vinfo, "setCast"):
        actors = []
        for idx, entry in enumerate(raw_cast):
            if isinstance(entry, dict):
                name = str(entry.get("name") or "")
                role = str(entry.get("role") or "")
                order = _safe_int(entry.get("order"), idx)
                thumb = str(entry.get("thumbnail") or "")
                if name:
                    actors.append(xbmc.Actor(name, role, order, thumb))
            elif isinstance(entry, (list, tuple)) and entry:
                name = str(entry[0] or "")
                role = str(entry[1] or "") if len(entry) > 1 else ""
                if name:
                    actors.append(xbmc.Actor(name, role, idx, ""))
            elif isinstance(entry, str) and entry:
                actors.append(xbmc.Actor(entry, "", idx, ""))
        if actors:
            try:
                vinfo.setCast(actors)
            except Exception:
                pass

    # Unique IDs
    unique_ids = info.get("uniqueid")
    if isinstance(unique_ids, dict) and unique_ids and hasattr(vinfo, "setUniqueIDs"):
        clean_ids = {str(k): str(v) for k, v in unique_ids.items() if k and v is not None and str(v) != ""}
        if clean_ids:
            try:
                vinfo.setUniqueIDs(clean_ids)
            except Exception:
                pass

    # Resume point
    resume = info.get("resume")
    if isinstance(resume, dict):
        pos = _safe_float(resume.get("position"), 0.0)
        total = _safe_float(resume.get("total"), 0.0)
        if pos > 0 and (total <= 0 or pos < total):
            props["ResumeTime"] = str(pos)
            props["TotalTime"] = str(total)
            if hasattr(vinfo, "setResumePoint"):
                try:
                    vinfo.setResumePoint(pos, total)
                except Exception:
                    pass

    # Stream details -> VideoStreamDetail / AudioStreamDetail / SubtitleStreamDetail
    streams = info.get("streamdetails")
    if isinstance(streams, dict):
        for vs in streams.get("video") or []:
            if isinstance(vs, dict) and hasattr(vinfo, "addVideoStream") and hasattr(xbmc, "VideoStreamDetail"):
                try:
                    kwargs = {
                        "width": _safe_int(vs.get("width"), 0),
                        "height": _safe_int(vs.get("height"), 0),
                        "aspect": _safe_float(vs.get("aspect"), 0.0),
                        "duration": _safe_int(vs.get("duration"), 0),
                        "codec": str(vs.get("codec") or ""),
                        "stereoMode": str(vs.get("stereomode") or ""),
                        "language": str(vs.get("language") or ""),
                    }
                    if vs.get("hdrtype"):
                        kwargs["hdrType"] = str(vs["hdrtype"])
                    try:
                        vinfo.addVideoStream(xbmc.VideoStreamDetail(**kwargs))
                    except TypeError:
                        kwargs.pop("hdrType", None)
                        vinfo.addVideoStream(xbmc.VideoStreamDetail(**kwargs))
                except Exception:
                    pass
        for aus in streams.get("audio") or []:
            if isinstance(aus, dict) and hasattr(vinfo, "addAudioStream") and hasattr(xbmc, "AudioStreamDetail"):
                try:
                    vinfo.addAudioStream(
                        xbmc.AudioStreamDetail(
                            channels=_safe_int(aus.get("channels"), -1),
                            codec=str(aus.get("codec") or ""),
                            language=str(aus.get("language") or ""),
                        )
                    )
                except Exception:
                    pass
        for sub in streams.get("subtitle") or []:
            if isinstance(sub, dict) and hasattr(vinfo, "addSubtitleStream") and hasattr(xbmc, "SubtitleStreamDetail"):
                try:
                    vinfo.addSubtitleStream(
                        xbmc.SubtitleStreamDetail(language=str(sub.get("language") or ""))
                    )
                except Exception:
                    pass

    # DateTime for Kodi 20+ SORT_METHOD_DATE
    dt_val = info.get("dateadded") or info.get("lastmodified")
    if dt_val and hasattr(item, "setDateTime"):
        dt_str = str(dt_val).strip().replace(" ", "T")
        if len(dt_str) == 10:
            dt_str = f"{dt_str}T00:00:00"
        if len(dt_str) >= 19:
            try:
                item.setDateTime(dt_str[:19])
            except Exception:
                pass


def _apply_music_info(item, info):
    """Populate Kodi 20/21/22 InfoTagMusic via typed setters."""
    minfo = item.getMusicInfoTag()
    mediatype = str(info.get("type") or info.get("mediatype") or "")
    if mediatype and mediatype != "unknown" and hasattr(minfo, "setMediaType"):
        try:
            minfo.setMediaType(mediatype)
        except Exception:
            pass

    str_setters = (
        ("title", "setTitle"),
        ("album", "setAlbum"),
        ("displayartist", "setArtist"),
        ("comment", "setComment"),
        ("lyrics", "setLyrics"),
        ("lastplayed", "setLastPlayed"),
        ("musicbrainzartistid", "setMusicBrainzArtistID"),
        ("musicbrainzalbumid", "setMusicBrainzAlbumID"),
        ("musicbrainztrackid", "setMusicBrainzTrackID"),
    )
    for key, method_name in str_setters:
        val = info.get(key)
        if val is not None and str(val) != "":
            setter = getattr(minfo, method_name, None)
            if callable(setter):
                try:
                    setter(str(val))
                except Exception:
                    pass

    # Artist / albumartist may be list or str
    if info.get("artist") and hasattr(minfo, "setArtist"):
        artists = _safe_str_list(info["artist"])
        if artists:
            try:
                minfo.setArtist(" / ".join(artists))
            except Exception:
                pass
    if info.get("albumartist") and hasattr(minfo, "setAlbumArtist"):
        a_artists = _safe_str_list(info["albumartist"])
        if a_artists:
            try:
                minfo.setAlbumArtist(" / ".join(a_artists))
            except Exception:
                pass
    if info.get("genre") and hasattr(minfo, "setGenres"):
        genres = _safe_str_list(info["genre"])
        if genres:
            try:
                minfo.setGenres(genres)
            except Exception:
                pass

    int_setters = (
        ("year", "setYear"),
        ("duration", "setDuration"),
        ("track", "setTrack"),
        ("disc", "setDisc"),
        ("playcount", "setPlayCount"),
    )
    for key, method_name in int_setters:
        val = info.get(key)
        if val is not None and val != "":
            iv = _safe_int(val, -1)
            if iv >= 0:
                setter = getattr(minfo, method_name, None)
                if callable(setter):
                    try:
                        setter(iv)
                    except Exception:
                        pass

    if info.get("rating") is not None and info.get("rating") != "" and hasattr(minfo, "setRating"):
        try:
            minfo.setRating(_safe_float(info["rating"]))
        except Exception:
            pass
    if info.get("userrating") is not None and info.get("userrating") != "" and hasattr(minfo, "setUserRating"):
        try:
            minfo.setUserRating(_safe_int(info["userrating"]))
        except Exception:
            pass
    dbid = info.get("id") if info.get("id") is not None else info.get("dbid")
    if dbid is not None and _safe_int(dbid, -1) > 0 and hasattr(minfo, "setDbId"):
        try:
            minfo.setDbId(_safe_int(dbid), mediatype or "song")
        except Exception:
            pass


def add_separator(title="", char="-", sort=""):
    _window = utils.get_active_window()
    if _window != "media":
        return

    sync = utils.get_art("sync")
    props = {"specialsort": sort} if sort else None

    if title:
        if isinstance(title, int):
            title = utils.get_string(title)
        split = (len(str(title)) + 2) / 2
        edge = char * max(1, int(40 - split))
        add_menu_item(title=f"{edge} {title} {edge}", art=sync, props=props)
    else:
        add_menu_item(title=char * 80, art=sync, props=props)


def add_sort_methods(handle):
    for method in _sort_methods:
        xbmcplugin.addSortMethod(handle, method)


@contextlib.contextmanager
def directory_session(handle, plugin_url=None):
    """Thread-local handle & item batch buffer (safe under reuselanguageinvoker=true)."""
    prev_handle = getattr(_BATCH_STATE, "handle", None)
    prev_plugin = getattr(_BATCH_STATE, "plugin_url", None)
    prev_items = getattr(_BATCH_STATE, "items", None)
    _BATCH_STATE.handle = int(handle)
    _BATCH_STATE.plugin_url = str(plugin_url or utils.get_plugin_url())
    _BATCH_STATE.items = []
    try:
        yield _BATCH_STATE.items
    finally:
        _BATCH_STATE.handle = prev_handle
        _BATCH_STATE.plugin_url = prev_plugin
        _BATCH_STATE.items = prev_items


def flush_directory_items(handle=None):
    """Emit all buffered directory items in a single Kodi C++ addDirectoryItems() call."""
    items = getattr(_BATCH_STATE, "items", None)
    if not items:
        return 0
    target_handle = int(handle) if handle is not None else getattr(_BATCH_STATE, "handle", -1)
    batch = list(items)
    items.clear()
    if hasattr(xbmcplugin, "addDirectoryItems"):
        xbmcplugin.addDirectoryItems(target_handle, batch, len(batch))
    else:
        for url, listitem, is_folder in batch:
            xbmcplugin.addDirectoryItem(
                handle=target_handle, url=url, listitem=listitem, isFolder=is_folder
            )
    return len(batch)


def add_menu_item(
    title="",
    params=None,
    path=None,
    info=None,
    cm=None,
    art=None,
    isFolder=False,
    props=None,
):
    session_plugin = getattr(_BATCH_STATE, "plugin_url", None)
    session_handle = getattr(_BATCH_STATE, "handle", None)
    _plugin = session_plugin if session_plugin else (sys.argv[0] if len(sys.argv) > 0 else utils.get_plugin_url())
    _handle = (
        session_handle
        if session_handle is not None
        else (int(sys.argv[1]) if len(sys.argv) > 1 and str(sys.argv[1]).lstrip("-").isdigit() else -1)
    )

    if params is not None and isinstance(params, dict):
        encode = {k: v for k, v in params.items() if k not in _exclude_params}
        _plugin = f"{_plugin}?{urlencode(encode)}"
        for param in _exclude_params:
            _plugin += f"&{param}={params.get(param, '')}"
    elif path is not None and isinstance(path, str):
        _plugin = path

    if isinstance(title, int):
        title = utils.get_string(title)

    item = xbmcgui.ListItem(str(title or ""), offscreen=True)
    merged_props = dict(props) if isinstance(props, dict) else {}
    resolved_art = dict(art) if isinstance(art, dict) else {}

    if info is not None and isinstance(info, dict):
        if isinstance(info.get("art"), dict) and art is None:
            resolved_art = dict(info["art"])
        if isinstance(info.get("customproperties"), dict):
            merged_props.update(info["customproperties"])
        if info.get("mimetype"):
            try:
                item.setMimeType(str(info["mimetype"]))
            except Exception:
                pass

        mediatype = str(info.get("type") or info.get("mediatype") or "unknown")
        info_type = info_types.get(mediatype, "video")
        if info_type == "music":
            _apply_music_info(item, info)
        else:
            _apply_video_info(item, info, merged_props)

    if merged_props:
        clean_props = {
            str(prop_key): str(prop_val if prop_val is not None else "")
            for prop_key, prop_val in merged_props.items()
            if prop_key
        }
        if clean_props:
            if hasattr(item, "setProperties"):
                item.setProperties(clean_props)
            else:
                for prop_key, prop_val in clean_props.items():
                    item.setProperty(prop_key, prop_val)

    if resolved_art is not None:
        if isinstance(info, dict):
            item_path = str(info.get("file") or "")
            item_label = str(info.get("label") or "")
            if any(i in item_path for i in ("studios", "countries", "genres")):
                if "studios" in item_path:
                    pack = settings.get_setting("icons.studios")
                    if pack:
                        resolved_art["icon"] = f"resource://{pack}/{item_label}.png"
                elif "countries" in item_path:
                    pack = settings.get_setting("icons.countries")
                    if pack:
                        resolved_art["icon"] = f"resource://{pack}/{item_label}.png"
                elif "genres" in item_path:
                    if "videodb" in item_path:
                        g_icon = settings.get_setting("icons.video_genre_icons")
                        g_fanart = settings.get_setting("icons.video_genre_fanart")
                        if g_icon:
                            resolved_art["icon"] = f"resource://{g_icon}/{item_label}.png"
                        if g_fanart:
                            resolved_art["fanart"] = f"resource://{g_fanart}/{item_label}.jpg"
                    elif "musicdb" in item_path:
                        m_icon = settings.get_setting("icons.music_genre_icons")
                        m_fanart = settings.get_setting("icons.music_genre_fanart")
                        if m_icon:
                            resolved_art["icon"] = f"resource://{m_icon}/{item_label}.jpg"
                        if m_fanart:
                            resolved_art["fanart"] = f"resource://{m_fanart}/{item_label}.jpg"

        if not any(resolved_art.get(i) for i in ("landscape", "poster")) and all(
            resolved_art.get(i) for i in ("thumb", "fanart")
        ):
            resolved_art["landscape"] = resolved_art["thumb"]

        clean_art = {str(k): str(v) for k, v in resolved_art.items() if k and v is not None and str(v) != ""}
        if clean_art:
            item.setArt(clean_art)

    if cm is not None and isinstance(cm, list) and cm:
        item.addContextMenuItems(cm)

    batch = getattr(_BATCH_STATE, "items", None)
    if batch is not None:
        batch.append((str(_plugin), item, bool(isFolder)))
    else:
        xbmcplugin.addDirectoryItem(
            handle=_handle, url=str(_plugin), listitem=item, isFolder=bool(isFolder)
        )
    return _plugin


def make_library_path(library, media_type, item_id):
    if not library or not media_type or item_id == -1:
        return ""
    path = f"{library}db://"
    if library == "video":
        if media_type == "tvshow":
            path = f"{path}{media_type}s/titles/{item_id}"
    elif library == "music":
        if media_type in ("artist", "album"):
            path = f"{path}{media_type}s/{item_id}/"
    return path


def finish_directory(handle, category, content_type):
    flush_directory_items(handle)
    xbmcplugin.setPluginCategory(handle, str(category or ""))
    xbmcplugin.setContent(handle, str(content_type or ""))
    xbmcplugin.endOfDirectory(handle)
