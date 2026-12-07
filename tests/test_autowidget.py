# -*- coding: utf-8 -*-
"""Comprehensive hermetic Kodi 21 (Omega) & Kodi 22 (Piers) test suite for Kanso AutoWidget."""

import ast
import io
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from tests.kodi_mock import KodiHarness


def _reset_addon_modules():
    for name in list(sys.modules):
        if name == "resources" or name.startswith("resources."):
            del sys.modules[name]


@pytest.fixture
def kodi_env(tmp_path):
    _reset_addon_modules()
    harness = KodiHarness(tmp_path, REPO_ROOT, strict_piers=True).install()
    yield harness
    harness.abort_requested = True
    _reset_addon_modules()


# ---------------------------------------------------------------------------
# 1. Directory & Strict Kodi 22 InfoTagVideo / InfoTagMusic Tests
# ---------------------------------------------------------------------------


def test_directory_movie_infotag_video_strict_piers(kodi_env):
    from resources.lib.common import directory

    movie_info = {
        "type": "movie",
        "label": "Spirited Away",
        "title": "Spirited Away",
        "originaltitle": "Sen to Chihiro no Kamikakushi",
        "year": 2001,
        "rating": 8.6,
        "votes": "850,000",
        "runtime": 7500,
        "genre": ["Animation", "Fantasy"],
        "country": ["Japan"],
        "director": ["Hayao Miyazaki"],
        "writer": ["Hayao Miyazaki"],
        "studio": ["Studio Ghibli"],
        "tag": ["anime", "classic"],
        "cast": [
            {"name": "Rumi Hiiragi", "role": "Chihiro", "order": 0, "thumbnail": "thumb.jpg"},
            {"name": None, "role": "Ignored"},
        ],
        "uniqueid": {"imdb": "tt0245429", "tmdb": "129"},
        "resume": {"position": 1200.5, "total": 7500.0},
        "dateadded": "2026-01-15 20:30:00",
        "streamdetails": {
            "video": [{"codec": "hevc", "width": 1920, "height": 1080, "aspect": 1.78, "duration": 7500}],
            "audio": [{"codec": "flac", "language": "jpn", "channels": 6}],
            "subtitle": [{"language": "eng"}],
        },
        "playcount": 1,
        "art": {"poster": "poster.jpg", "fanart": "fanart.jpg"},
    }

    directory.add_menu_item(
        title="Spirited Away",
        path="plugin://plugin.video.example/play/129",
        info=movie_info,
        isFolder=False,
        props={"autoID": "wid-1"},
    )

    assert len(kodi_env.directory_items) == 1
    _handle, url, li, is_folder = kodi_env.directory_items[0]
    assert url == "plugin://plugin.video.example/play/129"
    assert is_folder is False
    assert li.props["autoID"] == "wid-1"
    assert li.datetime == "2026-01-15T20:30:00"

    vtag = li.getVideoInfoTag()
    assert vtag.calls["title"] == "Spirited Away"
    assert vtag.calls["mediatype"] == "movie"
    assert vtag.calls["year"] == 2001
    assert vtag.calls["rating"] == pytest.approx(8.6)
    assert vtag.calls["votes"] == 850000
    assert vtag.calls["duration"] == 7500
    assert vtag.calls["genres"] == ["Animation", "Fantasy"]
    assert vtag.calls["studios"] == ["Studio Ghibli"]
    assert vtag.resume_point == (1200.5, 7500.0)
    assert vtag.unique_ids == {"imdb": "tt0245429", "tmdb": "129"}
    assert len(vtag.cast) == 1
    assert vtag.cast[0].name == "Rumi Hiiragi"
    assert len(vtag.streams["video"]) == 1
    assert len(vtag.streams["audio"]) == 1
    assert len(vtag.streams["subtitle"]) == 1


