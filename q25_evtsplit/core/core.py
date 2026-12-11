
"""长度前缀事件流的切分统计（现象：按网络分片切开后事件数时多时少，切点落进
头部中间时整条被算成噪声，被拒事件还把取值记到后一条的账上，载荷字节多的流慢得
不成比例）。

线上格式：魔数 A5 5A、类型 1/2/3、标志（必须为 0）、序号 u16 小端、
取值（类型 1/2/3 分别为 1/2/4 字节小端）、载荷长度 u16 小端（不超过 4096）、载荷。

扫描规则：在数据里找魔数；魔数之后依次读类型、标志、序号、取值与长度，任何一步
发现类型不属于 1/2/3、标志非零或长度超过 4096，就丢弃已读到的该事件头部并把被拒
计数加一，然后继续找下一个魔数；载荷长度声明的字节要凑齐才算一条事件，
流尾凑不齐的事件与凑不齐的头部都是残量，静默丢弃，不计入任何计数。

实现要点（与只读参照逐字节推进等价，但不拷贝载荷、不随载荷变长而变慢）：
- 块内用 bytes.find 跳到下一个魔数，载荷按长度做指针跳跃，载荷字节不进任何缓冲；
- 仅当头部跨片段时才把字节写入定长 12 字节的预分配缓冲（最大头 8+4），
  峰值新增内存与流大小无关；
- 全部状态都是 parse 调用内的局部变量，无模块级可变状态，多线程并发各自独立。

chunks 是可迭代的片段序列，片段可为空、可任意切分；同一条事件可以跨片段。
返回 {"events", "invalid", "by_type", "payload_bytes", "max_payload", "value_sum"}：
计入事件数、被拒事件数、三种类型各自的事件数、计入事件的载荷总字节、最长载荷字节、
取值之和（空流各项为 0）。
"""

_M0 = 0xA5
_M1 = 0x5A
_MAGIC = b"\xa5\x5a"
_MAXPAY = 4096
# 类型字节 -> 取值宽度；越界类型取 0，表示在第 3 字节立即拒绝
_W = (0, 1, 2, 4) + (0,) * 252

# 状态：0 找魔数 / 1 攒头部 / 2 跳过（跨界）载荷
_S_SEARCH = 0
_S_HEADER = 1
_S_PAYLOAD = 2


