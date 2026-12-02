#!/usr/bin/env python3
"""生成 eMMC 固件描述表 fw_tbl（含 KERNEL / DTB / AUDIO 三项）。

U-Boot 的 bootr 只加载 fw_tbl 里列出的固件。缺少 AUDIO（type 7）时 AVCPU
不会被拉起，HDMI 黑屏。表项里的 size / sha256 必须与写入 eMMC 的文件一致。

用法:
    build_fw_tbl.py --kernel uImage --dtb bpi-w2.dtb --audio bluecore.audio \
                    --out-normal fw_tbl_normal.bin --out-gold fw_tbl_gold.bin

写入 eMMC（扇区号均为十六进制）:
    NORMAL 表 -> 0x3100    GOLD 表 -> 0x3140    （各 8 个扇区 = 4096 字节）
"""
import argparse
import hashlib
import os
import struct

KERNEL_FLASH, KERNEL_LOAD, KERNEL_SLOT = 0x6B0200, 0x03000000, 0x013F5A00
DTB_FLASH, DTB_LOAD, DTB_SLOT = 0x670200, 0x02100000, 0x00040000
AUDIO_FLASH, AUDIO_LOAD = 0x1B00000, 0x0F900000

# 表头之后 0x60 字节的分区描述，所有 BPI-W2 / 家家云1 的表内容相同
PART_LIST = bytes.fromhex(
    "0180000000080000000002000000000000000000000000000000000000000000"
    "000000000000000000000000000000000200000000c0010000000104010000002f"
    "00000000000000000000000000000000000000000000000000000000000000"
)
assert len(PART_LIST) == 0x60

TYPE_KERNEL, TYPE_DTB, TYPE_AUDIO = 2, 4, 7


def entry(etype, load, flash, data, slot):
    e = bytearray(64)
    e[0x00] = etype
    e[0x01] = 0x80
    struct.pack_into("<H", e, 0x08, load >> 16)
    struct.pack_into("<Q", e, 0x0A, flash)
    struct.pack_into("<I", e, 0x12, len(data))
    struct.pack_into("<I", e, 0x16, slot)
    e[0x1A:0x3A] = hashlib.sha256(data).digest()
    return bytes(e)


def build(kernel, dtb, audio):
    assert len(dtb) <= DTB_SLOT, "DTB 超出槽位"
    assert KERNEL_FLASH + len(kernel) <= AUDIO_FLASH, "kernel 会覆盖 AUDIO 区"
    audio_slot = (len(audio) + 0x1FF) & ~0x1FF
    entries = (
        entry(TYPE_KERNEL, KERNEL_LOAD, KERNEL_FLASH, kernel, KERNEL_SLOT)
        + entry(TYPE_DTB, DTB_LOAD, DTB_FLASH, dtb, DTB_SLOT)
        + entry(TYPE_AUDIO, AUDIO_LOAD, AUDIO_FLASH, audio, audio_slot)
    )
    t = bytearray(4096)
    t[0:8] = b"VERONA__"
    struct.pack_into("<I", t, 0x0C, 2)  # 版本号，必须是 2，不是表项数量
    struct.pack_into("<I", t, 0x14, 0x200)
    struct.pack_into("<I", t, 0x18, len(PART_LIST))
    struct.pack_into("<I", t, 0x1C, len(entries))
    t[0x20:0x20 + len(PART_LIST)] = PART_LIST
    t[0x80:0x80 + len(entries)] = entries
    end = 0x20 + len(PART_LIST) + len(entries)
    struct.pack_into("<I", t, 0x08, sum(t[0x0C:end]) & 0xFFFFFFFF)
    return bytes(t)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kernel", required=True)
    ap.add_argument("--dtb", required=True)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--out-normal", default="fw_tbl_normal.bin")
    ap.add_argument("--out-gold", default="fw_tbl_gold.bin")
    a = ap.parse_args()

    kernel, dtb, audio = (open(p, "rb").read() for p in (a.kernel, a.dtb, a.audio))
    table = build(kernel, dtb, audio)
    for path in (a.out_normal, a.out_gold):
        with open(path, "wb") as f:
            f.write(table)

    print("checksum = 0x%04X" % struct.unpack_from("<I", table, 8)[0])
    for name, d in (("kernel", kernel), ("dtb", dtb), ("audio", audio)):
        print("%-6s %9d bytes  sha256 %s" % (name, len(d), hashlib.sha256(d).hexdigest()))
    print("wrote", os.path.abspath(a.out_normal), os.path.abspath(a.out_gold))


if __name__ == "__main__":
    main()
