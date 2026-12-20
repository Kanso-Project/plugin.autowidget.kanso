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

    # Low-end detection (< 500 MB) spawns 1 daemon worker; normal (>= 500 MB) spawns 2 balanced workers
    kodi_env.infolabels["System.FreeMemory"] = "1024 MB"
    svc = refresh.RefreshService(start_loop=False)
    try:
        assert svc.low_end is False
        assert len(svc._workers) == 2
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

    # Low-end spawns 1 worker
    kodi_env.abort_requested = False
    kodi_env.infolabels["System.FreeMemory"] = "320 MB"
    svc_low = refresh.RefreshService(start_loop=False)
    try:
        assert svc_low.low_end is True
        assert len(svc_low._workers) == 1
    finally:
        kodi_env.abort_requested = True

    # Deduplication logic (prefer_episodes)
    kodi_env.abort_requested = False
    titles = [{"type": "tvshow", "label": "Breaking Bad", "imdbnumber": "tt0903747", "showtitle": "Breaking Bad"}]
    ep = {"type": "episode", "label": "Pilot", "imdbnumber": "tt0903747", "showtitle": "Breaking Bad", "season": 1, "episode": 1}
    # prefer_episodes=True keeps episode (not treated as duplicate of parent show)
    kodi_env.settings["widgets.prefer_episodes"] = "true"
    assert refresh.is_duplicate(ep, titles) is False
    # Second identical show is treated as duplicate
    show_dup = {"type": "tvshow", "label": "Breaking Bad", "imdbnumber": "tt0903747", "showtitle": "Breaking Bad"}
    assert refresh.is_duplicate(show_dup, [show_dup]) is True
    # Regression: two DIFFERENT TV shows with empty showtitle="" MUST NOT collide!
    show_a = {"type": "tvshow", "label": "Frieren", "title": "Frieren", "showtitle": ""}
    show_b = {"type": "tvshow", "label": "Dandadan", "title": "Dandadan", "showtitle": ""}
    assert refresh.is_duplicate(show_b, [show_a]) is False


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


# ---------------------------------------------------------------------------
# 7. v1.1.0 Regression, Even-Quota Dedup-First Merge, SWR & Context Menu Tests
# ---------------------------------------------------------------------------


def test_merged_tvshows_empty_showtitle_even_quota_dedup_first(kodi_env):
    """Reproduce exact 10.13.0.16 5-list Kanso Trending Merged scenario (empty showtitle)."""
    from resources.lib import manage
    from resources.lib import menu
    from resources.lib.common import cache
    from resources.lib.common import utils

    # Create a Trending group with 5 Kanso TV-show Trending paths (last path has content=None)
    group_id = "trending-test"
    path_specs = [
        ("p1", "Trending Last Year", "plugin://plugin.video.kanso/trending_last_year", "tvshows"),
        ("p2", "Trending This Year", "plugin://plugin.video.kanso/trending_this_year", "tvshows"),
        ("p3", "Trending Last Season", "plugin://plugin.video.kanso/trending_last_season", "tvshows"),
        ("p4", "Trending This Season", "plugin://plugin.video.kanso/trending_this_season", "tvshows"),
        ("p5", "All Time Trending", "plugin://plugin.video.kanso/all_time_trending", None),
    ]
    group_def = {
        "id": group_id,
        "label": "Trending",
        "type": "widget",
        "cache_ttl": 30,
        "paths": [
            {
                "id": pid,
                "label": lbl,
                "content": ctype,
                "target": "widget",
                "file": {"file": url, "filetype": "directory"},
            }
            for pid, lbl, url, ctype in path_specs
        ],
    }
    manage.write_path(group_def)
    widget_id = "wid-trending-merged"
    manage.initialize(group_def, "merged", widget_id, keep=[0, 1, 2, 3, 4])

    # Pre-populate 5 caches: 5 shared overlapping shows + 25 unique shows per list (with showtitle="") + Next Page
    for list_idx, (_pid, _lbl, url, _ctype) in enumerate(path_specs):
        items = []
        # 5 overlapping shows across all lists (must be deduped BEFORE hitting the 60-item cap!)
        for s in range(5):
            items.append({
                "type": "tvshow",
                "label": f"Shared Hit Show {s}",
                "title": f"Shared Hit Show {s}",
                "showtitle": "",
                "filetype": "directory",
                "file": f"plugin://plugin.video.kanso/show/shared_{s}",
                "uniqueid": {"anilist": f"shared_{s}"},
            })
        # 25 unique shows per list (empty showtitle="" just like real Kodi Files.GetDirectory!)
        for u in range(25):
            items.append({
                "type": "tvshow",
                "label": f"List{list_idx+1} Unique Show {u}",
                "title": f"List{list_idx+1} Unique Show {u}",
                "showtitle": "",
                "filetype": "directory",
                "file": f"plugin://plugin.video.kanso/show/l{list_idx+1}_{u}",
                "uniqueid": {"anilist": f"l{list_idx+1}_{u}"},
            })
        # Trailing Next Page item (must not count against 60-item cap)
        items.append({
            "type": "unknown",
            "label": "Next Page (2)",
            "filetype": "directory",
            "file": f"{url}?page=2",
        })
        cache.cache_expiry(url, widget_id, add={"result": {"files": items}}, group_ttl_minutes=30)

    # 1. Interleaved (default) with merged_limit=60 -> exactly 60 unique shows, 12 evenly per list
    kodi_env.settings["widgets.merge_order"] = "0"
    kodi_env.settings["widgets.merged_limit"] = "60"
    kodi_env.directory_items.clear()
    ok, cat, ctype = menu.merged_path(group_id, widget_id)
    assert ok is True
    assert cat == "Trending"
    assert ctype == "tvshows"  # Preserved despite trailing path having content=None
    assert len(kodi_env.directory_items) == 60

    rendered_labels = [li.label for _, _, li, _ in kodi_env.directory_items]
    assert len(set(rendered_labels)) == 60  # Zero duplicates!
    # Every item carries autoGroup for zero-click Refresh AutoWidget Group
    assert all(li.props.get("autoGroup") == group_id for _, _, li, _ in kodi_env.directory_items)
    # First 5 items come 1 from each of the 5 lists (interleaved!)
    first_five_sources = [li.props.get("autoLabel") for _, _, li, _ in kodi_env.directory_items[:5]]
    assert len(set(first_five_sources)) == 5
    # Even distribution: 12 unique items contributed by each of the 5 lists
    from collections import Counter
    counts = Counter(li.props.get("autoLabel") for _, _, li, _ in kodi_env.directory_items)
    assert all(c == 12 for c in counts.values()), f"Expected even 12 per list, got {counts}"

    # 2. Sequential order with merged_limit=60 still gives 60 unique items evenly distributed
    kodi_env.settings["widgets.merge_order"] = "1"
    kodi_env.directory_items.clear()
    menu.merged_path(group_id, widget_id)
    assert len(kodi_env.directory_items) == 60
    seq_counts = Counter(li.props.get("autoLabel") for _, _, li, _ in kodi_env.directory_items)
    assert all(c == 12 for c in seq_counts.values()), f"Expected even 12 in sequential, got {seq_counts}"

    # Verify compact cache JSON was written with zero leftover .tmp files
    addon_data_real = kodi_env.translate_path(utils.get_addon_data())
    assert not any(".tmp." in fn for fn in os.listdir(addon_data_real))


def test_swr_preserves_cache_on_error_and_respects_per_group_ttl(kodi_env):
    """Stale-While-Revalidate always displays cache on expiry and never wipes good cache on error."""
    import time as _time
    from resources.lib import refresh
    from resources.lib.common import cache
    from resources.lib.common import utils

    url = "plugin://plugin.video.kanso/trending_swr"
    wid = "wid-swr-1"
    good_payload = {
        "result": {
            "files": [
                {"type": "tvshow", "label": "Cached Anime 1", "title": "Cached Anime 1", "file": "plugin://k/1"},
                {"type": "tvshow", "label": "Cached Anime 2", "title": "Cached Anime 2", "file": "plugin://k/2"},
            ]
        }
    }
    cache.cache_expiry(url, wid, add=good_payload, group_ttl_minutes=60)
    path_hash = cache.path2hash(url)

    # Verify per-group TTL (60m = 3600s) overrides global 15m setting
    assert cache.get_effective_ttl_seconds(60) == 3600
    assert cache.get_effective_ttl_seconds(0) == 900  # 15m global default

    # Backdate history entry so cache is expired (> 60m old)
    hist_path = os.path.join(utils.get_addon_data(), f"{path_hash}.history")
    hist = utils.read_json(hist_path)
    hist["history"][-1][0] = _time.time() - 7200
    utils.write_json(hist_path, hist, compact=True)

    # Reading expired cache MUST immediately return the 2 cached items (never blank/Loading)
    files, _ = refresh.get_files_list(url, "Trending", wid, background=True, group_ttl_minutes=60)
    assert [f["label"] for f in files] == ["Cached Anime 1", "Cached Anime 2"]

    # Transient upstream error MUST NOT overwrite or delete the last-good cache on disk!
    cache.cache_expiry(url, wid, add={"error": {"message": "upstream timeout"}}, group_ttl_minutes=60)
    cache.cache_expiry(url, wid, add={"result": {"files": []}}, group_ttl_minutes=60)
    files_after_err, _ = refresh.get_files_list(url, "Trending", wid, background=True, group_ttl_minutes=60)
    assert [f["label"] for f in files_after_err] == ["Cached Anime 1", "Cached Anime 2"]


