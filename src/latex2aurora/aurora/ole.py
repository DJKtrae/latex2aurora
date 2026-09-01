"""Read and rewrite Aurora Equation.Ribbit OLE objects."""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from pathlib import Path

from .cfb import CFB, END, FATSECT, FREE
from .property_set import parse_property_set, rebuild_property_set

AURORA_ROOT_CLSID = "EBA04E50-7AB8-457A-A960-A406C06A7B6C"
AURORA_FMTID = "66D5D17E-DF36-445A-9AB0-43481C8D33ED"
AURORA_PROGID = "Equation.Ribbit"

DEFAULT_PREAMBLE = (
    "\\usepackage{amsmath}\r\n"
    "\\usepackage{amssymb}\r\n"
    "% \\usepackage{euler}\r\n\r\n"
    "\\providecommand{\\abs}[1]{\\left\\lvert#1\\right\\rvert}\r\n"
    "\\providecommand{\\norm}[1]{\\left\\lVert#1\\right\\rVert}\r\n"
)


@dataclass(frozen=True)
class AuroraInfo:
    root_clsid: str
    stream_name: str
    fmtid: str
    codepage: int | None
    locale: int | None
    formula: str | None
    preamble: str | None
    units_or_dpi: int | None
    font_size: int | None
    color: int | None
    selection_raw: int | None
    selection_low: int | None
    selection_high: int | None
    pid106: int | None
    pid109: float | None


def _private_entry(cfb: CFB) -> dict:
    hits = [e for e in cfb.entries if e["type"] == 2 and e["name"].startswith("\x05")]
    if len(hits) != 1:
        raise ValueError(f"expected one Aurora property-set stream, got {len(hits)}")
    return hits[0]


def inspect_aurora_ole(data: bytes) -> AuroraInfo:
    cfb = CFB(data)
    entry = _private_entry(cfb)
    parsed = parse_property_set(cfb.read_stream(entry))
    props = {p["pid"]: p for p in parsed["properties"]}
    selection = props.get(101, {}).get("value")

    return AuroraInfo(
        root_clsid=cfb.root["clsid"],
        stream_name=entry["name"],
        fmtid=parsed["fmtid"],
        codepage=props.get(1, {}).get("value"),
        locale=props.get(0x80000000, {}).get("value"),
        formula=props.get(100, {}).get("value"),
        preamble=props.get(107, {}).get("value"),
        units_or_dpi=props.get(102, {}).get("value"),
        font_size=props.get(103, {}).get("value"),
        color=props.get(108, {}).get("value"),
        selection_raw=selection,
        selection_low=(selection & 0xFFFFFFFF if selection is not None else None),
        selection_high=((selection >> 32) & 0xFFFFFFFF if selection is not None else None),
        pid106=props.get(106, {}).get("value"),
        pid109=props.get(109, {}).get("value"),
    )


