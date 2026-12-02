#!/usr/bin/env python3
"""通过串口 + U-Boot 重置 Debian 的 root 密码（不需要知道旧密码）。

原理：在 U-Boot 里把内核的 init 临时换成 /bin/sh，启动后直接得到 root shell，
用 chpasswd 改密码，然后重启。全程不执行 saveenv，改动只对这一次启动有效。

    python3 reset_root_password.py --password NEWPASS
    python3 reset_root_password.py --password NEWPASS --port /dev/cu.usbserial-1330

脚本会:
  1. 如果系统正在运行，先用 SysRq 重启（需要内核开启 SysRq，BPI 官方内核默认开启）
  2. 在 Esc 窗口内进入 BPI-W2>
  3. setenv emmcroot_args ... init=/bin/sh，run set_emmcbootargs，bootr
  4. 等到 shell 提示符后执行 chpasswd，sync，reboot -f
  5. 等系统重新启动，用新密码登录验证

注意：这会重启板子，正在运行的服务和未保存的数据都会丢失。
"""
import argparse
import sys
import time

import rtdserial as rtd

ROOT_DEV = "/dev/mmcblk1p1"


def read_for(s, seconds):
    end = time.time() + seconds
    buf = bytearray()
    while time.time() < end:
        d = s.read(8192)
        if d:
            buf += d
        else:
            time.sleep(0.05)
    return bytes(buf)


def wait_for(s, pattern, timeout, buf=None):
    """读取串口直到出现 pattern，返回累计输出。"""
    buf = bytearray(buf or b"")
    end = time.time() + timeout
    while time.time() < end:
        d = s.read(8192)
        if d:
            buf += d
            if pattern in buf:
                return True, bytes(buf)
        else:
            time.sleep(0.05)
    return False, bytes(buf)


def ensure_uboot(s):
    """系统在运行时先用 SysRq 重启，然后抢 U-Boot 提示符。"""
    while s.read(8192):
        pass
    s.write(b"\r")
    time.sleep(0.5)
    rtd.sysrq_reboot(s)
    if not rtd.enter_uboot(s, timeout=150):
        sys.exit("没有进入 U-Boot。请断电再上电，并在上电后立即按 Esc。")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    ap.add_argument("--password", required=True, help="新的 root 密码")
    a = ap.parse_args()
    if any(c in a.password for c in "'\"\\ \r\n$`"):
        sys.exit("密码里不能有空格、引号、反斜杠、$ 或 ` 等字符")

    s = rtd.open_port(a.port)
    ensure_uboot(s)
    print("已进入 U-Boot", flush=True)

    rtd.cmd(s, "setenv emmcroot_args root=%s rootfstype=ext4 rootwait rw init=/bin/sh" % ROOT_DEV)
    rtd.cmd(s, "run set_emmcbootargs")
    bootargs = rtd.cmd(s, "printenv bootargs").decode("utf-8", "replace")
    if "init=/bin/sh" not in bootargs:
        sys.exit("bootargs 没有 init=/bin/sh，已停止。\n%s" % bootargs)
    print("bootargs 已设为单用户 shell，不保存环境变量", flush=True)

    s.write(b"bootr\r")
    buf = bytearray()
    end = time.time() + 240
    while time.time() < end:
        s.write(b"echo SHELL_$((3*3))\r")
        ok, buf = wait_for(s, b"SHELL_9", timeout=5, buf=buf)
        if ok:
            break
    else:
        sys.exit("没有等到 shell（探测命令无回应）")
    time.sleep(1)

    cmd_line = "mount -o remount,rw / 2>/dev/null; echo 'root:%s' | chpasswd; echo CHPASSWD_RC=$?\r" % a.password
    s.write(cmd_line.encode())
    ok, buf = wait_for(s, b"CHPASSWD_RC=0", timeout=30, buf=buf)
    if not ok:
        sys.exit("chpasswd 失败，请检查串口输出。板子仍停在 shell，手动处理后再 reboot -f。")
    print("root 密码已修改", flush=True)

    s.write(b"sync; reboot -f\r")
    print("已发送 reboot -f，等待系统重新启动……", flush=True)
    s.close()

    if verify(a.port, a.password):
        print("VERIFY_OK: 用新密码登录成功", flush=True)
    else:
        sys.exit("VERIFY_FAIL: 没能用新密码登录，请查看串口输出")


def verify(port, password, timeout=300):
    """重启后用新密码登录，确认可用。"""
    s = rtd.open_port(port)
    end = time.time() + timeout
    while time.time() < end:
        s.write(b"\r")
        out = read_for(s, 2).decode("utf-8", "replace")
        if "login:" in out:
            break
    else:
        sys.exit("等不到 login: 提示符")
    s.write(b"root\r")
    read_for(s, 2)
    s.write(password.encode() + b"\r")
    read_for(s, 3)
    s.write(b"echo LOGIN_OK_$((6*7))\r")
    ok, _ = wait_for(s, b"LOGIN_OK_42", timeout=10)
    s.write(b"exit\r")
    s.close()
    return ok


if __name__ == "__main__":
    main()
