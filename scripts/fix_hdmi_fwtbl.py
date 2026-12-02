"""Restore the HDMI (ACPU) fix on the eMMC's firmware tables.

Run this on the board after any of these:
  - the eMMC was re-flashed (fw_tbl goes back to 2 entries, HDMI goes black)
  - the tables were restored from the "before" backups
  - HDMI output stopped working and the RPC is timing out again

    python3 fix_hdmi_fwtbl.py            # dry run, shows what it would do
    python3 fix_hdmi_fwtbl.py --apply    # write both tables and verify
    python3 fix_hdmi_fwtbl.py --dev /dev/mmcblk2 --apply   # eMMC is mmcblk2 on the 4.9.183 kernel

What it does
------------
The board boots the eMMC with `bootr`, which loads whatever the vendor firmware
descriptor table (fw_tbl) at 0x620000 / 0x628000 lists. Those tables normally
carry only KERNEL and DTB, so the audio CPU (which also drives the video output
and the HDMI transmitter) is never started: `Start Audio Firmware ...` has
nothing to start, every kernel RPC to it times out, and HDMI stays black.

This appends an AUDIO entry (type 7) pointing at the bluecore.audio slot, in
the format the vendor's own Android table uses, and redoes the checksum.

The table header's +0x0C field is the VERSION and must stay 2. The entry count
comes from +0x1C (fw_list_len) / 64. Changing +0x0C to 3 makes u-boot reject the
whole table -- that mistake is why earlier attempts failed.

Requires: root, python3, the firmware present in the eMMC slot.
"""
import binascii
import hashlib
import struct
import subprocess
import sys

DEV = "/dev/mmcblk1"          # Debian / BPI 4.9.119 kernel; hanwckf 4.9.183 names it mmcblk2
if "--dev" in sys.argv:
    DEV = sys.argv[sys.argv.index("--dev") + 1]
TABLES = (0x620000, 0x628000)      # NORMAL, GOLD
BLOCK = 512

AUDIO_TYPE = 7
AUDIO_FLAG = 0x80
AUDIO_LOAD = 0x0F900000            # the firmware's link address
AUDIO_FLASH = 0x1B00000            # where bluecore.audio is stored on the eMMC
AUDIO_SIZE = 3969840               # official BPI bluecore.audio (sha256 59252270...)

APPLY = "--apply" in sys.argv


def read_at(off, length):
    with open(DEV, "rb") as f:
        f.seek(off)
        return f.read(length)


def write_at(off, data):
    with open(DEV, "r+b") as f:
        f.seek(off)
        f.write(data)
        f.flush()
    subprocess.run(["sync"], check=False)


def main():
    if not APPLY:
        print("(dry run; pass --apply to write)\n")

    # The firmware in the slot is what the entry must describe, so hash it
    # rather than trusting a constant.
    fw = read_at(AUDIO_FLASH, AUDIO_SIZE)
    if len(fw) != AUDIO_SIZE:
        raise SystemExit("short read of the firmware slot")
    sha = hashlib.sha256(fw).digest()
    print("firmware slot @0x%X: %d bytes, sha256 %s"
          % (AUDIO_FLASH, len(fw), sha.hex()))
    if fw[:4] != b"\x10\x00\x00\x63":
        print("  WARNING: unexpected firmware header %s -- is the slot right?"
              % binascii.hexlify(fw[:8]).decode())

    entry = bytearray(64)
    entry[0x00] = AUDIO_TYPE
    entry[0x01] = AUDIO_FLAG
    struct.pack_into("<H", entry, 0x08, AUDIO_LOAD >> 16)
    struct.pack_into("<Q", entry, 0x0A, AUDIO_FLASH)
    struct.pack_into("<I", entry, 0x12, AUDIO_SIZE)
    struct.pack_into("<I", entry, 0x16, (AUDIO_SIZE + 0x1FF) & ~0x1FF)
    entry[0x1A:0x3A] = sha
    entry = bytes(entry)

    for base in TABLES:
        t = bytearray(read_at(base, 0x1000))
        if t[:8] != b"VERONA__":
            raise SystemExit("0x%X: not a VERONA table (%r)" % (base, t[:8]))

        version = struct.unpack_from("<I", t, 0x0C)[0]
        part_len = struct.unpack_from("<I", t, 0x18)[0]
        fw_len = struct.unpack_from("<I", t, 0x1C)[0]
        count = fw_len // 64
        ent = 0x20 + part_len

        print("\n=== table @0x%X ===" % base)
        print("  version=%d count=%d part_len=0x%X" % (version, count, part_len))
        if version != 2:
            raise SystemExit("  version is %d, expected 2 -- refusing to touch"
                             % version)

        changed = False
        for i in range(count):
            o = ent + i * 64
            if t[o] == AUDIO_TYPE:
                if t[o:o + 64] == entry:
                    print("  AUDIO entry already correct at +0x%X" % o)
                else:
                    t[o:o + 64] = entry
                    changed = True
                    print("  AUDIO entry rewritten at +0x%X" % o)
                break
        else:
            o = ent + count * 64
            if o + 64 > len(t):
                raise SystemExit("  no room for another entry")
            t[o:o + 64] = entry
            struct.pack_into("<I", t, 0x1C, fw_len + 64)
            count += 1
            changed = True
            print("  AUDIO entry appended at +0x%X (count -> %d)" % (o, count))

        if not changed:
            print("  nothing to change")
            continue

        end = 0x20 + part_len + struct.unpack_from("<I", t, 0x1C)[0]
        struct.pack_into("<I", t, 0x08, sum(t[0x0C:end]) & 0xFFFFFFFF)
        print("  checksum -> 0x%08X (version stays %d)"
              % (struct.unpack_from("<I", t, 0x08)[0], version))

        for i in range(count):
            o = ent + i * 64
            print("    [%d] type=%d load=0x%08X flash=0x%08X size=0x%X"
                  % (i, t[o], struct.unpack_from("<H", t, o + 0x08)[0] << 16,
                     struct.unpack_from("<Q", t, o + 0x0A)[0],
                     struct.unpack_from("<I", t, o + 0x12)[0]))

        if APPLY:
            write_at(base, bytes(t))
            back = read_at(base, 0x1000)
            print("  written and read back: %s"
                  % ("identical" if back == bytes(t) else "DIFFERS"))

    if APPLY:
        print("\nDone. Reboot with:  sync; reboot")
        print("Expect: 'Start Audio Firmware ...' in u-boot, then no")
        print("'rpc timeout' in dmesg, and the console on HDMI.")


if __name__ == "__main__":
    main()
