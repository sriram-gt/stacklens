"""Compare indexed working bytes with the Git staging index without invoking Git."""

import hashlib
import struct

from .ingest import link


def unstaged(root, files):
    folder = root / ".git"
    index = folder / "index"
    max_index_bytes = 8388608
    try:
        if (
            not folder.is_dir()
            or link(folder)
            or not index.is_file()
            or link(index)
            or index.stat().st_size > max_index_bytes
        ):
            return None
        with index.open("rb") as stream:
            data = stream.read(max_index_bytes + 1)
    except OSError:
        # Git can atomically replace or remove an index while analysis runs.
        return None
    if len(data) > max_index_bytes or len(data) < 32 or data[:4] != b"DIRC":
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
                # Indexed source strips one UTF-8 BOM. Reconstruct exactly
                # those bytes only if the recorded raw digest confirms it.
                if len(blob) + 3 == entry["size"]:
                    blob = b"\xef\xbb\xbf" + blob
                if len(blob) == entry["size"] and hashlib.sha256(blob).hexdigest() == entry["digest"]:
                    expected = data[offset + 40 : offset + 60]
                    actual = hashlib.sha1(
                        b"blob " + str(len(blob)).encode() + b"\0" + blob, usedforsecurity=False
                    ).digest()
                    if actual != expected:
                        changed.append(name)
            offset += ((end - offset + 8) // 8) * 8
        # Unknown mandatory extensions (such as split or sparse indexes) can
        # change index semantics. Report unavailable rather than a false clean
        # result; optional uppercase extensions may be skipped.
        limit = len(data) - 20
        while offset < limit:
            if offset + 8 > limit:
                return None
            signature, size = struct.unpack_from(">4sI", data, offset)
            if not (65 <= signature[0] <= 90):
                return None
            offset += 8 + size
        if offset != limit:
            return None
    except (ValueError, struct.error):
        return None
    return changed[:200]
