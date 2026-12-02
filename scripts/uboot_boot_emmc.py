#!/usr/bin/env python3
"""进入 U-Boot 并从 eMMC 启动（走 fw_tbl 的 bootr 路径）。

默认 bootcmd 会先执行 set_sdbootargs，把 bootargs 改成 SD 卡的 root 设备。
此时再手输 bootr 会用错误的 root= 导致一直 `Waiting for root device`。
所以必须先 `run set_emmcbootargs` 再 `bootr`。

    python3 uboot_boot_emmc.py                       # 板子已在 BPI-W2>，或马上断电上电
    python3 uboot_boot_emmc.py --sysrq-reboot        # 板子在运行 Linux，先用 SysRq 重启
    python3 uboot_boot_emmc.py --set-root /dev/mmcblk1p1 --save   # 顺便修正并保存 root 设备

root 设备名随内核而变:
    BPI 官方内核 4.9.119 (Debian / BPI Ubuntu) : /dev/mmcblk1p1
    hanwckf 内核 4.9.183 (raycloud Ubuntu)     : /dev/mmcblk2p1
"""
import argparse
import sys

import rtdserial as rtd


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    ap.add_argument("--sysrq-reboot", action="store_true")
    ap.add_argument("--set-root", metavar="DEV")
    ap.add_argument("--save", action="store_true", help="saveenv")
    ap.add_argument("--no-boot", action="store_true", help="只进 U-Boot 并打印 bootargs，不启动")
    a = ap.parse_args()

    s = rtd.open_port(a.port)
    if a.sysrq_reboot:
        rtd.sysrq_reboot(s)
    print("等待 BPI-W2> ...（必要时现在给板子断电再上电）", flush=True)
    if not rtd.enter_uboot(s):
        sys.exit("没进到 U-Boot")

    if a.set_root:
        rtd.cmd(s, "setenv emmcroot_args root=%s rootfstype=ext4 rootwait rw" % a.set_root)
        if a.save:
            rtd.cmd(s, "saveenv")
    rtd.cmd(s, "run set_emmcbootargs")
    print(rtd.cmd(s, "printenv bootargs").decode("utf-8", "replace"))
    if a.no_boot:
        return
    s.write(b"bootr\r")
    print("已发送 bootr，之后请直接观察串口 / HDMI。", flush=True)


if __name__ == "__main__":
    main()
