# eMMC 布局、fw_tbl 与 U-Boot

## eMMC 布局（前 128 MiB 不要随意覆盖）

| 偏移 | 扇区 | 内容 |
|---|---|---|
| `0x000000` | 0 | MBR（根分区 type 0x83，起始 LBA `0x40000`） |
| `0x020000` | 0x100 | hwsetting（带 96 字节头），之后是 bootcode / FSBL / U-Boot |
| `0x420000` | 0x2100 | U-Boot 环境变量区（128 KiB，CRC32） |
| `0x620000` | 0x3100 | **fw_tbl NORMAL** |
| `0x628000` | 0x3140 | **fw_tbl GOLD**（备份表，内容与 NORMAL 相同） |
| `0x670200` | 0x3381 | DTB 槽位（容量 256 KiB） |
| `0x6B0200` | 0x3581 | kernel 槽位（uImage） |
| `0x1B00000` | 0xD800 | `bluecore.audio`（AVCPU 固件）存放位置 |
| `0x8000000` | 0x40000 | 根文件系统分区起点（128 MiB），ext4 |

## fw_tbl

`bootr` 只加载 fw_tbl 里列出的固件。表在 NORMAL / GOLD 两处各一份（各 4096 字节），两份都要更新。

### 表头（32 字节）

| 偏移 | 含义 |
|---|---|
| `+0x00` | 魔数 `VERONA__` |
| `+0x08` | u32 校验和 |
| `+0x0C` | u32 **版本号，必须保持 2**，不是表项数量 |
| `+0x14` | 保留，`0x200` |
| `+0x18` | `part_list_len`，本板 `0x60` |
| `+0x1C` | `fw_list_len`，表项区总字节数；表项数 = 它 ÷ 64 |

### 表项（每项 64 字节，从 `0x20 + part_list_len` 开始）

| 偏移 | 含义 |
|---|---|
| `+0x00` | u8 类型：`2` KERNEL，`4` DTB，`7` AUDIO，`3` ROOTFS，`5` GOLD_KERNEL |
| `+0x01` | flags，`0x80` |
| `+0x08` | u16 加载地址高 16 位（`0x0F90` → `0x0F900000`） |
| `+0x0A` | u64 flash 偏移 |
| `+0x12` | u32 数据长度 |
| `+0x16` | u32 槽位容量 |
| `+0x1A` | 32 字节 SHA256（对 flash 里这 size 个字节计算） |

本板可启动的三项：

| # | 类型 | 加载地址 | flash 偏移 | 说明 |
|---|---|---|---|---|
| 0 | KERNEL (2) | `0x03000000` | `0x006B0200` | uImage |
| 1 | DTB (4) | `0x02100000` | `0x00670200` | bpi-w2.dtb |
| 2 | AUDIO (7) | `0x0F900000` | `0x01B00000` | bluecore.audio，3,969,840 字节 |

### 三重校验

1. 每个表项的 SHA256；
2. 每个表项的 size；
3. 表头校验和 = `sum(table[0x0C : 0x20 + part_list_len + fw_list_len]) & 0xFFFFFFFF`。

范围由表头自己声明的长度决定，不是固定的 `0x100`。任何一项不符，U-Boot 会报 `Checksum not match(0x23b4 != 0x2826)` 一类的错误，回退 GOLD 表，再回退 USB rescue。报错里第二个数是按当前内容算出的正确值。

换了 kernel / dtb / audio 之后，表必须重新生成：

```bash
python3 scripts/build_fw_tbl.py --kernel uImage --dtb bpi-w2.dtb --audio bluecore.audio
```

### 顺序

表项顺序必须是 KERNEL、DTB、AUDIO。把 AUDIO 放第一项试过，U-Boot 的流程出错，回退到 USB rescue。

## U-Boot 常用命令

| 命令 | 用途 |
|---|---|
| `usb start` / `usb reset` | 初始化 USB（`Bad device usb 0` 时先做这个） |
| `fatload usb 0:1 <addr> <file> [bytes] [pos]` | 从 U 盘读文件到内存，可指定长度和文件内偏移（分块写大文件时用） |
| `mmc write <addr> <sect> <nsect>` / `mmc read ...` | 读写 eMMC，**所有数字参数都是十六进制** |
| `rtkemmc read/write <addr> <sect> <bytes>` | Realtek 的裸读写，参数同样是十六进制 |
| `cmp.b <a> <b> <len>` | 比较两段内存 |
| `md.b <addr> <len>` | 查看内存 |
| `bootr` | 按 fw_tbl 加载 kernel / dtb / audio 并启动 |
| `printenv` / `setenv` / `saveenv` | 环境变量 |

没有 `grep`、`sha256sum`；`ext4load` 对 Debian 的 ext4（`metadata_csum` / `64bit`）不可靠，不要用它读文件。

## U-Boot 环境变量（Debian 9 状态）

```
bootcmd=run set_sdbootargs && gosd;if test $? -ne 0; then run set_emmcbootargs && bootr; fi;
console_args=earlycon=uart8250,mmio32,0x98007800 fbcon=map:0 console=ttyS0,115200 loglevel=7
emmcroot_args=root=/dev/mmcblk1p1 rootfstype=ext4 rootwait rw
sdroot_args=noinitrd rootwait root=/dev/mmcblk0p2 rw
set_emmcbootargs=setenv bootargs ${console_args} ${emmcroot_args}
set_sdbootargs=setenv bootargs ${console_args} ${sdroot_args}
audio_loadaddr=0x0f900000
kernel_loadaddr=0x03000000
fdt_loadaddr=0x02100000
```

- 开机自动 `bootcmd` 的流程是对的：`gosd` 失败后会重新执行 `set_emmcbootargs`，再 `bootr`。
- **手动进 U-Boot 后不要直接敲 `bootr`**。此时 `bootargs` 还是 `set_sdbootargs` 设置的 SD 卡参数，内核会一直卡在 `Waiting for root device /dev/mmcblk2p1`。要先 `run set_emmcbootargs`。`scripts/uboot_boot_emmc.py` 已经这样做了。
- `saveenv` 对部分变量不可靠（Realtek 的 FACTORY 环境区有缺陷）。`emmcroot_args` 实测能保存；`audio_loadaddr` 曾经没保存成功。保存后用 `printenv` 在重启后再确认一次。
- 整盘镜像恢复后环境变量会被覆盖，需要重新检查 `emmcroot_args`。

## 在 U-Boot 里写 eMMC 的要点

- 在 U-Boot 里操作 eMMC 最安全，不会碰到正在运行的根分区。不要在 Linux 里对正在运行的根分区或整盘 `dd`。
- FAT32 单文件不能超过 4 GiB，大的 rootfs 要分片（`prep_bpi_image.py` 每片 3 GiB）。
- 每次 `fatload` 64 MiB 再 `mmc write`，由 `uboot_flash_emmc.py` 完成。
- 首个输入字符偶尔会被串口吞掉（出现 `sb reset`、`Bad device usb 0`），脚本里每条命令前先发回车并等一下。
