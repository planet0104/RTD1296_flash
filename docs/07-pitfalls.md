# 踩坑清单

都是在这块板子上实际踩过的。

## U-Boot / 串口

| 坑 | 现象 | 做法 |
|---|---|---|
| 数字参数没加 `0x` | `mmc write 0x30000000 12544 0x10000` 里的 `12544` 被当成十六进制，数据写到约 6 倍远的位置，曾经摧毁了根分区 | 所有 `mmc` / `rtkemmc` 参数都写 `0x...` |
| 首字符被吞 | `sb reset`、`Bad device usb 0` | 每条命令前发回车并等 1 秒；`usb reset` 后再 `fatload` |
| `bootdelay=0` | 上电后抢不到 U-Boot | 上电前就开始连发 `Esc`；进去后 `setenv bootdelay 3; saveenv` |
| 手动 `bootr` 卡在 `Waiting for root device /dev/mmcblk2p1` | bootargs 还是 SD 卡那份 | 先 `run set_emmcbootargs` |
| `saveenv` 不保存某些变量 | 重启后 `audio_loadaddr` 变回旧值 | 重启后再 `printenv` 确认 |
| `ext4load` 读不到文件 | Debian 的 ext4 用了新特性，U-Boot 2015.07 不支持 | 不要靠它，用 `mmc read/write` 裸读写 |
| U-Boot 没有 `grep` / `sha256sum` | — | 用 `md.b`、`cmp.b` 对比；或在电脑上算 |

## fw_tbl

| 坑 | 现象 | 做法 |
|---|---|---|
| 把表头 `+0x0C` 改成表项数 | U-Boot 拒绝整张表，回退 rescue | 它是版本号，保持 2 |
| AUDIO 放在第一项 | kernel 校验失败，回退 USB rescue | 顺序 KERNEL、DTB、AUDIO |
| 表项 size / SHA256 / 表头校验和只改了一部分 | `Checksum not match` / `FW Image sha FAILED` | 用 `build_fw_tbl.py` 整张重新生成 |
| 把 `+0x38` 当槽位容量 | 误判 DTB 放不下 | 那是 SHA256 的尾部字节；容量在 `+0x16` |
| 只写 NORMAL 表 | NORMAL 出错时回退到旧的 GOLD 表 | 两张表都写 |
| kernel 写入时扇区数算错 | 例如 uImage 应写 `0x92BD` 个扇区，写成了 `0x6CFD`，kernel sha 校验失败 | 扇区数 = `ceil(字节数 / 512)`，用脚本算 |
| 用了不匹配的 DTB | `bootr` 的 DTB sha 校验失败 | DTB 和表一起生成 |

## 写盘

| 坑 | 现象 | 做法 |
|---|---|---|
| 在运行的系统上对整盘 `dd` | 写到 2.9 GB 左右根文件系统被冲掉，`Kernel panic - not syncing: Attempted to kill init!` | 只在 U-Boot 里写 eMMC |
| 整盘刷 Android 镜像 | 覆盖 bootloader / DDR 参数，需要串口 ROM 恢复 | 不要整盘写；刷机前备份前 128 MiB |
| FAT32 单文件 4 GiB 限制 | `File too large` | rootfs 分片（`prep_bpi_image.py`） |
| 通过 adb / dd 流式写 | 太慢，还出现乱码 | 用 U 盘 + U-Boot 分块 |
| 热插拔 TF 卡 | SD 控制器报 `invalid bus width`，刷屏淹没串口 | 先断电再插拔 |
| 内核对 eMMC 的命名不同 | 4.9.119 是 `mmcblk1`，4.9.183 是 `mmcblk2`，救援内核是 `mmcblk0` | `root=` 按实际内核写 |
| 整盘镜像恢复后 `root=` 变了 | 环境变量被覆盖成 `mmcblk2p1` | 恢复后检查 `emmcroot_args` |

## 引导恢复

见 [02](02-uboot-serial-recovery.md) 第 4 节：公版 hwsetting、不更新 SHA256、把 U-Boot 当 burner 等。

## 其他

- 救援内核 `4.4.18`（`go ru` 加载）在本板连环崩溃（`rtk_pm_probe`、`rtk119x_ir_probe`、`rtk_rpc_probe`），`go ru` 自动刷机路径不可用。
- U-Boot 看门狗是关闭的，内核 panic 后只会死等或无限重启，刷机时串口要全程在线。
- 出现 `lircd ... Cannot glob` 等红外服务刷屏只是噪音，不是故障原因。
- Debian 9 已 EOL，`apt` 源需要换成 `archive.debian.org`。
