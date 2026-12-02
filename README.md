# RTD1296 刷机资料（家家云1 / Banana Pi BPI-W2 同方案）

Realtek RTD1296 小盒子（家家云1、BPI-W2 等）通过串口刷 U-Boot、往 eMMC 刷 Debian 9 / Ubuntu、并让 HDMI 出画面的完整资料。内容来自一块家家云1（2×K4A8G165WB，2 GB 内存）上的实机操作。

> **风险提示**
> - 引导区里的 DDR 参数（hwsetting）必须与本板内存颗粒一致，刷了别的板子的引导会直接变砖，只能靠串口 ROM 恢复。
> - 刷机前先备份 eMMC 前 128 MiB，见 [docs/02-uboot-serial-recovery.md](docs/02-uboot-serial-recovery.md)。
> - 不要拿 Android 整盘镜像直接 `dd` 到 eMMC，它会覆盖 bootloader。

## 目录

| 文档 | 内容 |
|---|---|
| [docs/01-hardware.md](docs/01-hardware.md) | 硬件参数、启动链、串口 |
| [docs/02-uboot-serial-recovery.md](docs/02-uboot-serial-recovery.md) | 串口烧写 / 恢复 U-Boot、DDR 适配、备份 |
| [docs/03-emmc-layout-and-fwtbl.md](docs/03-emmc-layout-and-fwtbl.md) | eMMC 布局、fw_tbl 结构与校验、U-Boot 命令与环境变量 |
| [docs/04-debian9.md](docs/04-debian9.md) | 刷 Debian 9 到 eMMC（已实机验证，HDMI + lightdm） |
| [docs/05-ubuntu.md](docs/05-ubuntu.md) | 刷 Ubuntu 的几种方式及 HDMI 注意点 |
| [docs/06-hdmi-fix.md](docs/06-hdmi-fix.md) | HDMI 黑屏的根因与修复 |
| [docs/07-pitfalls.md](docs/07-pitfalls.md) | 踩坑清单 |
| [docs/08-wifi-rtl8822be-dead-end.md](docs/08-wifi-rtl8822be-dead-end.md) | 板载 WiFi 走不通的记录（已排除的方向，避免重复） |
| [docs/09-rootfs-power-loss-repair.md](docs/09-rootfs-power-loss-repair.md) | **掉电导致根分区只读的诊断与修复 + log2ram 优化**（已实机验证） |
| [docs/downloads.md](docs/downloads.md) | 镜像与源码下载地址 |

## 仓库结构

```
firmware/
  uboot/
    dvrboot_8gb_shaok.bin          ROM 恢复用烧写包（本板 2×8Gb DDR4 参数，SHA256 已更新）
    board_hwsetting_rom.bin        本板原厂 hwsetting（3072 字节）
    from_working_emmc/             本板能启动时从 eMMC 取出的 fsbl / uboot / 前 4 MiB
    upstream/                      BPI 公版 dvrboot.exe.bin 与公版 hwsetting（仅作底包）
  fw_tbl/official_debian9_*.bin    官方 Debian 9 文件对应的 fw_tbl（含 AUDIO 项）
  emmc/mbr_sector0.bin             本板 MBR（根分区 0x40000 起）
  SHA256SUMS
pictures/                          主板、串口接线、内存颗粒照片
scripts/
  rom_flash_recover.py             串口 ROM 恢复（Ctrl+Q -> h -> s -> d -> g）
  make_dvrboot.py                  用本机 hwsetting 重新制作 dvrboot
  prep_bpi_image.py                BPI 官方镜像 -> U 盘刷机包（不需要挂载）
  build_fw_tbl.py                  生成含 KERNEL/DTB/AUDIO 的 fw_tbl
  uboot_flash_emmc.py              在 U-Boot 里把 U 盘文件分块写入 eMMC，并回读比对
  uboot_boot_emmc.py               进入 U-Boot 并正确地从 eMMC 启动
  reset_root_password.py           串口 + U-Boot 重置 root 密码（忘记密码时用）
  fix_hdmi_fwtbl.py                在板子上给现有 fw_tbl 补 AUDIO 项
  check_hdmi.sh                    在板子上检查 AVCPU / RPC 是否正常
  rtdserial.py                     串口公共函数
```

## 快速开始

准备：USB-TTL 串口（3.3V，115200 8N1）、FAT32 U 盘、`pip install pyserial`。

1. **板子已经变砖或要重刷引导**：看 [串口恢复](docs/02-uboot-serial-recovery.md)。
2. **刷 Debian 9 并让 HDMI 出画面**（以下为实际验证过的流程）：

```bash
python3 scripts/prep_bpi_image.py --image debian9.img --out /Volumes/USB   # 生成 U 盘文件
# 板子进 U-Boot（上电连按 Esc），U 盘插到板子上
python3 scripts/uboot_flash_emmc.py --dir /Volumes/USB --rootfs --boot       # 写入并回读比对
python3 scripts/uboot_boot_emmc.py                                          # run set_emmcbootargs && bootr
```

详细步骤与注意点见 [docs/04-debian9.md](docs/04-debian9.md)。

## 默认账号信息

本机当前系统：Debian 9（stretch）MATE，内核 `4.9.119-BPI-W2-Kernel`，主机名 `bpi-iot-ros-ai`，eMMC 上运行，HDMI 出 lightdm 登录界面。