def test_context_refresh_group_order_and_zero_videoinfoscanner(kodi_env):
    """Verify Refresh AutoWidget Group context menu placement, SWR group refresh, and zero UpdateLibrary spam."""
    from resources.lib import edit
    from resources.lib import manage
    from resources.lib import refresh
    from resources.lib.common import cache

    # 1. addon.xml places context_refresh_group.py directly below context_add.py
    root = ET.parse(os.path.join(REPO_ROOT, "addon.xml")).getroot()
    ctx_items = [el.attrib["library"] for el in root.findall("./extension[@point='kodi.context.item']/menu/item")]
    assert ctx_items[0] == "context_add.py"
    assert ctx_items[1] == "context_refresh_group.py"

    # 2. Refresh Widget context item is now visible on static & merged widgets too
    refresh_single_el = root.find("./extension[@point='kodi.context.item']/menu/item[@library='context_refresh_single.py']")
    vis = refresh_single_el.findtext("visible") or ""
    assert "static" not in vis and "merged" not in vis

    # 3. refresh_group() keeps existing cache intact, bumps targeted widget property, and emits ZERO UpdateLibrary
    group_def = {
        "id": "grp-refresh",
        "label": "Anime Lists",
        "type": "widget",
        "cache_ttl": 45,
        "paths": [
            {"id": "p1", "label": "List 1", "file": {"file": "plugin://ex/l1", "filetype": "directory"}},
            {"id": "p2", "label": "List 2", "file": {"file": "plugin://ex/l2", "filetype": "directory"}},
        ],
    }
    manage.write_path(group_def)
    wid = "wid-grp-merged"
    manage.initialize(group_def, "merged", wid, keep=[0, 1])
    cache.cache_expiry("plugin://ex/l1", wid, add={"result": {"files": [{"label": "A", "type": "tvshow"}]}})
    cache.cache_expiry("plugin://ex/l2", wid, add={"result": {"files": [{"label": "B", "type": "tvshow"}]}})

    kodi_env.builtins.clear()
    queued = refresh.refresh_group("grp-refresh", notify=True)
    assert queued == 2
    assert f"kanso.autowidget-{wid}-refresh" in kodi_env.window_props
    assert not any("UpdateLibrary" in b for b in kodi_env.builtins)
    # Existing caches MUST still be intact during SWR refresh!
    h1 = cache.path2hash("plugin://ex/l1")
    h2 = cache.path2hash("plugin://ex/l2")
    assert os.path.exists(kodi_env.translate_path(os.path.join(kodi_env.profile_dir, f"{h1}.cache")))
    assert os.path.exists(kodi_env.translate_path(os.path.join(kodi_env.profile_dir, f"{h2}.cache")))

    # 4. clear_cache(widget_id=wid) clears ALL caches of a merged widget
    cache.clear_cache(target=h1, widget_id=wid)
    assert not os.path.exists(kodi_env.translate_path(os.path.join(kodi_env.profile_dir, f"{h1}.cache")))
    assert not os.path.exists(kodi_env.translate_path(os.path.join(kodi_env.profile_dir, f"{h2}.cache")))

    # 5. Edit options expose cache_ttl on groups and human-readable path labels + merge_order + item_limit on merged widgets
    grp_opts = edit._get_options(manage.get_group_by_id("grp-refresh"))
    assert any("cache_ttl" in str(o) and "45m" in str(o) for o in grp_opts)

    w_opts = edit._get_widget_options(manage.get_widget_by_id(wid))
    joined_w = "\n".join(str(o) for o in w_opts)
    assert "List 1, List 2" in joined_w
    assert "merge_order" in joined_w
    assert "item_limit" in joined_w


def test_v111_never_deletes_widgets_on_startup_or_pops_modal_on_home(kodi_env):
    """Regression for 10.13.0.16 v1.1.0 upgrade: service startup must NEVER wipe .widget files or pop modal on Home."""
    from resources.lib import manage
    from resources.lib import menu
    from resources.lib import refresh
    from resources.lib.common import cache

    group_def = {
        "id": "trending-persist",
        "label": "Trending",
        "type": "widget",
        "paths": [
            {"id": "p1", "label": "List 1", "file": {"file": "plugin://ex/1", "filetype": "directory"}},
            {"id": "p2", "label": "List 2", "file": {"file": "plugin://ex/2", "filetype": "directory"}},
        ],
    }
    manage.write_path(group_def)
    wid = "wid-must-survive"
    manage.initialize(group_def, "merged", wid, keep=[0, 1])

    # 1. RefreshService startup with zero readable skin XMLs MUST NOT delete wid
    svc = refresh.RefreshService(start_loop=False)
    try:
        assert manage.get_widget_by_id(wid) is not None
    finally:
        kodi_env.abort_requested = True
        svc.cleanup()
        assert svc.player is None

    # 2. Active Widgets & fail-safe manual clean MUST NOT delete wid when skin refs are unreadable
    kodi_env.abort_requested = False
    menu.active_widgets_menu()
    assert manage.get_widget_by_id(wid) is not None
    assert manage.clean(notify=False, all=False) == 0
    assert manage.get_widget_by_id(wid) is not None

    # 3. Even if a merged .widget file is missing while rendering on Home, NEVER pop dialog.multiselect!
    os.remove(kodi_env.translate_path(os.path.join(kodi_env.profile_dir, f"{wid}.widget")))
    multiselect_called = {"count": 0}

    def fail_if_modal(*args, **kwargs):
        multiselect_called["count"] += 1
        raise AssertionError("Modal Choose Paths to Merge must NEVER open on Home screen!")

    kodi_env.dialog_responses["multiselect"] = fail_if_modal
    kodi_env.conditions["Window.IsVisible(home)"] = True
    cache.cache_expiry("plugin://ex/1", wid, add={"result": {"files": [{"label": "Show 1", "type": "tvshow"}]}})
    cache.cache_expiry("plugin://ex/2", wid, add={"result": {"files": [{"label": "Show 2", "type": "tvshow"}]}})

    kodi_env.directory_items.clear()
    menu.merged_path("trending-persist", wid)
    assert multiselect_called["count"] == 0
    assert len(kodi_env.directory_items) == 2
    assert manage.get_widget_by_id(wid) is not None


# ---------------------------------------------------------------------------
# 8. v1.2.0 Upstream Issue Fixes & Feature Pack Tests (All 13 Issues)
# ---------------------------------------------------------------------------


def test_v120_home_guard_static_and_cycling_widgets(kodi_env):
    """#157: path_menu() on Home auto-initializes missing static/cycling widgets without modal pickers."""
    from resources.lib import manage
    from resources.lib import menu
    from resources.lib.common import cache

    group_def = {
        "id": "grp-home-guard",
        "label": "Movies",
        "type": "widget",
        "paths": [
            {"id": "p1", "label": "Popular", "file": {"file": "plugin://ex/pop", "filetype": "directory"}},
            {"id": "p2", "label": "Top Rated", "file": {"file": "plugin://ex/top", "filetype": "directory"}},
        ],
    }
    manage.write_path(group_def)

    def fail_modal(*args, **kwargs):
        raise AssertionError("Modal dialog must NEVER pop on Home screen!")

    kodi_env.dialog_responses["select"] = fail_modal
    kodi_env.dialog_responses["multiselect"] = fail_modal
    kodi_env.conditions["Window.IsVisible(home)"] = True
    cache.cache_expiry("plugin://ex/pop", "wid-static-1", add={"result": {"files": [{"label": "Film A", "type": "movie"}]}})

    # Static auto-init on Home
    kodi_env.directory_items.clear()
    menu.path_menu("grp-home-guard", "static", "wid-static-1")
    w_static = manage.get_widget_by_id("wid-static-1")
    assert w_static is not None and w_static["action"] == "static" and w_static["path"] == "p1"
    assert [li.label for _, _, li, _ in kodi_env.directory_items] == ["Film A"]

    # Cycling auto-init on Home
    kodi_env.directory_items.clear()
    menu.path_menu("grp-home-guard", "cycling", "wid-cycle-1")
    w_cycle = manage.get_widget_by_id("wid-cycle-1")
    assert w_cycle is not None and w_cycle["action"] == "next"
    assert w_cycle["cycle_paths"] == ["p1", "p2"]
    assert [li.label for _, _, li, _ in kodi_env.directory_items] == ["Film A"]


