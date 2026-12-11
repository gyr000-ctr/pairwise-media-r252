//! 位序反转重排：待提速的高频调用段入口与只读的现状实现。
//!
//! 约定：点数必须是 2 的幂，至多 65536；重排后下标 i 的位置取原序列下标 rev(i) 的值，
//! 其中 rev 把下标的最低 k 位反转（k 为点数的二进制位数）。rev 是对合，重排两次回到原序列。

use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;

// ---- 本线程堆分配观测 ----

thread_local! {
    static LIVE: Cell<isize> = const { Cell::new(0) };
    static PEAK: Cell<isize> = const { Cell::new(0) };
    static ALLOCS: Cell<u64> = const { Cell::new(0) };
}

pub struct Tracker;

unsafe impl GlobalAlloc for Tracker {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let p = System.alloc(layout);
        if !p.is_null() {
            count();
            bump(layout.size() as isize);
        }
        p
    }

    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        System.dealloc(ptr, layout);
        shrink(layout.size() as isize);
    }

    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, new_size: usize) -> *mut u8 {
        let p = System.realloc(ptr, layout, new_size);
        if !p.is_null() {
            count();
            bump(new_size as isize - layout.size() as isize);
        }
        p
    }
}

fn count() {
    let _ = ALLOCS.try_with(|c| c.set(c.get() + 1));
}

fn bump(d: isize) {
    let _ = LIVE.try_with(|live| {
        let n = live.get() + d;
        live.set(n);
        let _ = PEAK.try_with(|peak| {
            if n > peak.get() {
                peak.set(n);
            }
        });
    });
}

fn shrink(d: isize) {
    let _ = LIVE.try_with(|live| live.set(live.get() - d));
}

#[global_allocator]
static GLOBAL: Tracker = Tracker;

/// 一次调用的分配记账（本线程）。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Mem {
    pub peak: usize,
    pub allocs: u64,
}

/// 在闭包执行期间记录本线程的新增分配峰值与分配次数。
pub fn measure<R>(f: impl FnOnce() -> R) -> (R, Mem) {
    let base = LIVE.with(|c| c.get());
    PEAK.with(|p| p.set(base));
    ALLOCS.with(|c| c.set(0));
    let r = f();
    let peak = PEAK.with(|p| p.get());
    let allocs = ALLOCS.with(|c| c.get());
    (
        r,
        Mem {
            peak: (peak - base).max(0) as usize,
            allocs,
        },
    )
}

/// 非法输入。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RevError {
    /// 点数为 0。
    Empty,
    /// 点数不是 2 的幂。
    NotPowerOfTwo,
    /// 点数超过 65536。
    TooLong,
}

/// 点数的位数；非法输入返回错误。
pub fn bits_of(n: usize) -> Result<usize, RevError> {
    if n == 0 {
        return Err(RevError::Empty);
    }
    if n & (n - 1) != 0 {
        return Err(RevError::NotPowerOfTwo);
    }
    let k = n.trailing_zeros() as usize;
    if k > MAX_BITS as usize {
        return Err(RevError::TooLong);
    }
    Ok(k)
}

/// 取值之和与相邻差绝对值之和（64 位无符号回绕）。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Checksum {
    pub sum: u64,
    pub adj: u64,
}

/// 点数上限的以 2 为底的对数。
pub const MAX_BITS: u32 = 16;

/// 取值之和与相邻差绝对值之和。
pub fn checksum(buf: &[u32]) -> Checksum {
    let mut sum: u64 = 0;
    for &v in buf {
        sum = sum.wrapping_add(v as u64);
    }
    let mut adj: u64 = 0;
    let mut prev = 0u32;
    let mut first = true;
    for &v in buf {
        if !first {
            let d = if v >= prev { v - prev } else { prev - v };
            adj = adj.wrapping_add(d as u64);
        }
        prev = v;
        first = false;
    }
    Checksum { sum, adj }
}

/// 现状实现：每个点先格式化成定宽位串再反转解析，铺一张与点数等大的置换表，
/// 再经临时缓冲整块搬回。
pub fn baseline(buf: &mut [u32]) -> Result<(), RevError> {
    let k = bits_of(buf.len())?;
    let n = buf.len();
    let mut table: Vec<usize> = Vec::new();
    for i in 0..n {
        let bits = format!("{:0width$b}", i, width = k);
        let flipped: String = bits.chars().rev().collect();
        let r = usize::from_str_radix(&flipped, 2).unwrap_or(0);
        table.push(r);
    }
    let mut out: Vec<u32> = Vec::with_capacity(n);
    for i in 0..n {
        out.push(buf[i]);
    }
    let mut tmp: Vec<u32> = vec![0u32; n];
    for i in 0..n {
        tmp[table[i]] = out[i];
    }
    buf.copy_from_slice(&tmp);
    Ok(())
}

// ---- 待实现 ----

/// 原地按低位反转重排 `buf`；空序列、非 2 的幂、点数超过 65536 返回对应错误。
pub fn bitrev_permute(buf: &mut [u32]) -> Result<(), RevError> {
    todo!()
}
