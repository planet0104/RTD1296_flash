# 下载地址

## 官方镜像（Banana Pi BPI-W2）

镜像库（Public → Images → BPI-W2）：<https://download.banana-pi.dev/d/ca025d76afd448aabc63/?p=/Images/BPI-W2>

| 系统 | 文件名 | 大小 |
|---|---|---|
| **Debian 9 MATE（本仓库验证过）** | `2018-09-17-debian-9-stretch-mate-desktop-demo-aarch64-bpi-w2-sd-emmc.img.zip` | 1.36 GB（1,464,094,430 字节） |
| Ubuntu 18.04 Server | `2018-09-16-ubuntu-18.04-server-demo-bpi-w2-sd-emmc.img.zip` | 522 MB |
| Ubuntu 18.04 MATE（aarch64） | `2018-09-16-ubuntu-18.04-mate-desktop-demo-aarch64-bpi-w2-sd-emmc.img.zip` | 1.6 GB |
| Ubuntu 18.04 MATE | `2018-09-16-ubuntu-18.04-mate-desktop-demo-bpi-w2-sd-emmc.img.zip` | 2.4 GB |
| Ubuntu 18.04 MATE Beta2（W2-M4） | `2019-04-01-ubuntu-18.04-mate-desktop-beta2-bpi-w2-m4-sd-emmc.img.zip` | 2.2 GB |
| Ubuntu 18.04 Server + Android 7 双系统 | `2018-09-15-ubuntu-18.04-server-bpi-copy-emmc-nvr-android7-bpi-w2-sd-emmc.img.zip` | 1.4 GB |
| Ubuntu 16.04 / Kali / openSUSE / Raspbian / RPiTC | 在库里对应的目录 | — |

文件名与大小来自 2026-11 对镜像库的查看，之后可能变动。

Debian 9 的直链（会 302 跳转，用 `curl -L` 或浏览器）：

```
https://download.banana-pi.dev/d/ca025d76afd448aabc63/files/?p=%2FImages%2FBPI-W2%2FDebian9%2F2018-09-17-debian-9-stretch-mate-desktop-demo-aarch64-bpi-w2-sd-emmc.img.zip&dl=1
```

```bash
curl -L -o debian9.img.zip "<上面的链接>"
unzip debian9.img.zip
```

这个 Debian 镜像里 `bananapi/bpi-w2/linux/` 下三个文件的 SHA256：

| 文件 | 字节 | SHA256 |
|---|---|---|
| `uImage` | 19,233,280 | `b64ab6cd24a360f719dd6178a142b40cecc8f34fa208db9511f1c3c1c969734b` |
| `bpi-w2.dtb` | 46,745 | `104b82b3e00e14c137bd1a629fb0bf4cab0f3fcf04d62cde95f6da99f1ba3402` |
| `bluecore.audio` | 3,969,840 | `59252270f05cc55cba0ddeb246bc7c6b20dab9554fa18be4e9595ea549fd9b1c` |

## 家家云 / raycloud 社区固件（hanwckf）

| 内容 | 地址 |
|---|---|
| rootfs 打包脚本与 release | <https://github.com/hanwckf/build-raycloud/releases> |
| 内核 4.9（无 avcpu）与 dtb 源码 | <https://github.com/hanwckf/raycloud-1296> |

Ubuntu 18.04.2 rootfs（最新 release `v2019-9-10`，默认 root 密码 `admin`）：

```
https://github.com/hanwckf/build-raycloud/releases/download/v2019-9-10/ubuntu-base-18.04.2-base-raycloud.tar.xz
```

同一个 release 里还有 `debian-buster-raycloud-2019-09-10.tar.xz` 和 `ArchLinuxARM-aarch64-raycloud-2019-09-10.tar.xz`。这些系统用 4.9.183 内核，没有 HDMI，见 [05-ubuntu.md](05-ubuntu.md)。

## 源码与参考

| 内容 | 地址 |
|---|---|
| BPI-W2 官方 BSP（U-Boot 2015.07 + Linux 4.9.119，含 avcpu） | <https://github.com/BPI-SINOVOIP/BPI-W2-bsp> |
| BPI-W2 Wiki | <https://wiki.banana-pi.org/Banana_Pi_BPI-W2> |
| BPI-W2 镜像分区表 | <https://wiki.banana-pi.org/W2_Image_Map> |
| RTD129x ROM 命令说明 | <https://github.com/robot9706/DS218/blob/master/info/rom.md> |
| RTD129x 镜像工具 / U-Boot（未使用，仅供参考） | <https://github.com/jjm2473/rtd129x-uboot> |

## 不建议刷的

- **Android 7 整盘镜像**（如 `Android7-W2-2019-08-16.img`）：会覆盖 bootloader 与 DDR 参数，本板刷入后引导损坏，必须靠串口 ROM 恢复，见 [07](07-pitfalls.md)。
- 其他 RTD1296 机型的 bootloader / hwsetting：DDR 颗粒不同会直接变砖，见 [02](02-uboot-serial-recovery.md)。
