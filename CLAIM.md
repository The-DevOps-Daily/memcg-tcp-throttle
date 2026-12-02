# Claim

Written on 2026-12-02, before the first run.

## What the reader should believe afterwards

A TCP socket that belongs to a non-root cgroup v2 memory cgroup gets a smaller
receive window, and a send buffer that stops growing, whenever reclaim inside that
cgroup frees too few of the pages it scans. Page-cache writes in the same cgroup
are enough to cause it. Over a 20 ms path the throughput of a single flow falls
from the link rate to roughly `4 * advmss / RTT` (about 0.3 MB/s for a 1448 byte
MSS), and `nstat`'s `TcpExtTCPMemoryPressures` stays at 0 while it happens. On
6.19 and later, `memory.events` `sock_throttled` rises. The same socket in the
root cgroup, with the same disk and CPU load next to it, is not throttled.

## Predictions, per configuration (receive direction unless noted)

| Config | Prediction |
| --- | --- |
| `nochurn-same-high` | not throttled: no reclaim |
| `write-same-high` | throttled during churn; `rcv_ssthresh` at 4 x advmss for most samples |
| `write-same-max` | throttled (reclaim at `memory.max` goes through the same path) |
| `read-same-high` | unsure: clean page cache reclaims well, so maybe little or no throttling |
| `write-sibling-high` | not throttled: reclaim is in the sibling cgroup |
| `write-root-high` | not throttled: vmpressure returns early for the root cgroup |
| `write-same-high2g` | throttled, later: page cache still fills the larger limit |
| `write-same-high-reserve` | less throttled: `SO_RESERVE_MEM` keeps `rcv_ssthresh` at the window of the unused reserve |
| `write-same-high-rmem` | throttled like `write-same-high`: `tcp_rmem` is not in the clamp |
| `write-same-nolimit` | unsure: depends on whether global reclaim scans this cgroup badly enough |
| `write-sibling-nolimit` | unsure, same reason |
| `write-root-nolimit` | not throttled |
| `write-same-high-send` | slower: `tcp_should_expand_sndbuf()` returns false under pressure |
| `write-root-high-send` | not throttled |

## What would prove it wrong

- `write-same-high` keeps its baseline throughput, or its `rcv_ssthresh` never
  reaches 4 x advmss: the mechanism does not fire for page-cache reclaim.
- `write-root-high` or `write-sibling-high` drops as much as `write-same-high`:
  the drop is disk or CPU contention, not the memory cgroup.
- `sock_throttled` stays 0 on a 6.19+ kernel in a run where `rcv_ssthresh` is
  clamped: the counter does not track this.
- `TcpExtTCPMemoryPressures` rises: the global TCP limit, not the cgroup, is
  doing it.

## Part 2, written 2026-12-02 after the smoke and exploration runs, before the main matrix

The first prediction failed. `write-same-high` was not throttled on 6.8: in 30 s
the churn wrote 16 GB through a 512 MiB `memory.high` cgroup and reclaim freed
99.998% of the pages it scanned (`pgsteal` / `pgscan` in `memory.stat`). A page
written and cleaned by writeback is the easiest page there is to reclaim, so
vmpressure never saw a bad window. The same held for re-reading 6 GiB of clean
files, for writes capped at 50 MB/s with `io.max`, with MGLRU off, for writes
next to 400 MiB of anonymous memory, and for writes next to 256 MiB of hot
mmapped file pages (`results/_explore68`, `results/_explore7x`).

What did throttle the socket on 6.8 was reclaim that fails: 400 MiB of anonymous
memory (no swap, so reclaim cannot take it) plus 256 MiB of file pages that are
mapped and touched all the time, in a 512 MiB cgroup. Reclaim freed about 51% of
what it scanned, about 1 in 6 of the 512-page windows was at medium pressure or
above, `rcv_ssthresh` sat at exactly 4 x 1448 = 5792 bytes for 96% of the churn
phase, and the flow fell from about 80 to 90 MB/s to 0.3 MB/s, which is
5792 bytes per 21 ms round trip.

On 7.0 the same workload produced more medium windows (8,850 of 27,966 in one
run, counted by `detect/vmpressure.bt`), but the long flow was never clamped and
`sock_throttled` stayed 0. Reading the source: `tcp_grow_window()` returns before
it checks for pressure when `rcv_ssthresh` has already reached
`min(window_clamp, tcp_space)`, and a long flow that is read quickly gets there
in its first seconds, before the churn starts. A connection that is still
growing its window does reach the check. That is the CDN77 case too: cache
misses open connections to the origin.

So the main matrix changes:

- The flow is many short connections (`pattern: fetch`, one 4 MiB object per
  connection), like a proxy that fetches cache misses. One long-flow config
  (`long-thrash`) stays for contrast.
- The trigger is the failing-reclaim workload above (`thrash`), with the
  page-cache-only workloads (`fetch-write`, `fetch-read`) kept as the negative
  result.
- The send direction is many short connections served from the cgroup
  (`serve-thrash`).
- Every run records `detect/vmpressure.bt`, which replays the kernel's
  window decision from `vmpressure()`'s arguments, so each run shows whether the
  kernel saw pressure, not only whether the socket reacted.
- `run_one.py` takes a host-wide lock. Two exploration runs on 6.8 overlapped
  with a diagnostic run before it had one; they are in
  `results/_explore68/_overlapped` and are not used.

Predictions for the main matrix: `fetch-thrash`, `fetch-thrash-max`,
`fetch-thrash-rmem` and `serve-thrash` throttled on both kernels;
`fetch-thrash-sibling`, `fetch-thrash-root`, `fetch-thrash-high2g` and
`serve-thrash-root` not throttled; `fetch-thrash-reserve` less throttled;
`fetch-write` and `fetch-read` not throttled; `fetch-write-nolimit` unsure;
`long-thrash` throttled on 6.8 and not on 7.0.
