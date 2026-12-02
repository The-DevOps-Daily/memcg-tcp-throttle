# memcg-tcp-throttle

```bash
# from a workstation with doctl (about $0.15 an hour while the droplets exist)
SSH_KEY_ID=<your DigitalOcean key id> scripts/00-provision.sh          # 2 lab hosts + 2 peers, tag cgroup-tcp
scripts/05-setup.sh <lab-public-ip> <peer-public-ip> <peer-private-ip>   # once per lab/peer pair
# on a lab host, as root, in /root/cgtcp
scripts/10-host-info.sh results/linux-$(uname -r | cut -d. -f1,2)
python3 scripts/15-check-tcpinfo.py <lab-private-ip> > results/<kernel>/15-tcpinfo.txt
scripts/20-run-matrix.sh results/<kernel>/runs <lab-private-ip> <peer-private-ip> 3   # about 70 minutes
scripts/25-demo.sh results/<kernel> <lab-private-ip> <peer-private-ip>
# Kubernetes, on a 7.0 lab host of its own
k8s/install-k3s.sh
k8s/run_k8s.py --pod same --rep 1 --out results/linux-7.0-k8s/runs --peer peer --peer-ip <peer-private-ip>   # and --pod split
# anywhere with Python 3 and curl
scripts/01-source-check.sh && scripts/30-summarize.py results/linux-6.8/runs results/linux-7.0/runs
scripts/90-destroy.sh
```