def build_aurora_ole(
    template: bytes,
    formula: str,
    *,
    font_size: int | None = None,
    selection: int | None = None,
    preamble: str | None = None,
) -> bytes:
    """Rewrite the editable Aurora formula inside a verified Aurora OLE shell.

    This version can grow the root mini-stream by appending CFB sectors, while
    keeping the Aurora private stream below the CFB 4096-byte mini-stream cutoff.
    That covers normal equations and substantially longer formulas than the first
    fixed-capacity prototype.
    """
    cfb = CFB(template)
    if cfb.root["clsid"].upper() != AURORA_ROOT_CLSID:
        raise ValueError(f"unexpected Aurora root CLSID: {cfb.root['clsid']}")
    if cfb.num_fat != 1 or len(cfb.fat_sectors) != 1:
        raise ValueError("prototype writer currently supports a one-FAT-sector Aurora template")
    if cfb.num_minifat != 1:
        raise ValueError("prototype writer currently supports a one-MiniFAT-sector Aurora template")

    private = _private_entry(cfb)
    old_stream = cfb.read_stream(private)
    parsed = parse_property_set(old_stream)
    if parsed["fmtid"].upper() != AURORA_FMTID:
        raise ValueError(f"unexpected Aurora property-set FMTID: {parsed['fmtid']}")

    updates: dict[int, object] = {100: formula}
    if font_size is not None:
        updates[103] = font_size
    if selection is not None:
        updates[101] = ((selection & 0xFFFFFFFF) << 32) | (selection & 0xFFFFFFFF)
    if preamble is not None:
        updates[107] = preamble

    new_stream = rebuild_property_set(old_stream, updates)

    raw = bytearray(cfb.data)
    fat_sector_id = cfb.fat_sectors[0]
    fat_offset = (fat_sector_id + 1) * cfb.sector_size
    fat_count = cfb.sector_size // 4
    fat = list(struct.unpack_from(f"<{fat_count}I", raw, fat_offset))
    mini_size = cfb.mini_sector_size
    private_start = private["start"]

    if len(new_stream) >= cfb.mini_cutoff:
        # CFB requires streams at or above the mini-stream cutoff to live in
        # regular FAT sectors, so grow the file and store the property stream
        # there.  Lifts the earlier fixed-mini-stream prototype capacity.
        private_count = math.ceil(len(new_stream) / cfb.sector_size)
        current_sector_count = (len(raw) - 512) // cfb.sector_size
        if current_sector_count + private_count >= fat_count:
            raise ValueError("formula exceeds the one-FAT-sector prototype capacity")
        private_sectors = list(
            range(current_sector_count, current_sector_count + private_count)
        )
        raw += b"\0" * (private_count * cfb.sector_size)
        for i, sector_id in enumerate(private_sectors):
            fat[sector_id] = private_sectors[i + 1] if i + 1 < private_count else END
        fat[fat_sector_id] = FATSECT
        struct.pack_into(f"<{fat_count}I", raw, fat_offset, *fat)
        for i, sector_id in enumerate(private_sectors):
            chunk = new_stream[i * cfb.sector_size : (i + 1) * cfb.sector_size]
            if len(chunk) < cfb.sector_size:
                chunk += b"\0" * (cfb.sector_size - len(chunk))
            offset = (sector_id + 1) * cfb.sector_size
            raw[offset : offset + cfb.sector_size] = chunk
        # Repoint the private directory entry at the new FAT chain.
        private_offset = cfb.directory_entry_file_offset(private["index"])
        struct.pack_into("<I", raw, private_offset + 116, private_sectors[0])
        struct.pack_into("<Q", raw, private_offset + 120, len(new_stream))
        # Free the private stream's old mini-sectors; keep other mini-streams.
        minifat_offset = (cfb.first_minifat + 1) * cfb.sector_size
        minifat_count = cfb.sector_size // 4
        minifat = [FREE] * minifat_count
        for entry in cfb.entries:
            if (
                entry["type"] == 2
                and entry["size"] < cfb.mini_cutoff
                and entry["start"] < private_start
            ):
                minifat[entry["start"]] = END
        struct.pack_into(f"<{minifat_count}I", raw, minifat_offset, *minifat)
        return bytes(raw)

    private_mini_count = math.ceil(len(new_stream) / mini_size)
    mini_count_needed = private_start + private_mini_count
    if mini_count_needed > len(cfb.minifat):
        raise ValueError("formula exceeds the one-MiniFAT-sector prototype capacity")

    new_root_size = mini_count_needed * mini_size
    root_sector_count_needed = math.ceil(new_root_size / cfb.sector_size)
    root_chain = cfb.chain_ids(cfb.root["start"])

    # Allocate extra normal sectors for the root mini-stream when needed.
    while len(root_chain) < root_sector_count_needed:
        current_sector_count = (len(raw) - 512) // cfb.sector_size
        if current_sector_count >= fat_count:
            raise ValueError("formula exceeds the one-FAT-sector prototype capacity")
        new_sector_id = current_sector_count
        raw += b"\0" * cfb.sector_size
        root_chain.append(new_sector_id)

    # Rebuild root stream FAT chain. Leave unused old root sectors free if any.
    original_root_chain = cfb.chain_ids(cfb.root["start"])
    for sector_id in original_root_chain:
        fat[sector_id] = FREE
    for i, sector_id in enumerate(root_chain[:root_sector_count_needed]):
        fat[sector_id] = root_chain[i + 1] if i + 1 < root_sector_count_needed else END
    fat[fat_sector_id] = FATSECT
    struct.pack_into(f"<{fat_count}I", raw, fat_offset, *fat)
    root_chain = root_chain[:root_sector_count_needed]

    # Build root mini-stream: preserve the standard Ole/ObjInfo mini sectors and
    # rewrite the Aurora private property stream from its existing start sector.
    mini_stream = bytearray(new_root_size)
    preserve = min(private_start * mini_size, len(cfb.ministream), len(mini_stream))
    mini_stream[:preserve] = cfb.ministream[:preserve]
    start = private_start * mini_size
    mini_stream[start : start + len(new_stream)] = new_stream

    for i, sector_id in enumerate(root_chain):
        chunk = mini_stream[i * cfb.sector_size : (i + 1) * cfb.sector_size]
        if len(chunk) < cfb.sector_size:
            chunk += b"\0" * (cfb.sector_size - len(chunk))
        offset = (sector_id + 1) * cfb.sector_size
        raw[offset : offset + cfb.sector_size] = chunk

    # Rebuild the MiniFAT. Mini sectors before private_start are kept as one-sector
    # streams; the private Aurora stream is a simple consecutive chain.
    minifat_offset = (cfb.first_minifat + 1) * cfb.sector_size
    minifat_count = cfb.sector_size // 4
    minifat = [FREE] * minifat_count
    for entry in cfb.entries:
        if entry["type"] == 2 and entry["size"] < cfb.mini_cutoff and entry["start"] < private_start:
            minifat[entry["start"]] = END
    for i in range(private_mini_count):
        mini_id = private_start + i
        minifat[mini_id] = private_start + i + 1 if i + 1 < private_mini_count else END
    struct.pack_into(f"<{minifat_count}I", raw, minifat_offset, *minifat)

    # Directory sizes.
    root_offset = cfb.directory_entry_file_offset(cfb.root["index"])
    private_offset = cfb.directory_entry_file_offset(private["index"])
    struct.pack_into("<Q", raw, root_offset + 120, new_root_size)
    struct.pack_into("<Q", raw, private_offset + 120, len(new_stream))

    return bytes(raw)


def build_aurora_ole_file(
    template_path: str | Path,
    output_path: str | Path,
    formula: str,
    **kwargs,
) -> Path:
    template_path = Path(template_path)
    output_path = Path(output_path)
    output_path.write_bytes(build_aurora_ole(template_path.read_bytes(), formula, **kwargs))
    return output_path
