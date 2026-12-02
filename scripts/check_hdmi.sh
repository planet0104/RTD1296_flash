#!/bin/sh
# 在板子上运行，判断 AVCPU / RPC 是否正常。
# 判据是 rpc timeout 与 RPC fail 是否为 0，不要看 RING_HEADER=(null)（正常启动时也会出现）。
d=$(dmesg)
count() { echo "$d" | grep -c "$1"; }
echo "kernel          : $(uname -r)"
echo "rpc timeout     : $(count 'rpc timeout')    (应为 0)"
echo "RPC fail        : $(count 'RPC fail')    (应为 0)"
echo "fb 控制台已创建 : $(count 'switching to colour frame buffer')    (应 >= 1)"
echo "HDMITx          : $(echo "$d" | grep 'HDMITx' | tail -n 1)"
echo "fb0             : $(cat /sys/class/graphics/fb0/virtual_size 2>/dev/null)"
if echo "$d" | grep -q 'rpc timeout'; then
  echo "结论: AVCPU 没有应答。检查 fw_tbl 是否含 AUDIO(type 7) 项，以及 eMMC 0x1B00000 处的 bluecore.audio 是否为官方文件。"
else
  echo "结论: RPC 正常。"
fi
