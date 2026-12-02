# 串口烧写 / 恢复 U-Boot 与 DDR 适配

## 什么时候需要

- 上电串口没有 U-Boot 提示符，日志停在 `verify fsbl fail`、`hwset verify fail (0x14)` 之类。
- 刷过整盘镜像（尤其是 Android）后引导区被覆盖。

引导正常时不需要这一步，`Esc` 就能进 U-Boot。

## 0. 先备份（引导还正常的时候）

在运行中的 Linux 里，eMMC 设备名按内核而定（`mmcblk1` 或 `mmcblk2`）：

```bash
dd if=/dev/mmcblk1 of=low128MiB.bin bs=1M count=128          # 引导区，最重要
dd if=/dev/mmcblk1boot0 of=mmcblk1boot0.bin
dd if=/dev/mmcblk1boot1 of=mmcblk1boot1.bin
```

`low128MiB.bin` 里有本板的 hwsetting、FSBL、U-Boot、环境变量和 fw_tbl，是之后用 [make_dvrboot.py](../scripts/make_dvrboot.py) 重新制作恢复包的来源。

## 1. 硬件准备

- USB-TTL 串口，3.3V，接线见 [01-hardware.md](01-hardware.md#串口接线)，**115200 8N1，无流控**。
- Mac / Linux：`pip install pyserial`。串口通常是 `/dev/cu.usbserial-*` 或 `/dev/ttyUSB0`。
- 板子先断电。

## 2. 使用本仓库的恢复包（家家云1，2×8Gb DDR4）

```bash
python3 scripts/rom_flash_recover.py \
    --hw  firmware/uboot/board_hwsetting_rom.bin \
    --dvr firmware/uboot/dvrboot_8gb_shaok.bin
```

1. 看到 `CTRLQ_READY` 后给板子断电，等约 5 秒再上电。脚本会持续发送 `Ctrl+Q`。
2. 出现 `d/g/r>` 后脚本自动执行：`h`（Y-modem 发 hwsetting）→ `s`（写 `98007058 = 01500000`）→ `d`（Y-modem 发 dvrboot，约 1.3 MB）→ `g`（跳转执行，dvrboot 把 hwsetting / bootcode / FSBL 写进 eMMC）。
3. 看到 `ROM_FLASH_END` 后断电，再上电并连按 `Esc`，应出现 `BPI-W2>`。

### 不用脚本，手动操作

在 minicom / HyperTerminal 等工具里：

1. 115200、无流控；按住 `Ctrl+Q` 上电，见到 `d/g/r>`。
2. 输入 `h`，用 Y-modem 发送 `board_hwsetting_rom.bin`。
3. 输入 `s`，回车后依次输入 `98007058`、`01500000`。
4. 输入 `d`，用 Y-modem 发送 `dvrboot_8gb_shaok.bin`。
5. 输入 `g`，等待写盘结束（日志里能看到写 block `0x100` hwsetting、`0x107` bootcode、`0x4F6` FSBL 等）。
6. 断电再上电，连按 `Esc` 进 `BPI-W2>`。

### ROM 命令备忘

| 命令 | 含义 |
|---|---|
| `h` | Y-modem 加载 hwsetting（初始化 / 训练 DDR） |
| `d` | Y-modem 下载二进制到 `0x98007058` 指向的地址 |
| `g` | 跳转执行（dvrboot 由此写 eMMC） |
| `s` | 写任意地址（两行：地址、数据） |
| `p` | 读内存 |

ROM 协议参考：<https://github.com/robot9706/DS218/blob/master/info/rom.md>

## 3. DDR 适配：其他板子怎么做

BPI 公版 `dvrboot.exe.bin` 内嵌的是 `4DDR4_4Gb_s1866`（4 颗 4Gb @ 1866）的 hwsetting。内存颗粒不同的板子必须换成自己的：

```bash
python3 scripts/make_dvrboot.py --low128 low128MiB.bin --out dvrboot_mine.bin
```

脚本做三件事：

1. 在 `low128MiB.bin` 里按特征码 `f0ffffff0000000032700098` 找到 3072 字节的 hwsetting（本板在 eMMC `0x20060`，即扇区 `0x100` 的头部之后）。
2. 把它写进底包 `dvrboot.exe.bin` 的偏移 `198504`。
3. **重新计算紧随其后的 SHA256**：对 hwsetting 前 `0xBE4`（3044）字节取 SHA256，写在 `198504 + 3072` 处。

第 3 步不能省。不更新 SHA256 时 ROM 会报 `hwset verify fail (0x14)`。

脚本会先检查底包的 MD5 和原 hwsetting 的 SHA256 前缀，对不上就拒绝执行，因为偏移只对这个底包成立。

### 本板内存识别结果

丝印 `K4A8G16 / 5WB BCRC`，Samsung `K4A8G165WB-BCRC` ×2，对应 `DC0 DDR4 8Gb(x16) × 2 = 2GB @ 2133`。如果你的板子是 4 颗 4Gb 颗粒，公版 hwsetting 才可能匹配，仍建议使用自己备份里的那份。

## 4. 本次踩过的坑

| 做法 | 结果 |
|---|---|
| 直接刷 BPI 公版整包 | hwsetting 能过，冷启动常见 `verify fsbl fail`（DDR 训练参数不对，FSBL 被加载到错误训练的内存里，SHA 对不上） |
| 只把 hwsetting 里的密度字节改掉，不改 SHA256 | `hwset verify fail (0x14)` |
| 整段换成本机 hwsetting，但不改 SHA256 | 同上 |
| 把 U-Boot 镜像直接当 `d` 的载荷然后 `g` | 不是 burner 格式，通常卡死 |
| 以为 `Esc` 能“安装 U-Boot” | `Esc` 只是进入已有的 U-Boot 控制台；引导损坏后要靠 `Ctrl+Q` + `d/g/r` |

## 5. 恢复后

- 能进 `BPI-W2>` 后，如果有 `low128MiB.bin` 备份，建议核对或写回引导区，确保 fw_tbl、U-Boot 环境变量与备份一致。
- 之后再刷系统时只写 `0x3100` 以后的区域和根分区，不要整盘覆盖，见 [03](03-emmc-layout-and-fwtbl.md)。
- 建议顺手把 `bootdelay` 改成 3，之后更容易抢到 U-Boot：`setenv bootdelay 3` 然后 `saveenv`。
