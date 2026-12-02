# 刷 Ubuntu

下面是三种情况，**哪些是实测、哪些是推断**已经分别标明。

| 方案 | 内核 | HDMI | 状态 |
|---|---|---|---|
| A. BPI 官方 Ubuntu 18.04 镜像 | 4.9.119（带 AVCPU） | 按 [06](06-hdmi-fix.md) 修复后应可用 | 流程与 Debian 9 相同，**本板未用官方 Ubuntu 镜像实测** |
| B. 家家云原厂 Ubuntu 18.04.2（hanwckf） | 4.9.183-raycloud（无 AVCPU） | **没有 HDMI** | 实测稳定，作无头 NAS 使用 |
| C. Ubuntu rootfs + BPI 4.9.119 内核 | 4.9.119 | 见下 | 本板曾经这样运行；HDMI 未成功，原因见下 |

## A. BPI 官方 Ubuntu 18.04（推荐）

BPI 官方 Ubuntu 与 Debian 9 镜像使用同样的分区布局：第 1 分区是 FAT，带 `bananapi/bpi-w2/linux/{uImage,bpi-w2.dtb,bluecore.audio}`；第 2 分区是 ext4 根文件系统。所以直接复用 Debian 的流程：

```bash
python3 scripts/prep_bpi_image.py --image 2018-09-16-ubuntu-18.04-server-demo-bpi-w2-sd-emmc.img --out /Volumes/USB
python3 scripts/uboot_flash_emmc.py --dir /Volumes/USB --rootfs --boot
python3 scripts/uboot_boot_emmc.py --set-root /dev/mmcblk1p1 --save
```

镜像文件名与下载地址见 [downloads.md](downloads.md)。

- Server 版没有桌面，内存占用最低（2 GB 内存友好）；MATE 桌面版约多占 300–500 MB。
- 内核同为 `4.9.119-BPI-W2-Kernel`，所以 `root=` 是 `/dev/mmcblk1p1`，AUDIO 项和 `bluecore.audio` 的处理与 Debian 完全一样。
- `prep_bpi_image.py` 会在这几处报错并停止：找不到 FAT / ext4 分区、找不到上述三个文件、rootfs 超出 eMMC 根分区（`0xDFFFF0` 扇区，约 7.5 GB）。遇到后者说明镜像太大，需要自己缩小 rootfs。
- 如果镜像里的文件路径不同，改 `prep_bpi_image.py` 里的 `BOOT_DIR`。

## B. 家家云原厂 Ubuntu 18.04.2（hanwckf 内核）

这是机器出厂时的系统：Ubuntu 18.04.2、`4.9.183-raycloud #67`、主机名 `raycloud`。

- 内核作者在 `build-raycloud` 的 README 里写明 *No fucking rtk_avcpu support*：编译时就去掉了 AVCPU，显示链路 `DC → RPC → AVCPU → HDMI` 断在 AVCPU，所以 **HDMI 永远没有画面，这不是配置问题**。想要 HDMI 就用方案 A。
- eMMC 设备名是 `mmcblk2`，启动参数 `root=/dev/mmcblk2p1 rootfstype=ext4 rootwait rw`。
- fw_tbl 只有 KERNEL 和 DTB 两项，不需要 AUDIO。
- 社区 rootfs（默认 root 密码 `admin`）：<https://github.com/hanwckf/build-raycloud/releases>，内核与 dtb 源码：<https://github.com/hanwckf/raycloud-1296>。
- 出厂时的安装包是一个 `install.img`（里面有 `Image`、`rtd-1296-raycloud-2GB.dtb`、`rootfs.bin`、`install_a`、`config.txt`），配合 TF 卡里的救援文件，在 U-Boot 里执行 `go ru` 刷入。这个安装包本仓库没有，也没有公开下载地址，只能自己备份。
- 想保留出厂系统，**刷别的系统之前先做整盘备份**：`gzip -c /dev/mmcblk2 > mmcblk2-full.img.gz`，同时保存前 128 MiB。

## C. Ubuntu rootfs + BPI 4.9.119 内核

本板曾经在 eMMC 上运行 Ubuntu 18.04 + `4.9.119-BPI-W2-Kernel`。这一配置下的结论：

- 网口 `r8169` 正常，SATA 驱动 `ahci_rtk` 就绪。
- 内核有 AVCPU，HDMITx 能读到 EDID，固件报 1080p60，但最终没有画面，当时的现象是 `RING_HEADER=null`、固件日志 `HDMI_EDID_RPC=0`。
- 这套 Ubuntu 是精简系统，没有 lightdm / X，即使通路正常也最多是字符控制台。要桌面需要自己 `apt install` 显示管理器和桌面环境。

**可能的原因（推断，未在 Ubuntu 上复测）**：当时没有留下 eMMC `0xD800` 里是哪一份 `bluecore.audio` 的核对记录。后来在 Debian 上遇到过同类问题：eMMC 里写进去的是一个 3,212,505 字节的 `bluecore.audio`，不是官方的 3,969,840 字节（SHA256 `59252270…`），表现为 `FW Image sha FAILED`、RPC 超时、HDMI 黑屏；换成官方文件并让 fw_tbl 的 AUDIO 项与之对应后，`rpc timeout`、`RPC fail` 消失，HDMI 出画面。Ubuntu 上的 `HDMI_EDID_RPC=0` / 无画面与“AVCPU 固件不对”的症状相符，但没有证据证明就是这个原因。

所以如果用 Ubuntu rootfs + BPI 内核，按 [06](06-hdmi-fix.md) 里的四条逐项确认即可。更省事的做法是直接用方案 A。
