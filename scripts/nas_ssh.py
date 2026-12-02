#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""串口登录板子并批量执行命令（掉电修复/日常诊断都用它）。

用法：
    python nas_ssh.py "cmd1" "cmd2" ...

依赖：pip install pyserial
串口默认 COM3（Windows）/ /dev/ttyUSB0（Linux），可用 --port 改。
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

PROMPT_RE = re.compile(rb"root@[^\r\n]*[#$]\s*$")

USER = "root"
PASSWORD = "bananapi"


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


def login(s, user=USER, password=PASSWORD):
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


def run(s, cmd, timeout=120, settle=0.5):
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
                rd(s, settle)
                break
        else:
            time.sleep(0.01)
    return clean(buf)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COM3")
    ap.add_argument("--user", default=USER)
    ap.add_argument("--password", default=PASSWORD)
    ap.add_argument("--timeout", type=float, default=120)
    ap.add_argument("cmds", nargs="*", help="要执行的命令")
    a = ap.parse_args()

    cmds = a.cmds or ["id; uname -a"]
    s = serial.Serial(a.port, 115200, bytesize=8, parity="N", stopbits=1, timeout=0.1)
    s.dtr = True
    s.rts = True
    try:
        rd(s, 0.4)
        if not login(s, a.user, a.password):
            sys.exit("[-] 登录失败，请确认板子已启动到 login: 且密码正确")
        print("[+] 已登录 %s" % a.port)
        for c in cmds:
            print("\n########## $ %s" % c)
            print(run(s, c, timeout=a.timeout))
    finally:
        s.close()


if __name__ == "__main__":
    main()
