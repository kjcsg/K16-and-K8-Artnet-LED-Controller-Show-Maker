"""Derivation of the per-program scramble keys (K = additive, M = address XOR) from a 512-byte xhmx header.

Re-implemented from the decompiled LedMagic2024 exporter (see ../FORMAT.md).
    out[n] = in[n ^ M] + K
"""
import os
from Crypto.Cipher import DES

_T2 = [143, 45, 28, 105, 84, 163, 200, 75, 46, 227, 249, 35, 118, 176, 209, 62]
_T4 = [206, 73, 147, 86, 164, 129, 63, 162, 113, 148, 42, 53, 23, 62, 91, 225]
_T5 = [140, 113, 41, 111, 227, 202, 180, 249, 55, 16, 77, 5, 147, 168, 138, 26]
_T6 = [int(x) for x in open(os.path.join(os.path.dirname(__file__), 'table280.txt')).read().strip(',').split(',')]
assert len(_T6) == 280


def derive_keys(H, variant=0):
    """H: 512-byte header (bytes). variant: 0 = no model-string sum, 1 = +sum(H[190:222]), 2 = +sum(H[289:321]).
    Returns (K, M)."""
    H = list(H)
    a3 = [(H[j + 185] + j) & 0xFF for j in range(16)]
    b5 = 0
    for k in range(16):
        b5 = (b5 + (a3[k] ^ _T2[k])) & 0xFF
    for k in range(16):
        b5 = (b5 + a3[k]) & 0xFF
    b5 = (b5 + _T2[0] + _T2[2] + _T2[7] + _T2[9] + _T2[15]) & 0xFF
    K = b5 ^ 0x5A
    b5 = 0
    for m in range(311, 427):
        b5 = (b5 + (H[m] ^ _T4[m % 16])) & 0xFF
    for n in range(430, 511):
        b5 = (b5 + (H[n] ^ 0x5A)) & 0xFF
    M = b5 ^ 0xA5
    if H[36] == 17:
        b5 = 0
        if variant == 1:
            b5 = sum(H[190:222]) & 0xFF
        elif variant == 2:
            b5 = sum(H[289:321]) & 0xFF
        for i in range(109):
            b5 = (b5 + (H[i] ^ _T5[i % 16])) & 0xFF
        if b5 < 128:
            b5 += 120
        a3 = [H[i + b5] for i in range(16)]
        a3[3], a3[4], a3[7], a3[8] = H[12], H[13], H[15], H[31]
        a3[10], a3[11], a3[15] = H[27], H[14], H[26]
        b10 = sum(a3) & 0xFF
        b5 = 0
        for i in range(16):
            b5 = (b5 + (a3[i] ^ _T6[i + b10])) & 0xFF
        key = bytes(_T6[b5:b5 + 8])
        b10 = 90
        for i in range(8):
            b10 ^= a3[i]
        b5 = 0
        for i in range(8):
            b5 = (b5 + (a3[i] ^ _T6[i + b10])) & 0xFF
        pt = bytes(a3[i] ^ _T6[i + b5] for i in range(8))
        ct = DES.new(key, DES.MODE_ECB).encrypt(pt)          # CBC with zero IV, one block == ECB
        a11 = [ct[0] ^ ct[1], (ct[2] + ct[3]) & 0xFF, (ct[4] - ct[5]) & 0xFF, ct[6] ^ ct[7]]
        b5 = 0
        b10 = a11[0] + (120 if a11[0] < 128 else 0)
        for i in range(119):
            b5 = (b5 + (H[i + b10] ^ _T5[i % 16])) & 0xFF
        K = ((K ^ b5) + a11[2]) & 0xFF
        b5 = 0
        b10 = a11[1] + (120 if a11[1] < 128 else 0)
        for i in range(149):
            b5 = (b5 + (H[i + b10] ^ _T5[i % 16])) & 0xFF
        M = ((M + b5) & 0xFF) ^ a11[3]
    return K, M
