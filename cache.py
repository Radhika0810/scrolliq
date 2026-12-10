"""A tiny in-memory cache so the same search or url is not processed again and again."""
import time

_store = {}


def get(key):
    item = _store.get(key)
    if not item:
        return None
    saved_at, ttl, value = item
    if time.time() - saved_at > ttl:
        _store.pop(key, None)
        return None
    return value


def put(key, value, ttl=600, max_items=200):
    if len(_store) >= max_items:                  # throw away the oldest entry
        oldest = min(_store, key=lambda k: _store[k][0])
        _store.pop(oldest, None)
    _store[key] = (time.time(), ttl, value)
