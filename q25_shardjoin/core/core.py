"""分片连接（现象：分片数与到达次序一变，连接出的行数、乘积合计与单边键数就对不上，
同一主键散落在多个分片时还会被少算一次）。

两张表：左表与右表，各由若干分片给出。每个分片是按主键升序排列的 (主键, 取值) 序列，
主键取 0..1048575，取值是 int32；同一主键可以在同一分片内重复，也可以跨分片重复；
分片顺序任意。连接是内连接，按主键成对。

返回 {"pairs", "sum_prod", "left_only", "right_only", "max_group"}：
连接出的行数（每个左行配每个同键右行算一行）、每个主键的左取值和乘右取值和之和、
只在左表出现的主键数、只在右表出现的主键数、单主键连接行数的最大值（空表为 0）。
非法输入：任一侧分片数超过 64、某分片未按主键升序、主键越界，抛 ValueError。

实现要点：不铺平、不建全量字典。每个分片本身有序，_groups 用一组分片头指针做
k 路归并并顺手按主键聚成 (键, 行数, 取值和) 流；左右两路聚合流做一次双指针归并
即得全部五项。常驻内存只与分片数（≤64）有关，与行数无关；全部状态都是局部变量，
无共享可变状态，多线程并发调用互不影响。
"""

_MAXSH = 64
_MAXKEY = 1 << 20

__all__ = ["join"]


def _check(shards):
    """校验一侧分片：片数上限、片内主键非降、主键范围（与只读参照逐条一致）。"""
    if len(shards) > _MAXSH:
        raise ValueError("分片数超过上限")
    for sh in shards:
        prev = -1
        for row in sh:
            k = row[0]
            if k < prev or k < 0 or k > _MAXKEY:
                raise ValueError("分片未按主键升序或主键越界")
            prev = k


def _groups(shards):
    """把若干有序分片归并成按主键升序的 (主键, 行数, 取值和) 流。

    只保存每片一个头指针与当前行，内存 O(分片数)；同一主键跨片、片内重复
    都在这里被聚成一条，不会漏算也不会重复算。
    """
    nxts = [it.__next__ for it in map(iter, shards)]
    heads = [None] * len(nxts)
    for i, nxt in enumerate(nxts):
        try:
            heads[i] = nxt()
        except StopIteration:
            pass
    while True:
        mk = None
        for h in heads:
            if h is not None and (mk is None or h[0] < mk):
                mk = h[0]
        if mk is None:
            return
        c = 0
        s = 0
        for i, h in enumerate(heads):
            while h is not None and h[0] == mk:
                c += 1
                s += h[1]
                try:
                    h = nxts[i]()
                except StopIteration:
                    h = None
                heads[i] = h
        yield mk, c, s


def join(left_shards, right_shards):
    """left_shards / right_shards: 分片序列，每片是按主键升序的 (主键, 取值) 序列。"""
    _check(left_shards)
    _check(right_shards)

    pairs = 0
    prod = 0
    left_only = 0
    right_only = 0
    max_group = 0

    lg = _groups(left_shards)
    rg = _groups(right_shards)
    nxt_l = lg.__next__
    nxt_r = rg.__next__

    try:
        lk, lc, ls = nxt_l()
    except StopIteration:
        lk = None
    try:
        rk, rc, rs = nxt_r()
    except StopIteration:
        rk = None

    while lk is not None and rk is not None:
        if lk == rk:
            g = lc * rc
            pairs += g
            prod += ls * rs
            if g > max_group:
                max_group = g
            try:
                lk, lc, ls = nxt_l()
            except StopIteration:
                lk = None
            try:
                rk, rc, rs = nxt_r()
            except StopIteration:
                rk = None
        elif lk < rk:
            left_only += 1
            try:
                lk, lc, ls = nxt_l()
            except StopIteration:
                lk = None
        else:
            right_only += 1
            try:
                rk, rc, rs = nxt_r()
            except StopIteration:
                rk = None

    while lk is not None:
        left_only += 1
        try:
            lk, lc, ls = nxt_l()
        except StopIteration:
            lk = None
    while rk is not None:
        right_only += 1
        try:
            rk, rc, rs = nxt_r()
        except StopIteration:
            rk = None

    return {"pairs": pairs, "sum_prod": prod, "left_only": left_only,
            "right_only": right_only, "max_group": max_group}
