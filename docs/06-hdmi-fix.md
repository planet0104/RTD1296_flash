# HDMI 黑屏的根因与修复

## 症状

系统能启动，网络和 SSH 正常，但 HDMI 完全没有画面（连字符控制台也没有）。内核日志里能看到：

```
E/DC: [dc_queue_vo_buffer 1332] pdc_info->RING_HEADER = (null)
kernel rpc timeout -> disable rpc-1...
[ALSA RPC_TOAGENT_SET_VOLUME ... fail]
[ALSA RPC_TOAGENT_CREATE_AI_AGENT ... RPC fail]
```

`/dev/fb0` 和 `HDMITx` 驱动都在，容易误导人。

## 根因

RTD1296 的显示链路是：

```
DC 显示控制器 → RPC 环 → AVCPU 协处理器 → HDMI TX
```

AVCPU 由固件 `bluecore.audio` 驱动。U-Boot 的 `bootr` 只加载 fw_tbl 里列出的东西：

- fw_tbl 里没有 AUDIO（type 7）项 → `Start A/V Firmware ...` 没有东西可启动 → AVCPU 不运行 → 所有内核 RPC 超时 → DC 拿不到图层 → 黑屏。
- 有 AUDIO 项但固件文件不对（不是官方 `bluecore.audio`）→ SHA256 校验失败，或固件起来了但 RPC 不通，现象相同。

SD 卡启动（`gosd`）时 U-Boot 按 `audio_loadaddr=0x0f900000` 从 FAT 分区加载 `bluecore.audio`，所以同一个系统在 SD 上正常、在 eMMC 上黑屏。

## 判据

看 `rpc timeout` 和 `RPC fail` 是不是 0。**不要用 `RING_HEADER = (null)` 当判据**：正常出画面的启动日志里这行也出现。

```bash
sudo scripts/check_hdmi.sh
```

## 修复

需要同时满足四条：

1. **内核带 AVCPU**：BPI 官方 `4.9.119-BPI-W2-Kernel`。hanwckf 的 `4.9.183-raycloud` 不带，无解。
2. **eMMC `0x1B00000`（扇区 `0xD800`）里是官方 `bluecore.audio`**：3,969,840 字节，SHA256 `59252270f05cc55cba0ddeb246bc7c6b20dab9554fa18be4e9595ea549fd9b1c`，取自官方镜像 FAT 分区的 `bananapi/bpi-w2/linux/bluecore.audio`。
3. **fw_tbl 有 AUDIO 项**（load `0x0F900000`，flash `0x1B00000`，size / SHA256 对应上面的文件），表头校验和正确，两张表（`0x3100` / `0x3140`）都要改。
4. **用 `bootr` 启动**，并且 `bootargs` 正确（`run set_emmcbootargs`）。`booti` 是标准 U-Boot 命令，会跳过 AVCPU 启动，必然黑屏；`bootr m` 会主动跳过（日志 `[Skip A] boot manual mode`）。

### 方式一：在 U-Boot 里重新刷（推荐，随整套刷机一起做）

见 [04-debian9.md](04-debian9.md)，`uboot_flash_emmc.py --boot` 一次写好四个文件并回读比对。

### 方式二：在板子上给现有的表补 AUDIO 项

适用于 eMMC 上已经有系统和官方 `bluecore.audio`，只是表里缺 AUDIO：

```bash
sudo python3 fix_hdmi_fwtbl.py            # 先看会改什么（dry run）
sudo python3 fix_hdmi_fwtbl.py --apply    # 写入两张表并回读核对
sudo python3 fix_hdmi_fwtbl.py --dev /dev/mmcblk2 --apply   # 4.9.183 内核的 eMMC 名
sync; reboot
```

脚本会读取 `0x1B00000` 处的固件、自己算 SHA256，所以固件必须已经在那里。重新刷过整个 eMMC 后这个 AUDIO 项会丢失，再跑一次即可。

## 容易误判 / 容易出错的点

| 问题 | 说明 |
|---|---|
| 把表头 `+0x0C` 改成 3 | 那是**版本号**，必须是 2。改错后 U-Boot 拒绝整张表并回退 rescue。表项数量由 `+0x1C ÷ 64` 决定 |
| 表项顺序 | 必须 KERNEL、DTB、AUDIO。AUDIO 放第一项会让 U-Boot 流程出错 |
| 固件 SHA256 / DTB SHA256 对不上 | 日志出现 `FW Image sha FAILED`，随后回退。换文件后必须重新生成表 |
| 写入的 `bluecore.audio` 不是官方文件 | 本板曾有一个 3,212,505 字节的版本，表里 SHA256 对不上，或 RPC 不通。Android 版 `bluecore.audio`（3,530,913 字节）也不是同一个文件 |
| `audio_loadaddr` | 活动值是 `0x0f900000`，不需要改。eMMC `0x7B000` 处还有一份失效的旧环境变量副本，里面写着 `0x01b00000`，是干扰项 |
| 手动 `bootr` 前没有 `run set_emmcbootargs` | root 设备错，卡在 `Waiting for root device` |
| `Kernel command line` 没有 `fbcon=map:0` | 说明用的是 `set_sdbootargs` 的参数，同上 |
| 用 HDMI 采集卡测试 | 采集卡的 EDID 可能是 `HDMI TO USB`，输出是 YUV444，不少采集卡不兼容。先换一台普通显示器 / 电视确认 |

## fw_tbl 写入位置速查

```
NORMAL 表    扇区 0x3100   (0x620000)   4096 字节
GOLD 表      扇区 0x3140   (0x628000)   4096 字节
DTB          扇区 0x3381   (0x670200)
KERNEL       扇区 0x3581   (0x6B0200)
AUDIO 固件   扇区 0xD800   (0x1B00000)
```

表的结构和校验算法见 [03](03-emmc-layout-and-fwtbl.md)。
