# 根文件系统掉电损坏的诊断与修复（2026-12-02 实机）

> 一次真实故障的完整记录：NAS 突然启动不了，串口抓到根因，修复后又做了抗掉电加固。
> 全部结论来自这块板子上的串口实测，不是推测。

## 一、故障现象

开机后看起来"死机"：HDMI 无画面、网络不通、SSH 连不上。但串口其实能进系统：

```
Debian GNU/Linux 9 bpi-iot-ros-ai ttyS0

bpi-iot-ros-ai login:
```

用 `root / bananapi` 能登录，拿到 `root@bpi-iot-ros-ai:~#`。

### 关键表现

| 项目 | 状态 |
|---|---|
| 系统启动 | ✅ 成功，能到登录提示符 |
| 根分区挂载 | ❌ **只读 `ro`** |
| 图形界面 `lightdm` | ❌ failed |
| `eth0` | ❌ `NO-CARRIER`，无 IP |
| 写入任何文件 | ❌ `Read-only file system` |

**所以「启动不了」是表象，真实情况是「能启动但根分区被强制只读」。**

## 二、定位过程（串口实证）

### 1. dmesg 里的决定性错误

```
[    3.848373] mmc1: EMMC driver initialized
[    4.003479] mmc1: new HS200 MMC card at address 0001
[    4.003988] mmcblk1: mmc1:0001 H8G4a  7.28 GiB
[    6.336958] EXT4-fs (mmcblk1p1): warning: mounting unchecked fs, running e2fsck is recommended
[    6.347386] EXT4-fs (mmcblk1p1): mounted filesystem without journal. Opts: (null)
[    7.343964] EXT4-fs (mmcblk1p1): re-mounted. Opts: commit=600,errors=remount-ro
[    8.353426] EXT4-fs error (device mmcblk1p1): ext4_mb_generate_buddy:758:
             group 52, block bitmap and bg descriptor inconsistent: 24412 vs 24413 free clusters
[    8.377645] EXT4-fs (mmcblk1p1): Remounting filesystem read-only
[    8.385288] EXT4-fs (mmcblk1p1): ext4_writepages: jbd2_start: 9223372036854775806 pages,
             ino 398755; err -30
```

链条：元数据错位 → 触发 `errors=remount-ro` → `/` 变只读 → `lightdm` 写不了 `/var/lib/lightdm` → 图形界面起不来。

### 2. 排除硬件故障

```bash
# eMMC 层零错误
dmesg | grep -icE 'mmc1.*(error|timeout|retry)'    # → 0
# 块设备没被硬件写保护
cat /sys/block/mmcblk1/ro                          # → 0
cat /sys/block/mmcblk1/force_ro                    # → 0
```

**结论：eMMC 芯片是好的，这是纯文件系统损坏。**

### 3. 找到真凶：文件系统根本没有 journal

```bash
tune2fs -l /dev/mmcblk1p1 | grep -i features
```

输出：

```
Filesystem features: ext_attr resize_inode dir_index filetype extent flex_bg
                     sparse_super large_file huge_file uninit_bg dir_nlink extra_isize
```

**没有 `has_journal`。** 启动日志里的 `mounted filesystem without journal` 就是这个意思。

> 这就是为什么掉电必坏：
> ext4 抗断电靠 journal（日志）。没有 journal 的 ext4，抗掉电能力约等于 ext2。
> 写到一半断电 → 块位图 / 组描述符不同步 → 下次挂载报 `ext4_mb_generate_buddy` → remount-ro。

### 4. 为什么 8 年没被发现（三重配置漏洞叠加）

```bash
tune2fs -l /dev/mmcblk1p1 | grep -iE 'Last checked|Maximum mount count|Filesystem state'
```

```
Filesystem state:         not clean with errors
Maximum mount count:      -1                 ← 永不到期
Last checked:             Mon Sep 17 09:59:21 2018   ← 8 年 2 个月没查过
```

| 漏洞 | 实测值 | 后果 |
|---|---|---|
| **fstab 设备名错** | `/dev/mmcblk0p2`（实际是 `mmcblk1p1`） | fsck 找不到设备，直接跳过 |
| 挂载计数检查关闭 | `Maximum mount count: -1` | 永不到期 |
| 上次检查 | `2018-09-17` | 8 年没查 |
| 不自动修复 | `/lib/init/vars.sh: FSCKFIX=no` | 就算跑了也只问不修 |
| 内核直接挂 rw | cmdline 带 `rw` | fsck 条件不满足，直接 dead |

最后一条有实证：

