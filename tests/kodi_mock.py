# -*- coding: utf-8 -*-
"""Hermetic Kodi 21 (Omega) & strict Kodi 22 (Piers) mock harness for Kanso AutoWidget tests."""

import json
import os
import shutil
import sys
import types


class _FakeInfoTagVideo:
    def __init__(self):
        self.calls = {}
        self.streams = {"video": [], "audio": [], "subtitle": []}
        self.cast = []
        self.unique_ids = {}
        self.resume_point = None

    def _rec(self, name, value):
        if value is None:
            raise TypeError(f"SWIG non-null contract violated: {name}(None)")
        self.calls[name] = value

    def setTitle(self, v): self._rec("title", str(v))
    def setOriginalTitle(self, v): self._rec("originaltitle", str(v))
    def setSortTitle(self, v): self._rec("sorttitle", str(v))
    def setTagLine(self, v): self._rec("tagline", str(v))
    def setPlot(self, v): self._rec("plot", str(v))
    def setPlotOutline(self, v): self._rec("plotoutline", str(v))
    def setMediaType(self, v): self._rec("mediatype", str(v))
    def setTvShowTitle(self, v): self._rec("tvshowtitle", str(v))
    def setTvShowStatus(self, v): self._rec("tvshowstatus", str(v))
    def setPremiered(self, v): self._rec("premiered", str(v))
    def setFirstAired(self, v): self._rec("firstaired", str(v))
    def setDateAdded(self, v): self._rec("dateadded", str(v))
    def setLastPlayed(self, v): self._rec("lastplayed", str(v))
    def setMpaa(self, v): self._rec("mpaa", str(v))
    def setIMDBNumber(self, v): self._rec("imdbnumber", str(v))
    def setTrailer(self, v): self._rec("trailer", str(v))
    def setSet(self, v): self._rec("set", str(v))
    def setSetOverview(self, v): self._rec("setoverview", str(v))
    def setAlbum(self, v): self._rec("album", str(v))
    def setPath(self, v): self._rec("path", str(v))
    def setFilenameAndPath(self, v): self._rec("filenameandpath", str(v))
    def setDbId(self, v): self._rec("dbid", int(v))
    def setSetId(self, v): self._rec("setid", int(v))
    def setYear(self, v): self._rec("year", int(v))
    def setSeason(self, v): self._rec("season", int(v))
    def setEpisode(self, v): self._rec("episode", int(v))
    def setSortSeason(self, v): self._rec("sortseason", int(v))
    def setSortEpisode(self, v): self._rec("sortepisode", int(v))
    def setDuration(self, v): self._rec("duration", int(v))
    def setPlaycount(self, v): self._rec("playcount", int(v))
    def setTop250(self, v): self._rec("top250", int(v))
    def setTrackNumber(self, v): self._rec("tracknumber", int(v))
    def setVotes(self, v): self._rec("votes", int(v))
    def setRating(self, v): self._rec("rating", float(v))
    def setUserRating(self, v): self._rec("userrating", int(v))
    def setGenres(self, v): self._rec("genres", list(v))
    def setCountries(self, v): self._rec("countries", list(v))
    def setDirectors(self, v): self._rec("directors", list(v))
    def setWriters(self, v): self._rec("writers", list(v))
    def setStudios(self, v): self._rec("studios", list(v))
    def setTags(self, v): self._rec("tags", list(v))
    def setArtists(self, v): self._rec("artists", list(v))
    def setShowLinks(self, v): self._rec("showlinks", list(v))
    def setProductionCode(self, v): self._rec("productioncode", str(v))
    def setOriginalLanguage(self, v): self._rec("originallanguage", str(v))
    def setCast(self, actors):
        self.cast = list(actors)
    def setUniqueIDs(self, ids, default=""):
        self.unique_ids = dict(ids)
    def setResumePoint(self, time_val, total_val=0.0):
        self.resume_point = (float(time_val), float(total_val))
    def addVideoStream(self, s):
        self.streams["video"].append(s)
    def addAudioStream(self, s):
        self.streams["audio"].append(s)
    def addSubtitleStream(self, s):
        self.streams["subtitle"].append(s)