def test_directory_episode_and_music_infotags(kodi_env):
    from resources.lib.common import directory

    ep_info = {
        "type": "episode",
        "title": "Pilot",
        "showtitle": "Breaking Bad",
        "season": 1,
        "episode": 1,
        "firstaired": "2008-01-20",
        "playcount": 0,
    }
    directory.add_menu_item(title="1x01 Pilot", path="plugin://ex/ep1", info=ep_info, isFolder=False)
    vtag = kodi_env.directory_items[-1][2].getVideoInfoTag()
    assert vtag.calls["tvshowtitle"] == "Breaking Bad"
    assert vtag.calls["season"] == 1
    assert vtag.calls["episode"] == 1
    assert vtag.calls["mediatype"] == "episode"

    song_info = {
        "type": "song",
        "title": "One Summer's Day",
        "artist": ["Joe Hisaishi"],
        "album": "Spirited Away OST",
        "track": 1,
        "disc": 1,
        "duration": 189,
        "genre": ["Soundtrack"],
        "year": 2001,
    }
    directory.add_menu_item(title="One Summer's Day", path="musicdb://songs/1", info=song_info, isFolder=False)
    mtag = kodi_env.directory_items[-1][2].getMusicInfoTag()
    assert mtag.calls["title"] == "One Summer's Day"
    assert mtag.calls["artist"] == "Joe Hisaishi"
    assert mtag.calls["album"] == "Spirited Away OST"
    assert mtag.calls["track"] == 1
    assert mtag.calls["genres"] == ["Soundtrack"]


def test_directory_library_paths_and_kanso_studio_icon_pack(kodi_env):
    from resources.lib.common import directory

    assert directory.make_library_path("video", "tvshow", 42) == "videodb://tvshows/titles/42"
    assert directory.make_library_path("music", "album", 7) == "musicdb://albums/7/"
    assert directory.make_library_path("music", "artist", 3) == "musicdb://artists/3/"
    assert directory.make_library_path("video", "tvshow", -1) == ""

    studio_info = {"type": "studio", "label": "Studio Ghibli", "file": "videodb://movies/studios/1/"}
    directory.add_menu_item(title="Studio Ghibli", path="videodb://movies/studios/1/", info=studio_info, isFolder=True)
    li = kodi_env.directory_items[-1][2]
    assert "resource.images.studios.kanso.white" in li.art.get("icon", "")


# ---------------------------------------------------------------------------
# 2. Settings & Utils Tests
# ---------------------------------------------------------------------------


def test_utils_memory_parsing_json_and_pil_art(kodi_env):
    from resources.lib.common import utils

    kodi_env.infolabels["System.FreeMemory"] = "768 MB"
    assert utils.parse_free_memory_mb() == pytest.approx(768.0)

    kodi_env.infolabels["System.FreeMemory"] = "1.5 GB"
    assert utils.parse_free_memory_mb() == pytest.approx(1536.0)

    kodi_env.infolabels["System.FreeMemory"] = "unavailable"
    assert utils.parse_free_memory_mb(default=512.0) == pytest.approx(512.0)

    # JSON safe default (non-mutating {}) & custom fallback & roundtrip
    missing_path = os.path.join(utils.get_addon_data(), "missing.json")
    assert utils.read_json(missing_path) == {}
    assert utils.read_json(missing_path, default=[]) == []

    good_path = os.path.join(utils.get_addon_data(), "empty.json")
    utils.write_json(good_path, {"ok": True})
    assert utils.read_json(good_path) == {"ok": True}

    # PIL tinting produces cached PNG icon
    art = utils.get_art("folder", color="#ccad72")
    assert art["icon"].endswith(".png")
    assert os.path.exists(kodi_env.translate_path(art["icon"]))


# ---------------------------------------------------------------------------
# 3. Cache Tests (including widget_id=None regression fix & daemon notify)
# ---------------------------------------------------------------------------


