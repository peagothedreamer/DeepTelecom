"""Discover one local Studio project in the current Windows logon, without credential files."""

import ctypes
import hashlib
import hmac
import mmap
import os
import re
import secrets
from contextlib import contextmanager


def review_key(token):
    """Derive a window-only capability, independent of the control protocol."""
    return hmac.digest(
        token.encode("ascii"), b"DeepTelecom:local algorithm review:v1", "sha256"
    ).hex()


def endpoint_name():
    from studio.backend.job import ROOT

    test_id = os.getenv("DT_STUDIO_TEST_SESSION", "")
    if test_id and not re.fullmatch("[0-9a-f]{32}", test_id):
        raise ValueError("Invalid Studio test session")
    project = os.path.normcase(str(ROOT.resolve()))
    profile = os.getenv("DT_STUDIO_PROFILE", "")
    key = hashlib.sha256("\0".join((project, profile, test_id)).encode()).hexdigest()
    return "Local\\DeepTelecom.Studio." + key[:32]


def _crypt(data, operation):
    block = ctypes.create_string_buffer(data, len(data))
    crypt = getattr(ctypes.WinDLL("crypt32", use_last_error=True), operation)
    crypt.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong]
    crypt.restype = ctypes.c_int
    # CRYPTPROTECTMEMORY_SAME_LOGON, lengths are multiples of 16 bytes.
    if not crypt(block, len(data), 2):
        raise ctypes.WinError(ctypes.get_last_error())
    return block.raw


@contextmanager
def desktop_session(port):
    """Publish after binding and withdraw before closing. Preserve explicit SDK sessions."""
    if (
        os.name != "nt"
        or not os.getenv("DT_STUDIO_DESKTOP_PORT")
        or os.getenv("DT_STUDIO_NATIVE_TOKEN")
    ):
        yield
        return
    if str(port) != os.environ["DT_STUDIO_DESKTOP_PORT"]:
        raise RuntimeError("Mismatched Studio service port")
    key = secrets.token_hex(32)
    with mmap.mmap(-1, 80, tagname=endpoint_name()) as handle:
        if any(handle[:]):
            raise RuntimeError("This Studio project already has an active service")
        handle[:] = _crypt(f"{port:016d}{key}".encode("ascii"), "CryptProtectMemory")
        os.environ["DT_STUDIO_NATIVE"] = "agent"
        os.environ["DT_STUDIO_NATIVE_TOKEN"] = key
        try:
            yield
        finally:
            handle[:] = bytes(80)
            for name in ("DT_STUDIO_NATIVE", "DT_STUDIO_NATIVE_TOKEN", "DT_STUDIO_DESKTOP_PORT"):
                os.environ.pop(name, None)


def endpoint():
    with mmap.mmap(-1, 80, tagname=endpoint_name()) as handle:
        raw = handle[:]
    if not any(raw):
        return None
    value = _crypt(raw, "CryptUnprotectMemory")
    if not re.fullmatch(rb"[0-9]{16}[0-9a-f]{64}", value) or not 0 < int(value[:16]) < 65536:
        raise RuntimeError("Invalid Studio session. Reopen DeepTelecom Studio.")
    return int(value[:16]), value[16:].decode("ascii")
