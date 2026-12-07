"""Load the channel catalogue through the shared Type 2 loader."""

from .catalogue import CatalogueLoadError as ChannelLoadError, load_catalogue


def load_channel(conn, snapshot_id, metadata):
    return load_catalogue(conn, snapshot_id, metadata, "channel")
