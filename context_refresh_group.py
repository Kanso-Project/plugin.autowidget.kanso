# -*- coding: utf-8 -*-
"""Context menu action: Non-destructively refresh an entire Kanso AutoWidget Group (SWR)."""

from urllib.parse import parse_qsl, urlparse

from resources.lib import refresh
from resources.lib.common import utils


def _resolve_focused_group_id():
    group_id = utils.get_infolabel("ListItem.Property(autoGroup)")
    if group_id:
        return group_id
    folder = utils.get_infolabel("ListItem.FolderPath")
    if folder and utils.get_addon_id() in folder:
        params = dict(parse_qsl(urlparse(folder).query))
        if params.get("group"):
            return params["group"]
    return None


if __name__ == "__main__":
    utils.ensure_addon_data()
    refresh.refresh_group(group_id=_resolve_focused_group_id(), notify=True)
