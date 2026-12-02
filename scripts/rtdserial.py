"""U-Boot 串口交互的公共函数（供 uboot_*.py 使用）。"""
import glob
import re
import sys
import time

import serial

PROMPT = b"BPI-W2>"


def open_port(port=None):
    port = port or (sorted(glob.glob("/dev/cu.usbserial*") + glob.glob("/dev/ttyUSB*")) or [None])[0]
    if not port:
        sys.exit("没找到 USB 串口，请用 --port 指定")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    return serial.Serial(port, 115200, timeout=0.1)


def sysrq_reboot(s):
    """从运行中的 Linux 串口控制台重启: BREAK + 'b'（需内核开启 SysRq）。"""
    s.send_break(duration=0.5)
    time.sleep(1)
    s.write(b"b")


def enter_uboot(s, timeout=120):
    """持续发 Esc，直到出现 BPI-W2> 提示符。板子需要在此期间上电/重启。

    已经停在提示符时 U-Boot 不会重新打印它，所以同时发回车让它回显。
    """
    buf = bytearray()
    end = time.time() + timeout
    while time.time() < end:
        s.write(b"\x1b\r")
        buf += s.read(4096)
        if PROMPT in buf:
            time.sleep(0.5)
            s.read(4096)
            return True
        time.sleep(0.3)
    return False


def cmd(s, c, timeout=300):
    """执行一条 U-Boot 命令，返回回显。首字符偶尔会被吞，所以先发回车并稍等。"""
    while s.read(8192):
        pass
    s.write(b"\r")
    time.sleep(0.4)
    while s.read(8192):
        pass
    s.write((c + "\r").encode())
    s.flush()
    end = time.time() + timeout
    buf = bytearray()
    while time.time() < end:
        d = s.read(8192)
        if d:
            buf += d
            if PROMPT in buf[len(c) + 2:]:
                time.sleep(0.2)
                buf += s.read(8192)
                break
        else:
            time.sleep(0.02)
    return bytes(buf)


def ok(output, pattern):
    return re.search(pattern, output, re.I) is not None
