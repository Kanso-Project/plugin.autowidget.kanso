# -*- coding: utf-8 -*-
"""Defensive Kodi 20/21/22 xbmcaddon.Addon settings facade for Kanso AutoWidget."""

import xbmcaddon

ADDON_ID = "plugin.autowidget.kanso"
ADDON_NAME = "Kanso AutoWidget"

# Pure-Python string cache (zero C++ SWIG references retained across invoker exit)
_ADDON_INFO_CACHE = {}


def clear_cache():
    """Clear pure-Python addon info cache (e.g. on settings change or test reset)."""
    _ADDON_INFO_CACHE.clear()


def _open_addon(addon=None):
    return xbmcaddon.Addon(str(addon)) if addon else xbmcaddon.Addon()


def get_localized_string(_id, addon=None):
    _addon = None
    try:
        _addon = _open_addon(addon)
        return str(_addon.getLocalizedString(int(_id)) or "")
    except Exception:
        return ""
    finally:
        if _addon is not None:
            del _addon


def get_setting(setting, addon=None, default=""):
    _addon = None
    try:
        _addon = _open_addon(addon)
        val = _addon.getSetting(str(setting))
        return str(val) if val is not None else str(default)
    except Exception:
        return str(default)
    finally:
        if _addon is not None:
            del _addon


def get_setting_bool(setting, addon=None, default=False):
    _addon = None
    try:
        _addon = _open_addon(addon)
        try:
            return bool(_addon.getSettingBool(str(setting)))
        except (AttributeError, TypeError, RuntimeError):
            raw = str(_addon.getSetting(str(setting)) or "").strip().lower()
            if not raw:
                return bool(default)
            return raw in ("true", "1", "yes", "on")
    except Exception:
        return bool(default)
    finally:
        if _addon is not None:
            del _addon


def get_setting_int(setting, addon=None, default=0):
    _addon = None
    try:
        _addon = _open_addon(addon)
        try:
            return int(_addon.getSettingInt(str(setting)))
        except (AttributeError, TypeError, RuntimeError, ValueError):
            raw = _addon.getSetting(str(setting))
            return int(float(raw)) if str(raw or "").strip() else int(default)
    except Exception:
        return int(default)
    finally:
        if _addon is not None:
            del _addon


def get_setting_float(setting, addon=None, default=0.0):
    _addon = None
    try:
        _addon = _open_addon(addon)
        try:
            return float(_addon.getSettingNumber(str(setting)))
        except (AttributeError, TypeError, RuntimeError, ValueError):
            raw = _addon.getSetting(str(setting))
            return float(raw) if str(raw or "").strip() else float(default)
    except Exception:
        return float(default)
    finally:
        if _addon is not None:
            del _addon


def get_setting_string(setting, addon=None, default=""):
    _addon = None
    try:
        _addon = _open_addon(addon)
        try:
            val = _addon.getSettingString(str(setting))
            return str(val) if val is not None else str(default)
        except (AttributeError, TypeError, RuntimeError):
            val = _addon.getSetting(str(setting))
            return str(val) if val is not None else str(default)
    except Exception:
        return str(default)
    finally:
        if _addon is not None:
            del _addon


def set_setting(setting, value, addon=None):
    _addon = None
    try:
        _addon = _open_addon(addon)
        return _addon.setSetting(str(setting), str(value if value is not None else ""))
    except Exception:
        return False
    finally:
        if _addon is not None:
            del _addon


def set_setting_bool(setting, value, addon=None):
    _addon = None
    bval = bool(value)
    try:
        _addon = _open_addon(addon)
        try:
            return _addon.setSettingBool(str(setting), bval)
        except (AttributeError, TypeError, RuntimeError):
            return _addon.setSetting(str(setting), "true" if bval else "false")
    except Exception:
        return False
    finally:
        if _addon is not None:
            del _addon


def set_setting_int(setting, value, addon=None):
    _addon = None
    ival = int(value)
    try:
        _addon = _open_addon(addon)
        try:
            return _addon.setSettingInt(str(setting), ival)
        except (AttributeError, TypeError, RuntimeError):
            return _addon.setSetting(str(setting), str(ival))
    except Exception:
        return False
    finally:
        if _addon is not None:
            del _addon


def set_setting_float(setting, value, addon=None):
    _addon = None
    fval = float(value)
    try:
        _addon = _open_addon(addon)
        try:
            return _addon.setSettingNumber(str(setting), fval)
        except (AttributeError, TypeError, RuntimeError):
            return _addon.setSetting(str(setting), str(fval))
    except Exception:
        return False
    finally:
        if _addon is not None:
            del _addon


def set_setting_string(setting, value, addon=None):
    _addon = None
    sval = str(value if value is not None else "")
    try:
        _addon = _open_addon(addon)
        try:
            return _addon.setSettingString(str(setting), sval)
        except (AttributeError, TypeError, RuntimeError):
            return _addon.setSetting(str(setting), sval)
    except Exception:
        return False
    finally:
        if _addon is not None:
            del _addon


def open_settings(addon=None):
    _addon = None
    try:
        _addon = _open_addon(addon)
        return _addon.openSettings()
    except Exception:
        return None
    finally:
        if _addon is not None:
            del _addon


def get_addon_info(label, addon=None):
    key = (str(addon or ""), str(label))
    if not addon and key in _ADDON_INFO_CACHE:
        return _ADDON_INFO_CACHE[key]
    _addon = None
    try:
        _addon = _open_addon(addon)
        val = _addon.getAddonInfo(str(label))
        result = str(val) if val is not None else ""
        if not addon and result:
            _ADDON_INFO_CACHE[key] = result
        return result
    except Exception:
        if not addon and label == "id":
            return ADDON_ID
        if not addon and label == "name":
            return ADDON_NAME
        return ""
    finally:
        if _addon is not None:
            del _addon
