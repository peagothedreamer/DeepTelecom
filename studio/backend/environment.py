"""Limit the environment inherited by simulations and the local browser."""

import os

_token = None


def token():
    return os.getenv("DT_STUDIO_NATIVE_TOKEN", "") if _token is None else _token


def child_environment():
    return {
        name: value
        for name, value in os.environ.items()
        if not name.upper().endswith(("_API_KEY", "_TOKEN", "_SECRET"))
    }


def clear_credentials():
    keep = child_environment()
    for name in tuple(os.environ):
        if name not in keep:
            os.environ.pop(name, None)


def seal():
    global _token
    if _token is None:
        _token = token()
    clear_credentials()
