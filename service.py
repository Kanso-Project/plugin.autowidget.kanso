# -*- coding: utf-8 -*-
"""Background widget refresh service entrypoint for Kanso AutoWidget."""

from resources.lib import refresh


if __name__ == "__main__":
    _monitor = None
    try:
        _monitor = refresh.RefreshService()
    finally:
        if _monitor is not None:
            _monitor.cleanup()
            del _monitor
