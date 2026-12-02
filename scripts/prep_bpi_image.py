#!/usr/bin/env python3
"""把 BPI-W2 官方 sd-emmc 镜像拆成 U 盘刷机包（不需要挂载、不需要 root）。

输入: 解压后的 .img（Debian 9 / Ubuntu 18.04 等 BPI 官方镜像，布局相同）
输出目录（拷到 FAT32 U 盘根目录）:
    rootfs.part00 ...        第 2 分区（ext4 根文件系统），每片 3GiB
    uImage bpi-w2.dtb bluecore.audio   取自第 1 分区 bananapi/bpi-w2/linux/
    fw_tbl_normal.bin fw_tbl_gold.bin  含 KERNEL/DTB/AUDIO 三项的固件表
    mbr_sector0.bin                    （可选）本机原厂 MBR

    python3 prep_bpi_image.py --image debian9.img --out /Volumes/USB
"""
import argparse
import os
import shutil
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_fw_tbl import build  # noqa: E402

PART_SIZE = 3 * 1024 ** 3
BOOT_DIR = ["bananapi", "bpi-w2", "linux"]
BOOT_FILES = ["uImage", "bpi-w2.dtb", "bluecore.audio"]
EMMC_ROOT_SECTORS = 0xDFFFF0  # 本机 eMMC 根分区容量


def read_mbr(f):
    f.seek(0)
    m = f.read(512)
    if m[510:512] != b"\x55\xaa":
        sys.exit("不是带 MBR 的整盘镜像")
    parts = []
    for i in range(4):
        e = m[446 + 16 * i:462 + 16 * i]
        if e[4]:
            parts.append((e[4], *struct.unpack("<II", e[8:16])))
    return parts


class Fat:
    """只读 FAT16 / FAT32，仅够按路径取文件（支持长文件名）。"""

    def __init__(self, f, start_sector):
        self.f, self.base = f, start_sector * 512
        b = self._read(0, 512)
        self.bps = struct.unpack_from("<H", b, 11)[0]
        self.spc = b[13]
        reserved = struct.unpack_from("<H", b, 14)[0]
        nfats = b[16]
        fatsz16 = struct.unpack_from("<H", b, 22)[0]
        self.fat32 = fatsz16 == 0
        fatsz = struct.unpack_from("<I", b, 36)[0] if self.fat32 else fatsz16
        self.fat_off = reserved * self.bps
        root_off = (reserved + nfats * fatsz) * self.bps
        if self.fat32:
            self.root = struct.unpack_from("<I", b, 44)[0]
            self.data_off = root_off
        else:
            self.root = 0  # FAT16 根目录是固定区域，不在簇链里
            root_len = struct.unpack_from("<H", b, 17)[0] * 32
            self.root_blob = self._read(root_off, root_len)
            self.data_off = root_off + (root_len + self.bps - 1) // self.bps * self.bps
        self.csize = self.bps * self.spc
        self.eoc = 0x0FFFFFF8 if self.fat32 else 0xFFF8

    def _read(self, off, n):
        self.f.seek(self.base + off)
        return self.f.read(n)

    def _chain(self, c):
        width = 4 if self.fat32 else 2
        while c < self.eoc:
            yield c
            raw = self._read(self.fat_off + c * width, width)
            c = int.from_bytes(raw, "little") & (0x0FFFFFFF if self.fat32 else 0xFFFF)

    def _cluster(self, c):
        return self._read(self.data_off + (c - 2) * self.csize, self.csize)

    def _dir_blobs(self, cluster):
        if cluster == 0:
            yield self.root_blob
        else:
            for c in self._chain(cluster):
                yield self._cluster(c)

    def _entries(self, cluster):
        lfn = []
        for data in self._dir_blobs(cluster):
            for i in range(0, len(data), 32):
                e = data[i:i + 32]
                if e[0] == 0:
                    return
                if e[0] == 0xE5:
                    lfn = []
                    continue
                if e[11] == 0x0F:
                    part = (e[1:11] + e[14:26] + e[28:32]).decode("utf-16-le").split("\x00")[0].split("\uffff")[0]
                    lfn.insert(0, part)
                    continue
                short = e[0:8].decode("latin1").rstrip() + ("." + e[8:11].decode("latin1").rstrip() if e[8:11].strip() else "")
                name = "".join(lfn) or short
                lfn = []
                hi, lo = struct.unpack_from("<H", e, 20)[0], struct.unpack_from("<H", e, 26)[0]
                yield name, (hi << 16) | lo, struct.unpack_from("<I", e, 28)[0], bool(e[11] & 0x10)

    def read_file(self, path):
        cluster = self.root
        for part in path:
            for name, c, size, is_dir in self._entries(cluster):
                if name.lower() == part.lower():
                    cluster = c
                    break
            else:
                raise FileNotFoundError("/".join(path))
        data = b"".join(self._cluster(c) for c in self._chain(cluster))
        return data[:size]


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mbr", default=os.path.join(os.path.dirname(__file__), "..", "firmware", "emmc", "mbr_sector0.bin"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    with open(a.image, "rb") as f:
        parts = read_mbr(f)
        fat = next((p for p in parts if p[0] in (0x0B, 0x0C, 0x0E)), None)
        root = next((p for p in parts if p[0] == 0x83), None)
        if not fat or not root:
            sys.exit("没找到 FAT 引导分区或 ext4 根分区: %r" % (parts,))
        if root[2] > EMMC_ROOT_SECTORS:
            sys.exit("根分区 %d 扇区超过 eMMC 根分区容量 %d" % (root[2], EMMC_ROOT_SECTORS))

        fs = Fat(f, fat[1])
        boot = {}
        for name in BOOT_FILES:
            boot[name] = fs.read_file(BOOT_DIR + [name])
            with open(os.path.join(a.out, name), "wb") as o:
                o.write(boot[name])
            print("boot file %-15s %9d bytes" % (name, len(boot[name])))

        table = build(boot["uImage"], boot["bpi-w2.dtb"], boot["bluecore.audio"])
        for n in ("fw_tbl_normal.bin", "fw_tbl_gold.bin"):
            with open(os.path.join(a.out, n), "wb") as o:
                o.write(table)
        print("fw_tbl checksum 0x%04X" % struct.unpack_from("<I", table, 8)[0])

        if os.path.isfile(a.mbr):
            shutil.copy(a.mbr, os.path.join(a.out, "mbr_sector0.bin"))

        f.seek(root[1] * 512)
        left, idx = root[2] * 512, 0
        while left:
            n = min(PART_SIZE, left)
            path = os.path.join(a.out, "rootfs.part%02d" % idx)
            with open(path, "wb") as o:
                remain = n
                while remain:
                    buf = f.read(min(64 * 1024 * 1024, remain))
                    o.write(buf)
                    remain -= len(buf)
            print("rootfs part%02d %d bytes" % (idx, n))
            left -= n
            idx += 1
    print("完成。把 %s 里的文件拷到 FAT32 U 盘根目录。" % a.out)


if __name__ == "__main__":
    main()
