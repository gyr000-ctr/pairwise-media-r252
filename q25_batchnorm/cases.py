
"""单字节采样批构造（按种子生成；公开检查侧另有未公开的切分与超限构造）。"""
import random

PUBLIC = ("uniform", "ramp", "twopeak", "flat", "mid", "big", "empty")
CAP = 1 << 23


def values(case="uniform", seed=7):
    """返回 (取值列表, 总数)。"""
    rnd = random.Random(seed)
    if case == "empty":
        return [], 0
    if case == "uniform":
        vals = [rnd.randrange(0, 256) for _ in range(4096)]
        return vals, len(vals)
    if case == "ramp":
        vals = [(i * 7) & 0xFF for i in range(2048)]
        return vals, len(vals)
    if case == "twopeak":
        vals = [17 if i % 2 else 240 for i in range(1024)]
        vals += [128] * 5
        return vals, len(vals)
    if case == "flat":
        val = rnd.randrange(0, 256)
        return [val] * 777, 777
    if case in ("mid", "big"):
        n = {"mid": 20000, "big": 1 << 20}[case]
        vals = [rnd.randrange(0, 256) for _ in range(n)]
        return vals, n
    raise ValueError(case)


def pack(vals):
    return bytes(vals)


def split(vals, mode="whole", seed=7, k=2):
    n = len(vals)
    if mode == "whole":
        return [pack(vals)]
    if mode == "byte":
        return [pack(vals[i:i + 1]) for i in range(n)] or [b""]
    if mode == "random":
        rnd = random.Random(seed)
        m = min(k, max(n - 1, 0))
        cuts = sorted(rnd.sample(range(1, n), m)) if n > 1 else []
        out = []
        prev = 0
        for c in cuts:
            out.append(pack(vals[prev:c]))
            prev = c
        out.append(pack(vals[prev:]))
        return out or [b""]
    if mode == "even":
        step = max(1, n // max(k, 1))
        return [pack(vals[i:i + step]) for i in range(0, n, step)] or [b""]
    raise ValueError(mode)
