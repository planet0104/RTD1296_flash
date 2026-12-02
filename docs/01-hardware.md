# 硬件参数

数据来自串口实测、运行中系统和导出的设备树。

## 概览

| 项目 | 值 |
|---|---|
| 商品名 / 方案 | 家家云1，Banana Pi BPI-W2（RTD1296 公版）同方案；U-Boot 提示符是 `BPI-W2>` |
| SoC | Realtek RTD1296，4× Cortex-A53，300–1400 MHz |
| 内存 | 2 GB DDR4 @ 2133 MT/s，板载两颗 Samsung `K4A8G165WB-BCRC`（U13 / U14，U15 / U16 空焊），即 8Gb(x16)×2 |
| eMMC | Hynix `H8G4a`，7.28 GiB，HS200 8 bit；boot0 / boot1 / rpmb 各 4 MiB |
| 有线网络 | RTL8168g（`r8169`）@ `98016000.gmac`，1 个可用网口 |
| 第二网口 | 设备树里 `gmac@98060000` 是 `disabled`，面板上的第二个 RJ45 没有启用 |
| SATA | `ahci_rtk @ 9803f000.sata`，2 口，控制器和 PHY 初始化正常；实测时未接硬盘，没有测过读写 |
| 板载 WiFi | PCIe RTL8822BE（`10ec:b822`），不可用，见下 |
| HDMI | `hdmitx@9800D000`；画面由 AVCPU 协处理器驱动，需要 fw_tbl 加载 `bluecore.audio`，见 [06](06-hdmi-fix.md) |
| 串口 | `ttyS0 @ 0x98007800`，115200 8N1，接线见下 |

> **WiFi**：Linux 下 RTL8822BE 能枚举，但向端点 `COMMAND` 寄存器写入无效（`MemorySpaceEnable` 一直是 0），驱动无法工作。这像是 PCIe 复位 / 时序问题而不是缺驱动。改用 USB 网卡最省事。

## 实物照片

### 主板正面

![主板正面](../pictures/board-front.jpg)

板子左下角、三个按键旁边有一个白色的多针串口插座，串口线接在这里。

### 串口接线

![串口接线](../pictures/uart-wiring.png)

图中标注的是板子一侧的信号：GND、TXD、RXD。接 USB-TTL 适配器时 **TX / RX 要交叉**（板子 TXD 接适配器 RXD，板子 RXD 接适配器 TXD），GND 相连，适配器用 3.3V 电平，**不要接适配器的电源脚**。串口参数 115200 8N1，无流控。

### 内存与 eMMC

![内存与 eMMC](../pictures/ddr-and-emmc.jpg)

- SoC：`RTD1296PB`。
- 内存：右侧两颗 Samsung `K4A8G165WB-BCRC`（丝印 `K4A8G16 / 5WB BCRC`，位号 U13、U14）。左侧 U15、U16 两个 BGA 位置空焊。这决定了 hwsetting 要用 2×8Gb，见 [02](02-uboot-serial-recovery.md)。
- eMMC：右下 SK hynix `H26M41204HPR`（位号 U2）。

## 启动链

```
ROM -> FSBL（eMMC bootcode）
    -> BL31 v1.2 + TEE OS v2.1
    -> U-Boot 2015.07（Realtek QA Board，提示符 BPI-W2>）
    -> bootcmd: 先 gosd（SD 卡），失败再 bootr（eMMC，按 fw_tbl 加载 kernel + dtb + audio）
```

- 上电时按住 `Ctrl+Q` 进 ROM 恢复台 `d/g/r>`（引导损坏时用）。
- 引导正常时，连按 `Esc` 进入 U-Boot 控制台。原厂 `bootdelay=0`，没有等待时间，需要在上电前就开始发 Esc。
- SD 卡优先于 eMMC，所以插一张烧好 Debian 的 SD 卡可以零风险试系统，失败会回退 eMMC。

## 内核对照

| 内核 | avcpu / HDMI | eMMC 设备名 | 说明 |
|---|---|---|---|
| BPI 官方 `4.9.119-BPI-W2-Kernel`（Debian 9、BPI Ubuntu） | 有 | `mmcblk1` | 推荐 |
| hanwckf `4.9.183-raycloud`（家家云原厂 Ubuntu） | 无（作者编译时裁掉了 rtk_avcpu） | `mmcblk2` | 没有 HDMI 输出，适合无头使用 |
| 救援内核 `4.4.18`（`go ru`） | — | `mmcblk0` | 在本板会连环崩溃，不可用 |

`root=` 必须和实际加载的内核对应，写错会一直停在 `Waiting for root device`，不会 panic，也不会重启。
