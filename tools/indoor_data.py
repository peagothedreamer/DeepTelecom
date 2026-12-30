"""Fetch only six CC BY 4.0 path-loss tables, 3.5 GHz. OSF T9EDP."""

from __future__ import annotations

import argparse
import hashlib
import ssl
import urllib.request
from pathlib import Path

PL = {
    "comms_1": ("dpukf", "d6c0ea81fd84a36a7d4925440915ff5ca5205c6bc8f4a6ca10320fc42845616a"),
    "comms_2": ("gqsem", "0f20c39172703b6c0670370aa3fd6a9871af5c43fa1df873206c9ccbced2bad9"),
    "sse_1": ("hpwqt", "35ca136f3423adfe5b4cc2171497c486ccf61ba8740b99280294d352a0a0b57a"),
    "sse_2": ("ya6fu", "7f0aec8c1cc36cd47fb6c2ebf7f3d7b253f0d7bec4babe4c176afe08d14a1768"),
    "library_1": ("j8wvn", "7929a47188f2a0f98ea237620bb91869efab8d7df382a70def3d7f82175c59be"),
    "library_2": ("ax3v9", "4673acfcc3fc02c0aa92b21c8aed038b3853f6847e09eaa1cdc326a67ffd7492"),
}


def load_table(folder: Path, name: str, *, download=False) -> str:
    code, sha = PL[name]
    path = folder / (name + ".csv")
    if path.exists():
        raw = path.read_bytes()
    elif download:
        with urllib.request.urlopen(
            "https://osf.io/download/" + code + "/",
            timeout=40,
            context=ssl.create_default_context(),
        ) as response:
            raw = response.read(1_000_001)
    else:
        raise FileNotFoundError(path)
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError(f"{name}: unexpected source file. Check version and license.")
    if download and not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(raw)
    return raw.decode("utf-8-sig")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    for table in PL:
        t = load_table(args.folder, table, download=True)
        print(table, len(t.splitlines()), t.splitlines()[0])