def test_v120_pvr_shortcuts_and_quoted_playmedia(kodi_env):
    """#155 & #152: PVR sections route to native PVR windows; PlayMedia quotes URLs with commas/spaces."""
    from resources.lib import manage
    from resources.lib import menu

    group_def = {
        "id": "grp-pvr-media",
        "label": "Shortcuts",
        "type": "shortcut",
        "paths": [
            {"id": "pvr-guide", "label": "TV Guide", "target": "shortcut", "file": {"file": "pvr://guide/tv/", "filetype": "directory"}},
            {"id": "pvr-chans", "label": "TV Channels", "target": "shortcut", "file": {"file": "pvr://channels/tv/All channels/", "filetype": "directory"}},
            {"id": "pvr-rec", "label": "Recordings", "target": "shortcut", "file": {"file": "pvr://recordings/tv/active/", "filetype": "directory"}},
            {"id": "pvr-play", "label": "BBC One", "target": "shortcut", "file": {"file": "pvr://channels/tv/All/bbc1.pvr", "filetype": "file"}},
            {"id": "radio-guide", "label": "Radio Guide", "target": "shortcut", "file": {"file": "pvr://guide/radio/", "filetype": "directory"}},
            {
                "id": "movie-comma",
                "label": "Movie with Comma",
                "target": "shortcut",
                "content": "movies",
                "file": {"file": "plugin://plugin.video.kanso/play?title=One, Two&id=9", "filetype": "file", "type": "movie"},
            },
        ],
    }
    manage.write_path(group_def)

    expected = {
        "pvr-guide": "ActivateWindow(TVGuide)",
        "pvr-chans": 'ActivateWindow(TVChannels,"pvr://channels/tv/All channels/",return)',
        "pvr-rec": 'ActivateWindow(TVRecordings,"pvr://recordings/tv/active/",return)',
        "pvr-play": 'PlayMedia("pvr://channels/tv/All/bbc1.pvr")',
        "radio-guide": "ActivateWindow(RadioGuide)",
        "movie-comma": 'PlayMedia("plugin://plugin.video.kanso/play?title=One, Two&id=9")',
    }
    for pid, want in expected.items():
        kodi_env.builtins.clear()
        menu.call_path(pid)
        assert kodi_env.builtins[-1] == want


def test_v120_copy_path_reports_exact_copied_count_excluding_playable(kodi_env):
    """#144: _copy_path() skips playable items and reports only the actual copied count."""
    from resources.lib import add
    from resources.lib import manage

    group_def = {"id": "grp-clone-dest", "label": "Cloned Menu", "type": "shortcut", "paths": []}
    manage.write_path(group_def)

    def fake_rpc(req):
        if req["method"] == "Files.GetDirectory":
            return {
                "result": {
                    "files": [
                        {"label": "Genres", "file": "plugin://ex/genres", "filetype": "directory", "type": "unknown"},
                        {"label": "Years", "file": "plugin://ex/years", "filetype": "directory", "type": "unknown"},
                        {"label": "Playable Movie 1", "file": "plugin://ex/m1", "filetype": "file", "type": "movie"},
                        {"label": "Playable Episode 1", "file": "plugin://ex/e1", "filetype": "file", "type": "episode"},
                        {"label": "Playable Song 1", "file": "plugin://ex/s1", "filetype": "file", "type": "song"},
                    ]
                }
            }
        return None

    kodi_env.jsonrpc_handler = fake_rpc
    # _group_dialog options: [0: Create New Shortcut Group, 1: Cloned Menu] -> pick index 1
    kodi_env.dialog_responses["select"] = 1
    kodi_env.dialog_responses["notifications"].clear()

    copied = add._copy_path(
        {"target": "shortcut", "file": {"file": "plugin://ex/menu", "filetype": "directory"}},
        copy_type="clone",
    )
    assert copied == 2
    saved = manage.get_group_by_id("grp-clone-dest")
    assert len(saved["paths"]) == 2
    # Notification message must say "2", NOT "5"!
    assert any("2" in msg and "5" not in msg for _, msg, _, _ in kodi_env.dialog_responses["notifications"])


def test_v120_sort_items_and_deterministic_seeded_random(kodi_env):
    """#80 & #47: sort_items handles all sort modes and seeded random stays identical until seed rotates."""
    from resources.lib import menu

    sample = [
        {"label": "[B]Zelda[/B]", "title": "Zelda", "year": 2019, "rating": 7.5, "dateadded": "2024-01-01"},
        {"label": "Alpha", "title": "Alpha", "year": 2024, "rating": 9.1, "dateadded": "2026-05-01"},
        {"label": "Middle", "title": "Middle", "year": 2021, "rating": 8.4, "dateadded": "2025-03-10"},
        {"label": "Beta", "title": "Beta", "year": 2020, "rating": 6.2, "dateadded": "2023-07-01"},
    ]

    assert [i["title"] for i in menu.sort_items(sample, "title_asc")] == ["Alpha", "Beta", "Middle", "Zelda"]
    assert [i["title"] for i in menu.sort_items(sample, "title_desc")] == ["Zelda", "Middle", "Beta", "Alpha"]
    assert [i["title"] for i in menu.sort_items(sample, "year_desc")] == ["Alpha", "Middle", "Beta", "Zelda"]
    assert [i["title"] for i in menu.sort_items(sample, "year_asc")] == ["Zelda", "Beta", "Middle", "Alpha"]
    assert [i["title"] for i in menu.sort_items(sample, "rating_desc")] == ["Alpha", "Middle", "Zelda", "Beta"]
    assert [i["title"] for i in menu.sort_items(sample, "date_desc")] == ["Alpha", "Middle", "Zelda", "Beta"]

    # Deterministic seeded random: identical across repeated calls with same seed, rotates on new seed
    big = [{"title": f"Item {i}"} for i in range(25)]
    run1 = [i["title"] for i in menu.sort_items(big, "random", seed="wid1:100")]
    run2 = [i["title"] for i in menu.sort_items(big, "random", seed="wid1:100")]
    run3 = [i["title"] for i in menu.sort_items(big, "random", seed="wid1:200")]
    assert run1 == run2
    assert run1 != run3


def test_v120_proactive_expiry_sweep_oldest_first_and_idle_guard(kodi_env):
    """#135: get_expired_active_paths() returns oldest-expired active caches; service skips while playing."""
    import time as _time
    from resources.lib import manage
    from resources.lib import refresh
    from resources.lib.common import cache
    from resources.lib.common import utils

    group_def = {
        "id": "grp-sweep",
        "label": "Sweep",
        "type": "widget",
        "paths": [
            {"id": "p1", "label": "Oldest", "file": {"file": "plugin://ex/oldest", "filetype": "directory"}},
            {"id": "p2", "label": "NewerExpired", "file": {"file": "plugin://ex/newer", "filetype": "directory"}},
            {"id": "p3", "label": "Fresh", "file": {"file": "plugin://ex/fresh", "filetype": "directory"}},
        ],
    }
    manage.write_path(group_def)
    manage.initialize(group_def, "merged", "wid-sweep", keep=[0, 1, 2])

    now = _time.time()
    for url, age_secs in (
        ("plugin://ex/oldest", 7200),
        ("plugin://ex/newer", 3600),
        ("plugin://ex/fresh", 60),
    ):
        cache.cache_expiry(url, "wid-sweep", add={"result": {"files": [{"label": "X", "type": "movie"}]}})
        h = cache.path2hash(url)
        hp = os.path.join(utils.get_addon_data(), f"{h}.history")
        hd = utils.read_json(hp)
        hd["history"][-1][0] = now - age_secs
        utils.write_json(hp, hd, compact=True)

    expired = cache.get_expired_active_paths(max_items=4)
    assert [p for _, p, _ in expired] == ["plugin://ex/oldest", "plugin://ex/newer"]

    svc = refresh.RefreshService(start_loop=False)
    try:
        # While playing video, sweep MUST NOT queue
        svc.player._playing = True
        assert svc._sweep_expired_caches() == 0

        # Immediately after playback stops, post-playback grace holds the sweep
        svc.player._playing = False
        assert svc._sweep_expired_caches() == 0

        # Once post-playback grace elapses and Kodi is idle, sweep enqueues the 2 expired paths
        svc._last_playback_end_mono = _time.monotonic() - 20.0
        assert svc._sweep_expired_caches() == 2
    finally:
        kodi_env.abort_requested = True
        svc.cleanup()