```bash
systemctl status systemd-fsck-root.service
# Condition: start condition failed
#   └─ ConditionPathIsReadWrite=!/ was not met
```

内核一上来就 `rw` 挂载，systemd 认为"已可写，不需要 fsck"，彻底跳过。

另外 `fstab` 里那个 `mmcblk0p2` 是从 BPI-W2 公版抄来的（那边 eMMC 是 mmcblk0），
本板是 `mmcblk1`。这个错误让开机 fsck 永远找不到设备。

### 5. e2fsck 只读检查（评估损坏范围）

```bash
e2fsck -fn /dev/mmcblk1p1
```

结果：

```
Deleted inode 172097 has zero dtime.  Fix? no
...
Pass 2: Checking directory structure
Pass 3: Checking directory connectivity
Pass 4: Checking reference counts
Pass 5: Checking group summary information
Block bitmap differences:  -(557202--557207) ...
Free blocks count wrong for group #52 (24413, counted=24412).
Free blocks count wrong (705629, counted=730040).
Inode bitmap differences:  -171847 -172097 ...
BPI-ROOT: ********** WARNING: Filesystem still has errors **********
```

**关键判断：Pass 2/3/4（目录结构、连接性、引用计数）全部无错，只有 Pass 5 的位图与计数问题。**
这是掉电损坏里最轻的一类，修复不会丢数据。

## 三、修复步骤（全部实机执行）

### 步骤 0：备份

根分区只读时不能 `mkdir`，用 `/tmp`（tmpfs，可写）挂 U 盘：

```bash
mkdir -p /tmp/usb
mount /dev/sda1 /tmp/usb
mkdir -p /tmp/usb/rescue-20261202

tar czf /tmp/usb/rescue-20261202/etc.tar.gz  /etc
tar czf /tmp/usb/rescue-20261202/home.tar.gz /home
cp /etc/fstab        /tmp/usb/rescue-20261202/fstab.orig
cp /etc/default/rcS  /tmp/usb/rescue-20261202/rcS.orig
dumpe2fs -h /dev/mmcblk1p1 > /tmp/usb/rescue-20261202/dumpe2fs_before.txt
```

### 步骤 1：在线修复文件系统

根分区是 `ro` 挂载、系统空闲，**可以安全地在线 `e2fsck`**：

```bash
e2fsck -fy /dev/mmcblk1p1 > /tmp/usb/rescue-20261202/fsck_repair.log 2>&1
```

输出（节选）：

```
Deleted inode 172097 has zero dtime.  Fix? yes
...
Free blocks count wrong for group #17 (3, counted=15).      Fix? yes
Free blocks count wrong for group #20 (4354, counted=4366). Fix? yes
Free blocks count wrong for group #21 (1587, counted=1590). Fix? yes
Free blocks count wrong for group #52 (24413, counted=24442). Fix? yes
Free blocks count wrong (730039, counted=730094).           Fix? yes
Inode bitmap differences: ...                               Fix? yes
Free inodes count wrong for group #21 (5574, counted=5592). Fix? yes
Free inodes count wrong (300865, counted=300883).           Fix? yes

BPI-ROOT: ***** FILE SYSTEM WAS MODIFIED *****
BPI-ROOT: ***** REBOOT SYSTEM *****
```

验证：

```bash
tune2fs -l /dev/mmcblk1p1 | grep -iE 'Filesystem state|FS Error count'
# Filesystem state: clean
```

### 步骤 2：加回 journal（最关键）

> **意外收获**：e2fsprogs 1.43.4 支持**在已挂载状态下添加 journal**，
> 不需要进 U-Boot 单用户模式，省掉一大风险。

```bash
tune2fs -j /dev/mmcblk1p1
# tune2fs 1.43.4 (31-Jan-2017)
# Creating journal inode: done
```

验证：

```bash
tune2fs -l /dev/mmcblk1p1 | grep -iE 'Filesystem features|Journal inode'
# Filesystem features: has_journal ext_attr ...     ← 出现了 has_journal
# Journal inode:            83
```

重启后 dmesg 从

```
EXT4-fs (mmcblk1p1): mounted filesystem without journal
```

变成

```
EXT4-fs (mmcblk1p1): mounted filesystem with ordered data mode
```

### 步骤 3：修 fstab（不改的话下次开机还是跳过 fsck）

```bash
cp /etc/fstab /etc/fstab.bak-20261202
sed -i 's|^/dev/mmcblk0p2|/dev/mmcblk1p1|' /etc/fstab
```

修复后：

