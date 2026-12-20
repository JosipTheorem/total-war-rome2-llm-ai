"""Read-only reader for Total War: ROME II `.pack` files (PFH4).

Stdlib only. Lists and extracts files; never writes into the game folder.

Usage:
    python tools/rome2_pack.py list <pack> [--filter SUBSTRING]
    python tools/rome2_pack.py extract <pack> <out_dir> [--filter SUBSTRING]
"""

from __future__ import annotations

import argparse
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

PFH4_MAGIC = b"PFH4"
FLAG_TIMESTAMPED_FILES = 0x40
FLAG_INDEX_ENCRYPTED = 0x80
FLAG_EXTENDED_HEADER = 0x100
PFH4_HEADER_SIZE = 28


@dataclass
class PackEntry:
    path: str
    offset: int
    size: int


@dataclass
class PackIndex:
    pack_type: int
    dependencies: list[str]
    entries: list[PackEntry]


def read_pack_index(pack_path: Path) -> PackIndex:
    with open(pack_path, "rb") as handle:
        header = handle.read(PFH4_HEADER_SIZE)
        if len(header) < PFH4_HEADER_SIZE or header[:4] != PFH4_MAGIC:
            raise ValueError(f"{pack_path}: not a PFH4 pack (magic={header[:4]!r})")
        pack_type, dep_count, dep_index_size, file_count, file_index_size, _timestamp = struct.unpack(
            "<6I", header[4:28]
        )
        if pack_type & FLAG_INDEX_ENCRYPTED:
            raise ValueError(f"{pack_path}: encrypted index is not supported")
        if pack_type & FLAG_EXTENDED_HEADER:
            raise ValueError(f"{pack_path}: extended header is not supported")
        dep_blob = handle.read(dep_index_size)
        index_blob = handle.read(file_index_size)
        data_start = PFH4_HEADER_SIZE + dep_index_size + file_index_size

    dependencies = [name.decode("utf-8", "replace") for name in dep_blob.split(b"\0")[:dep_count]]

    entries: list[PackEntry] = []
    cursor = 0
    offset = data_start
    has_timestamps = bool(pack_type & FLAG_TIMESTAMPED_FILES)
    for _ in range(file_count):
        (size,) = struct.unpack_from("<I", index_blob, cursor)
        cursor += 4
        if has_timestamps:
            cursor += 4
        end = index_blob.index(b"\0", cursor)
        name = index_blob[cursor:end].decode("utf-8", "replace").replace("\\", "/")
        cursor = end + 1
        entries.append(PackEntry(path=name, offset=offset, size=size))
        offset += size
    return PackIndex(pack_type=pack_type, dependencies=dependencies, entries=entries)


def extract_entries(pack_path: Path, entries: list[PackEntry], out_dir: Path) -> int:
    out_root = out_dir.resolve()
    written = 0
    with open(pack_path, "rb") as handle:
        for entry in entries:
            target = (out_root / entry.path).resolve()
            if out_root not in target.parents:
                raise ValueError(f"refusing to write outside {out_root}: {entry.path}")
            target.parent.mkdir(parents=True, exist_ok=True)
            handle.seek(entry.offset)
            target.write_bytes(handle.read(entry.size))
            written += 1
    return written


PACK_TYPE_MOD = 3


def read_entry_bytes(pack_path: Path, entry_path: str) -> bytes:
    """Return the bytes of one file inside a pack (path compared case-insensitively)."""
    wanted = entry_path.replace("\\", "/").lower()
    index = read_pack_index(pack_path)
    for entry in index.entries:
        if entry.path.lower() == wanted:
            with open(pack_path, "rb") as handle:
                handle.seek(entry.offset)
                return handle.read(entry.size)
    raise KeyError(f"{entry_path} not found in {pack_path}")


def build_pack_bytes(files: dict[str, bytes], pack_type: int = PACK_TYPE_MOD, timestamp: int = 0) -> bytes:
    """Build an uncompressed PFH4 pack (no dependencies, no per-file timestamps).

    Paths are stored with backslashes, like the stock Rome II packs.
    """
    names = sorted(files, key=str.lower)
    index = bytearray()
    for name in names:
        stored = name.replace("/", "\\").encode("utf-8")
        index += struct.pack("<I", len(files[name])) + stored + b"\0"
    header = PFH4_MAGIC + struct.pack("<6I", pack_type, 0, 0, len(names), len(index), timestamp)
    return header + bytes(index) + b"".join(files[name] for name in names)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    list_cmd = sub.add_parser("list")
    list_cmd.add_argument("pack", type=Path)
    list_cmd.add_argument("--filter", default="")
    extract_cmd = sub.add_parser("extract")
    extract_cmd.add_argument("pack", type=Path)
    extract_cmd.add_argument("out_dir", type=Path)
    extract_cmd.add_argument("--filter", default="")
    args = parser.parse_args(argv)

    index = read_pack_index(args.pack)
    needle = args.filter.lower()
    selected = [entry for entry in index.entries if needle in entry.path.lower()]
    if args.command == "list":
        for entry in selected:
            print(f"{entry.size}\t{entry.path}")
        print(f"# {len(selected)} of {len(index.entries)} files, type=0x{index.pack_type:x}", file=sys.stderr)
        return 0
    count = extract_entries(args.pack, selected, args.out_dir)
    print(f"extracted {count} files to {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