def test_v120_per_widget_paging_overrides_and_local_virtual_paging(kodi_env):
    """#45 & #133: Per-widget show_next/paged overrides & zero-network local Virtual Paging."""
    from resources.lib import manage
    from resources.lib import menu
    from resources.lib import refresh
    from resources.lib.common import cache

    group_def = {
        "id": "grp-vp",
        "label": "Big Unpaged List",
        "type": "widget",
        "paths": [
            {"id": "p1", "label": "All 75", "file": {"file": "plugin://ex/big75", "filetype": "directory"}},
        ],
    }
    manage.write_path(group_def)
    wdef = manage.initialize(group_def, "static", "wid-vp", keep=0)
    wdef["page_size"] = 25
    wdef["sort_by"] = "random"
    wdef["sort_seed"] = 424242
    wdef["show_next"] = 1
    manage.save_path_details(wdef)

    items = [{"label": f"Movie {i:02d}", "title": f"Movie {i:02d}", "type": "movie", "file": f"plugin://ex/m/{i}"} for i in range(75)]
    cache.cache_expiry("plugin://ex/big75", "wid-vp", add={"result": {"files": items}})

    # Page 0: 25 items + Next Page (virtual_next), zero Previous Page
    kodi_env.jsonrpc_calls.clear()
    kodi_env.directory_items.clear()
    menu.path_menu("grp-vp", "static", "wid-vp")
    assert len(kodi_env.directory_items) == 26
    assert "target=virtual_next" in kodi_env.directory_items[-1][1]
    page0_labels = [li.label for _, _, li, _ in kodi_env.directory_items[:25]]

    # Advance to Page 1 via update_path("wid-vp", "virtual_next"): zero Files.GetDirectory RPC calls!
    refresh.update_path("wid-vp", "virtual_next")
    kodi_env.directory_items.clear()
    menu.path_menu("grp-vp", "static", "wid-vp")
    assert len(kodi_env.directory_items) == 27  # Previous + 25 + Next
    assert "target=virtual_prev" in kodi_env.directory_items[0][1]
    assert "target=virtual_next" in kodi_env.directory_items[-1][1]
    page1_labels = [li.label for _, _, li, _ in kodi_env.directory_items[1:26]]
    # Deterministic seeded random guarantees ZERO overlap between page 0 and page 1!
    assert set(page0_labels).isdisjoint(set(page1_labels))
    assert not any(c.get("method") == "Files.GetDirectory" for c in kodi_env.jsonrpc_calls)

    # Per-widget show_next = 0 suppresses Next Page even when global setting is 1
    wdef2 = manage.get_widget_by_id("wid-vp")
    wdef2["show_next"] = 0
    manage.save_path_details(wdef2)
    kodi_env.directory_items.clear()
    menu.path_menu("grp-vp", "static", "wid-vp")
    assert not any("target=virtual_next" in u for _, u, _, _ in kodi_env.directory_items)


def test_v120_hide_unhide_shortcuts_and_paths(kodi_env):
    """#119: Hidden paths are excluded on Home & merged widgets, but shown with (Hidden) in Group Editor."""
    from resources.lib import manage
    from resources.lib import menu
    from resources.lib.common import cache

    group_def = {
        "id": "grp-hide",
        "label": "Mixed Group",
        "type": "widget",
        "paths": [
            {"id": "p-vis", "label": "Visible List", "file": {"file": "plugin://ex/vis", "filetype": "directory"}},
            {"id": "p-hid", "label": "Secret List", "file": {"file": "plugin://ex/hid", "filetype": "directory"}},
        ],
    }
    manage.write_path(group_def)
    assert manage.toggle_path_hidden("grp-hide", "p-hid") is True

    # Home view hides p-hid completely
    kodi_env.conditions["Window.IsMedia"] = False
    kodi_env.conditions["Window.IsVisible(home)"] = True
    kodi_env.directory_items.clear()
    menu.group_menu("grp-hide")
    home_labels = [li.label for _, _, li, _ in kodi_env.directory_items]
    assert "Visible List" in home_labels
    assert not any("Secret List" in lbl for lbl in home_labels)

    # Group Editor (media window) shows p-hid marked (Hidden) with Unhide context item
    kodi_env.conditions["Window.IsMedia"] = True
    kodi_env.directory_items.clear()
    menu.group_menu("grp-hide")
    editor_items = {li.label: li for _, _, li, _ in kodi_env.directory_items}
    hidden_matches = [lbl for lbl in editor_items if "Secret List" in lbl and "Hidden" in lbl]
    assert len(hidden_matches) == 1
    cm_labels = [lbl for lbl, _ in editor_items[hidden_matches[0]].cm]
    assert "Unhide" in cm_labels

    # Merged widget excludes hidden path items
    kodi_env.conditions["Window.IsMedia"] = False
    kodi_env.conditions["Window.IsVisible(home)"] = True
    manage.initialize(manage.get_group_by_id("grp-hide"), "merged", "wid-hide-m", keep=[0, 1])
    cache.cache_expiry("plugin://ex/vis", "wid-hide-m", add={"result": {"files": [{"label": "Public Movie", "type": "movie"}]}})
    cache.cache_expiry("plugin://ex/hid", "wid-hide-m", add={"result": {"files": [{"label": "Hidden Movie", "type": "movie"}]}})
    kodi_env.directory_items.clear()
    menu.merged_path("grp-hide", "wid-hide-m")
    assert [li.label for _, _, li, _ in kodi_env.directory_items] == ["Public Movie"]


def test_v120_common_path_presets(kodi_env):
    """#20: apply_path_preset() populates file, filetype, and window cleanly for Kodi/PVR/built-in presets."""
    from resources.lib import edit

    path_def = {"label": "Shortcut", "file": {"file": "", "filetype": "file"}, "window": "videos"}
    # Find Live TV Guide preset
    tv_guide_idx = next(i for i, p in enumerate(edit.COMMON_PATH_PRESETS) if p[0] == "Live TV Guide")
    edit.apply_path_preset(path_def, tv_guide_idx)
    assert path_def["file"]["file"] == "pvr://guide/tv/"
    assert path_def["file"]["filetype"] == "directory"
    assert path_def["window"] == "tvguide"

    # Find Update Video Library built-in preset
    upd_idx = next(i for i, p in enumerate(edit.COMMON_PATH_PRESETS) if p[0] == "Update Video Library")
    edit.apply_path_preset(path_def, upd_idx)
    assert path_def["file"]["file"] == "UpdateLibrary(video)"
    assert path_def["file"]["filetype"] == "file"


def test_v120_shortcut_subgroups_and_cycle_protection(kodi_env):
    """#156/#158/#28: Subgroups render as navigable folders and BFS guard rejects direct & indirect cycles."""
    from resources.lib import add
    from resources.lib import manage
    from resources.lib import menu

    for gid, lbl in (("grp-a", "Root Shortcuts"), ("grp-b", "Child Shortcuts"), ("grp-c", "Grandchild")):
        manage.write_path({"id": gid, "label": lbl, "type": "shortcut", "paths": []})

    # Link A -> B and B -> C
    assert add.link_subgroup("grp-a", "grp-b") is not None
    assert add.link_subgroup("grp-b", "grp-c") is not None

    # Direct cycle (A -> A) and indirect cycle (C -> A) MUST be rejected!
    assert manage.would_create_cycle("grp-a", "grp-a") is True
    assert manage.would_create_cycle("grp-c", "grp-a") is True
    assert add.link_subgroup("grp-c", "grp-a") is None

    # Rendering grp-a exposes Child Shortcuts as isFolder=True navigating to mode=group&group=grp-b
    kodi_env.conditions["Window.IsMedia"] = True
    kodi_env.directory_items.clear()
    menu.group_menu("grp-a")
    sub_items = [item for item in kodi_env.directory_items if "mode=group&group=grp-b" in item[1]]
    assert len(sub_items) == 1
    assert sub_items[0][3] is True  # isFolder=True
    assert any("action=add_subgroup" in u for _, u, _, _ in kodi_env.directory_items)


