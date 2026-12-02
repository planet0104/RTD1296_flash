#!/usr/bin/env python3
"""在 U-Boot 里把 U 盘上的文件分块写入 eMMC（只依赖串口 + FAT32 U 盘）。

U 盘根目录需要有 prep_bpi_image.py 生成的文件:
    rootfs.part00 rootfs.part01 ...   根文件系统分片（FAT32 单文件 < 4GiB）
    uImage  bpi-w2.dtb  bluecore.audio
    fw_tbl_normal.bin  fw_tbl_gold.bin
    mbr_sector0.bin                   （可选，仅 eMMC 没有分区表时用）

--dir 指向电脑上与 U 盘内容相同的目录，只用来读取文件大小。
先让板子进入 U-Boot（BPI-W2> 提示符），再运行本脚本。

    python3 uboot_flash_emmc.py --dir /Volumes/USB --rootfs --boot
    python3 uboot_flash_emmc.py --dir /Volumes/USB --verify     # 只比对，不写入

所有 U-Boot 数值参数必须带 0x 前缀（十进制会被当成十六进制，写到错误位置）。
"""
import argparse
import glob
import os
import re
import sys
import time

import rtdserial as rtd

SECTOR = 512
CHUNK = 64 * 1024 * 1024
ROOT_SECT = 0x40000
RAM = "0x30000000"
RAM_VERIFY = "0x38000000"

# 文件名 -> (eMMC 起始扇区)
BOOT_ITEMS = [
    ("fw_tbl_normal.bin", 0x3100),
    ("fw_tbl_gold.bin", 0x3140),
    ("uImage", 0x3581),
    ("bpi-w2.dtb", 0x3381),
    ("bluecore.audio", 0xD800),
]


def fail(s, msg):
    print("FAIL", msg, flush=True)
    s.close()
    sys.exit(1)


def load(s, name, size, offset=None, timeout=300):
    c = "fatload usb 0:1 %s %s" % (RAM, name)
    if offset is not None:
        c += " %#x %#x" % (size, offset)
    r = rtd.cmd(s, c, timeout)
    if not rtd.ok(r, rb"\d+\s*bytes read"):
        fail(s, "fatload " + name)


def write_rootfs(s, d):
    parts = sorted(glob.glob(os.path.join(d, "rootfs.part*")))
    if not parts:
        fail(s, "目录里没有 rootfs.part*")
    total = sum(os.path.getsize(p) for p in parts)
    sect, done, t0 = ROOT_SECT, 0, time.time()
    for p in parts:
        name, psz = os.path.basename(p), os.path.getsize(p)
        off = 0
        while off < psz:
            n = min(CHUNK, psz - off)
            if n % SECTOR:
                fail(s, "%s 大小不是 512 的整数倍" % name)
            load(s, name, n, off)
            nsect = n // SECTOR
            r = rtd.cmd(s, "mmc write %s %#x %#x" % (RAM, sect, nsect), 300)
            if not rtd.ok(r, rb"blocks written: OK"):
                fail(s, "mmc write sect %#x" % sect)
            sect += nsect
            off += n
            done += n
            print("PROGRESS %.1f%% sect=%#x t=%ds" % (100.0 * done / total, sect, time.time() - t0), flush=True)
    print("ROOTFS_WRITE_DONE", flush=True)


def write_or_verify(s, d, name, sect, verify_only):
    path = os.path.join(d, name)
    size = os.path.getsize(path)
    nsect = (size + SECTOR - 1) // SECTOR
    load(s, name, size)
    if not verify_only:
        r = rtd.cmd(s, "mmc write %s %#x %#x" % (RAM, sect, nsect), 180)
        if not rtd.ok(r, rb"blocks written: OK"):
            fail(s, "mmc write " + name)
    rtd.cmd(s, "mmc read %s %#x %#x" % (RAM_VERIFY, sect, nsect), 180)
    r = rtd.cmd(s, "cmp.b %s %s %#x" % (RAM, RAM_VERIFY, size), 60)
    # 不一致时 U-Boot 也会打印 "Total of N byte(s) were the same"（N 小于 size），
    # 所以必须比较 N 与文件大小，不能只匹配这句话
    m = re.search(rb"Total of (\d+) byte\(s\) were the same", r)
    if b"!=" in r or (m and int(m.group(1)) != size):
        fail(s, "%s 与 eMMC 内容不一致" % name)
    elif m and int(m.group(1)) == size:
        print("OK     %-18s sect=%#x size=%d" % (name, sect, size), flush=True)
    else:
        fail(s, "%s: cmp.b 没有给出结论" % name)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    ap.add_argument("--dir", required=True)
    ap.add_argument("--mbr", action="store_true", help="写 mbr_sector0.bin 到扇区 0（仅当 eMMC 没有分区表）")
    ap.add_argument("--rootfs", action="store_true", help="写根文件系统")
    ap.add_argument("--boot", action="store_true", help="写 kernel / dtb / audio / fw_tbl")
    ap.add_argument("--verify", action="store_true", help="只比对 boot 项，不写入")
    a = ap.parse_args()
    if not (a.mbr or a.rootfs or a.boot or a.verify):
        ap.error("至少选一项: --mbr --rootfs --boot --verify")

    s = rtd.open_port(a.port)
    r = rtd.cmd(s, "usb start", 90)
    if rtd.ok(r, rb"Bad device"):
        fail(s, "usb start 失败，请确认 U 盘是 FAT32 且已插好")

    if a.mbr:
        write_or_verify(s, a.dir, "mbr_sector0.bin", 0, False)
    if a.rootfs:
        write_rootfs(s, a.dir)
    if a.boot or a.verify:
        for name, sect in BOOT_ITEMS:
            write_or_verify(s, a.dir, name, sect, a.verify and not a.boot)
    print("ALL_DONE", flush=True)
    s.close()


if __name__ == "__main__":
    main()
