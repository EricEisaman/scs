"""Clean simple localStorage API for any SCS app.

One storage path only: window.localStorage.
Values set with set() are JSON encoded so type round trips.
Values set outside SCS are read back as raw strings when they are not JSON.
No memory fallback. If localStorage is unavailable, every call raises LocalStorageError.
"""

import json

try:
    from browser import window as _window
    HAS_BROWSER = True
except Exception:
    _window = None
    HAS_BROWSER = False

class LocalStorageError(Exception):
    pass

def _require_str(value, name):
    if not isinstance(value, str) or value == "":
        raise LocalStorageError("localStorage " + name + " must be a non empty string")
    return value

def _get_ls():
    if not HAS_BROWSER or _window is None:
        raise LocalStorageError("localStorage unavailable: not in browser")
    ls = getattr(_window, "localStorage", None)
    if ls is None:
        raise LocalStorageError("localStorage unavailable: window.localStorage is None")
    return ls

def _encode(value):
    try:
        return json.dumps(value)
    except Exception as exc:
        raise LocalStorageError("localStorage set failed: value is not JSON serializable: " + str(exc))

def _decode(raw):
    try:
        return json.loads(raw)
    except Exception:
        return raw

def value_type(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "dict"
    return "raw"

def get(key, default=None):
    _require_str(key, "key")
    ls = _get_ls()
    try:
        raw = ls.getItem(key)
    except Exception as exc:
        raise LocalStorageError("localStorage get failed for key " + key + ": " + str(exc))
    if raw is None:
        return default
    return _decode(raw)

def set(key, value):
    _require_str(key, "key")
    ls = _get_ls()
    raw = _encode(value)
    try:
        ls.setItem(key, raw)
    except Exception as exc:
        raise LocalStorageError("localStorage set failed for key " + key + ": " + str(exc))

def delete(key):
    _require_str(key, "key")
    ls = _get_ls()
    try:
        ls.removeItem(key)
    except Exception as exc:
        raise LocalStorageError("localStorage delete failed for key " + key + ": " + str(exc))

def remove(key):
    return delete(key)

def has(key):
    _require_str(key, "key")
    ls = _get_ls()
    try:
        return ls.getItem(key) is not None
    except Exception as exc:
        raise LocalStorageError("localStorage has failed for key " + key + ": " + str(exc))

def keys():
    ls = _get_ls()
    try:
        count = int(ls.length)
    except Exception as exc:
        raise LocalStorageError("localStorage keys failed: cannot read length: " + str(exc))
    out = []
    try:
        for i in range(count):
            k = ls.key(i)
            if k is not None:
                out.append(k)
    except Exception as exc:
        raise LocalStorageError("localStorage keys failed: " + str(exc))
    out.sort()
    return out

def items():
    return [(k, get(k)) for k in keys()]

def values():
    return [get(k) for k in keys()]

def clear():
    ls = _get_ls()
    try:
        ls.clear()
    except Exception as exc:
        raise LocalStorageError("localStorage clear failed: " + str(exc))

def get_raw(key, default=None):
    _require_str(key, "key")
    ls = _get_ls()
    try:
        raw = ls.getItem(key)
    except Exception as exc:
        raise LocalStorageError("localStorage get_raw failed for key " + key + ": " + str(exc))
    if raw is None:
        return default
    return raw

def set_raw(key, raw):
    _require_str(key, "key")
    if not isinstance(raw, str):
        raise LocalStorageError("localStorage set_raw failed: raw must be a string")
    ls = _get_ls()
    try:
        ls.setItem(key, raw)
    except Exception as exc:
        raise LocalStorageError("localStorage set_raw failed for key " + key + ": " + str(exc))

def length():
    ls = _get_ls()
    try:
        return int(ls.length)
    except Exception as exc:
        raise LocalStorageError("localStorage length failed: " + str(exc))

class LocalStorage(object):
    def get(self, key, default=None):
        return get(key, default)

    def set(self, key, value):
        return set(key, value)

    def delete(self, key):
        return delete(key)

    def remove(self, key):
        return delete(key)

    def has(self, key):
        return has(key)

    def keys(self):
        return keys()

    def items(self):
        return items()

    def values(self):
        return values()

    def clear(self):
        return clear()

    def get_raw(self, key, default=None):
        return get_raw(key, default)

    def set_raw(self, key, raw):
        return set_raw(key, raw)

    def length(self):
        return length()

    def __len__(self):
        return length()

    def __contains__(self, key):
        return has(key)

    def __getitem__(self, key):
        if not has(key):
            raise LocalStorageError("localStorage key not found: " + str(key))
        return get(key)

    def __setitem__(self, key, value):
        return set(key, value)

    def __delitem__(self, key):
        return delete(key)

__all__ = ["LocalStorageError", "LocalStorage", "get", "set", "delete", "remove", "has", "keys", "items", "values", "clear", "get_raw", "set_raw", "length", "value_type"]
