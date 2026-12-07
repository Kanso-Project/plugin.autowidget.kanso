# -*- coding: utf-8 -*-
"""Context menu action: Clear cache for a single Kanso AutoWidget target or merged widget."""

from resources.lib.common import cache
from resources.lib.common import utils


if __name__ == "__main__":
    target = utils.get_infolabel("ListItem.Property(autoCache)")
    widget_id = utils.get_infolabel("ListItem.Property(autoID)")
    action = utils.get_infolabel("ListItem.Property(autoAction)")
    if action == "merged" and widget_id:
        cache.clear_cache(target=target or None, widget_id=widget_id)
    elif target:
        cache.clear_cache(target=target, widget_id=widget_id or None)