```
/dev/mmcblk1p1 / ext4 defaults,noatime,nodiratime,commit=600,errors=remount-ro 0 1
tmpfs /tmp tmpfs defaults,nosuid 0 0
# /var/swap disabled 2026-12-02
```

### 步骤 4：彻底关闭 swap

理由：`/var/swap` 是 128MB **文件**，压在 eMMC 根分区上。
掉电时 swap 内容丢失没意义，还额外增加 eMMC 写入磨损。2GB 内存的 NAS 更适合用 zram。

```bash
swapoff -a
rm -f /var/swap
# fstab 里注释掉 /var/swap 那行
```

验证：

```bash
free -h
# Swap:            0B          0B          0B
```

### 步骤 5：开启开机自动修复

```bash
# /etc/default/rcS
sed -i 's|^#FSCKFIX=no|FSCKFIX=yes|' /etc/default/rcS
```

验证：`grep FSCKFIX /etc/default/rcS` → `FSCKFIX=yes`

### 步骤 6：开启定期检查

```bash
tune2fs -c 20 -i 30d /dev/mmcblk1p1
# Setting maximal mount count to 20
# Setting interval between checks to 2592000 seconds
```

含义：每挂载 20 次，或每 30 天，触发一次 fsck（配合 `FSCKFIX=yes` 会自动修复）。

## 四、日志优化（log2ram）

### 发现的问题

`log2ram` 本来已装好（Armbian 版），但配置有隐患：

```bash
df -h /var/log
# log2ram  50M  37M  14M  73% /var/log      ← 快满了

du -sh /var/log/* | sort -h | tail -5
# 9.1M  /var/log/kern.log
# 9.7M  /var/log/messages
# 14M   /var/log/syslog
```

日志暴涨的原因：

```bash
cat /var/lib/logrotate/status
# "/var/log/syslog" 2017-8-10-6:0:0       ← 上次轮转是 2017 年
```

**logrotate 从 2017-08-10 之后就没运行过**，`syslog` 无限增长到 14M。
手动强制轮转时直接失败：

```
error: failed to compress log /var/log/apt/term.log.1
gzip: stdout: No space left on device
```

### 优化措施

**① 调大 log2ram 容量**（`/etc/default/log2ram`）

```sh
# 2026-12-02: 调整以适配 2GB 内存 NAS
# - SIZE 提到 128M：原 50M 已用 37M(73%)，随时可能溢出
# - 机器仅 1.6G 可用内存，128M tmpfs 占比合理
ENABLED=true
SIZE=128M
USE_RSYNC=true
```

**② 清理积压并应用新配置**

```bash
rm -f /var/log/*.gz /var/log/*.1 /var/log/*.2 /var/log/*.3
systemctl stop log2ram && systemctl start log2ram
df -h /var/log
# log2ram  128M  480K  128M  1% /var/log
```

**③ 限制 journald 占用**（`/etc/systemd/journald.conf.d/99-size.conf`）

```ini
[Journal]
# 2026-12-02: 2GB NAS 限制 journal 占用，避免写爆 eMMC / tmpfs
Storage=volatile
RuntimeMaxUse=32M
SystemMaxUse=32M
SystemMaxFileSize=8M
```

**④ 用 systemd timer 替代失效的 cron 轮转**

`/etc/systemd/system/logrotate.service`：

```ini
[Unit]
Description=Rotate log files
Documentation=man:logrotate(8) man:logrotate.conf(5)
RequiresMountsFor=/var/log
ConditionPathExists=/etc/logrotate.conf

[Service]
Type=oneshot
ExecStart=/usr/sbin/logrotate /etc/logrotate.conf
Nice=19
IOSchedulingClass=best-effort
IOSchedulingPriority=7
```

`/etc/systemd/system/logrotate.timer`：

```ini
[Unit]
Description=Daily rotation of log files
Documentation=man:logrotate(8) man:logrotate.conf(5)

[Timer]
OnCalendar=daily
AccuracySec=1h
Persistent=true

[Install]
WantedBy=timers.target
```

启用：

```bash
systemctl daemon-reload
systemctl enable --now logrotate.timer
chmod -x /etc/cron.daily/logrotate      # 禁用 cron 版本，避免重复
```

**⑤ log2ram 同步从 1 小时改到 15 分钟**

原机制是 `/etc/cron.hourly/log2ram` 每小时同步一次，掉电最多丢 1 小时日志。
改为 systemd timer：

```bash
rm -f /etc/cron.hourly/log2ram
```

`/etc/systemd/system/log2ram-sync.service`：