def parse(chunks):
    """chunks: 可迭代的字节片段（任意切分，每片可为空）。"""
    magic = _MAGIC
    wtab = _W
    maxpay = _MAXPAY
    m0 = _M0
    m1 = _M1

    events = 0
    invalid = 0
    pay_bytes = 0
    max_pay = 0
    vsum = 0
    by0 = by1 = by2 = 0

    state = _S_SEARCH
    carry = 0          # 搜索态下，上一片最后一个字节是否为 0xA5
    hdr = bytearray(12)  # 定长缓冲，仅跨界头部使用，最大头长 8+4=12
    hcnt = 0           # hdr 中已攒字节数
    w = 0
    payleft = 0        # 跨界载荷还差多少字节
    pslot = pnpay = pv = 0  # 跨界载荷对应的待入账结果

    for chunk in chunks:
        n = len(chunk)
        p = 0
        while p < n:
            # ---- 状态 2：跳过跨片段的载荷，载荷内容一律不检查、不拷贝 ----
            if state == _S_PAYLOAD:
                avail = n - p
                if payleft > avail:
                    payleft -= avail
                    p = n
                    break
                p += payleft
                payleft = 0
                # 载荷凑齐，入账（与参照在载荷最后一个字节处入账等价）
                events += 1
                if pslot == 0:
                    by0 += 1
                elif pslot == 1:
                    by1 += 1
                else:
                    by2 += 1
                pay_bytes += pnpay
                if pnpay > max_pay:
                    max_pay = pnpay
                vsum += pv
                state = _S_SEARCH
                carry = 0
                continue

            # ---- 状态 1：头部跨片段，逐字节补进定长缓冲 ----
            if state == _S_HEADER:
                while p < n and hcnt < 3:
                    hdr[hcnt] = chunk[p]
                    hcnt += 1
                    p += 1
                if hcnt < 3:
                    break  # 连类型字节都没凑齐，等下一片；流尾则作为残量丢弃
                w = wtab[hdr[2]]
                if w == 0:
                    # 类型越界：头部在第 3 字节即被拒，后续字节重新找魔数
                    invalid += 1
                    state = _S_SEARCH
                    carry = 0
                    continue
                hl = 8 + w
                while p < n and hcnt < hl:
                    hdr[hcnt] = chunk[p]
                    hcnt += 1
                    p += 1
                if hcnt < hl:
                    break  # 头部残量，等下一片
                if hdr[3] != 0:
                    invalid += 1
                    state = _S_SEARCH
                    carry = 0
                    continue
                npay = hdr[6 + w] | (hdr[7 + w] << 8)
                if npay > maxpay:
                    invalid += 1
                    state = _S_SEARCH
                    carry = 0
                    continue
                if w == 1:
                    v = hdr[6]
                    slot = 0
                elif w == 2:
                    v = hdr[6] | (hdr[7] << 8)
                    slot = 1
                else:
                    v = (hdr[6] | (hdr[7] << 8)
                         | (hdr[8] << 16) | (hdr[9] << 24))
                    slot = 2
                if npay == 0:
                    # 空载荷：头部完整即入账，参照同样不经过载荷阶段
                    events += 1
                    if slot == 0:
                        by0 += 1
                    elif slot == 1:
                        by1 += 1
                    else:
                        by2 += 1
                    pay_bytes += 0
                    vsum += v
                    state = _S_SEARCH
                    carry = 0
                    continue
                avail = n - p
                if avail >= npay:
                    events += 1
                    if slot == 0:
                        by0 += 1
                    elif slot == 1:
                        by1 += 1
                    else:
                        by2 += 1
                    pay_bytes += npay
                    if npay > max_pay:
                        max_pay = npay
                    vsum += v
                    p += npay
                    state = _S_SEARCH
                    carry = 0
                    continue
                # 载荷也跨界：登记待入账信息，转入跳载荷状态
                payleft = npay - avail
                pslot, pnpay, pv = slot, npay, v
                state = _S_PAYLOAD
                p = n
                break

            # ---- 状态 0：找魔数 ----
            if carry:
                # 上一片结尾的 0xA5 与本片开头拼魔数
                carry = 0
                if chunk[p] == m1:
                    hdr[0] = m0
                    hdr[1] = m1
                    hcnt = 2
                    p += 1
                    state = _S_HEADER
                    continue
            idx = chunk.find(magic, p)
            if idx < 0:
                # 整片无魔数；仅结尾的 0xA5 可能与下一片拼成魔数
                if chunk[n - 1] == m0:
                    carry = 1
                p = n
                break
            p = idx
            if p + 3 > n:
                # 魔数或类型字节跨界：把本片剩余字节抄入定长缓冲，交状态 1
                hcnt = n - p          # 1 或 2
                k = 0
                while k < hcnt:
                    hdr[k] = chunk[p + k]
                    k += 1
                state = _S_HEADER
                break
            # find 命中保证 p+2 < n，类型字节一定可读
            w = wtab[chunk[p + 2]]
            if w == 0:
                # 类型越界：参照在头部第 3 字节拒绝，从下一字节继续搜索
                invalid += 1
                p += 3
                continue
            hl = 8 + w
            if p + hl > n:
                # 头部跨界：把本片剩余字节抄入定长缓冲，交状态 1 继续
                k = 0
                while p < n:
                    hdr[k] = chunk[p]
                    k += 1
                    p += 1
                hcnt = k
                state = _S_HEADER
                break
            # 头部完整落在本片内，全部判定直接走下标读取，零拷贝
            if chunk[p + 3] != 0:
                invalid += 1
                p += hl
                continue
            npay = chunk[p + 6 + w] | (chunk[p + 7 + w] << 8)
            if npay > maxpay:
                invalid += 1
                p += hl
                continue
            b = p + 6
            if w == 1:
                v = chunk[b]
                slot = 0
            elif w == 2:
                v = chunk[b] | (chunk[b + 1] << 8)
                slot = 1
            else:
                v = (chunk[b] | (chunk[b + 1] << 8)
                     | (chunk[b + 2] << 16) | (chunk[b + 3] << 24))
                slot = 2
            end = p + hl + npay
            if end <= n:
                # 头部与载荷都在本片内：指针直接跨过整个载荷
                events += 1
                if slot == 0:
                    by0 += 1
                elif slot == 1:
                    by1 += 1
                else:
                    by2 += 1
                pay_bytes += npay
                if npay > max_pay:
                    max_pay = npay
                vsum += v
                p = end
            else:
                # 载荷跨界：只登记差额与待入账结果，载荷字节不缓冲
                payleft = end - n
                pslot, pnpay, pv = slot, npay, v
                state = _S_PAYLOAD
                p = n

    return {"events": events, "invalid": invalid,
            "by_type": [by0, by1, by2],
            "payload_bytes": pay_bytes, "max_payload": max_pay,
            "value_sum": vsum}