def test_cache_and_update_handles_none_widget_id_and_daemon_notify(kodi_env):
    from resources.lib.common import cache
    from resources.lib.common import utils

    payload_state = {"items": [{"label": "Movie A", "file": "plugin://ex/a", "type": "movie"}]}

    def fake_rpc(req):
        if req["method"] == "Files.GetDirectory":
            return {"result": {"files": list(payload_state["items"])}}
        return None

    kodi_env.jsonrpc_handler = fake_rpc

    # Regression: widget_id=None must NOT crash with AssertionError
    widgets = cache.cache_and_update("plugin://ex/popular", None, None)
    assert isinstance(widgets, list)

    # Identical payload returns [] (no unnecessary refresh); changed payload returns affected widget IDs
    assert cache.cache_and_update("plugin://ex/popular", "wid-123", None) == []
    payload_state["items"].append({"label": "Movie B", "file": "plugin://ex/b", "type": "movie"})
    widgets2 = cache.cache_and_update("plugin://ex/popular", "wid-123", None)
    assert "wid-123" in widgets2

    # Cache file exists and holds the returned JSON-RPC directory payload
    path_hash = cache.path2hash("plugin://ex/popular")
    cache_file = os.path.join(utils.get_addon_data(), f"{path_hash}.cache")
    cached = utils.read_json(cache_file)
    assert cached["result"]["files"][0]["label"] == "Movie A"

    # clear_cache(target) removes targeted cache files without touching unrelated files
    cache.clear_cache(path_hash)
    assert not os.path.exists(kodi_env.translate_path(cache_file))


# ---------------------------------------------------------------------------
# 4. Manage, Refresh, Edit, Menu & Router Tests
# ---------------------------------------------------------------------------


def test_manage_group_widget_lifecycle_and_choose_paths_cancel(kodi_env):
    from resources.lib import manage
    from resources.lib import refresh
    from resources.lib.common import utils

    group_def = {
        "label": "My Anime Widgets",
        "type": "widget",
        "paths": [],
        "id": "my_anime_widgets-1000",
        "art": utils.get_art("folder-sync"),
        "version": "1.0.0",
    }
    manage.write_path(group_def)
    manage.write_path(
        group_def,
        path_def={
            "label": "Trending Anime",
            "content": "tvshows",
            "file": {"file": "plugin://plugin.video.kanso/trending", "filetype": "directory"},
            "target": "widget",
            "id": "path-1",
            "version": "1.0.0",
        },
    )
    manage.write_path(
        group_def,
        path_def={
            "label": "Popular Movies",
            "content": "movies",
            "file": {"file": "plugin://plugin.video.kanso/movies", "filetype": "directory"},
            "target": "widget",
            "id": "path-2",
            "version": "1.0.0",
        },
    )

    loaded = manage.get_group_by_id("my_anime_widgets-1000")
    assert len(loaded["paths"]) == 2

    # Regression: single-select cancel (-1) must return -1, never wrap to paths[-1]
    kodi_env.dialog_responses["select"] = -1
    assert manage.choose_paths("Choose", loaded["paths"], indices=True, single=True) == -1

    # Initialize cycling widget and rotate it via refresh.refresh()
    wdef = manage.initialize(loaded, "next", "widget-alpha", keep=[0, 1])
    assert wdef["path"] == "path-1"

    refresh.refresh("widget-alpha", force=True, single=True)
    updated_wdef = manage.get_widget_by_id("widget-alpha")
    assert updated_wdef["path"] == "path-2"
    assert "kanso.autowidget-widget-alpha-refresh" in kodi_env.window_props


