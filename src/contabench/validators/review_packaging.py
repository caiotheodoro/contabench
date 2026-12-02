"""Checksums and a byte-stable archive for what is sent to a reviewer and what comes back.

Nothing here knows what a review is. The functions hash text files, write a `SHA256SUMS` file
that `sha256sum -c` reads, pack files into a zip whose bytes depend on the content only, and
compare a directory with the files it should hold.
"""

from __future__ import annotations

import hashlib
import io
import zipfile
from collections.abc import Mapping
from pathlib import Path

SUMS_NAME = "SHA256SUMS"
_ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)  # the earliest date a zip entry can carry


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256sums(files: Mapping[str, str]) -> str:
    """One `<sha256>  <name>` line per file, by name, in the format `sha256sum -c` checks."""
    for name in files:
        if "/" in name or "\\" in name or "\n" in name or name == SUMS_NAME:
            raise ValueError(f"not a flat file name for a checksum list: {name!r}")
    return "".join(f"{sha256_text(files[name])}  {name}\n" for name in sorted(files))


def parse_sha256sums(text: str) -> dict[str, str]:
    """`name -> sha256` from a checksum list. Strict: any other line is an error."""
    out: dict[str, str] = {}
    for line in text.split("\n")[:-1] if text.endswith("\n") else text.split("\n"):
        digest, sep, name = line.partition("  ")
        if not sep or len(digest) != 64 or set(digest) - set("0123456789abcdef") or not name:
            raise ValueError(f"not a checksum line: {line!r}")
        if name in out:
            raise ValueError(f"{name} is listed twice")
        out[name] = digest
    return out


def deterministic_zip(files: Mapping[str, str], folder: str) -> bytes:
    """A zip of `files` under `folder/`: stored, sorted, one fixed date. Same files, same bytes.

    Entries are stored and not deflated, so the bytes do not depend on the zlib build.
    """
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(f"{folder}/{name}", date_time=_ZIP_EPOCH)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o644 << 16
            archive.writestr(info, files[name].encode("utf-8"))
    return buffer.getvalue()


def read_zip(data: bytes) -> dict[str, str]:
    """`name -> text` of a kit archive, folder stripped."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {
            info.filename.split("/", 1)[1]: archive.read(info).decode("utf-8")
            for info in archive.infolist()
        }


def directory_problems(expected: Mapping[str, str], directory: Path) -> list[str]:
    """How `directory` differs from the files it should hold. Empty is a match, byte for byte."""
    problems = []
    if not directory.is_dir():
        return [f"{directory} is not a directory"]
    for name in sorted(expected):
        path = directory / name
        if not path.is_file():
            problems.append(f"{name}: missing")
        elif sha256_bytes(path.read_bytes()) != sha256_text(expected[name]):
            problems.append(f"{name}: not the file this tree builds")
    for path in sorted(directory.iterdir()):
        if path.name not in expected:
            problems.append(f"{path.name}: not a file of the kit")
    return problems
