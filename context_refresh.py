# -*- coding: utf-8 -*-
"""Context menu action: Force refresh all Kanso AutoWidget widgets."""

from resources.lib import refresh


if __name__ == "__main__":
    refresh.refresh_paths(notify=True, force=True)