def test_refresh_service_daemon_workers_and_dedup(kodi_env):
    from resources.lib import refresh
    from resources.lib.common import cache

    # Low-end detection (< 500 MB) spawns 1 daemon worker; normal (>= 500 MB) spawns 4
    kodi_env.infolabels["System.FreeMemory"] = "1024 MB"
    svc = refresh.RefreshService(start_loop=False)
    try:
        assert svc.low_end is False
        assert len(svc._workers) == 4
        assert all(t.daemon for t in svc._workers)
        assert kodi_env.window_props.get("kanso.context.autowidget") == "true"

        # Notification enqueues onto OrderedSetQueue
        ok = svc.onNotification(
            cache.NOTIFY_SENDER,
            "AutoWidget.UpdateCache",
            json.dumps(["abc12", "plugin://ex/list", "wid-1"]),
        )
        assert ok is True

        # tick() aborts immediately when abort_requested is True
        kodi_env.abort_requested = True
        assert list(svc.tick(step=0.1, max_secs=10)) == []
    finally:
        kodi_env.abort_requested = True

    # Deduplication logic (prefer_episodes)
    kodi_env.abort_requested = False
    titles = [{"type": "tvshow", "label": "Breaking Bad", "imdbnumber": "tt0903747", "showtitle": "Breaking Bad"}]
    ep = {"type": "episode", "label": "Pilot", "imdbnumber": "tt0903747", "showtitle": "Breaking Bad"}
    # prefer_episodes=True replaces the show with the episode (not treated as duplicate)
    kodi_env.settings["widgets.prefer_episodes"] = "true"
    assert refresh.is_duplicate(ep, titles) is False
    # Second identical show is treated as duplicate
    show_dup = {"type": "tvshow", "label": "Breaking Bad", "imdbnumber": "tt0903747", "showtitle": "Breaking Bad"}
    assert refresh.is_duplicate(show_dup, [show_dup]) is True


def test_menu_tools_xsp_precedence_and_router_dispatch(kodi_env):
    from resources.lib import menu
    from resources.lib.common import router

    # Tools menu contains Import from Legacy AutoWidget (#30167)
    kodi_env.directory_items.clear()
    router.dispatch(1, "mode=tools")
    urls = [item[1] for item in kodi_env.directory_items]
    assert any("mode=import_legacy" in u for u in urls)
    assert all("plugin.program.autowidget" not in u for u in urls)
    assert kodi_env.directory_end[-1] == (1, True, False, True)

    # _is_page_item recognizes Next Page / Previous Page cleanly
    assert menu._is_page_item("[B]Next Page (2)[/B]", next=True) is True
    assert menu._is_page_item("Regular Movie Title", next=True) is False
    assert menu._is_page_item("Previous Page", next=False) is True


def test_edit_dialog_cancel_safety(kodi_env):
    from resources.lib import edit
    from resources.lib import manage
    from resources.lib.common import utils

    group_def = {
        "label": "Sample Group",
        "type": "shortcut",
        "paths": [
            {
                "label": "[B]Path One[/B]",
                "file": {"file": "plugin://ex/1", "filetype": "directory", "art": {}},
                "id": "p1",
                "target": "shortcut",
                "version": "1.0.0",
            }
        ],
        "id": "sample_group-1",
        "art": utils.get_art("folder-shortcut"),
        "version": "1.0.0",
    }
    manage.write_path(group_def)

    # Cancel (-1) must NOT remove the group or crash
    kodi_env.dialog_responses["select"] = -1
    edit.edit_dialog("sample_group-1")
    assert manage.get_group_by_id("sample_group-1") is not None


# ---------------------------------------------------------------------------
# 5. Backup, Zip-Slip Protection & Legacy AutoWidget Migration Tests
# ---------------------------------------------------------------------------


def test_backup_zip_slip_guard_and_legacy_url_rewrite(kodi_env):
    from resources.lib import backup
    from resources.lib.common import utils

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("../../outside_escape.group", '{"bad": true}')
        z.writestr("/etc/passwd.group", '{"bad": true}')
        z.writestr(
            "my_group.group",
            json.dumps({
                "id": "my_group",
                "label": "Migrated",
                "paths": [{"file": {"file": "plugin://plugin.program.autowidget/?mode=group&group=my_group"}}],
            }),
        )

    restored = backup.restore_from_zip_bytes(buf.getvalue(), [".group"], overwrite=False, rewrite_legacy=True)
    assert restored == 1

    dest = os.path.join(utils.get_addon_data(), "my_group.group")
    data = utils.read_json(dest)
    assert data["paths"][0]["file"]["file"] == "plugin://plugin.autowidget.kanso/?mode=group&group=my_group"
    assert not os.path.exists(os.path.join(kodi_env.tmp_path, "outside_escape.group"))


