#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""诊断 / 修复 eMMC 根分区的 ext4 掉电损坏。

两种模式：
  --check    只读检查（e2fsck -fn），安全，不改任何东西
  --fix      在线修复（e2fsck -fy），根分区必须处于 ro 挂载或系统空闲
  --journal  加回 journal（tune2fs -j），e2fsprogs 1.43+ 可在线执行
  --all      依次执行 check -> fix -> journal

前置：板子已启动到登录界面，串口在线，root 密码正确。
依赖：pip install pyserial

示例：
    python fix_ext4_powerloss.py --check
    python fix_ext4_powerloss.py --all --backup-dir /tmp/usb/rescue
"""
import sys
import time
import re
import argparse

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

try:
    import serial
except ImportError:
    sys.exit("请先安装 pyserial:  python -m pip install pyserial")

DEV = "/dev/mmcblk1p1"
PROMPT_RE = re.compile(rb"root@[^\r\n]*[#$]\s*$")


def rd(s, sec=0.3):
    out = b""
    end = time.time() + sec
    while time.time() < end:
        d = s.read(8192)
        if d:
            out += d
        else:
            time.sleep(0.01)
    return out


def wait(s, pats, timeout=20):
    out = b""
    end = time.time() + timeout
    while time.time() < end:
        d = s.read(8192)
        if d:
            out += d
            t = out.decode("utf-8", "replace")
            for p in pats:
                if p in t:
                    return out, p
        else:
            time.sleep(0.01)
    return out, None


def clean(b):
    t = b.decode("utf-8", "replace")
    t = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", t)
    return t.replace("\r\n", "\n").replace("\r", "\n")


def login(s, user, password):
    s.write(b"\r")
    out, hit = wait(s, ["login:", "# ", "$ "], 6)
    if hit in ("# ", "$ "):
        return True
    if hit != "login:":
        return False
    s.write(user.encode() + b"\r")
    out, hit = wait(s, ["Password:", "login:"], 8)
    if hit != "Password:":
        return False
    s.write(password.encode() + b"\r")
    out, hit = wait(s, ["# ", "$ ", "Login incorrect"], 12)
    return hit in ("# ", "$ ")


def run(s, cmd, timeout=900):
    s.write(b"\r")
    rd(s, 0.2)
    s.write(cmd.encode() + b"\r")
    buf = b""
    end = time.time() + timeout
    while time.time() < end:
        d = s.read(8192)
        if d:
            buf += d
            if PROMPT_RE.search(buf):
                rd(s, 0.5)
                break
        else:
            time.sleep(0.01)
    return clean(buf)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default="COM3")
    ap.add_argument("--user", default="root")
    ap.add_argument("--password", default="bananapi")
    ap.add_argument("--dev", default=DEV)
    ap.add_argument("--check", action="store_true", help="只读检查 e2fsck -fn")
    ap.add_argument("--fix", action="store_true", help="在线修复 e2fsck -fy")
    ap.add_argument("--journal", action="store_true", help="加回 journal（tune2fs -j）")
    ap.add_argument("--all", action="store_true", help="check + fix + journal")
    ap.add_argument("--backup-dir", default="/tmp/usb/rescue",
                    help="U 盘挂载点下的备份目录（--fix 前建议先备份）")
    a = ap.parse_args()

    if not any([a.check, a.fix, a.journal, a.all]):
        ap.print_help()
        return 1

    do_check = a.check or a.all
    do_fix = a.fix or a.all
    do_journal = a.journal or a.all

    s = serial.Serial(a.port, 115200, bytesize=8, parity="N", stopbits=1, timeout=0.1)
    s.dtr = True
    s.rts = True
    try:
        rd(s, 0.4)
        if not login(s, a.user, a.password):
            sys.exit("[-] 登录失败")
        print("[+] 已登录 %s" % a.port)

        print("\n===== 当前状态 =====")
        print(run(s, "mount | grep ' / '; df -h /", timeout=30))
        print(run(s, "tune2fs -l %s | grep -iE 'features|state|Last checked|Maximum mount'" % a.dev,
                  timeout=30))

        if do_check:
            print("\n===== e2fsck -fn（只读检查）=====")
            print(run(s, "e2fsck -fn %s 2>&1 | tail -50" % a.dev, timeout=900))

        if do_fix:
            print("\n===== 备份到 %s =====" % a.backup_dir)
            print(run(s, "mkdir -p %s && tar czf %s/etc.tar.gz /etc 2>/dev/null; "
                         "tar czf %s/home.tar.gz /home 2>/dev/null; ls -lh %s"
                      % (a.backup_dir, a.backup_dir, a.backup_dir, a.backup_dir), timeout=600))

            print("\n===== e2fsck -fy（修复，请勿断电）=====")
            print(run(s, "e2fsck -fy %s 2>&1 | tail -60" % a.dev, timeout=1800))

        if do_journal:
            print("\n===== tune2fs -j（加回 journal）=====")
            print(run(s, "tune2fs -j %s 2>&1" % a.dev, timeout=300))
            print(run(s, "tune2fs -l %s | grep -iE 'features|Journal inode'" % a.dev, timeout=30))

        print("\n===== 结果 =====")
        print(run(s, "tune2fs -l %s | grep -iE 'state|features'" % a.dev, timeout=30))
        print("\n[!] 若文件系统被修改，请执行:  reboot -f")
    finally:
        s.close()


if __name__ == "__main__":
    main()
