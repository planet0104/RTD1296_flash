#!/usr/bin/env python3
"""用本机 hwsetting（DDR 参数）重新制作 dvrboot 烧写包。

BPI 公版 dvrboot.exe.bin 内嵌的是 4x4Gb@1866 的 DDR 参数。内存颗粒不同的板子
（例如家家云1: 2x8Gb@2133）必须换成本机原厂 hwsetting，并同步更新紧随其后的
SHA256（对 hwsetting 前 0xBE4 字节计算），否则 ROM 报 `hwset verify fail (0x14)`。

hwsetting 来源二选一:
  --low128 low128MiB.bin    从能启动时备份的 eMMC 前 128MiB 里按特征码抽取
  --hwsetting file.bin      直接给 3072 字节的 hwsetting

用法:
    make_dvrboot.py --low128 low128MiB.bin --out dvrboot_mine.bin
"""
import argparse
import hashlib
import sys

BASE_MD5 = "91431a65c402c418360510f3392e5bc6"   # BPI dvrboot.exe.bin
HS_OFFSET = 198504
HS_SIZE = 3072
HS_HASH_LEN = 0xBE4
HS_SIGNATURE = bytes.fromhex("f0ffffff0000000032700098")
BASE_HS_SHA_PREFIX = "f90ba908"


def extract_from_low128(path):
    data = open(path, "rb").read(16 * 1024 * 1024)
    pos = data.find(HS_SIGNATURE)
    if pos < 0:
        sys.exit("在 %s 里没找到 hwsetting 特征码" % path)
    return data[pos:pos + HS_SIZE]


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="firmware/uboot/upstream/dvrboot.exe.bin")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--low128")
    src.add_argument("--hwsetting")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    base = bytearray(open(a.base, "rb").read())
    if hashlib.md5(base).hexdigest() != BASE_MD5:
        sys.exit("底包不是 BPI 原版 dvrboot.exe.bin（MD5 不符），偏移不可信")
    if not hashlib.sha256(base[HS_OFFSET:HS_OFFSET + HS_HASH_LEN]).hexdigest().startswith(BASE_HS_SHA_PREFIX):
        sys.exit("底包 hwsetting 校验异常")

    hs = extract_from_low128(a.low128) if a.low128 else open(a.hwsetting, "rb").read()
    if len(hs) != HS_SIZE or hs[:12] != HS_SIGNATURE:
        sys.exit("hwsetting 必须是 %d 字节且以特征码开头" % HS_SIZE)

    base[HS_OFFSET:HS_OFFSET + HS_SIZE] = hs
    base[HS_OFFSET + HS_SIZE:HS_OFFSET + HS_SIZE + 32] = hashlib.sha256(hs[:HS_HASH_LEN]).digest()
    open(a.out, "wb").write(base)
    print("wrote", a.out, "md5", hashlib.md5(base).hexdigest())


if __name__ == "__main__":
    main()
