"""OLE Property Set parsing/writing for the Aurora/Ribbit private stream."""
from __future__ import annotations

import struct
from typing import Any

from .cfb import guid_le

VT_NAMES = {
    2: "VT_I2",
    3: "VT_I4",
    5: "VT_R8",
    8: "VT_BSTR",
    19: "VT_UI4",
    20: "VT_I8",
}


def align4(value: int) -> int:
    return (value + 3) & ~3


def parse_property_set(stream: bytes) -> dict[str, Any]:
    byte_order, version = struct.unpack_from("<HH", stream, 0)
    system_id = struct.unpack_from("<I", stream, 4)[0]
    clsid = guid_le(stream[8:24])
    num_sets = struct.unpack_from("<I", stream, 24)[0]
    if num_sets != 1:
        raise ValueError(f"prototype expects one property set, got {num_sets}")

    fmtid = guid_le(stream[28:44])
    set_offset = struct.unpack_from("<I", stream, 44)[0]
    set_size, count = struct.unpack_from("<II", stream, set_offset)
    entries = [struct.unpack_from("<II", stream, set_offset + 8 + i * 8) for i in range(count)]

    properties = []
    for i, (pid, prop_offset) in enumerate(entries):
        start = set_offset + prop_offset
        end = set_offset + (entries[i + 1][1] if i + 1 < len(entries) else set_size)
        raw = stream[start:end]
        variant_type = struct.unpack_from("<I", raw, 0)[0]
        value: Any = None

        if variant_type == 2:
            value = struct.unpack_from("<h", raw, 4)[0]
        elif variant_type == 3:
            value = struct.unpack_from("<i", raw, 4)[0]
        elif variant_type == 5:
            value = struct.unpack_from("<d", raw, 4)[0]
        elif variant_type == 19:
            value = struct.unpack_from("<I", raw, 4)[0]
        elif variant_type == 20:
            value = struct.unpack_from("<q", raw, 4)[0]
        elif variant_type == 8:
            byte_len = struct.unpack_from("<I", raw, 4)[0]
            text_bytes = raw[8 : 8 + byte_len]
            if text_bytes.endswith(b"\0\0"):
                text_bytes = text_bytes[:-2]
            value = text_bytes.decode("utf-16le", "replace")

        properties.append(
            {
                "pid": pid,
                "offset": prop_offset,
                "type": variant_type,
                "type_name": VT_NAMES.get(variant_type, str(variant_type)),
                "value": value,
                "raw": raw,
            }
        )

    return {
        "byte_order": byte_order,
        "version": version,
        "system_id": system_id,
        "clsid": clsid,
        "num_sets": num_sets,
        "fmtid": fmtid,
        "set_offset": set_offset,
        "set_size": set_size,
        "properties": properties,
    }


def encode_typed_value(variant_type: int, value: Any) -> bytes:
    if variant_type == 2:
        return struct.pack("<IhH", 2, int(value), 0)
    if variant_type == 3:
        return struct.pack("<Ii", 3, int(value))
    if variant_type == 5:
        return struct.pack("<Id", 5, float(value))
    if variant_type == 19:
        return struct.pack("<II", 19, int(value) & 0xFFFFFFFF)
    if variant_type == 20:
        return struct.pack("<Iq", 20, int(value))
    if variant_type == 8:
        encoded = str(value).encode("utf-16le") + b"\0\0"
        out = struct.pack("<II", 8, len(encoded)) + encoded
        return out + b"\0" * (align4(len(out)) - len(out))
    raise ValueError(f"unsupported property variant type: {variant_type}")


def rebuild_property_set(stream: bytes, updates: dict[int, Any]) -> bytes:
    parsed = parse_property_set(stream)
    set_offset = parsed["set_offset"]
    properties = parsed["properties"]

    blobs: list[bytes] = []
    for prop in properties:
        if prop["pid"] in updates:
            blobs.append(encode_typed_value(prop["type"], updates[prop["pid"]]))
        else:
            blobs.append(prop["raw"])

    cursor = 8 + 8 * len(properties)
    entries: list[tuple[int, int]] = []
    for prop, blob in zip(properties, blobs):
        entries.append((prop["pid"], cursor))
        cursor += len(blob)

    property_set = bytearray(struct.pack("<II", cursor, len(properties)))
    for pid, offset in entries:
        property_set += struct.pack("<II", pid, offset)
    for blob in blobs:
        property_set += blob

    return bytes(stream[:set_offset]) + bytes(property_set)
