"""Minimal pure-Python Keccak-256 (Ethereum flavour, not SHA3-256).

The backend venv has no Ethereum toolkit installed and the project intentionally adds no
new Python dependency for the hackathon. This module implements the 24-round Keccak-f[1600]
permutation and is cross-checked against the forge artifact selectors/event topics in
``tests/test_acquisition_chain.py``.
"""
from __future__ import annotations

from collections.abc import Iterable

_MASK = (1 << 64) - 1
_RATE = 136  # bytes, capacity 512 bits for 256-bit output

_ROT = (
    (0, 36, 3, 41, 18),
    (1, 44, 10, 45, 2),
    (62, 6, 43, 15, 61),
    (28, 55, 25, 21, 56),
    (27, 20, 39, 8, 14),
)

_RC = (
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
)


def _rotl(value: int, shift: int) -> int:
    if shift == 0:
        return value
    return ((value << shift) | (value >> (64 - shift))) & _MASK


def _permute(state: list[int]) -> None:
    for rc in _RC:
        columns = [state[x] ^ state[x + 5] ^ state[x + 10] ^ state[x + 15] ^ state[x + 20] for x in range(5)]
        deltas = [columns[(x - 1) % 5] ^ _rotl(columns[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                state[x + 5 * y] ^= deltas[x]
        lanes = [0] * 25
        for x in range(5):
            for y in range(5):
                lanes[y + 5 * ((2 * x + 3 * y) % 5)] = _rotl(state[x + 5 * y], _ROT[x][y])
        for x in range(5):
            for y in range(5):
                idx = x + 5 * y
                state[idx] = (lanes[idx] ^ ((~lanes[(x + 1) % 5 + 5 * y] & _MASK) & lanes[(x + 2) % 5 + 5 * y])) & _MASK
        state[0] ^= rc


def keccak256(data: bytes | bytearray | memoryview | Iterable[bytes]) -> bytes:
    payload = bytes(data)
    padded = bytearray(payload)
    padded.append(0x01)
    while len(padded) % _RATE:
        padded.append(0)
    padded[-1] |= 0x80
    state = [0] * 25
    for offset in range(0, len(padded), _RATE):
        block = padded[offset:offset + _RATE]
        for lane in range(_RATE // 8):
            state[lane] ^= int.from_bytes(block[lane * 8:lane * 8 + 8], "little")
        _permute(state)
    return b"".join(state[i].to_bytes(8, "little") for i in range(4))


def keccak_hex(data: bytes | str) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return keccak256(raw).hex()