def test_v120_auto_sync_exploded_group_preserves_custom_edits(kodi_env):
    """#34: sync_exploded_group() adds new folders, removes gone synced folders, keeps edits & manual paths."""
    from resources.lib import manage
    from resources.lib import refresh

    group_def = {
        "id": "grp-exploded",
        "label": "Genres",
        "type": "widget",
        "source_path": "plugin://plugin.video.kanso/genres",
        "synced": True,
        "paths": [
            {
                "id": "p-action",
                "label": "My Custom Action Label",
                "_synced": True,
                "file": {"file": "plugin://plugin.video.kanso/genres/action", "filetype": "directory", "art": {"icon": "custom.png"}},
            },
            {
                "id": "p-removed",
                "label": "Old Genre",
                "_synced": True,
                "file": {"file": "plugin://plugin.video.kanso/genres/old", "filetype": "directory"},
            },
            {
                "id": "p-manual",
                "label": "Manually Added",
                "file": {"file": "plugin://plugin.video.kanso/my_favorites", "filetype": "directory"},
            },
        ],
    }
    manage.write_path(group_def)

    def fake_rpc(req):
        if req["method"] == "Files.GetDirectory":
            return {
                "result": {
                    "files": [
                        {"label": "Action", "file": "plugin://plugin.video.kanso/genres/action", "filetype": "directory"},
                        {"label": "Sci-Fi", "file": "plugin://plugin.video.kanso/genres/scifi", "filetype": "directory"},
                    ]
                }
            }
        return None

    kodi_env.jsonrpc_handler = fake_rpc
    added, removed = refresh.sync_exploded_group("grp-exploded")
    assert (added, removed) == (1, 1)

    updated = manage.get_group_by_id("grp-exploded")
    by_url = {p["file"]["file"]: p for p in updated["paths"]}
    # Existing edited path kept its custom label & art!
    assert by_url["plugin://plugin.video.kanso/genres/action"]["label"] == "My Custom Action Label"
    assert by_url["plugin://plugin.video.kanso/genres/action"]["file"]["art"]["icon"] == "custom.png"
    # New upstream folder was added with _synced=True
    assert "plugin://plugin.video.kanso/genres/scifi" in by_url
    assert by_url["plugin://plugin.video.kanso/genres/scifi"]["_synced"] is True
    # Disappeared synced folder was removed
    assert "plugin://plugin.video.kanso/genres/old" not in by_url
    # User's manual path was untouched
    assert "plugin://plugin.video.kanso/my_favorites" in by_url


# ---------------------------------------------------------------------------
# 9. v1.2.1 Per-Group Hide Watched & Live 10.13.0.16 Log Regressions
# ---------------------------------------------------------------------------


def test_v121_per_group_hide_watched_override_single_and_merged(kodi_env):
    """Per-group hide_watched (default / true / false) overrides global widgets.hide_watched."""
    from resources.lib import edit
    from resources.lib import manage
    from resources.lib import menu
    from resources.lib.common import cache

    group_def = {
        "id": "grp-watch-override",
        "label": "Trending",
        "type": "widget",
        "hide_watched": "true",
        "paths": [
            {"id": "p1", "label": "List 1", "file": {"file": "plugin://ex/hw1", "filetype": "directory"}},
            {"id": "p2", "label": "List 2", "file": {"file": "plugin://ex/hw2", "filetype": "directory"}},
        ],
    }
    manage.write_path(group_def)
    manage.initialize(group_def, "static", "wid-hw-static", keep=0)
    manage.initialize(group_def, "merged", "wid-hw-merged", keep=[0, 1])

    cache.cache_expiry(
        "plugin://ex/hw1",
        "wid-hw-static",
        add={
            "result": {
                "files": [
                    {"label": "Watched Show", "title": "Watched Show", "type": "tvshow", "playcount": 1},
                    {"label": "Unwatched Show", "title": "Unwatched Show", "type": "tvshow", "playcount": 0},
                ]
            }
        },
    )
    cache.cache_expiry(
        "plugin://ex/hw2",
        "wid-hw-merged",
        add={
            "result": {
                "files": [
                    {"label": "Watched Movie", "title": "Watched Movie", "type": "movie", "playcount": 2},
                    {"label": "Fresh Movie", "title": "Fresh Movie", "type": "movie", "playcount": 0},
                ]
            }
        },
    )

    # Global hide_watched = false, Group hide_watched = "true" -> hides watched in BOTH static & merged!
    kodi_env.settings["widgets.hide_watched"] = "false"
    kodi_env.directory_items.clear()
    menu.path_menu("grp-watch-override", "static", "wid-hw-static")
    assert [li.label for _, _, li, _ in kodi_env.directory_items] == ["Unwatched Show"]

    kodi_env.directory_items.clear()
    menu.merged_path("grp-watch-override", "wid-hw-merged")
    assert {li.label for _, _, li, _ in kodi_env.directory_items} == {"Unwatched Show", "Fresh Movie"}

    # Global hide_watched = true, Group hide_watched = "false" (e.g. Watch History) -> keeps watched!
    kodi_env.settings["widgets.hide_watched"] = "true"
    grp = manage.get_group_by_id("grp-watch-override")
    grp["hide_watched"] = "false"
    manage.write_path(grp)

    kodi_env.directory_items.clear()
    menu.path_menu("grp-watch-override", "static", "wid-hw-static")
    assert [li.label for _, _, li, _ in kodi_env.directory_items] == ["Watched Show", "Unwatched Show"]

    kodi_env.directory_items.clear()
    menu.merged_path("grp-watch-override", "wid-hw-merged")
    assert len(kodi_env.directory_items) == 4

    # Edit Group exposes hide_watched and formats "default" with global state
    grp["hide_watched"] = "default"
    opts = [str(o) for o in edit._get_options(grp)]
    assert any("hide_watched" in o and "Default (Enabled)" in o for o in opts)

    # Selecting "Disabled" (index 2) updates hide_watched to "false"
    kodi_env.dialog_responses["select"] = 2
    assert edit._get_value(grp, "hide_watched") == "false"


def test_v121_service_shutdown_safety_inflight_dedup_and_ft_formatting(kodi_env):
    """Regressions from 10.13.0.16 logs: cleanup() AttributeError, duplicate in-flight scrapes, negative ft()."""
    from resources.lib import refresh
    from resources.lib.common import cache
    from resources.lib.common import utils

    # 1. Negative duration formats cleanly as -0:14:51 instead of "-1 day, 23:45:09"
    assert utils.ft(-891) == "-0:14:51"
    assert utils.ft(900) == "0:15:00"

    # 2. RefreshService shutdown safety + in-flight duplicate queue suppression
    svc = refresh.RefreshService(start_loop=False)
    try:
        # Simulate path already in-flight -> duplicate onNotification MUST NOT enqueue a second copy!
        svc._in_flight_hashes.add("deadbeef1234")
        before_q = svc.queue.qsize()
        ok = svc.onNotification(
            cache.NOTIFY_SENDER,
            "queue",
            json.dumps(["deadbeef1234", "plugin://ex/trending", "wid-1"]),
        )
        assert ok is True
        assert svc.queue.qsize() == before_q
        svc._in_flight_hashes.discard("deadbeef1234")

        # Cleanup sets svc.player = None; flushing refreshes MUST NOT raise AttributeError
        svc._pending_refresh_widgets.add("wid-1")
        svc.cleanup()
        assert svc.player is None
        assert svc._is_playing_video() is False
        svc._flush_pending_refreshes(force=True)  # Must succeed cleanly without raising
    finally:
        kodi_env.abort_requested = True
        svc.cleanup()


