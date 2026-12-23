"""Object storage abstractions for MY SNAP."""

from packages.mysnap_core.storage.base import ObjectStore
from packages.mysnap_core.storage.local_store import LocalObjectStore
from packages.mysnap_core.storage.r2_client import R2ObjectStore, create_object_store, get_object_store

__all__ = [
    "ObjectStore",
    "LocalObjectStore",
    "R2ObjectStore",
    "create_object_store",
    "get_object_store",
]