def test_import_from_legacy_autowidget(kodi_env):
    from resources.lib import backup
    from resources.lib.common import utils

    legacy_dir = kodi_env.translate_path("special://profile/addon_data/plugin.program.autowidget/")
    os.makedirs(legacy_dir, exist_ok=True)
    with open(os.path.join(legacy_dir, "old.group"), "w", encoding="utf-8") as f:
        json.dump(
            {
                "id": "old",
                "label": "Old Group",
                "paths": [{"file": {"file": "plugin://plugin.program.autowidget/?mode=path&group=old"}}],
            },
            f,
        )
    with open(os.path.join(legacy_dir, "old.widget"), "w", encoding="utf-8") as f:
        json.dump({"id": "w1", "group": "old", "action": "static", "path": "p1"}, f)

    count = backup.import_from_legacy(confirm=False)
    assert count == 2

    migrated = utils.read_json(os.path.join(utils.get_addon_data(), "old.group"))
    assert migrated["paths"][0]["file"]["file"] == "plugin://plugin.autowidget.kanso/?mode=path&group=old"
    assert utils.read_json(os.path.join(utils.get_addon_data(), "old.widget"))["id"] == "w1"


# ---------------------------------------------------------------------------
# 6. Manifest, Settings v1 Schema, Localization & AST Guardrail Tests
# ---------------------------------------------------------------------------


def test_addon_xml_and_settings_v1_schema_parity():
    addon_xml = os.path.join(REPO_ROOT, "addon.xml")
    root = ET.parse(addon_xml).getroot()
    assert root.attrib["id"] == "plugin.autowidget.kanso"
    assert root.attrib["name"] == "Kanso AutoWidget"
    assert root.attrib["provider-name"] == "Kanso Project"

    imports = {imp.attrib["addon"]: imp.attrib.get("version", "") for imp in root.findall("./requires/import")}
    assert "xbmc.python" in imports
    assert "script.module.pil" in imports
    assert "script.module.six" not in imports
    assert "plugin.video.kanso" not in imports

    provides = root.find("./extension[@point='xbmc.python.pluginsource']/provides").text
    assert "audio" in provides.split()
    assert "music" not in provides.split()

    meta = root.find("./extension[@point='xbmc.addon.metadata']")
    news = meta.find("news").text or ""
    assert len(news) < 1500
    assets = meta.find("assets")
    assert assets.find("poster") is None
    for child in assets:
        assert os.path.exists(os.path.join(REPO_ROOT, child.text)), f"Missing asset {child.text}"

    # Validate settings.xml v1 and cross-check every string ID against en_gb/strings.po
    settings_xml = os.path.join(REPO_ROOT, "resources", "settings.xml")
    sroot = ET.parse(settings_xml).getroot()
    assert sroot.attrib.get("version") == "1"

    po_path = os.path.join(REPO_ROOT, "resources", "language", "resource.language.en_gb", "strings.po")
    with open(po_path, "r", encoding="utf-8") as fh:
        po_text = fh.read()
    po_ids = set(re.findall(r'msgctxt "#(\d+)"', po_text))
    assert len(po_ids) >= 200

    defined_setting_ids = set()
    for elem in sroot.iter():
        for attr in ("label", "help"):
            val = elem.attrib.get(attr, "")
            if val.isdigit():
                assert val in po_ids, f"Missing string ID {val} in strings.po"
        if elem.tag == "heading" and (elem.text or "").isdigit():
            assert elem.text in po_ids, f"Missing heading string ID {elem.text} in strings.po"
        if elem.tag == "setting" and "id" in elem.attrib:
            defined_setting_ids.add(elem.attrib["id"])
            if elem.attrib["id"] == "icons.studios":
                assert elem.findtext("default") == "resource.images.studios.kanso.white"

    # Every setting ID referenced in production Python code must exist in settings.xml
    code_setting_ids = set()
    for dirpath, _, filenames in os.walk(os.path.join(REPO_ROOT, "resources", "lib")):
        for fn in filenames:
            if not fn.endswith(".py"):
                continue
            with open(os.path.join(dirpath, fn), "r", encoding="utf-8") as fh:
                src = fh.read()
            for match in re.finditer(r'(?:get|set)_setting(?:_bool|_int|_float|_string)?\(\s*["\']([a-z0-9_.]+)["\']', src):
                code_setting_ids.add(match.group(1))
    assert len(code_setting_ids) >= 15
    missing = code_setting_ids - defined_setting_ids
    assert not missing, f"Settings referenced in code but missing in settings.xml: {missing}"