def test_v122_show_last_refresh_time_global_and_per_group(kodi_env):
    """Global widgets.show_refresh_time & per-Group show_refresh_time display refresh timestamps."""
    from resources.lib import edit
    from resources.lib import manage
    from resources.lib import menu
    from resources.lib.common import cache

    group_a = {
        "id": "grp-rt-on",
        "label": "Trending",
        "type": "widget",
        "show_refresh_time": "true",
        "paths": [
            {"id": "p1", "label": "This Season", "file": {"file": "plugin://ex/rt1", "filetype": "directory"}},
        ],
    }
    group_b = {
        "id": "grp-rt-off",
        "label": "Watch History",
        "type": "widget",
        "show_refresh_time": "false",
        "paths": [
            {"id": "p2", "label": "History", "file": {"file": "plugin://ex/rt2", "filetype": "directory"}},
        ],
    }
    manage.write_path(group_a)
    manage.write_path(group_b)
    manage.initialize(group_a, "merged", "wid-rt-merged", keep=[0])
    manage.initialize(group_a, "static", "wid-rt-static", keep=0)
    manage.initialize(group_b, "static", "wid-rt-off", keep=0)

    cache.cache_expiry("plugin://ex/rt1", "wid-rt-merged", add={"result": {"files": [{"label": "Show 1", "type": "tvshow"}]}})
    cache.cache_expiry("plugin://ex/rt2", "wid-rt-off", add={"result": {"files": [{"label": "Show 2", "type": "tvshow"}]}})

    # Global OFF, group_a = "true" -> Trending shows "- Updated ...", Watch History does NOT
    kodi_env.settings["widgets.show_refresh_time"] = "false"
    kodi_env.directory_items.clear()
    menu.my_groups_menu()
    group_titles = [li.label for _, _, li, _ in kodi_env.directory_items]
    assert any(t.startswith("Trending (1) - Updated ") for t in group_titles)
    assert any(t == "Watch History (1)" for t in group_titles)

    # Merged widget category, autoGroupLabel, autoLastRefresh & window property carry refresh time
    kodi_env.directory_items.clear()
    ok, cat, _ = menu.merged_path("grp-rt-on", "wid-rt-merged")
    assert ok is True
    assert cat.startswith("Trending - Updated ")
    li = kodi_env.directory_items[0][2]
    assert li.props["autoGroupLabel"].startswith("Trending - Updated ")
    assert li.props.get("autoLastRefresh")
    assert kodi_env.window_props.get("kanso.autowidget-wid-rt-merged-last_refresh") == li.props["autoLastRefresh"]

    # Static widget category & autoLabel carry refresh time when enabled on group
    kodi_env.directory_items.clear()
    _, cat_static, _ = menu.path_menu("grp-rt-on", "static", "wid-rt-static")
    assert cat_static.startswith("This Season - Updated ")
    assert kodi_env.directory_items[0][2].props["autoLabel"].startswith("This Season - Updated ")

    # Global ON, group_b = "false" -> group_b explicitly suppresses refresh time!
    kodi_env.settings["widgets.show_refresh_time"] = "true"
    kodi_env.directory_items.clear()
    _, cat_off, _ = menu.path_menu("grp-rt-off", "static", "wid-rt-off")
    assert cat_off == "History"

    # Active Widgets shows refresh time on group_a widgets and omits it on group_b
    kodi_env.directory_items.clear()
    menu.active_widgets_menu()
    aw_titles = [li.label for _, _, li, _ in kodi_env.directory_items]
    assert any("Trending - Updated " in t for t in aw_titles)
    assert all("Watch History - Updated " not in t for t in aw_titles)

    # Edit Group exposes show_refresh_time formatted with global default and updates cleanly
    grp_edit = manage.get_group_by_id("grp-rt-on")
    grp_edit["show_refresh_time"] = "default"
    opts = [str(o) for o in edit._get_options(grp_edit)]
    assert any("show_refresh_time" in o and "Default (Enabled)" in o for o in opts)
    kodi_env.dialog_responses["select"] = 1  # Enabled -> "true"
    assert edit._get_value(grp_edit, "show_refresh_time") == "true"

    # Unchanged cache_and_update does not force needless poster reload; live title property updates in-place
    kodi_env.jsonrpc_handler = lambda req: (
        {"result": {"files": [{"label": "Show 1", "type": "tvshow"}]}}
        if req.get("method") == "Files.GetDirectory"
        else None
    )
    assert cache.cache_and_update("plugin://ex/rt1", "wid-rt-merged", None) == []
    assert kodi_env.window_props.get("kanso.autowidget-wid-rt-merged-title", "").startswith("Trending - Updated ")


def test_v123_live_dynamic_homescreen_widget_titles(kodi_env):
    """Widget creation emits live $INFO[Window(10000).Property(...)] titles that update dynamically."""
    from resources.lib import manage
    from resources.lib import menu
    from resources.lib import refresh
    from resources.lib.common import cache

    group_def = {
        "id": "grp-live-title",
        "label": "Trending",
        "type": "widget",
        "show_refresh_time": "default",
        "paths": [
            {"id": "p1", "label": "This Season", "file": {"file": "plugin://ex/live1", "filetype": "directory"}},
        ],
    }
    manage.write_path(group_def)

    # 1. Skin Settings dialog picker: my_groups_menu omits static baked timestamp;
    #    _create_action_items emits distinct UUIDs with live $INFO[Window(10000).Property(...)] titles
    kodi_env.settings["widgets.show_refresh_time"] = "true"
    cache.cache_expiry("plugin://ex/live1", "wid-seed", add={"result": {"files": [{"label": "Show A", "type": "tvshow"}]}})

    kodi_env.conditions["Window.IsMedia"] = False
    kodi_env.infolabels["Window.Property(xmlfile)"] = "DialogSelect.xml"
    kodi_env.directory_items.clear()
    menu.my_groups_menu()
    assert any(li.label == "Trending (1)" for _, _, li, _ in kodi_env.directory_items)

    kodi_env.directory_items.clear()
    menu.group_menu("grp-live-title")
    action_items = [item for item in kodi_env.directory_items if "mode=path&action=" in item[1]]
    assert len(action_items) == 3
    labels = [li.label for _, _, li, _ in action_items]
    assert labels == ["Trending (Static)", "Trending (Cycling)", "Trending (Merged)"]
    seen_ids = set()
    for _, url, li, _ in action_items:
        assert "$INFO[" not in li.label
        # Distinct widget IDs per action URL
        m_id = [part.split("=", 1)[1] for part in url.split("?", 1)[1].split("&") if part.startswith("id=")]
        assert len(m_id) == 1 and m_id[0]
        seen_ids.add(m_id[0])
    assert len(seen_ids) == 3

    # Also verify plain readable action labels in normal Kodi media browsing (_window == "media")
    kodi_env.conditions["Window.IsMedia"] = True
    kodi_env.infolabels["Window.Property(xmlfile)"] = "MyPrograms.xml"
    kodi_env.directory_items.clear()
    menu.group_menu("grp-live-title")
    media_action_labels = [li.label for _, url, li, _ in kodi_env.directory_items if "mode=path&action=" in url]
    assert media_action_labels == ["Trending (Static)", "Trending (Cycling)", "Trending (Merged)"]

    # 2. Once widget is created, toggling show_refresh_time updates Window(10000) title property LIVE!
    manage.initialize(group_def, "merged", "wid-live-merged", keep=[0])
    kodi_env.settings["widgets.show_refresh_time"] = "false"
    refresh.sync_all_widget_title_properties()
    assert kodi_env.window_props["kanso.autowidget-wid-live-merged-title"] == "Trending"

    # Toggle global setting ON -> RefreshService.onSettingsChanged() updates Home title immediately!
    kodi_env.settings["widgets.show_refresh_time"] = "true"
    svc = refresh.RefreshService(start_loop=False)
    try:
        assert kodi_env.window_props["kanso.autowidget-wid-live-merged-title"].startswith("Trending - Updated ")
        # Merged widget autoLabel also reflects live group title + timestamp for skins using autoLabel
        kodi_env.infolabels["Window.Property(xmlfile)"] = "Home.xml"
        kodi_env.conditions["Window.IsVisible(home)"] = True
        kodi_env.directory_items.clear()
        menu.merged_path("grp-live-title", "wid-live-merged")
        assert kodi_env.directory_items[0][2].props["autoLabel"].startswith("Trending - Updated ")

        # Toggle OFF -> flips back cleanly to "Trending"
        kodi_env.settings["widgets.show_refresh_time"] = "false"
        svc.onSettingsChanged()
        assert kodi_env.window_props["kanso.autowidget-wid-live-merged-title"] == "Trending"
    finally:
        kodi_env.abort_requested = True
        svc.cleanup()


# ---------------------------------------------------------------------------
# 10. v1.3.0 Instant Cache Display, Reusable Invoker & Coalescing Tests
# ---------------------------------------------------------------------------


