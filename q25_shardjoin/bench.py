
import time

import cases
import core


def main():
    for case in cases.PUBLIC[:-2]:
        left, right = cases.table(case, 11)
        tl = sum(len(sh) for sh in left)
        tr = sum(len(sh) for sh in right)
        t0 = time.perf_counter()
        got = core.join(left, right)
        dt = (time.perf_counter() - t0) * 1e3
        print("case=%s shards=%d/%d rows=%d/%d pairs=%d ms=%.3f"
              % (case, len(left), len(right), tl, tr, got["pairs"], dt))
    left, right = cases.table("perf", 12)
    best = 0.0
    for _ in range(3):
        t0 = time.perf_counter()
        core.join(left, right)
        dt = time.perf_counter() - t0
        n = sum(len(sh) for sh in left) + sum(len(sh) for sh in right)
        rate = n / dt if dt > 0 else 0.0
        if rate > best:
            best = rate
    print("perf rows=%d rows_per_s=%.0f" % (n, best))
    print("done")


if __name__ == "__main__":
    main()