class _FakeInfoTagMusic:
    def __init__(self):
        self.calls = {}

    def _rec(self, name, value):
        if value is None:
            raise TypeError(f"SWIG non-null contract violated: {name}(None)")
        self.calls[name] = value

    def setTitle(self, v): self._rec("title", str(v))
    def setArtist(self, v): self._rec("artist", str(v))
    def setAlbum(self, v): self._rec("album", str(v))
    def setAlbumArtist(self, v): self._rec("albumartist", str(v))
    def setMediaType(self, v): self._rec("mediatype", str(v))
    def setComment(self, v): self._rec("comment", str(v))
    def setLyrics(self, v): self._rec("lyrics", str(v))
    def setLastPlayed(self, v): self._rec("lastplayed", str(v))
    def setReleaseDate(self, v): self._rec("releasedate", str(v))
    def setURL(self, v): self._rec("url", str(v))
    def setMusicBrainzTrackID(self, v): self._rec("musicbrainztrackid", str(v))
    def setMusicBrainzArtistID(self, v): self._rec("musicbrainzartistid", list(v))
    def setMusicBrainzAlbumID(self, v): self._rec("musicbrainzalbumid", str(v))
    def setMusicBrainzAlbumArtistID(self, v): self._rec("musicbrainzalbumartistid", list(v))
    def setGenres(self, v): self._rec("genres", list(v))
    def setDbId(self, v, _t=""): self._rec("dbid", int(v))
    def setTrack(self, v): self._rec("track", int(v))
    def setDisc(self, v): self._rec("disc", int(v))
    def setDuration(self, v): self._rec("duration", int(v))
    def setYear(self, v): self._rec("year", int(v))
    def setPlayCount(self, v): self._rec("playcount", int(v))
    def setListeners(self, v): self._rec("listeners", int(v))
    def setRating(self, v): self._rec("rating", float(v))
    def setUserRating(self, v): self._rec("userrating", int(v))


class _FakeActor:
    def __init__(self, name="", role="", order=-1, thumbnail=""):
        if name is None or role is None or thumbnail is None:
            raise TypeError("SWIG non-null contract violated in xbmc.Actor")
        self.name = str(name)
        self.role = str(role)
        self.order = int(order)
        self.thumbnail = str(thumbnail)