def test_v130_reuselanguageinvoker_batched_items_and_lazy_imports(kodi_env):
    """v1.3.0 enables reuselanguageinvoker, batches addDirectoryItems with offscreen ListItems, and lazy-loads PIL."""
    import threading
    from resources.lib import manage
    from resources.lib.common import router
    from resources.lib.common import utils

    # 1. addon.xml declares version >= 1.3.0 (or channel-suffixed 1.x.y.omega/piers.N) and reuselanguageinvoker=true
    root = ET.parse(os.path.join(REPO_ROOT, "addon.xml")).getroot()
    assert re.match(r"^1\.(?:[3-9]|\d{2,})\.\d+(?:\.(omega|piers)\.\d+)?$", root.attrib["version"])
    assert root.findtext("./extension[@point='xbmc.addon.metadata']/reuselanguageinvoker") == "true"

    # 2. Lazy PIL import: default white icons must NOT trigger _PIL_CHECKED; custom color does
    assert utils._PIL_CHECKED is False
    white_art = utils.get_art("folder", color="white")
    assert white_art["icon"].endswith("folder.png")
    assert utils._PIL_CHECKED is False
    tinted_art = utils.get_art("folder", color="#336699")
    assert tinted_art["icon"].endswith(".png")
    assert utils._PIL_CHECKED is True

    # 3. Single addDirectoryItems() batch per dispatch + concurrent handle isolation
    manage.write_path(
        {
            "id": "grp-batch",
            "label": "Batch Group",
            "type": "widget",
            "paths": [
                {"id": "p1", "label": "List 1", "file": {"file": "plugin://ex/b1", "filetype": "directory"}},
            ],
        }
    )
    kodi_env.directory_items.clear()
    kodi_env.directory_batch_calls.clear()
    router.dispatch(77, "mode=tools")
    assert any(h == 77 and count == total and count >= 8 for h, count, total in kodi_env.directory_batch_calls)
    assert all(li.offscreen is True for h, _, li, _ in kodi_env.directory_items if h == 77)

    # Concurrent router dispatches on separate threads must keep handles strictly isolated
    errors = []

    def _run_route(handle, query):
        try:
            router.dispatch(handle, query)
        except Exception as exc:
            errors.append(exc)

    kodi_env.directory_items.clear()
    kodi_env.directory_batch_calls.clear()
    t1 = threading.Thread(target=_run_route, args=(101, "mode=tools"))
    t2 = threading.Thread(target=_run_route, args=(102, ""))
    t1.start()
    t2.start()
    t1.join(timeout=5)
    t2.join(timeout=5)
    assert not errors
    h101_items = [x for x in kodi_env.directory_items if x[0] == 101]
    h102_items = [x for x in kodi_env.directory_items if x[0] == 102]
    assert len(h101_items) >= 8
    assert len(h102_items) == 3


def test_v130_startup_no_double_reload_settle_window_and_per_widget_coalesce(kodi_env):
    """v1.3.0 eliminates startup double-reloads, settles Home loads, and coalesces per widget until drain."""
    import time as _time
    from resources.lib import manage
    from resources.lib import refresh
    from resources.lib.common import cache

    group_def = {
        "id": "grp-v130",
        "label": "Merged Anime",
        "type": "widget",
        "paths": [
            {"id": "p1", "label": "L1", "file": {"file": "plugin://ex/m1", "filetype": "directory"}},
            {"id": "p2", "label": "L2", "file": {"file": "plugin://ex/m2", "filetype": "directory"}},
        ],
    }
    manage.write_path(group_def)
    manage.initialize(group_def, "merged", "wid-merged-v130", keep=[0, 1])
    manage.initialize(group_def, "static", "wid-static-v130", keep=0)

    # 1. RefreshService startup must NOT trigger container reload; onSettingsChanged() MUST
    kodi_env.window_props.clear()
    svc = refresh.RefreshService(start_loop=False)
    try:
        assert "kanso.autowidget-wid-merged-v130-refresh" not in kodi_env.window_props
        assert "kanso.autowidget-wid-static-v130-refresh" not in kodi_env.window_props

        svc.onSettingsChanged()
        assert "kanso.autowidget-wid-merged-v130-refresh" in kodi_env.window_props
        assert "kanso.autowidget-wid-static-v130-refresh" in kodi_env.window_props

        # 2. Non-forced refresh_paths skips bumping unchanged static/merged widgets
        kodi_env.window_props.clear()
        refresh.refresh_paths(notify=False, force=False)
        assert "kanso.autowidget-wid-merged-v130-refresh" not in kodi_env.window_props
        assert "kanso.autowidget-wid-static-v130-refresh" not in kodi_env.window_props

        # Forced refresh_paths DOES bump all widgets
        refresh.refresh_paths(notify=False, force=True)
        assert "kanso.autowidget-wid-merged-v130-refresh" in kodi_env.window_props

        # 3. _wait_for_home_settle() returns promptly when settled and clears expired burst timestamps
        svc._service_start_mono = _time.monotonic() - 60.0
        svc._startup_settle_secs = 0.0
        svc._burst_start_mono = _time.monotonic() - 30.0
        svc._last_queue_push_mono = _time.monotonic() - 30.0
        assert svc._wait_for_home_settle() is True
        assert svc._last_queue_push_mono is None
        assert svc._burst_start_mono is None

        # 4. Per-widget coalescing: hold wid-merged while p2 is still queued, flush wid-static immediately
        kodi_env.conditions["Window.IsVisible(home)"] = True
        svc.queue.put(("h2", "plugin://ex/m2", "wid-merged-v130"))
        assert svc.queue.pending_widget_ids() == {"wid-merged-v130"}

        svc._pending_refresh_widgets.update({"wid-merged-v130", "wid-static-v130"})
        svc._pending_widget_since["wid-merged-v130"] = _time.monotonic()
        svc._pending_widget_since["wid-static-v130"] = _time.monotonic()
        kodi_env.window_props.clear()

        flushed = svc._flush_pending_refreshes(force=False)
        assert flushed == ["wid-static-v130"]
        assert "kanso.autowidget-wid-static-v130-refresh" in kodi_env.window_props
        assert "kanso.autowidget-wid-merged-v130-refresh" not in kodi_env.window_props

        # Drain queued item and move into _in_flight_widgets -> STILL held until in-flight finishes
        svc.queue.get()
        svc._in_flight_widgets["h2"] = {"wid-merged-v130"}
        assert svc._flush_pending_refreshes(force=False) == []
        svc._in_flight_widgets.pop("h2", None)

        flushed2 = svc._flush_pending_refreshes(force=False)
        assert flushed2 == ["wid-merged-v130"]
        assert "kanso.autowidget-wid-merged-v130-refresh" in kodi_env.window_props

        # Verify cache.push_cache_queue honors preloaded history_data without redundant disk reads
        cache.push_cache_queue("plugin://ex/m1", widget_id="wid-merged-v130", history_data={"history": [], "widgets": []})
        h1_path = os.path.join(kodi_env.profile_dir, f"{cache.path2hash('plugin://ex/m1')}.history")
        assert os.path.exists(h1_path)
    finally:
        kodi_env.abort_requested = True
        svc.cleanup()


def test_post_playback_quiet_grace_defers_widget_refreshes_between_binge_episodes(kodi_env):
    """Ending playback triggers a quiet grace window so consecutive binge episode handoffs aren't contended."""
    import time as _time
    from resources.lib import refresh

    svc = refresh.RefreshService(start_loop=False)
    try:
        svc._post_playback_grace_secs = 15.0
        assert svc._in_post_playback_grace() is False
        assert svc._should_defer_for_playback() is False

        # Player.stopped() notifies monitor and opens the quiet grace window
        svc.player.onPlayBackEnded()
        assert svc._last_playback_end_mono is not None
        assert svc._in_post_playback_grace() is True
        assert svc._should_defer_for_playback() is True

        # Proactive expiry sweep pauses cleanly during post-playback grace
        assert svc._sweep_expired_caches(max_items=4) == 0

        # Once the grace window elapses, deferral clears cleanly
        svc._last_playback_end_mono = _time.monotonic() - 20.0
        assert svc._in_post_playback_grace() is False
        assert svc._last_playback_end_mono is None
        assert svc._should_defer_for_playback() is False
    finally:
        kodi_env.abort_requested = True
        svc.cleanup()


def test_playback_exit_edge_arms_grace_window_before_delayed_callback(kodi_env):
    """isPlayingVideo() True -> False arms the 15s grace window immediately before Kodi dispatches onPlayBackEnded."""
    from unittest.mock import patch
    from resources.lib import refresh

    svc = refresh.RefreshService(start_loop=False)
    try:
        svc._post_playback_grace_secs = 15.0
        playing = [True]

        with patch.object(svc, "_is_playing_video", side_effect=lambda: playing[0]):
            # While video is actively playing, worker polls record active playback
            assert svc._should_defer_for_playback() is True
            assert svc._was_playing_video is True
            assert svc._last_playback_end_mono is None

            # CVideoPlayer exits (isPlayingVideo() flips False) BEFORE Kodi fires onPlayBackEnded
            playing[0] = False
            assert svc._should_defer_for_playback() is True
            assert svc._was_playing_video is False
            armed_at = svc._last_playback_end_mono
            assert armed_at is not None
            assert svc._in_post_playback_grace() is True

            # Subsequent worker polls stay deferred throughout the grace window
            assert svc._should_defer_for_playback() is True

            # Delayed onPlayBackEnded arriving seconds later must not extend an active grace window
            svc.player.onPlayBackEnded()
            assert svc._last_playback_end_mono == armed_at

            # Starting the next episode primes _was_playing_video immediately
            svc.player.onPlayBackStarted()
            assert svc._was_playing_video is True

            # Disabling grace (0s) clears deferral cleanly on exit edge
            svc._post_playback_grace_secs = 0.0
            svc._last_playback_end_mono = None
            assert svc._should_defer_for_playback() is False
            assert svc._was_playing_video is False
    finally:
        kodi_env.abort_requested = True
        svc.cleanup()


