"""Minimal Compound File Binary (CFB/OLE) reader used by the Aurora prototype."""
from __future__ import annotations

import struct

FREE = 0xFFFFFFFF
END = 0xFFFFFFFE
FATSECT = 0xFFFFFFFD
DIFSECT = 0xFFFFFFFC


def guid_le(data: bytes) -> str:
    d1, d2, d3 = struct.unpack("<IHH", data[:8])
    d4 = data[8:]
    return f"{d1:08X}-{d2:04X}-{d3:04X}-{d4[:2].hex().upper()}-{d4[2:].hex().upper()}"


class CFB:
    """Small read-only CFB parser sufficient for the observed Aurora OLE object."""

    def __init__(self, data: bytes):
        self.data = bytes(data)
        header = self.data[:512]
        if header[:8] != bytes.fromhex("D0CF11E0A1B11AE1"):
            raise ValueError("not a CFB/OLE compound file")

        (
            self.minor,
            self.major,
            self.byteorder,
            self.sector_shift,
            self.mini_sector_shift,
        ) = struct.unpack_from("<HHHHH", header, 24)
        self.sector_size = 1 << self.sector_shift
        self.mini_sector_size = 1 << self.mini_sector_shift
        self.num_fat = struct.unpack_from("<I", header, 44)[0]
        self.first_dir = struct.unpack_from("<I", header, 48)[0]
        self.mini_cutoff = struct.unpack_from("<I", header, 56)[0]
        self.first_minifat = struct.unpack_from("<I", header, 60)[0]
        self.num_minifat = struct.unpack_from("<I", header, 64)[0]
        self.first_difat = struct.unpack_from("<I", header, 68)[0]
        self.num_difat = struct.unpack_from("<I", header, 72)[0]

        difat = [x for x in struct.unpack_from("<109I", header, 76) if x not in (FREE, END)]
        cur = self.first_difat
        for _ in range(self.num_difat):
            if cur in (FREE, END):
                break
            vals = list(struct.unpack(f"<{self.sector_size // 4}I", self.sector(cur)))
            difat.extend(x for x in vals[:-1] if x not in (FREE, END))
            cur = vals[-1]
        self.fat_sectors = difat[: self.num_fat]

        self.fat: list[int] = []
        for sector_id in self.fat_sectors:
            self.fat.extend(struct.unpack(f"<{self.sector_size // 4}I", self.sector(sector_id)))

        directory = self.read_chain(self.first_dir)
        self.entries: list[dict] = []
        for offset in range(0, len(directory), 128):
            entry = directory[offset : offset + 128]
            if len(entry) < 128:
                break
            name_len = struct.unpack_from("<H", entry, 64)[0]
            name = entry[: max(0, name_len - 2)].decode("utf-16le", "replace") if name_len >= 2 else ""
            entry_type = entry[66]
            start = struct.unpack_from("<I", entry, 116)[0]
            size = struct.unpack_from("<Q", entry, 120)[0]
            if self.major == 3:
                size &= 0xFFFFFFFF
            self.entries.append(
                {
                    "index": offset // 128,
                    "name": name,
                    "type": entry_type,
                    "start": start,
                    "size": size,
                    "clsid": guid_le(entry[80:96]),
                }
            )

        self.root = next(e for e in self.entries if e["type"] == 5)

        self.minifat: list[int] = []
        if self.num_minifat:
            minifat_bytes = self.read_chain(self.first_minifat)
            self.minifat = list(
                struct.unpack(f"<{len(minifat_bytes) // 4}I", minifat_bytes[: len(minifat_bytes) // 4 * 4])
            )
        self.ministream = self.read_chain(self.root["start"])[: self.root["size"]]

    def sector(self, sector_id: int) -> bytes:
        offset = (sector_id + 1) * self.sector_size
        return self.data[offset : offset + self.sector_size]

    def chain_ids(self, start: int, table: list[int] | None = None) -> list[int]:
        table = self.fat if table is None else table
        out: list[int] = []
        seen: set[int] = set()
        cur = start
        while cur not in (FREE, END) and cur < len(table) and cur not in seen:
            out.append(cur)
            seen.add(cur)
            cur = table[cur]
        return out

    def read_chain(self, start: int) -> bytes:
        return b"".join(self.sector(s) for s in self.chain_ids(start))

    def read_stream(self, entry: dict) -> bytes:
        if entry["size"] < self.mini_cutoff and self.minifat:
            out = bytearray()
            for mini_sector in self.chain_ids(entry["start"], self.minifat):
                offset = mini_sector * self.mini_sector_size
                out += self.ministream[offset : offset + self.mini_sector_size]
            return bytes(out[: entry["size"]])
        return self.read_chain(entry["start"])[: entry["size"]]

    def directory_entry_file_offset(self, entry_index: int) -> int:
        byte_offset = entry_index * 128
        chain = self.chain_ids(self.first_dir)
        sector_id = chain[byte_offset // self.sector_size]
        return (sector_id + 1) * self.sector_size + byte_offset % self.sector_size
