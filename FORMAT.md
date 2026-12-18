# The K8/K16 `.led` card format

These are the `.led` files LedMagic writes for the K-series SD card controllers. The 16-port layout is confirmed on a
CANRIA K16. The 8-port layout comes from 8-port files exported by LedMagic and hasn't been played on a K8.

The code is in `k16tool/k16write.py` (writer), `k16tool/k16key.py` (keys) and `app/ledimport.py` (reader).

## Card file

A 16-port file is two blocks: ports 1-8, then ports 9-16. Each block is a 512-byte table header followed by its programs.

Table header:

| Bytes | Content |
|---|---|
| 0-9 | ``xbltk-```` `` |
| 100-103 | program count (int32, little endian) |
| 104-107 | 1, the sector where program 1 starts |
| 108... | start sector of each following program, then the end of the block (512-byte sectors) |
| others | random filler, or 0 for unused table entries |

LedMagic's 8-port samples have no table header. Each program is a file of its own, named `00_name.led`, `01_name.led` and so on.

## Program

A 512-byte header, the frames, then 20480 zero bytes. In a 16-port file both blocks use the same program header.
Multi-byte numbers here are big endian.

| Byte | 16 ports | 8 ports | Meaning |
|---|---|---|---|
| 0-3 | `xhmx` | `xhmx` | magic |
| 4-6 | `001` | `002` | |
| 7 | 2 | 1 | number of 8-port groups |
| 8-9 | c0 00 | 60 00 | bytes per frame, all groups |
| 10-11 | 60 00 | 60 00 | bytes per frame, one group |
| 12-13, 23 | | | frame count: low 16 bits, then frame count / 65536 |
| 14 | 32 | 32 | ms per frame (the K16 ignores it and uses its speed setting) |
| 15 | 1f | 1f | controller code |
| 18-20 | 00 c0 00 | 00 60 00 | bytes per frame, all groups |
| 21-22 | 55 aa | 55 aa | |
| 24 | 10 | 10 | |
| 26 | aa or 55 | aa | 1024 or 512 lights per port |
| 27 | 01 | aa | |
| 31 | 16 | 00 | controller sub-type |
| 35, 36 | 01, 11 | 01, 11 | byte 36 turns on the DES step in the keys |
| 37-38 | 04 00 | 00 0c | most lights on any port (12 in the 8-port samples) |
| 28, 30, 32-34, 39-45, 49 | 0 | 0 | |
| 50-54 | 00 01 03 02 00 | 00 01 03 02 00 | |
| others | random | random | filler |

Sizes are for 1024 lights per port. With 512 they halve.

## Frames

Each port sends 3072 bytes per frame (1536 in 512 mode). They leave the port exactly as stored, so a pixel is 3 bytes for RGB
LEDs and 4 for RGBW, in the LED's own colour order.

For each of those bytes a group stores 8 bytes, one per bit, most significant bit first. Bit `p` of each stored byte belongs to
port `p + 1` of the group.

The result is scrambled with two one-byte keys, `K` and `M`:

```
stored[j] = (plain[j ^ M] + K) & 0xFF
```

Both keys are computed from the 512-byte program header, so the controller can work them out again. `derive_keys` in
`k16key.py` does this. Any frame count and any random filler work, as long as the keys are computed from the final header.

## Show tag

This app writes a tag into the random filler: bytes 10-99 of the table header, or bytes 55-144 of the program header in
one-file-per-program exports. It is `K16SHOW`, 0x01, a 16-byte id, a 1-byte name length and the show name in UTF-8.
