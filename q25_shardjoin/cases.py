
"""两张按主键升序的表及其分片构造（按种子生成；公开检查侧另有未公开的切法）。"""
import random

PUBLIC = ("single", "multi", "dupkeys", "sparse", "empty", "mixed", "perf", "big")
MAXSH = 64
MAXKEY = 1 << 20


def rows(rnd, n, lo, hi):
    keys = sorted(rnd.randrange(lo, hi) for _ in range(n))
    return [(k, rnd.randrange(-1000, 1000)) for k in keys]


def cut(rows_, k):
    """把一张有序表按连续区间切成不超过 k 片（每片仍然有序）。"""
    n = len(rows_)
    if k <= 1 or n == 0:
        return [list(rows_)]
    step = -(-n // k)
    return [list(rows_[i:i + step]) for i in range(0, n, step)]


def table(case="multi", seed=7):
    """返回 (左表分片列表, 右表分片列表)。"""
    rnd = random.Random(seed)
    if case == "empty":
        return [], []
    if case == "single":
        left = rows(rnd, 60, 0, 40)
        right = rows(rnd, 70, 0, 45)
        return cut(left, 1), cut(right, 1)
    if case == "multi":
        left = rows(rnd, 400, 0, 200)
        right = rows(rnd, 460, 0, 220)
        return cut(left, 6), cut(right, 5)
    if case == "dupkeys":
        left = [(k, 5) for k in sorted([3] * 40 + [9] * 7 + [11] * 1)]
        right = [(k, -7) for k in sorted([3] * 3 + [9] * 12 + [10] * 2)]
        return cut(left, 3), cut(right, 2)
    if case == "sparse":
        left = rows(rnd, 90, 0, 100000)
        right = rows(rnd, 80, 50000, 120000)
        return cut(left, 4), cut(right, 3)
    if case == "mixed":
        left = rows(rnd, 300, 0, 120)
        right = rows(rnd, 240, 60, 200)
        return cut(left, 7), cut(right, 9)
    if case == "perf":
        left = rows(rnd, 2000, 0, 4000)
        right = rows(rnd, 2000, 1500, 5000)
        return cut(left, 4), cut(right, 4)
    if case == "big":
        left = rows(rnd, 4000, 0, 6000)
        right = rows(rnd, 4000, 2000, 8000)
        return cut(left, 8), cut(right, 8)
    raise ValueError(case)


def flatten(shards):
    out = []
    for sh in shards:
        out.extend(sh)
    return out
