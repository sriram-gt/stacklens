"""Compare indexed working bytes with the Git staging index without invoking Git."""

import hashlib
import struct

from .ingest import link


def unstaged(root, files):
    folder = root / ".git"
    index = folder / "index"
    if (
        not folder.is_dir()
        or link(folder)
        or not index.is_file()
        or link(index)
        or index.stat().st_size > 8388608
    ):
        return None
    data = index.read_bytes()
    if len(data) < 32 or data[:4] != b"DIRC":
        return None
    version, count = struct.unpack_from(">II", data, 4)
    if version not in (2, 3) or count > 100000:
        return None
    if hashlib.sha1(data[:-20], usedforsecurity=False).digest() != data[-20:]:
        return None
    offset = 12
    changed = []
    try:
        for _ in range(count):
            flags = struct.unpack_from(">H", data, offset + 60)[0]
            start = offset + 62 + (2 if flags & 0x4000 else 0)
            end = data.index(b"\x00", start)
            name = data[start:end].decode("utf8")
            entry = files.get(name)
            if entry and entry["digest"] and not flags & 0x3000:
                blob = entry["text"].encode("utf8")
                if len(blob) == entry["size"]:
                    expected = data[offset + 40 : offset + 60]
                    actual = hashlib.sha1(
                        b"blob " + str(len(blob)).encode() + b"\0" + blob, usedforsecurity=False
                    ).digest()
                    if actual != expected:
                        changed.append(name)
            offset += ((end - offset + 8) // 8) * 8
    except (ValueError, struct.error):
        return None
    return changed[:200]
