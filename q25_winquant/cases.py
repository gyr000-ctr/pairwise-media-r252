
"""单字节采样流构造（按种子生成；公开检查侧另有未公开的窗口与切分组合）。"""
import random

PUBLIC = ("ramp", "noise", "bimodal", "flat", "dups", "mid", "big", "empty")
_W = {"ramp": 128, "noise": 96, "bimodal": 64, "flat": 33, "dups": 128,
      "mid": 128, "big": 128, "empty": 16}


def window(case="noise"):
    return _W[case]


def values(case="noise", seed=7):
    """返回 (单字节采样串, 采样数)。"""
    rnd = random.Random(seed)
    if case == "empty":
        return b"", 0
    if case == "ramp":
        vals = bytes((i * 5) & 0xFF for i in range(700))
    elif case == "noise":
        vals = bytes(rnd.randrange(0, 256) for _ in range(600))
    elif case == "bimodal":
        vals = bytes(3 if i % 2 else 250 for i in range(500))
    elif case == "flat":
        vals = bytes([42]) * 400
    elif case == "dups":
        pool = bytes([0, 0, 0, 17, 17, 200, 255])
        vals = bytes(pool[rnd.randrange(0, len(pool))] for _ in range(512))
    elif case in ("mid", "big"):
        n = {"mid": 400, "big": 40000}[case]
        vals = bytes(rnd.randrange(0, 256) for _ in range(n))
    else:
        raise ValueError(case)
    return vals, len(vals)


def split(values, mode="whole", seed=7, k=2):
    n = len(values)
    if mode == "whole":
        return [values]
    if mode == "byte":
        return [values[i:i + 1] for i in range(n)] or [b""]
    if mode == "random":
        rnd = random.Random(seed)
        m = min(k, max(n - 1, 0))
        cuts = sorted(rnd.sample(range(1, n), m)) if n > 1 else []
        out = []
        prev = 0
        for c in cuts:
            out.append(values[prev:c])
            prev = c
        out.append(values[prev:])
        return out or [b""]
    raise ValueError(mode)