When reclaim in a cgroup v2 memory cgroup frees too few of the pages it scans, Linux tells the TCP sockets in that cgroup (and in the cgroups below it) to back off for at least a second: the receive window is cut to 4 x MSS (`tcp_adjust_rcv_ssthresh()`) when TCP next tries to grow it, and send buffers stop growing. No counter showed it before Linux 6.19, which added `sock_throttled` to `memory.events`. [CDN77 described it from production](https://www.cdn77.com/blog/debugging-nginx-linux-contribution). This repo reproduces it on Ubuntu 24.04 (Linux 6.8) and Ubuntu 26.04 (Linux 7.0), measures what triggers it and what does not, and checks the mitigations.

The claim and what would prove it wrong are in [CLAIM.md](CLAIM.md), written before the first run. Part 2 was added after the first smoke run proved the first prediction wrong, before the main matrix.

## What each script does

| Script | Where | What it records |
| --- | --- | --- |
| `scripts/00-provision.sh` | workstation | Creates the droplets (tag `cgroup-tcp`) and a firewall that allows SSH from your IP only, plus any traffic between the tagged droplets. |
| `scripts/05-setup.sh` | workstation | Puts 20 ms of `netem` delay on the peer's private interface, copies the repo to the lab host, installs bpftrace, writes 6 GiB of churn files and 3.25 GiB of prefill files, and gives the lab host an SSH key for the peer. |
| `scripts/01-source-check.sh` | anywhere | The upstream kernel lines the post relies on, at v6.8, v6.19, v7.0 and v7.3. `results/01-source-check.txt` |
| `scripts/10-host-info.sh` | lab | Kernel, memory, swap, MGLRU, sysctls, the keys in a fresh `memory.events`, RTT to the peer. `results/<kernel>/00-host.txt` |
| `scripts/15-check-tcpinfo.py` | lab | Checks the `TCP_INFO` offsets in `flow.py` against `ss -ti` for the same socket. `results/<kernel>/15-tcpinfo.txt` |
| `scripts/20-run-matrix.sh` | lab | Runs every config in `MAIN` (in `scripts/lib/run_one.py`) 3 times, interleaved. |
| `scripts/25-demo.sh` | lab | One more `fetch-thrash` run; 10 s after the cgroup first hits `memory.high`, runs the commands an operator would try. `results/<kernel>/25-demo.txt` |
| `scripts/50-charts.py` | anywhere | Chart data for the post. `results/charts.json` |
| `scripts/lib/run_one.py` | lab | One run: makes the cgroups under `/sys/fs/cgroup/cgtcp`, writes the limit, starts the flow in its cgroup and the peer over SSH, starts the churn at 15 s for 30 s, samples the cgroup files, `/proc/vmstat`, `/proc/meminfo`, `TcpExt` every 100 ms and `ss -tmi --cgroup` every second, and runs `detect/vmpressure.bt`. Takes a host-wide lock. `results/<kernel>/runs/<config>-r<n>/` |
| `scripts/lib/flow.py` | lab, peer | The TCP flows. `fetch`/`serve`: one connection per 4 MiB object; `listen`/`connect`: one connection for the whole run. Samples its own `TCP_INFO` every 100 ms. `--reserve` sets `SO_RESERVE_MEM`. |
| `scripts/lib/churn.py` | lab | The memory workloads: `write` and `read` (page cache), `anon` (anonymous memory), `mmaphot` (mapped file pages touched in a loop). |
| `detect/vmpressure.bt` | lab | Replays the kernel's decision: sums `vmpressure()`'s scanned and reclaimed pages per 512-page window per cgroup and counts the windows at medium pressure or above, the ones that set `socket_pressure`. |
| `detect/sockpress.bt` | any host | For kernels before 6.19: per cgroup, segments received while the socket's memcg was under socket pressure, and segments with `rcv_ssthresh <= 4 x advmss`. |
| `detect/sockstate.bt` | any host | Diagnostic: the fields `tcp_grow_window()` looks at, for one port. |
| `detect/clamped-sockets.sh` | any host | No bpftrace: lists established sockets with `rcv_ssthresh <= 4 x advmss` and the cgroup that owns each one (`ss -tni --cgroup`). |
| `k8s/run_k8s.py` | lab with k3s | The same fetch flow and thrash workload in a pod: one container, or two containers in one pod. Same output layout. |
| `scripts/30-summarize.py` | anywhere | Per-run and per-config tables. Refuses a batch with an incomplete run, a non-zero exit, a socket error on the lab end during the 60 s, an empty vmpressure trace, or mixed code stamps. The stamp covers `scripts/lib`; `detect/` and `k8s/` are not stamped. Errors on the peer side are not checked (the send runs log resets at teardown, after the measured phase). `<batch>/summary.{md,json}` |
| `scripts/90-destroy.sh` | workstation | Deletes every droplet tagged `cgroup-tcp` and the firewall, and shows that nothing is left. |

## Results

Post: [Linux Quietly Throttles TCP in a Memory Cgroup That Can't Reclaim](https://devops-daily.com/posts/memory-cgroup-tcp-throttle-measured). Full tables: [6.8](results/linux-6.8/runs/summary.md), [7.0](results/linux-7.0/runs/summary.md), [k3s pod](results/linux-7.0-k8s/runs/summary.md).

Hosts: DigitalOcean 2 vCPU / 4 GB, no swap, MGLRU on. Ubuntu 24.04 with 6.8.0-149 and Ubuntu 26.04 with 7.0.0-43; k3s v1.37.2+k3s1 on a second 7.0 host. Peers 20 ms away with netem (21 ms RTT). Flow: one 4 MiB object per connection, 60 s; the workload runs from 15 s to 45 s; "during" is 20 s to 45 s. Medians of 3 runs (range of the per-run "during" values). `vmpressure.bt` window counts are a reconstruction from `vmpressure()`'s arguments (no kernel lock, empty windows at start, same-name cgroups added up), for Linux 4.5 to 7.1. thrash = 400 MiB anonymous + 256 MiB hot mapped file in a 512 MiB `memory.high` cgroup. "clamped" = share of 100 ms `TCP_INFO` samples with `rcv_ssthresh <= 4 x advmss` during the workload.

| Config | Workload next to the flow | 6.8 before / during MB/s | 6.8 clamped | 7.0 before / during MB/s | 7.0 clamped | 7.0 `sock_throttled` |
| --- | --- | --- | --- | --- | --- | --- |
| `fetch-nochurn` | nothing | 15.4 / 15.5 (14.0 to 16.4) | 0% | 17.9 / 16.9 (16.8 to 18.0) | 0% | 0 |
| `fetch-write` | page-cache writes | 15.2 / 11.8 (9.1 to 13.5) | 0% | 17.4 / 4.9 (2.2 to 15.9) | 74% | 1,758 |
| `fetch-read` | page-cache reads | 14.0 / 12.4 (11.1 to 13.1) | 0% | 18.6 / 17.3 (15.2 to 18.0) | 0% | 0 |
| `fetch-thrash` | thrash | 14.9 / 0.27 (0.27 to 0.28) | 100% | 18.5 / 0.30 (0.29 to 0.30) | 99.6% | 2,840 |
| `fetch-thrash-max` | thrash, `memory.max` instead | 15.3 / 0.28 (0.27 to 0.28) | 99.6% | 18.1 / 0.29 (0.29 to 0.29) | 100% | 2,384 |
| `fetch-thrash-sibling` | thrash in a sibling cgroup | 11.4 / 11.4 (11.3 to 13.2) | 0% | 17.0 / 16.8 (14.9 to 17.5) | 0% | 0 |
| `fetch-thrash-root` | thrash, flow in the root cgroup | 14.2 / 13.2 (13.1 to 14.2) | 0% | 18.6 / 16.7 (15.7 to 17.6) | 0% | - |
| `fetch-thrash-high2g` | thrash, `memory.high` 2 GiB | 16.8 / 10.1 (7.4 to 10.3) | 0% | 14.6 / 18.4 (16.5 to 19.1) | 0% | 0 |
| `fetch-thrash-reserve` | thrash, `SO_RESERVE_MEM` 4 MiB | 13.9 / 12.5 (12.4 to 15.1) | 0% | 17.1 / 18.0 (17.7 to 18.3) | 0% | 8,542 |
| `fetch-thrash-rmem` | thrash, `tcp_rmem` 1M/4M/16M | 12.7 / 0.28 (0.28 to 0.28) | 100% | 15.7 / 0.53 (0.51 to 0.62) | 100% | 2,495 |
| `fetch-write-nolimit` | writes, no limits, host page cache full | 15.6 / 11.5 (9.1 to 12.1) | 0% | 18.2 / 7.5 (1.9 to 11.1) | 56% | 1,054 |
| `fetch-write-nolimit-root` | same, flow in the root cgroup | 14.0 / 11.8 (9.7 to 13.8) | 0% | 16.1 / 16.3 (13.8 to 18.3) | 0% | - |
| `serve-thrash` | thrash, lab end sends | 18.1 / 4.9 (4.4 to 5.0) | 0% | 16.7 / 4.9 (4.9 to 5.3) | 0% | 23,126 |
| `serve-thrash-root` | same, sender in the root cgroup | 17.7 / 16.0 (16.0 to 17.0) | 0% | 18.7 / 14.8 (12.0 to 17.0) | 0% | - |
| `long-thrash` | thrash, one long connection | 80.8 / 0.28 (0.27 to 21.4) | 100% | 56.0 / 0.29 (0.29 to 50.9) | 100% | 3,010 |
| `k8s-same` | pod: flow and thrash in one container, limit 512Mi | - | - | 13.8 / 0.28 (0.28 to 0.29) | 100% | 2,137 |
| `k8s-split` | pod: thrash in a second container | - | - | 16.3 / 15.2 (12.3 to 15.7) | 0% | 0 |

- 6.8 never clamped a socket for page cache: reclaim freed all but a few dozen of the pages it scanned and `detect/vmpressure.bt` counted 0 pressure windows. 7.0 clamped the flow in 3 of 3 `fetch-write` runs (4.4%, 74% and 80% of samples) and 3 of 3 `fetch-write-nolimit` runs (34%, 56% and 91%).
- Connection times in `summary.md` count only connections that start and end inside the phase; during a thrash, a 4 MiB fetch took about 14 to 15 s against 0.2 s before.
- `sock_throttled` rose in the `SO_RESERVE_MEM` runs too (median 8,542) while the flow was never clamped: it counts back-off decisions, not slowdowns.
- `TcpExtTCPMemoryPressures` stayed 0 in every run.
- The long flow on 7.0 was clamped in 2 of 3 matrix runs and in 0 of 5 other runs (`results/_explore7x`, `results/linux-7.0-k8s/diag-long`): `detect/sockstate.bt` shows pressure set on the cgroup while `rcv_ssthresh == window_clamp`, so `tcp_grow_window()` returns before the pressure check.
- `results/linux-*/25-demo.txt`: what `nstat`, `memory.events`, `memory.stat`, `memory.pressure`, `detect/clamped-sockets.sh` and (6.8) `detect/sockpress.bt` show ten seconds into the thrash.

## Runs that are not used

- `results/_smoke`, `_smoke68b`, `_smoke7xb`, `_smokek8s`: smoke runs with earlier code.
- `results/_explore68`, `_explore7x`: exploration before the main matrix (long flows); `CLAIM.md` part 2 says what they changed. `_explore68/_overlapped`: runs that overlapped with a second driver before `run_one.py` had a lock. `_explore*/_killed`: runs killed by a harness timeout.
- `results/linux-6.8/_demo-too-early`, `_demo-bt-bug`: the first two 6.8 demo attempts (commands ran before the thrash; then a bpftrace 0.20 string bug in `sockpress.bt`, fixed).

## What this does not show

- Two small hosts, two Ubuntu kernels, no swap, MGLRU on. No classic LRU in the main matrix, no swap or zswap, no 7.2+ kernel.
- A Python fetcher and server stand in for nginx; the thrash is synthetic.
- Why 6.8 and 7.0 differ on page cache. The throttled 7.0 write runs had more dirty pages in the cgroup (median 13 to 18 MiB against 1 MiB), not traced further.
- What let the long flow through the clamp in the runs where it was clamped.
- The addresses in the logs are private VPC addresses of droplets that no longer exist.

## License

MIT