def test_path_plugin_host_extraction():
    from resources.lib import refresh

    assert refresh._path_plugin_host("plugin://plugin.video.alpha/trending?page=1") == "plugin.video.alpha"
    assert refresh._path_plugin_host("  PLUGIN://Plugin.Video.Beta/list  ") == "plugin.video.beta"
    assert refresh._path_plugin_host("videodb://movies/titles/") == ""
    assert refresh._path_plugin_host("special://profile/playlists/video/") == ""
    assert refresh._path_plugin_host("") == ""
    assert refresh._path_plugin_host(None) == ""


def test_ordered_set_queue_pop_first_matching_skips_blocked_items():
    from resources.lib import refresh

    q = refresh.OrderedSetQueue()
    q.put(("h1", "plugin://plugin.video.alpha/1", "w1"))
    q.put(("h2", "plugin://plugin.video.alpha/2", "w2"))
    q.put(("h3", "plugin://plugin.video.beta/1", "w3"))

    # Skip alpha items and claim beta without disturbing FIFO order of alpha items
    item = q.pop_first_matching(lambda it: refresh._path_plugin_host(it[1]) != "plugin.video.alpha")
    assert item == ("h3", "plugin://plugin.video.beta/1", "w3")
    assert q.pop_first_matching(lambda it: refresh._path_plugin_host(it[1]) != "plugin.video.alpha") is None

    # Popped item is removed from _seen so it can be re-queued cleanly
    q.put(("h3", "plugin://plugin.video.beta/1", "w3"))
    assert q.get() == ("h1", "plugin://plugin.video.alpha/1", "w1")
    assert q.get() == ("h2", "plugin://plugin.video.alpha/2", "w2")
    assert q.get() == ("h3", "plugin://plugin.video.beta/1", "w3")


def test_refresh_service_serializes_same_plugin_host_and_parallelizes_distinct_hosts(kodi_env):
    """Two workers run distinct plugins concurrently while strictly serializing + staggering same-plugin routes."""
    import threading
    import time as _time
    from unittest.mock import patch
    from resources.lib import refresh
    from resources.lib.common import cache

    kodi_env.infolabels["System.FreeMemory"] = "1024 MB"
    svc = refresh.RefreshService(start_loop=False)
    try:
        svc._startup_settle_secs = 0.0
        svc._burst_quiet_secs = 0.0
        svc._burst_max_wait_secs = 0.0
        svc._same_host_stagger_secs = 0.08

        lock = threading.Lock()
        active_per_host = {}
        max_concurrent_per_host = {}
        events = []
        alpha1_started = threading.Event()
        beta1_started = threading.Event()
        all_done = threading.Event()
        completed = []

        def fake_cache_and_update(path, widget_id, cache_data):
            host = refresh._path_plugin_host(path)
            t_start = _time.monotonic()
            with lock:
                active_per_host[host] = active_per_host.get(host, 0) + 1
                max_concurrent_per_host[host] = max(
                    max_concurrent_per_host.get(host, 0), active_per_host[host]
                )
                events.append(("start", path, t_start))
            try:
                if path.endswith("/1") and "alpha" in path:
                    alpha1_started.set()
                    # Wait briefly for beta/1 to prove distinct plugins overlap in parallel
                    beta1_started.wait(timeout=2.0)
                elif "beta" in path:
                    beta1_started.set()
                    alpha1_started.wait(timeout=2.0)
                else:
                    _time.sleep(0.01)
                return []
            finally:
                t_end = _time.monotonic()
                with lock:
                    active_per_host[host] -= 1
                    events.append(("end", path, t_end))
                    completed.append(path)
                    if len(completed) == 3:
                        all_done.set()

        with patch.object(cache, "cache_and_update", side_effect=fake_cache_and_update):
            svc.queue.put(("ha1", "plugin://plugin.video.alpha/1", "w1"))
            svc.queue.put(("ha2", "plugin://plugin.video.alpha/2", "w2"))
            svc.queue.put(("hb1", "plugin://plugin.video.beta/1", "w3"))
            assert all_done.wait(timeout=5.0), f"Timed out waiting for workers; completed={completed}"

        assert alpha1_started.is_set() and beta1_started.is_set()
        assert max_concurrent_per_host["plugin.video.alpha"] == 1
        assert max_concurrent_per_host["plugin.video.beta"] == 1

        # alpha/2 must start strictly after alpha/1 ended + stagger cooldown
        alpha1_end = next(ts for kind, p, ts in events if kind == "end" and p.endswith("alpha/1"))
        alpha2_start = next(ts for kind, p, ts in events if kind == "start" and p.endswith("alpha/2"))
        assert (alpha2_start - alpha1_end) >= 0.07

        # beta/1 overlapped with alpha/1 (no head-of-line blocking behind alpha/2)
        beta1_start = next(ts for kind, p, ts in events if kind == "start" and p.endswith("beta/1"))
        assert beta1_start < alpha1_end + 0.5
    finally:
        kodi_env.abort_requested = True
        svc.cleanup()


def test_refresh_service_releases_host_lock_on_exception_and_aborts_cleanly(kodi_env):
    """An exception in cache_and_update must release the host slot so queued items for the same plugin proceed."""
    import threading
    from unittest.mock import patch
    from resources.lib import refresh
    from resources.lib.common import cache

    kodi_env.infolabels["System.FreeMemory"] = "1024 MB"
    svc = refresh.RefreshService(start_loop=False)
    try:
        svc._startup_settle_secs = 0.0
        svc._burst_quiet_secs = 0.0
        svc._same_host_stagger_secs = 0.02

        second_ran = threading.Event()
        calls = []

        def flaky_update(path, widget_id, cache_data):
            calls.append(path)
            if path.endswith("/fail"):
                raise RuntimeError("simulated plugin crash")
            second_ran.set()
            return []

        with patch.object(cache, "cache_and_update", side_effect=flaky_update):
            svc.queue.put(("hf1", "plugin://plugin.video.gamma/fail", "w1"))
            svc.queue.put(("hf2", "plugin://plugin.video.gamma/ok", "w2"))
            assert second_ran.wait(timeout=3.0), f"Second item starved after exception; calls={calls}"

        assert calls == ["plugin://plugin.video.gamma/fail", "plugin://plugin.video.gamma/ok"]
        with svc._queue_lock:
            assert "plugin.video.gamma" not in svc._in_flight_hosts
    finally:
        kodi_env.abort_requested = True
        for t in svc._workers:
            t.join(timeout=1.0)
        assert all(not t.is_alive() for t in svc._workers)
        svc.cleanup()


def test_refresh_service_does_not_serialize_non_plugin_paths(kodi_env):
    """Non-plugin paths (e.g. videodb://) remain eligible to run concurrently across both workers."""
    import threading
    from unittest.mock import patch
    from resources.lib import refresh
    from resources.lib.common import cache

    kodi_env.infolabels["System.FreeMemory"] = "1024 MB"
    svc = refresh.RefreshService(start_loop=False)
    try:
        svc._startup_settle_secs = 0.0
        svc._burst_quiet_secs = 0.0
        svc._same_host_stagger_secs = 5.0  # Large stagger must NOT block non-plugin URLs

        barrier = threading.Barrier(2, timeout=3.0)
        both_overlapped = threading.Event()

        def parallel_non_plugin(path, widget_id, cache_data):
            barrier.wait()
            both_overlapped.set()
            return []

        with patch.object(cache, "cache_and_update", side_effect=parallel_non_plugin):
            svc.queue.put(("v1", "videodb://movies/titles/", "w1"))
            svc.queue.put(("v2", "videodb://tvshows/titles/", "w2"))
            assert both_overlapped.wait(timeout=4.0)
    finally:
        kodi_env.abort_requested = True
        svc.cleanup()