| 项目 | 内容 |
|---|---|
| 系统登录账号 | `root` |
| root 密码 | `bananapi`（串口实测可登录） |
| 其他账号 | `pi`（UID 1000，在 `sudo` 组），密码未验证，可用 `root` 执行 `passwd pi` 设置 |
| 串口参数 | 115200 8N1，无流控，接线见 [docs/01-hardware.md](docs/01-hardware.md#串口接线) |

### 忘记 root 密码：用串口 + U-Boot 重置

前提是能接串口、能进 U-Boot。自动化脚本 [scripts/reset_root_password.py](scripts/reset_root_password.py)，一条命令完成：

```bash
python3 scripts/reset_root_password.py --password 新密码
```

脚本会用 SysRq 重启（系统在运行时），抢 `BPI-W2>`，临时把 `init` 改成 `/bin/sh`，`chpasswd` 修改密码，`reboot -f`，最后用新密码登录验证。**全程不执行 `saveenv`**，重启后启动参数自动恢复正常。

手动操作等价于：

1. 用 USB-TTL 串口连接，115200 8N1。
2. 断电，上电后立即连按 `Esc`，直到出现 `BPI-W2>`（`bootdelay=0`，要在上电瞬间就开始按）。
3. 在 U-Boot 里执行下面三条（**不要执行 `saveenv`**，改动只在本次启动有效）：

   ```
   setenv emmcroot_args root=/dev/mmcblk1p1 rootfstype=ext4 rootwait rw init=/bin/sh
   run set_emmcbootargs
   bootr
   ```

4. 启动后会直接进入 `sh` 的命令行（没有登录界面）。执行：

   ```sh
   mount -o remount,rw /
   passwd root          # 输入两次新密码
   sync
   reboot -f
   ```

5. 断电再上电。不需要 `saveenv`，之后会恢复正常的 `emmcroot_args`（`root=/dev/mmcblk1p1 rootfstype=ext4 rootwait rw`）。

如果仍然进不去，确认第 3 步的 `emmcroot_args` 里确实有 `init=/bin/sh`，再用 `printenv bootargs` 检查内核命令行。

## 验证状态

| 项目 | 状态 |
|---|---|
| ROM 串口恢复流程（2026-11-30） | 实机成功，进入 `BPI-W2>` |
| Debian 9 rootfs + kernel + dtb + bluecore.audio + fw_tbl 写入 eMMC，HDMI 出 lightdm（2026-12-02） | 实机成功 |
| `build_fw_tbl.py` 生成的表 | 与实机可启动的表前 0x140 字节逐字节一致；官方文件的校验和 `0x3C72` 与 2026-11-28 成功记录一致 |
| `prep_bpi_image.py` 输出 | 与实际刷入的 rootfs 分片、官方 FAT 分区里的文件逐字节一致 |
| `make_dvrboot.py` | 输出与实机成功的 `dvrboot_8gb_shaok.bin` MD5 一致 |
| `uboot_boot_emmc.py`（SysRq 重启、进 U-Boot、`run set_emmcbootargs`、`bootr`）、`uboot_flash_emmc.py --verify`（2026-12-02） | 实机通过：5 项（fw_tbl ×2、kernel、dtb、audio）回读比对全部 `OK`，故意错位时能报“不一致”，随后 `bootr` 启动到 Debian 登录界面。测试中发现并修掉两个 bug：已在 `BPI-W2>` 时误判“没进到 U-Boot”、`cmp.b` 不一致时被误判为通过 |
| `uboot_flash_emmc.py --rootfs / --boot / --mbr`（写入路径）、`rom_flash_recover.py` | 由实机跑通的脚本整理而来，整理后只做了语法和参数检查，**未在板子上重新跑过**（写入会覆盖当前系统，ROM 恢复需要变砖状态才能测） |
| `reset_root_password.py`（串口 + U-Boot 重置 root 密码）（2026-12-02） | 实机通过：SysRq 重启 → U-Boot 设 `init=/bin/sh` → `chpasswd` → `reboot -f` → 新密码登录成功，重启后 `/proc/cmdline` 已恢复、`lightdm` active。重置为同一密码，凭据未变 |
| Ubuntu 各方案 | 见 [docs/05-ubuntu.md](docs/05-ubuntu.md)，只有部分是实测结论 |
| 板载 WiFi（RTL8822BE）| 不可用，端点 `COMMAND` 寄存器写不进去，原因未定位。详见 [docs/08-wifi-rtl8822be-dead-end.md](docs/08-wifi-rtl8822be-dead-end.md) |
| Android 7 | 整盘镜像刷入后引导损坏，已放弃 |
| **掉电导致根分区只读的修复**（2026-12-02） | 实机成功：在线 `e2fsck -fy` 修好位图错位 → `tune2fs -j` 在线加回 journal（原文件系统**无 `has_journal`**，等同 ext2 抗掉电能力）→ 修 fstab（`mmcblk0p2`→`mmcblk1p1`）→ 关闭 swap → `FSCKFIX=yes` + 定期检查。三轮启动（`reboot -f` / `systemctl reboot` / 冷上电）全部正常，`lightdm` 恢复 Started。详见 [docs/09-rootfs-power-loss-repair.md](docs/09-rootfs-power-loss-repair.md) |
| **log2ram 优化**（2026-12-02） | 实机成功：`/var/log` tmpfs 从 50M（已用 73%）扩到 128M；`logrotate` 自 2017-08-10 起从未运行（`syslog` 涨到 14M），改用 systemd `logrotate.timer` 每日轮转；`log2ram` 同步从 cron 每小时改为 timer 每 15 分钟；journald 限制 32M。详见 [docs/09-rootfs-power-loss-repair.md](docs/09-rootfs-power-loss-repair.md) |

## 版权说明

`firmware/uboot/upstream/` 与 `from_working_emmc/` 里的二进制来自 Banana Pi / Realtek 的公开发布包和本板备份，版权归原作者。仓库里的脚本与文档可自由使用。
