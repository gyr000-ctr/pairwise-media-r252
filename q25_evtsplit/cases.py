
"""事件流构造（按种子生成；公开检查侧另有未公开的畸形与切分构造）。

线上格式：魔数 A5 5A、类型 1/2/3、标志（必须为 0）、序号 u16 小端、
取值（类型 1/2/3 分别为 1/2/4 字节小端）、载荷长度 u16 小端（不超过 4096）、载荷。
噪声字节一律取自 0x41..0x7a，保证不会撞上魔数。
"""
import random
import struct

MAGIC = b"\xa5\x5a"
MAXPAY = 4096
_W = {1: 1, 2: 2, 3: 4}
NOISE = bytes(range(0x41, 0x7B))
PUBLIC = ("empty", "one", "tiny", "maxpay", "overpay", "badtype", "badflags",
          "noise", "mixed", "trunc", "bulk", "mid", "big")


def event(typ, seq=0, value=0, payload=b"", flags=0):
    return (MAGIC + bytes([typ, flags]) + struct.pack("<H", seq & 0xFFFF)
            + int(value).to_bytes(_W[typ], "little") + struct.pack("<H", len(payload))
            + bytes(payload))


def noise(rnd, n):
    return bytes(rnd.choice(NOISE) for _ in range(n))


def pay(rnd, n):
    return noise(rnd, n)


def bad_type(rnd):
    """类型字节不在 1/2/3 里：魔数 + 类型 4 + 一串噪声。"""
    return MAGIC + bytes([4]) + noise(rnd, 9)


def bad_flags(rnd):
    """标志非零：类型 2 + 标志 1 + 序号 + 取值 + 长度 + 载荷。"""
    return (MAGIC + bytes([2, 1]) + struct.pack("<H", 7) + b"\x01\x02"
            + struct.pack("<H", 3) + noise(rnd, 3))


def bad_pay(rnd):
    """载荷长度 4097 超过上限：类型 1 + 标志 0 + 序号 + 取值 + 长度 4097。"""
    return (MAGIC + bytes([1, 0]) + b"\x41\x42" + b"\x43" + struct.pack("<H", 4097))


def stream(case="mixed", seed=7):
    """返回 (字节串, 事件数, 被拒数)。"""
    rnd = random.Random(seed)
    if case == "empty":
        return b"", 0, 0
    if case == "one":
        return event(2, 1, 1234, pay(rnd, 5)), 1, 0
    if case == "tiny":
        ev = [event(1, 0, 7), event(2, 1, 300, pay(rnd, 3)),
              event(3, 2, 70000, pay(rnd, 9))]
        return b"".join(ev), 3, 0
    if case == "maxpay":
        ev = [event((1, 2, 3)[i % 3], i, i * 17, pay(rnd, MAXPAY))
              for i in range(4)]
        return b"".join(ev), 4, 0
    if case == "overpay":
        parts = [event(1, 0, 5), bad_pay(rnd), event(2, 1, 6, pay(rnd, 2)),
                 event(3, 2, 70000, pay(rnd, 4))]
        return b"".join(parts), 3, 1
    if case == "badtype":
        parts = [event(1, 0, 9), bad_type(rnd), event(3, 1, 65536, pay(rnd, 6))]
        return b"".join(parts), 2, 1
    if case == "badflags":
        parts = [bad_flags(rnd), event(2, 1, 1234), bad_flags(rnd), event(1, 2, 7)]
        return b"".join(parts), 2, 2
    if case == "noise":
        parts = [noise(rnd, 11), event(1, 0, 1, pay(rnd, 4)), noise(rnd, 5),
                 event(2, 1, 800, pay(rnd, 2)), noise(rnd, 3)]
        return b"".join(parts), 2, 0
    if case == "trunc":
        good = [event(3, i, i, pay(rnd, 30)) for i in range(3)]
        tail = event(2, 9, 1234, pay(rnd, 40))[:10]
        return b"".join(good) + tail, 3, 0
    if case == "mixed":
        parts = []
        ev = inv = 0
        for i in range(30):
            m = i % 10
            if m == 3:
                parts.append(bad_type(rnd))
                inv += 1
            elif m == 7:
                parts.append(bad_pay(rnd))
                inv += 1
            else:
                t = (1, 2, 3, 2)[i % 4]
                parts.append(event(t, i & 0xFFFF, i * 2654435761 & ((1 << (8 * _W[t])) - 1),
                                   pay(rnd, (i * 37) % 400)))
                ev += 1
        return b"".join(parts), ev, inv
    if case in ("bulk", "mid", "big"):
        n = {"bulk": 1200, "mid": 200, "big": 1400}[case]
        size = {"bulk": 3000, "mid": 2400, "big": 2800}[case]
        parts = []
        for i in range(n):
            t = (1, 2, 3)[i % 3]
            parts.append(event(t, i & 0xFFFF, i % (1 << (8 * _W[t])),
                               pay(rnd, size - (i % 3) * 40)))
        return b"".join(parts), n, 0
    raise ValueError(case)


def split(data, mode="whole", seed=7, k=2):
    """把字节串切成片段列表（whole / byte / random）。"""
    n = len(data)
    if mode == "whole":
        return [data]
    if mode == "byte":
        return [data[i:i + 1] for i in range(n)] or [b""]
    if mode == "random":
        rnd = random.Random(seed)
        m = min(k, max(n - 1, 0))
        cuts = sorted(rnd.sample(range(1, n), m)) if n > 1 else []
        out = []
        prev = 0
        for c in cuts:
            out.append(data[prev:c])
            prev = c
        out.append(data[prev:])
        return out or [b""]
    raise ValueError(mode)
