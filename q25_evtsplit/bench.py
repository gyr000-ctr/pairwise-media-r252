
import time

import cases
import core


def main():
    for case in cases.PUBLIC[:-3]:
        blob, nev, ninv = cases.stream(case, 11)
        t0 = time.perf_counter()
        got = core.parse(cases.split(blob, "whole"))
        dt = (time.perf_counter() - t0) * 1e3
        print("case=%s bytes=%d events=%d invalid=%d ms=%.3f sum=%d"
              % (case, len(blob), got["events"], got["invalid"], dt,
                 got["value_sum"]))
    blob, _nev, _ninv = cases.stream("bulk", 12)
    best = 0.0
    for _ in range(3):
        t0 = time.perf_counter()
        core.parse([blob])
        dt = time.perf_counter() - t0
        rate = len(blob) / dt if dt > 0 else 0.0
        if rate > best:
            best = rate
    print("bulk bytes=%d bytes_per_s=%.0f" % (len(blob), best))
    print("done")


if __name__ == "__main__":
    main()
