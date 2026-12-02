# 板载 WiFi（RTL8822BE）：走不通的记录

> 结论先说：**板载 RTL8822BE 在本板上没有点亮，原因未定位。** 如果你只想要网络，直接用 USB 网卡。
> 下面记录的是已经试过什么、哪些结论是错的，避免别人重复走同样的路。

## 现象

- 系统：Debian 9 + `4.9.119-BPI-W2-Kernel`，芯片是焊在板上的 RTL8822BE（PCIe，`10ec:b822`）。
- PCIe 能枚举到设备（`0001:01:00.0`，PCIe slot2 / `9803B000.pcie2`），配置空间能读。
- 驱动 `88x2be.ko` 能加载，但 HALMAC 初始化失败，报 `HALMAC_RET_CHIP_NOT_SUPPORT`。
- 根本原因看起来是：**端点的 `COMMAND` 寄存器（偏移 `0x04`）写入后读回恒为 `0000`**，所以 `MemorySpaceEnable=0`，端点不响应 MMIO，驱动读芯片版本寄存器全 0。

```
RTW: Bus master is not enabled by BIOS! usPciCommand=0
RTW: WARN RTD129X: pci_io_read_129x: DLLP(#0) 0x30 reg=0xfc val=0x0
RTW: ERROR [HALMAC][ERR]HALMAC_RET_CHIP_NOT_SUPPORT
```

## 已经排除的方向

| 方向 | 结果 |
|---|---|
| 配置写通路有问题 | **排除**。同一通路上 `CacheLine`、`BAR0`、`InterruptLine`、`LinkCtl`、`DevCtl`、MSI 都能写入并生效，只有 `COMMAND` 不行 |
| DBI 隐藏通路（RC 的 `0xC10` 位矩阵） | **排除**。`C10` 只影响 RC 自己的配置空间，对端点没有效果 |
| RC `LinkCtl` 的 Link Disable 位 | **排除**。清掉之后端点状态不变；Retrain 会直接断链，需要重启 |
| PERST# 时序（释放延迟 0–50 ms 扫描） | **未成功**。拉低 GPIO131 期间端点一直在、配置空间没变化，**怀疑 GPIO131 并没有接到模块的 PERST#** |
| U-Boot 里尽早写 COMMAND | **做不到**。现成 U-Boot 没有 PCIe 驱动，`md.l 0x9803B000` 全为 `deadbeef`，PCIe2 根本没起来 |
| 驱动对 BAR2 的访问 | 驱动在 `RTK_129X_PLATFORM` 下通过 `0x9803C000` 窗口访问芯片，最终仍要经过端点的地址译码，所以 COMMAND 不开就没法读写 |
| 速率（GEN1 / GEN2） | 不是根因。DTB 里是 GEN2，RC 的 `[0A0]` 低 4 位为 1 对应 GEN1 的正确设置，二者并不矛盾 |
| 对端点做 Secondary Bus Reset | 做过，`insmod` 卡死，日志丢失，需要重启。不建议重复 |

## 已经证伪的旧结论（如果你在看旧笔记，请忽略）

- **“链路没有完成训练，所以 COMMAND 写不进去”**：被推翻。端点的配置空间完整可读，AER 无新错误，500 次连读无抖动，配置写能到达端点，说明链路是通的。端点 `LinkSta` 的 `DL_Active=0` 是读回不可信。
- **“DevCtl 和 LinkCtl 不可写”**：是偏移算错。PCIe 能力结构里 `DevCtl=0x78`、`LinkCtl=0x80`，`0x84` 是 `LinkSta2`。修正后两者都可写。
- **“`[0A0]=0x00010001` 说明跑在 GEN2”**：错。那是 GEN1 的设置。
- **“IP 冲突 / 网络不通”**：与 WiFi 无关，是网络配置问题，换 MAC 或固定 IP 即可。

## 仍然没有解释清楚的现象

- AER 的 Correctable Error Status 里有 `Receiver Error`（bit0），Uncorrectable 里有 `Flow Control Protocol Error` 和 `Malformed TLP`。这可能是物理层问题，但没有进一步确认。
- lspci 报告的 Vendor ID 是 `103c`（HP），而驱动匹配表只认 `10ec`。这意味着 `insmod` 之后需要 `driver_override` 才能绑定。这个问题本身可以绕过，但它说明设备的标识和驱动预期不完全一致。
- 官方 BPI 论坛的测试帖声称 RTL8822BE 在 BPI-W2 上可用，但测试的是 M.2 / mPCIe **模块**，而本板的芯片是**焊死**在板上的，复位和供电方式可能不同。这一点没有验证。

## 如果你还想继续

按可能性从高到低：

1. **换一块 M.2 形式的 RTL8822BE 模块**做对照。如果模块能点亮，问题在板载焊接或板上的电路；不能点亮则说明驱动或 BSP 的 PCIe 初始化有问题。
2. **对照 Android 镜像的 PCIe 配置**。Android DTB 与 Debian 的 PCIe 设置不同（例如速率设为 GEN2，CLKREQ 引脚复用），但这些差异在 Debian 上已逐项排除为根因。Android 镜像本身的引导已经损坏，需要先修好（本仓库里 Android 已放弃，见 [07](07-pitfalls.md)）。
3. **读 PCIe 私有寄存器**（RC 的 `0xA0` 等），找 Realtek 的 PHY 或链路训练参数。

## 实用建议

- 只需要网络：**USB 网卡最省事**。本板 USB 控制器正常，但具体型号没有在本板上测过，购买前确认 Linux 4.9 内核下有驱动。
- 只需要 WiFi：USB WiFi 适配器，选 Linux 驱动成熟的芯片型号（例如 Realtek 的 USB 型号要确认内核 4.9 下有驱动）。
- 不要再尝试靠修改 U-Boot 或 PERST# 时序“开 COMMAND”，前面的记录已经说明这条路投入很大、收效很小。