class _FakeVideoStreamDetail:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class _FakeAudioStreamDetail:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class _FakeSubtitleStreamDetail:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class KodiHarness:
    """In-memory Kodi runtime supporting strict Kodi 22 (Piers) and Kodi 21 (Omega) profiles."""

    def __init__(self, tmp_path, addon_root, strict_piers=True):
        self.tmp_path = str(tmp_path)
        self.addon_root = str(addon_root)
        self.strict_piers = strict_piers
        self.addon_id = "plugin.autowidget.kanso"
        self.profile_dir = os.path.join(self.tmp_path, "userdata", "addon_data", self.addon_id)
        self.temp_dir = os.path.join(self.tmp_path, "temp")
        os.makedirs(self.profile_dir, exist_ok=True)
        os.makedirs(self.temp_dir, exist_ok=True)

        self.settings = {
            "widgets.hide_watched": "false",
            "widgets.show_refresh_time": "false",
            "widgets.show_next": "1",
            "widgets.paged": "true",
            "widgets.hide_duplicates": "true",
            "widgets.prefer_episodes": "true",
            "widgets.merge_order": "0",
            "widgets.merged_limit": "60",
            "widgets.virtual_page_size": "0",
            "cache.min_ttl_minutes": "15",
            "cache.background_sweep_enabled": "true",
            "cache.background_sweep_minutes": "5",
            "service.refresh_enabled": "0",
            "service.refresh_duration": "2.0",
            "service.refresh_notification": "1",
            "service.refresh_sound": "false",
            "service.legacy_library_reload": "false",
            "context.warning": "false",
            "ui.color": "white",
            "icons.video_genre_icons": "resource.images.moviegenreicons.transparent",
            "icons.video_genre_fanart": "resource.images.moviegenrefanart.metrocity",
            "icons.music_genre_icons": "resource.images.musicgenreicons.poster",
            "icons.music_genre_fanart": "resource.images.musicgenrefanart.coloured",
            "icons.studios": "resource.images.studios.kanso.white",
            "icons.countries": "resource.images.moviecountryicons.maps",
            "context.autowidget": "true",
            "context.advanced": "false",
            "logging.debug": "false",
            "backup.location": os.path.join(self.profile_dir, "backups"),
        }
        self.strings = {}
        self.window_props = {}
        self.infolabels = {
            "System.FreeMemory": "1024 MB",
            "System.BuildVersion": "22.0 (22.0.0)" if strict_piers else "21.2 (21.2.0)",
            "System.CurrentWindow": "Home",
            "ListItem.Label": "Test Item",
            "ListItem.FolderPath": "plugin://plugin.video.example/?action=popular",
            "Container.FolderPath": "plugin://plugin.video.example/",
            "Container.Content": "movies",
            "Container.PluginName": "plugin.video.example",
        }
        self.conditions = {
            "Window.IsVisible(home)": True,
            "System.HasAddon(resource.images.studios.kanso.white)": True,
            "System.HasAddon(resource.images.moviegenreicons.transparent)": True,
            "System.HasAddon(resource.images.moviegenrefanart.metrocity)": True,
            "System.HasAddon(resource.images.moviecountryicons.maps)": True,
        }
        self.builtins = []
        self.directory_items = []
        self.directory_batch_calls = []
        self.directory_end = []
        self.directory_content = []
        self.directory_category = []
        self.jsonrpc_handler = None
        self.jsonrpc_calls = []
        self.dialog_responses = {
            "yesno": True,
            "select": 0,
            "multiselect": [0],
            "input": "Test Input",
            "browse": "",
            "notifications": [],
        }
        self.abort_requested = False
        self.logs = []

        self._load_po_strings()

    def _load_po_strings(self):
        po_path = os.path.join(
            self.addon_root, "resources", "language", "resource.language.en_gb", "strings.po"
        )
        if not os.path.exists(po_path):
            return
        cur_id = None
        in_msgstr = False
        buf = []
        with open(po_path, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s.startswith('msgctxt "#'):
                    if cur_id is not None and buf:
                        self.strings[cur_id] = "".join(buf)
                    cur_id = int(s.split("#")[1].split('"')[0])
                    in_msgstr = False
                    buf = []
                elif s.startswith('msgstr "'):
                    in_msgstr = True
                    buf = [s[len('msgstr "'):-1].replace('\\n', '\n').replace('\\"', '"')]
                elif in_msgstr and s.startswith('"') and s.endswith('"'):
                    buf.append(s[1:-1].replace('\\n', '\n').replace('\\"', '"'))
                elif not s:
                    if cur_id is not None and buf:
                        self.strings[cur_id] = "".join(buf)
                        cur_id = None
                        in_msgstr = False
                        buf = []
        if cur_id is not None and buf:
            self.strings[cur_id] = "".join(buf)

    def translate_path(self, path):
        s = str(path or "")
        if s.startswith("special://profile/"):
            rel = s[len("special://profile/"):]
            return os.path.join(self.tmp_path, "userdata", rel)
        if s.startswith("special://temp/"):
            rel = s[len("special://temp/"):]
            return os.path.join(self.temp_dir, rel)
        if s.startswith("special://home/addons/"):
            rel = s[len("special://home/addons/"):]
            if rel.startswith(self.addon_id):
                rest = rel[len(self.addon_id):].lstrip("/")
                return os.path.join(self.addon_root, rest)
            return os.path.join(self.tmp_path, "addons", rel)
        if s.startswith("special://skin/"):
            rel = s[len("special://skin/"):]
            return os.path.join(self.tmp_path, "skin", rel)
        return s

    def install(self):
        harness = self

        # --- xbmc ---
        xbmc = types.ModuleType("xbmc")
        xbmc.LOGDEBUG = 0
        xbmc.LOGINFO = 1
        xbmc.LOGWARNING = 2
        xbmc.LOGERROR = 3
        xbmc.LOGFATAL = 4
        xbmc.Actor = _FakeActor
        xbmc.VideoStreamDetail = _FakeVideoStreamDetail
        xbmc.AudioStreamDetail = _FakeAudioStreamDetail
        xbmc.SubtitleStreamDetail = _FakeSubtitleStreamDetail

        def _log(msg, level=1):
            harness.logs.append((level, str(msg)))

        def _getInfoLabel(key):
            return harness.infolabels.get(key, "")

        def _getCondVisibility(cond):
            return bool(harness.conditions.get(cond, False))

        def _executebuiltin(cmd, wait=False):
            harness.builtins.append(str(cmd))

        def _executeJSONRPC(payload):
            req = json.loads(payload)
            harness.jsonrpc_calls.append(req)
            if harness.jsonrpc_handler:
                res = harness.jsonrpc_handler(req)
                if res is not None:
                    return json.dumps(res)
            method = req.get("method", "")
            if method == "JSONRPC.Version":
                return json.dumps({"result": {"version": {"major": 13, "minor": 5, "patch": 0}}})
            if method == "JSONRPC.NotifyAll":
                return json.dumps({"result": "OK"})
            if method == "Files.GetDirectory":
                return json.dumps({"result": {"files": []}})
            return json.dumps({"result": {}})

        def _sleep(ms):
            pass

        class _Monitor:
            def __init__(self):
                pass
            def abortRequested(self):
                return harness.abort_requested
            def waitForAbort(self, timeout=0.0):
                if harness.abort_requested:
                    return True
                if timeout and timeout > 0:
                    import time as _time

                    _time.sleep(min(float(timeout), 0.01))
                return harness.abort_requested

        class _Player:
            def __init__(self):
                self._playing = False
            def isPlayingVideo(self):
                return self._playing
            def isPlayingAudio(self):
                return False

        xbmc.log = _log
        xbmc.getInfoLabel = _getInfoLabel
        xbmc.getCondVisibility = _getCondVisibility
        xbmc.getRegion = lambda key: "%I:%M %p" if key == "time" else ""
        xbmc.executebuiltin = _executebuiltin
        xbmc.executeJSONRPC = _executeJSONRPC
        xbmc.sleep = _sleep
        xbmc.Monitor = _Monitor
        xbmc.Player = _Player

        # --- xbmcvfs ---
        xbmcvfs = types.ModuleType("xbmcvfs")
        xbmcvfs.translatePath = harness.translate_path

        def _exists(p):
            return os.path.exists(harness.translate_path(p))

        def _mkdirs(p):
            os.makedirs(harness.translate_path(p), exist_ok=True)
            return True

        def _delete(p):
            rp = harness.translate_path(p)
            if os.path.exists(rp):
                os.remove(rp)
                return True
            return False

        def _rmdir(p, force=False):
            rp = harness.translate_path(p)
            if os.path.exists(rp):
                if force:
                    shutil.rmtree(rp)
                else:
                    os.rmdir(rp)
                return True
            return False

        def _listdir(p):
            rp = harness.translate_path(p)
            if not os.path.isdir(rp):
                return [], []
            dirs, files = [], []
            for entry in sorted(os.listdir(rp)):
                if os.path.isdir(os.path.join(rp, entry)):
                    dirs.append(entry)
                else:
                    files.append(entry)
            return dirs, files

        class _VfsFile:
            def __init__(self, path, mode="r"):
                self._path = harness.translate_path(path)
                self._mode = mode
                if "w" in mode:
                    os.makedirs(os.path.dirname(self._path), exist_ok=True)
                    self._fh = open(self._path, "wb")
                else:
                    self._fh = open(self._path, "rb") if os.path.exists(self._path) else None

            def read(self):
                if not self._fh:
                    return ""
                return self._fh.read().decode("utf-8", errors="replace")

            def readBytes(self):
                if not self._fh:
                    return bytearray()
                return bytearray(self._fh.read())

            def write(self, data):
                if not self._fh:
                    return False
                if isinstance(data, str):
                    self._fh.write(data.encode("utf-8"))
                else:
                    self._fh.write(bytes(data))
                return True

            def close(self):
                if self._fh:
                    self._fh.close()
                    self._fh = None

            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        class _Stat:
            def __init__(self, path):
                self._rp = harness.translate_path(path)
            def st_size(self):
                return os.path.getsize(self._rp) if os.path.exists(self._rp) else 0
            def st_mtime(self):
                return os.path.getmtime(self._rp) if os.path.exists(self._rp) else 0

        xbmcvfs.exists = _exists
        xbmcvfs.mkdirs = _mkdirs
        xbmcvfs.delete = _delete
        xbmcvfs.rmdir = _rmdir
        xbmcvfs.listdir = _listdir
        xbmcvfs.File = _VfsFile
        xbmcvfs.Stat = _Stat

        # --- xbmcaddon ---
        xbmcaddon = types.ModuleType("xbmcaddon")

        class _Addon:
            def __init__(self, addon_id=None):
                self._id = addon_id or harness.addon_id

            def getAddonInfo(self, key):
                info = {
                    "id": self._id,
                    "name": "Kanso AutoWidget",
                    "version": "1.0.0",
                    "path": harness.addon_root,
                    "profile": f"special://profile/addon_data/{self._id}/",
                    "icon": os.path.join(harness.addon_root, "resources", "media", "icon.png"),
                    "fanart": os.path.join(harness.addon_root, "resources", "media", "fanart.jpg"),
                }
                return info.get(key, "")

            def getLocalizedString(self, sid):
                return harness.strings.get(int(sid), "")

            def getSetting(self, key):
                return str(harness.settings.get(key, ""))

            def getSettingBool(self, key):
                val = str(harness.settings.get(key, "false")).lower()
                return val in ("true", "1", "yes")

            def getSettingInt(self, key):
                return int(float(harness.settings.get(key, 0)))

            def getSettingNumber(self, key):
                return float(harness.settings.get(key, 0.0))

            def getSettingString(self, key):
                return str(harness.settings.get(key, ""))

            def setSetting(self, key, value):
                if value is None:
                    raise TypeError("SWIG non-null setSetting")
                harness.settings[key] = str(value)

            def setSettingBool(self, key, value):
                harness.settings[key] = "true" if value else "false"

            def setSettingInt(self, key, value):
                harness.settings[key] = str(int(value))

            def setSettingNumber(self, key, value):
                harness.settings[key] = str(float(value))

            def setSettingString(self, key, value):
                if value is None:
                    raise TypeError("SWIG non-null setSettingString")
                harness.settings[key] = str(value)

        xbmcaddon.Addon = _Addon

        # --- xbmcgui ---
        xbmcgui = types.ModuleType("xbmcgui")
        xbmcgui.NOTIFICATION_INFO = "info"
        xbmcgui.NOTIFICATION_WARNING = "warning"
        xbmcgui.NOTIFICATION_ERROR = "error"

        class _Window:
            def __init__(self, wid=10000):
                self._wid = wid
            def setProperty(self, k, v):
                if v is None:
                    raise TypeError("SWIG non-null setProperty")
                harness.window_props[k] = str(v)
            def getProperty(self, k):
                return harness.window_props.get(k, "")
            def clearProperty(self, k):
                harness.window_props.pop(k, None)

        class _ListItem:
            def __init__(self, label="", label2="", path="", offscreen=False):
                if label is None or label2 is None or path is None:
                    raise TypeError("SWIG non-null ListItem")
                self.label = str(label)
                self.label2 = str(label2)
                self.path = str(path)
                self.offscreen = bool(offscreen)
                self.art = {}
                self.props = {}
                self.cm = []
                self.datetime = ""
                self._video_tag = _FakeInfoTagVideo()
                self._music_tag = _FakeInfoTagMusic()

            def setArt(self, art_dict):
                self.art.update(art_dict)
            def setProperty(self, k, v):
                if v is None:
                    raise TypeError("SWIG non-null setProperty")
                self.props[k] = str(v)
            def setProperties(self, d):
                for k, v in d.items():
                    self.setProperty(k, v)
            def addContextMenuItems(self, items, replaceItems=False):
                self.cm.extend(items)
            def setDateTime(self, dt):
                self.datetime = str(dt)
            def getVideoInfoTag(self):
                return self._video_tag
            def getMusicInfoTag(self):
                return self._music_tag

        if not harness.strict_piers:
            # Kodi 21 still exposes legacy methods, though our code must never call them
            _ListItem.setInfo = lambda self, t, d: (_ for _ in ()).throw(AssertionError("Legacy setInfo must not be called"))

        class _Dialog:
            def yesno(self, *args, **kwargs):
                val = harness.dialog_responses["yesno"]
                return val(*args, **kwargs) if callable(val) else val
            def select(self, *args, **kwargs):
                val = harness.dialog_responses["select"]
                return val(*args, **kwargs) if callable(val) else val
            def multiselect(self, *args, **kwargs):
                val = harness.dialog_responses["multiselect"]
                return val(*args, **kwargs) if callable(val) else val
            def input(self, *args, **kwargs):
                val = harness.dialog_responses["input"]
                return val(*args, **kwargs) if callable(val) else val
            def browse(self, *args, **kwargs):
                val = harness.dialog_responses["browse"]
                return val(*args, **kwargs) if callable(val) else val
            def ok(self, heading, message=""):
                harness.dialog_responses.setdefault("ok_dialogs", []).append((heading, message))
                return True
            def notification(self, heading, message, icon="", time=5000, sound=True):
                harness.dialog_responses["notifications"].append((heading, message, icon, sound))

        class _DialogProgress:
            def __init__(self):
                self.updates = []
                self.closed = False
            def create(self, heading, message=""):
                self.heading = heading
                self.message = message
            def update(self, percent, heading="", message=""):
                self.updates.append((percent, heading, message))
            def close(self):
                self.closed = True

        class _DialogProgressBG(_DialogProgress):
            pass

        xbmcgui.Window = _Window
        xbmcgui.ListItem = _ListItem
        xbmcgui.Dialog = _Dialog
        xbmcgui.DialogProgress = _DialogProgress
        xbmcgui.DialogProgressBG = _DialogProgressBG

        # --- xbmcplugin ---
        xbmcplugin = types.ModuleType("xbmcplugin")

        def _addDirectoryItem(handle, url, listitem, isFolder=False, totalItems=0):
            harness.directory_items.append((handle, url, listitem, isFolder))
            return True

        def _addDirectoryItems(handle, items, totalItems=0):
            batch = list(items)
            harness.directory_batch_calls.append((handle, len(batch), totalItems))
            for entry in batch:
                url, listitem = entry[0], entry[1]
                is_folder = bool(entry[2]) if len(entry) > 2 else False
                harness.directory_items.append((handle, url, listitem, is_folder))
            return True

        def _endOfDirectory(handle, succeeded=True, updateListing=False, cacheToDisc=True):
            harness.directory_end.append((handle, succeeded, updateListing, cacheToDisc))

        def _setContent(handle, content):
            harness.directory_content.append((handle, content))

        def _setPluginCategory(handle, cat):
            harness.directory_category.append((handle, cat))

        xbmcplugin.SORT_METHOD_UNSORTED = 40
        xbmcplugin.SORT_METHOD_LABEL = 1
        xbmcplugin.SORT_METHOD_LABEL_IGNORE_THE = 2
        xbmcplugin.SORT_METHOD_DATE = 3
        xbmcplugin.SORT_METHOD_TITLE = 9
        xbmcplugin.SORT_METHOD_TITLE_IGNORE_THE = 10
        xbmcplugin.SORT_METHOD_LASTPLAYED = 37
        xbmcplugin.addSortMethod = lambda handle, method, labelMask="", label2Mask="": None
        xbmcplugin.addDirectoryItem = _addDirectoryItem
        xbmcplugin.addDirectoryItems = _addDirectoryItems
        xbmcplugin.endOfDirectory = _endOfDirectory
        xbmcplugin.setContent = _setContent
        xbmcplugin.setPluginCategory = _setPluginCategory

        for name, mod in {
            "xbmc": xbmc,
            "xbmcvfs": xbmcvfs,
            "xbmcaddon": xbmcaddon,
            "xbmcgui": xbmcgui,
            "xbmcplugin": xbmcplugin,
        }.items():
            sys.modules[name] = mod

        return self
