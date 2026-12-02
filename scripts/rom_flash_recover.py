#!/usr/bin/env python3
"""RTD1296 ROM 串口恢复: Ctrl+Q -> d/g/r -> 发 hwsetting -> 发 dvrboot -> 写入 eMMC。

先运行本脚本，看到 CTRLQ_READY 后给板子断电，等约 5 秒再上电。
成功后断电再上电，连按 Esc 进入 BPI-W2> 提示符。

    python3 rom_flash_recover.py \
        --hw  firmware/uboot/board_hwsetting_rom.bin \
        --dvr firmware/uboot/dvrboot_8gb_shaok.bin

依赖: pip install pyserial
"""
import argparse
import glob
import struct
import sys
import time

import serial

SOH, STX, EOT, ACK, NAK, CAN = 0x01, 0x02, 0x04, 0x06, 0x15, 0x18


def crc16(data):
    c = 0
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


class Rom:
    def __init__(self, port):
        self.s = serial.Serial(port, 115200, timeout=0.05,
                               xonxoff=False, rtscts=False, dsrdtr=False)

    def echo(self, d):
        sys.stdout.write(d.decode("utf-8", "replace"))
        sys.stdout.flush()

    def read_some(self, t=0.2):
        end = time.time() + t
        buf = bytearray()
        while time.time() < end:
            d = self.s.read(4096)
            if d:
                buf += d
                self.echo(d)
            else:
                time.sleep(0.01)
        return bytes(buf)

    def wait_prompt(self, seconds=300.0):
        """持续发 Ctrl+Q（0x11）抢 ROM 恢复台。"""
        end = time.time() + seconds
        buf = bytearray()
        last_q = 0.0
        while time.time() < end:
            now = time.time()
            if now - last_q >= 0.05:
                self.s.write(b"\x11" * 32)
                self.s.flush()
                last_q = now
            d = self.s.read(4096)
            if d:
                buf += d
                self.echo(d)
                if b"d/g/r" in buf:
                    return "dgr"
                if b"BPI-W2>" in buf or b"Realtek>" in buf:
                    return "uboot"
            else:
                time.sleep(0.01)
        return None

    def send_block(self, seq, payload):
        if len(payload) <= 128:
            hdr = bytes([SOH, seq & 0xFF, 0xFF - (seq & 0xFF)])
            body = payload.ljust(128, b"\x00")
        else:
            hdr = bytes([STX, seq & 0xFF, 0xFF - (seq & 0xFF)])
            body = payload.ljust(1024, b"\x00")
        frame = hdr + body + struct.pack(">H", crc16(body))
        for _ in range(10):
            self.s.write(frame)
            self.s.flush()
            ack_end = time.time() + 3
            while time.time() < ack_end:
                r = self.s.read(64)
                if not r:
                    time.sleep(0.02)
                    continue
                self.echo(r)
                if ACK in r:
                    return True
                if NAK in r:
                    break
                if CAN in r:
                    print("YMODEM_CANCEL", flush=True)
                    return False
            time.sleep(0.05)
        return False

    def ymodem_send(self, path, timeout=120.0):
        data = open(path, "rb").read()
        name = path.replace("\\", "/").split("/")[-1].encode("ascii", "replace")
        print("\n[YMODEM] send %s (%d bytes)" % (path, len(data)), flush=True)

        end = time.time() + 30
        got_c = False
        while time.time() < end:
            d = self.s.read(256)
            if d:
                self.echo(d)
                if b"C" in d or b"ymodem" in d.lower():
                    got_c = True
                    break
            else:
                time.sleep(0.02)
        if not got_c:
            print("YMODEM_NO_C", flush=True)
            return False

        meta = name + b"\x00" + str(len(data)).encode("ascii") + b"\x00"
        if not self.send_block(0, meta):
            print("YMODEM_HDR_FAIL", flush=True)
            return False

        seq, off, t0 = 1, 0, time.time()
        while off < len(data):
            if time.time() - t0 > timeout:
                print("YMODEM_TIMEOUT", flush=True)
                return False
            chunk = data[off:off + 1024]
            if not self.send_block(seq, chunk):
                print("YMODEM_DATA_FAIL", seq, flush=True)
                return False
            off += len(chunk)
            seq = (seq + 1) & 0xFF
            if seq % 8 == 0:
                print("  %d/%d" % (off, len(data)), flush=True)

        for _ in range(10):
            self.s.write(bytes([EOT]))
            self.s.flush()
            r = self.read_some(1.0)
            if bytes([ACK]) in r or b"d/g/r" in r:
                break
        self.send_block(0, b"")
        print("[YMODEM] done", flush=True)
        return True


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    ap.add_argument("--hw", required=True, help="3072 字节 hwsetting")
    ap.add_argument("--dvr", required=True, help="已更新 SHA256 的 dvrboot 包")
    a = ap.parse_args()

    port = a.port or (sorted(glob.glob("/dev/cu.usbserial*") + glob.glob("/dev/ttyUSB*")) or [None])[0]
    if not port:
        sys.exit("NO_SERIAL: 没找到 USB 串口，请用 --port 指定")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    rom = Rom(port)
    print("PORT", port, flush=True)
    print("CTRLQ_READY: 现在给板子断电，等约 5 秒再上电", flush=True)

    kind = rom.wait_prompt(300)
    if kind is None:
        sys.exit("\nFAILED_GET_DGR: 没抢到 d/g/r> 提示符")
    if kind == "uboot":
        print("\n已经在 U-Boot，不需要 ROM 恢复", flush=True)
        return

    print("\n=== GOT d/g/r ===", flush=True)
    time.sleep(0.3)
    rom.read_some(0.5)

    print("\n[ROM] h (hwsetting)", flush=True)
    rom.s.write(b"h")
    time.sleep(0.3)
    if not rom.ymodem_send(a.hw):
        sys.exit("HW_SEND_FAIL")
    rom.read_some(1.0)

    print("\n[ROM] s 98007058 / 01500000", flush=True)
    rom.s.write(b"s")
    time.sleep(0.2)
    rom.read_some(0.3)
    rom.s.write(b"98007058\r")
    time.sleep(0.3)
    rom.read_some(0.5)
    rom.s.write(b"01500000\r")
    time.sleep(0.3)
    rom.read_some(0.5)

    print("\n[ROM] d (dvrboot)", flush=True)
    rom.s.write(b"d")
    time.sleep(0.3)
    if not rom.ymodem_send(a.dvr, timeout=300):
        sys.exit("DVR_SEND_FAIL")
    rom.read_some(1.0)

    print("\n[ROM] g", flush=True)
    rom.s.write(b"g")
    rom.read_some(180)
    print("\nROM_FLASH_END: 断电再上电，连按 Esc 进 BPI-W2>", flush=True)


if __name__ == "__main__":
    main()