```ini
[Unit]
Description=Sync log2ram RAM logs to eMMC
After=log2ram.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/log2ram write
```

`/etc/systemd/system/log2ram-sync.timer`：

```ini
[Unit]
Description=Periodically sync log2ram to eMMC (every 15min)

[Timer]
OnBootSec=10min
OnUnitActiveSec=15min
AccuracySec=1min

[Install]
WantedBy=timers.target
```

```bash
systemctl daemon-reload
systemctl enable --now log2ram-sync.timer
```

## 五、验证结果

### 修复前后对比

| 项目 | 修复前 | 修复后 |
|---|---|---|
| 根分区挂载 | `ro`（只读） | **`rw`** |
| 文件系统状态 | `not clean with errors` | **`clean`** |
| journal | **无**（`without journal`） | **`has_journal`**, inode 83, `data=ordered` |
| `EXT4-fs error` | 每次启动必现 | **0 次** |
| `Remounting read-only` | 必现 | **不再出现** |
| Light Display Manager | **FAILED** | **Started** |
| swap | 128MB 在 eMMC 上 | **0B，已关闭** |
| fstab 设备名 | `/dev/mmcblk0p2`（错误） | `/dev/mmcblk1p1` |
| 自动 fsck | `FSCKFIX=no` | **`FSCKFIX=yes`** |
| 定期检查 | `-1`（永不） | **20 次挂载 / 30 天** |
| `/var/log` 容量 | 50M，已用 73% | **128M，已用 1%** |
| logrotate | 2017 年后未运行 | **每日 systemd timer** |
| log2ram 同步 | 每 1 小时 | **每 15 分钟** |

### 三轮启动验证

1. `reboot -f`（强制重启）→ 正常
2. `systemctl reboot`（正常重启，走 journal 提交）→ 正常
3. `systemctl poweroff` + 冷上电 → **正常，`Light Display Manager Started`**

## 六、遗留问题

| 问题 | 影响 | 说明 |
|---|---|---|
| cmdline 仍有 `rw` | 开机不主动 fsck | `systemd-fsck-root` 条件不满足被跳过。要彻底改需动 U-Boot env（`emmcroot_args` 去掉 `rw`），有变砖风险，**未做** |
| `xrdp` 一直 failed | 无远程桌面 | 与断电无关，历史遗留。不用可 `systemctl disable xrdp xrdp-sesman` |
| `eth0` 无载波时 `NO-CARRIER` | 网络不通 | 需插网线；网口本身正常 |
| 关机时 `rtk_iso_suspend` panic | 无 | vendor 内核 bug，发生在 `poweroff` 最后一步，不影响使用 |

## 七、经验总结

1. **「开机黑屏」不等于「系统没启动」** —— 先接串口，很可能已经进了系统只是根分区只读。
2. **掉电前先确认文件系统有 journal**：`tune2fs -l <dev> | grep has_journal`。
   没有 `has_journal` 的 ext4 = ext2 的抗掉电能力。
3. **fsck 的三个开关都要检查**：
   - `fstab` 里的设备名对不对（错了就永远跳过）
   - `Maximum mount count` 是不是 `-1`
   - `FSCKFIX` 是不是 `no`
4. **`errors=remount-ro` 是双刃剑**：保护数据不被继续破坏，但也让系统"活着却不能用"。
5. **`tune2fs -j` 可以在线加 journal**（e2fsprogs 1.43+），不必冒险进 U-Boot。
6. **日志不轮转 = 定时炸弹**：`log2ram` 的 tmpfs 满了会连带 gzip 失败。
7. **根分区只读时用 `/tmp` 当挂载点**：`/tmp` 是 tmpfs，始终可写。

## 八、快速命令备忘

```bash
# 诊断
dmesg | grep -iE 'EXT4-fs|Remounting|mmc1'
tune2fs -l /dev/mmcblk1p1 | grep -iE 'features|state|Last checked|Maximum mount'
e2fsck -fn /dev/mmcblk1p1          # 只读检查，安全

# 修复
e2fsck -fy /dev/mmcblk1p1          # 实际修复
tune2fs -j  /dev/mmcblk1p1         # 加 journal（可在线）
tune2fs -c 20 -i 30d /dev/mmcblk1p1

# 验证
mount | grep ' / '                 # 看是 rw 还是 ro
dmesg | grep EXT4-fs               # 看是 with 还是 without journal
free -h                            # 看 Swap 是否 0B
df -h /var/log                     # 看 log2ram 用量
systemctl list-timers --all        # 看 logrotate / log2ram-sync 是否在跑
```
