"""Object storage abstractions for EventSnap AI."""

from packages.eventsnap_core.storage.base import ObjectStore
from packages.eventsnap_core.storage.local_store import LocalObjectStore
from packages.eventsnap_core.storage.r2_client import R2ObjectStore, create_object_store, get_object_store

__all__ = [
    "ObjectStore",
    "LocalObjectStore",
    "R2ObjectStore",
    "create_object_store",
    "get_object_store",
]