def test_all_language_packs_have_zero_duplicate_ids():
    lang_root = os.path.join(REPO_ROOT, "resources", "language")
    po_files = []
    for entry in sorted(os.listdir(lang_root)):
        p = os.path.join(lang_root, entry, "strings.po")
        if os.path.isfile(p):
            po_files.append(p)
    assert len(po_files) >= 12
    for p in po_files:
        with open(p, "r", encoding="utf-8") as fh:
            text = fh.read()
        ids = re.findall(r'msgctxt "#(\d+)"', text)
        assert len(ids) == len(set(ids)), f"Duplicate string IDs in {p}"


def test_ast_kodi22_and_python3_guardrails():
    forbidden_imports = {"six", "cgi", "pipes", "imghdr", "sunau"}
    py_files = []
    for root_dir, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "tests", ".pytest_cache")]
        for fn in files:
            if fn.endswith(".py"):
                py_files.append(os.path.join(root_dir, fn))

    assert len(py_files) >= 15, f"Expected >= 15 production .py files, scanned {len(py_files)}"

    for path in py_files:
        with open(path, "r", encoding="utf-8") as fh:
            src = fh.read()
        tree = ast.parse(src, filename=path)

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in forbidden_imports, f"Forbidden import {alias.name} in {path}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in forbidden_imports, f"Forbidden import {node.module} in {path}"
            elif isinstance(node, ast.ExceptHandler):
                assert node.type is not None, f"Bare except: in {path}:{node.lineno}"
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    assert node.func.id != "print", f"print() call in {path}:{node.lineno}"
                elif isinstance(node.func, ast.Attribute):
                    # Allow xbmcvfs.translatePath and utils.translatePath; forbid removed xbmc.translatePath
                    if node.func.attr == "translatePath":
                        is_allowed = isinstance(node.func.value, ast.Name) and node.func.value.id in ("xbmcvfs", "utils")
                        assert is_allowed, f"Deprecated translatePath call in {path}:{node.lineno}"
                    elif node.func.attr in ("setInfo", "addStreamInfo"):
                        raise AssertionError(f"Deprecated Kodi API {node.func.attr}() in {path}:{node.lineno}")
                    elif node.func.attr == "Thread":
                        has_daemon = any(kw.arg == "daemon" for kw in node.keywords)
                        assert has_daemon, f"threading.Thread without daemon=True in {path}:{node.lineno}"
                    elif node.func.attr == "sleep" and isinstance(node.func.value, ast.Name):
                        if node.func.value.id == "time" and node.args and isinstance(node.args[0], ast.Constant):
                            assert float(node.args[0].value) <= 0.5, f"Blocking time.sleep > 0.5s in {path}:{node.lineno}"
                        if node.func.value.id == "xbmc" and node.args and isinstance(node.args[0], ast.Constant):
                            assert int(node.args[0].value) <= 500, f"Blocking xbmc.sleep > 500ms in {path}:{node.lineno}"
            elif isinstance(node, ast.Attribute):
                assert node.attr != "LOGNOTICE", f"Removed xbmc.LOGNOTICE in {path}:{node.lineno}"

        # No hardcoded plugin.program.autowidget runtime URLs
        for lineno, line in enumerate(src.splitlines(), 1):
            if "plugin.program.autowidget" in line:
                assert (
                    "LEGACY_ADDON_ID" in line or '"""' in line or "#" in line
                ), f"Hardcoded legacy addon ID in {path}:{lineno}: {line}"
