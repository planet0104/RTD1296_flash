# 刷 Debian 9 到 eMMC（HDMI + lightdm）

流程已在家家云1上实机验证：eMMC 冷启动进入 Debian 9 MATE，HDMI 显示 lightdm。

| 项 | 值 |
|---|---|
| 镜像 | `2018-09-17-debian-9-stretch-mate-desktop-demo-aarch64-bpi-w2-sd-emmc.img`（解压后 7,650,410,496 字节） |
| 内核 | `4.9.119-BPI-W2-Kernel #1 SMP PREEMPT Fri Sep 14 2018`，带 AVCPU |
| eMMC 设备名 | `mmcblk1`，根分区 `/dev/mmcblk1p1` |

## 前提

- 板子能进 `BPI-W2>`（否则先看 [02](02-uboot-serial-recovery.md)）。
- 已经备份过 eMMC 前 128 MiB。
- 官方镜像的 fw_tbl 是全 0：它设计成走 SD 卡的 FAT 分区 + `gosd` 启动，不使用 `bootr`。要从 eMMC 启动，就要自己写 fw_tbl、kernel、dtb、audio，这正是本流程做的事。

## 步骤

### 1. 下载并生成 U 盘文件

下载地址见 [downloads.md](downloads.md)。解压 `.zip` 得到 `.img` 后：

```bash
python3 scripts/prep_bpi_image.py --image 2018-09-17-debian-9-...-sd-emmc.img --out /Volumes/USB
```

输出（拷到 **FAT32** U 盘根目录，约 7.3 GB）：

```
rootfs.part00 rootfs.part01 rootfs.part02      根文件系统，每片 3 GiB
uImage  bpi-w2.dtb  bluecore.audio             取自镜像的 FAT 分区 bananapi/bpi-w2/linux/
fw_tbl_normal.bin  fw_tbl_gold.bin             含 KERNEL / DTB / AUDIO 三项
mbr_sector0.bin                                本板 MBR
```

脚本打印的 `fw_tbl checksum` 对官方文件应为 `0x3C72`。

### 2. 进 U-Boot，写入 eMMC

U 盘插在板子上，串口接好，上电连按 `Esc` 到 `BPI-W2>`，然后在电脑上运行：

```bash
python3 scripts/uboot_flash_emmc.py --dir /Volumes/USB --rootfs --boot
```

- `--rootfs` 约 7 GB，分 64 MiB 一块，实测耗时约 11 分钟（680 秒，取决于 U 盘速度）。
- `--boot` 写 `fw_tbl`（`0x3100` / `0x3140`）、dtb（`0x3381`）、kernel（`0x3581`）、audio（`0xD800`），每项写完都用 `mmc read` + `cmp.b` 回读比对，输出 `OK` 才算成功。
- 如果 eMMC 上没有分区表（全新或被整盘覆盖过），先加 `--mbr`，它把 `mbr_sector0.bin` 写到扇区 0。
- 只想确认当前 eMMC 内容与 U 盘文件一致：`--verify`（不写入）。

### 3. 从 eMMC 启动

```bash
python3 scripts/uboot_boot_emmc.py
```

它会 `run set_emmcbootargs` 再 `bootr`。第一次建议带上 `--set-root /dev/mmcblk1p1 --save`，确保 `emmcroot_args` 正确。

之后断电再上电，默认 `bootcmd` 会自动走 eMMC 路径，不需要任何手动命令。

### 4. 验证

串口应依次出现：`Start A/V Firmware`、`Kernel command line: ... root=/dev/mmcblk1p1`、`Welcome to Debian GNU/Linux 9 (stretch)!`、`login:`。登录后：

```bash
sudo ./check_hdmi.sh        # scripts/check_hdmi.sh
```

`rpc timeout`、`RPC fail` 为 0，且有 `switching to colour frame buffer` 即正常；显示器上看到 lightdm。

## 首次启动后

```bash
# Debian 9 已 EOL，换源到归档站
sed -i 's|deb.debian.org|archive.debian.org|g; s|security.debian.org|archive.debian.org|g' /etc/apt/sources.list
sed -i '/stretch-updates/d' /etc/apt/sources.list
apt update

# 根分区比镜像大一些，可扩容
resize2fs /dev/mmcblk1p1

# 不需要桌面时省 300-500 MB 内存
systemctl set-default multi-user.target
```

- 官方镜像的默认账号请以 BPI wiki 为准，本次没有验证具体用户名和密码。
- 网口 DHCP 有时拿不到地址：NetworkManager 可能把 `eth0` 标成 `unmanaged`，需要检查 `/etc/network/interfaces`。

## 替代：先用 SD 卡试

U-Boot 的 `bootcmd` 优先 `gosd`，所以把官方镜像烧到 microSD（balenaEtcher），插进去上电，成功就用 SD 上的系统，失败自动回退 eMMC。不改 eMMC，零风险，适合先确认镜像在你的板子上能出画面。

## 如果用了和本文不同的 DTB / kernel

fw_tbl 里记录了它们的 SHA256 和长度，换文件后必须用 `build_fw_tbl.py` 重新生成表再写入，否则 `bootr` 会报 `FW Image sha FAILED` 并回退到 USB rescue。
