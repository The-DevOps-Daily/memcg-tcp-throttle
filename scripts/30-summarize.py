#!/usr/bin/env python3
"""Summarize recorded runs into per-run and per-config tables.

  scripts/30-summarize.py results/linux-6.8/runs results/linux-7.0/runs ...

Writes <batch>/summary.json and <batch>/summary.md next to each batch.
Refuses a batch with a run that has no meta.json, a non-zero exit code, or a
code stamp that differs from the rest of the batch.

Phases (seconds after the driver starts the peer; churn starts at 15): base 5-15,
churn 20-45, after 50-60. Throughput: for many-connection runs, the lab end's
own running byte count (bytes received, or bytes accepted by send() when it
sends); for one long connection, TCP_INFO bytes_received or bytes_acked. Both
are divided by the actual time between the first and last sample in the phase.
Connection times count only connections that start and end inside the phase.
"clamped" is the share of 100 ms samples in the phase with rcv_ssthresh <=
4 * advmss. Reclaim efficiency is pgsteal / pgscan in the cgroup that holds the
workload, from 15 to 46 s. Event counters (sock_throttled, high, max) and
vmpressure windows cover the whole run. Per-config values are medians of the
per-run values.
"""
import glob
import gzip
import json
import os
import statistics
import sys

PHASES = {"base": (5, 15), "churn": (20, 45), "after": (50, 60)}


def jl(path):
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt") as f:
        return [json.loads(x) for x in f if x.strip()]


def find(rdir, name):
    for p in (f"{rdir}/{name}", f"{rdir}/{name}.gz"):
        if os.path.exists(p):
            return p
    return None


def parse_vmpressure(path, t0):
    """vmpressure.txt -> list of (t, {map: {cgroup: value}})."""
    out = []
    cur = None
    for line in open(path):
        line = line.strip()
        if line.startswith("T "):
            cur = (int(line[2:]) - t0, {})
            out.append(cur)
        elif line.startswith("@") and cur is not None and "[" in line:
            m, rest = line[1:].split("[", 1)
            k, v = rest.split("]: ")
            cur[1].setdefault(m, {})[k] = int(v)
    return out


def phase_rows(rows, a, b):
    return [r for r in rows if a <= r["t"] < b]


def run_summary(rdir):
    meta = json.load(open(f"{rdir}/meta.json"))
    flow = [r for r in jl(find(rdir, "flow.jsonl")) if r.get("kind") == "s"]
    # put flow samples on the driver's clock: the flow's own t starts at accept()
    for r in flow:
        r["t"] = r["epoch"] - meta["t0_epoch"]
    samples = jl(find(rdir, "samples.jsonl"))
    send = meta["spec"]["dir"] == "send"
    pattern = meta["spec"].get("pattern", "long")
    # many connections: the kernel counters restart per connection, so use the
    # flow's own running byte count; one connection: the kernel's counter
    key = "app_bytes" if pattern != "long" else ("bytes_acked" if send else "bytes_received")
    conns = [r for r in jl(find(rdir, "flow.jsonl")) if r.get("kind") == "conn"]
    for r in conns:
        r["t"] = r["start"] - meta["t0_epoch"]
    out = {"run": meta["run"], "config": meta["config"], "rep": meta["rep"],
           "code": meta["code"], "kernel": meta["kernel"], "dir": meta["spec"]["dir"]}
    for ph, (a, b) in PHASES.items():
        xs = phase_rows(flow, a, b)
        if len(xs) < 2:
            out[f"{ph}_mbps"] = None
            continue
        out[f"{ph}_mbps"] = round((xs[-1][key] - xs[0][key]) / (xs[-1]["t"] - xs[0]["t"]) / 1e6, 2)
        out[f"{ph}_clamped_pct"] = round(100 * sum(
            1 for x in xs if x["rcv_ssthresh"] <= 4 * x["advmss"]) / len(xs), 1)
        out[f"{ph}_rcv_ssthresh_med"] = statistics.median(x["rcv_ssthresh"] for x in xs)
        out[f"{ph}_sndbuf_med"] = statistics.median(x["sndbuf"] for x in xs)
        out[f"{ph}_snd_cwnd_med"] = statistics.median(x["snd_cwnd"] for x in xs)
        cs = [c for c in conns if a <= c["t"] and c["end"] - meta["t0_epoch"] < b]
        out[f"{ph}_conns"] = len(cs)
        out[f"{ph}_conn_secs_med"] = round(statistics.median(c["secs"] for c in cs), 3) if cs else None
        out[f"{ph}_conn_secs_max"] = round(max(c["secs"] for c in cs), 3) if cs else None
    out["advmss"] = statistics.median(x["advmss"] for x in flow)
    out["min_rtt_us"] = min(x["min_rtt_us"] for x in flow if x.get("min_rtt_us"))

    def delta(group, field, sub, a=0, b=1e9):
        xs = [s for s in samples if a <= s["t"] < b and group in s]
        if len(xs) < 2 or field not in xs[-1][group][sub]:
            return None
        return xs[-1][group][sub][field] - xs[0][group][sub].get(field, 0)

    # the cgroup that holds the memory workload; in the same-cgroup and
    # one-container runs that is the flow's own cgroup
    if meta.get("churn_cg") and meta.get("churn_cg") != meta.get("flow_cg"):
        holder = "churn"
    else:
        holder = "flow"
    a, b = 15, 46
    scan = delta(holder, "pgscan", "stat", a, b)
    steal = delta(holder, "pgsteal", "stat", a, b)
    out["reclaim_pgscan"] = scan
    out["reclaim_pgsteal"] = steal
    out["reclaim_eff_pct"] = round(100 * steal / scan, 1) if scan else None
    out["high_events"] = delta(holder, "high", "events")
    out["max_events"] = delta(holder, "max", "events")
    out["oom_kill"] = delta(holder, "oom_kill", "events")
    out["sock_throttled"] = delta("flow", "sock_throttled", "events")
    if any("bg" in s for s in samples):
        bs = delta("bg", "pgscan", "stat", a, b)
        bt = delta("bg", "pgsteal", "stat", a, b)
        out["bg_reclaim_eff_pct"] = round(100 * bt / bs, 1) if bs else None
    host_scan = sum(filter(None, (samples[-1]["vmstat"].get(k, 0) - samples[0]["vmstat"].get(k, 0)
                                  for k in ("pgscan_kswapd", "pgscan_direct"))))
    host_steal = sum(filter(None, (samples[-1]["vmstat"].get(k, 0) - samples[0]["vmstat"].get(k, 0)
                                   for k in ("pgsteal_kswapd", "pgsteal_direct"))))
    out["host_pgscan"] = host_scan
    out["host_reclaim_eff_pct"] = round(100 * host_steal / host_scan, 1) if host_scan else None
    t0, t1 = samples[0]["tcpext"], samples[-1]["tcpext"]
    out["TCPMemoryPressures"] = t1.get("TCPMemoryPressures", 0) - t0.get("TCPMemoryPressures", 0)
    cs = phase_rows(samples, a, b)
    if len(cs) > 1:
        c0, c1 = cs[0]["cpu"], cs[-1]["cpu"]
        tot = sum(c1) - sum(c0)
        idle = (c1[3] - c0[3]) + (c1[4] - c0[4])
        out["churn_cpu_busy_pct"] = round(100 * (1 - idle / tot), 1) if tot else None
        hs = [x for x in cs if holder in x]
        out["churn_psi_some_ms"] = round((hs[-1][holder]["psi"].get("some", 0) - hs[0][holder]["psi"].get("some", 0)) / 1000) if len(hs) > 1 else None
    # bytes written or read by page-cache churn (mmaphot and anon count pages
    # touched, which is not I/O, so they are left out)
    churn_bytes = 0
    for p in glob.glob(f"{rdir}/churn*.jsonl*"):
        rs = jl(p)
        if rs and rs[0].get("mode") in ("write", "read"):
            churn_bytes += sum(r["total_bytes"] for r in rs if r.get("kind") == "end")
    out["churn_gb"] = round(churn_bytes / 1e9, 2)
    vp = find(rdir, "vmpressure.txt")
    # a trace counts only if it attached and printed at least one report
    out["vmp_ok"] = bool(vp) and "Attach" in open(vp).read(200) and "\nT " in open(vp).read()
    if vp:
        secs = parse_vmpressure(vp, meta["t0_epoch"])
        names = {os.path.basename(meta["flow_cg"]), os.path.basename(meta["churn_cg"])}
        for nm in names:
            if nm == "cgroup":
                continue
            win = sum(d.get("win", {}).get(nm, 0) for t, d in secs)
            pw = sum(d.get("pressure_win", {}).get(nm, 0) for t, d in secs)
            out[f"vmp_{nm}_windows"] = win
            out[f"vmp_{nm}_pressure_windows"] = pw
        fl = os.path.basename(meta["flow_cg"])
        # one-second report buckets with at least one pressure window in the
        # flow's own cgroup (not the time the flag was set)
        out["vmp_flow_pressure_buckets"] = sum(1 for t, d in secs if d.get("pressure_win", {}).get(fl, 0))
    # a socket error on the lab end during the measured 60 s makes the run invalid
    errs = [r for r in jl(find(rdir, "flow.jsonl"))
            if r.get("kind") == "error" and r["epoch"] - meta["t0_epoch"] < meta["seconds"]]
    out["flow_errors"] = len(errs)
    out["flow_cg"] = meta.get("flow_cg")
    out["churn_cg"] = meta.get("churn_cg")
    out["exit"] = meta["exit"]
    return out


def meta_traced(d):
    return json.load(open(f"{d}/meta.json")).get("traced", False)


def med(vals):
    vals = [v for v in vals if v is not None]
    return round(statistics.median(vals), 2) if vals else None


def rng(vals):
    vals = [v for v in vals if v is not None]
    return f"{min(vals)} to {max(vals)}" if vals else "-"


def summarize(batch):
    runs = sorted(d for d in glob.glob(f"{batch}/*/") if os.path.isdir(d))
    rows = []
    for d in runs:
        if not os.path.exists(f"{d}/meta.json"):
            raise SystemExit(f"refusing {batch}: {d} has no meta.json (incomplete run)")
        r = run_summary(d.rstrip("/"))
        ex = r["exit"]
        bad = [k for k, v in ex.items() if (v not in (0, None) and not isinstance(v, list)) or (isinstance(v, list) and any(x != 0 for x in v))]
        if bad:
            raise SystemExit(f"refusing {batch}: {r['run']} exited non-zero: {ex}")
        if r["flow_errors"]:
            raise SystemExit(f"refusing {batch}: {r['run']} had {r['flow_errors']} socket errors in the measured phase")
        if meta_traced(d) and not r.get("vmp_ok"):
            raise SystemExit(f"refusing {batch}: {r['run']} has an empty vmpressure trace")
        rows.append(r)
    codes = {r["code"] for r in rows}
    if len(codes) != 1:
        raise SystemExit(f"refusing {batch}: mixed code stamps {codes}")
    configs = {}
    for r in rows:
        configs.setdefault(r["config"], []).append(r)
    agg = []
    for cfg, rs in configs.items():
        agg.append({
            "config": cfg, "n": len(rs), "dir": rs[0]["dir"],
            "base_mbps": med(r["base_mbps"] for r in rs),
            "churn_mbps": med(r["churn_mbps"] for r in rs),
            "churn_mbps_range": rng([r["churn_mbps"] for r in rs]),
            "base_conn_secs_med": med(r.get("base_conn_secs_med") for r in rs),
            "churn_conn_secs_med": med(r.get("churn_conn_secs_med") for r in rs),
            "churn_conn_secs_max": max((r.get("churn_conn_secs_max") or 0) for r in rs),
            "churn_conns": med(r.get("churn_conns") for r in rs),
            "vmp_flow_pressure_windows": med(r.get(f"vmp_{os.path.basename(r['flow_cg'] or 'cgroup')}_pressure_windows") for r in rs),
            "vmp_churn_pressure_windows": med(r.get(f"vmp_{os.path.basename(r['churn_cg'] or 'cgroup')}_pressure_windows") for r in rs),
            "after_mbps": med(r["after_mbps"] for r in rs),
            "churn_clamped_pct": med(r.get("churn_clamped_pct") for r in rs),
            "churn_clamped_range": rng([r.get("churn_clamped_pct") for r in rs]),
            "churn_conns_complete": med(r.get("churn_conns") for r in rs),
            "reclaim_eff_pct": med(r["reclaim_eff_pct"] for r in rs),
            "sock_throttled": med(r["sock_throttled"] for r in rs),
            "sock_throttled_range": rng([r["sock_throttled"] for r in rs]),
            "TCPMemoryPressures": max(r["TCPMemoryPressures"] for r in rs),
            "churn_sndbuf_med": med(r.get("churn_sndbuf_med") for r in rs),
            "base_sndbuf_med": med(r.get("base_sndbuf_med") for r in rs),
            "churn_gb": med(r["churn_gb"] for r in rs),
            "churn_cpu_busy_pct": med(r.get("churn_cpu_busy_pct") for r in rs),
            "host_reclaim_eff_pct": med(r["host_reclaim_eff_pct"] for r in rs),
            "bg_reclaim_eff_pct": med(r.get("bg_reclaim_eff_pct") for r in rs),
            "oom_kill": max((r["oom_kill"] or 0) for r in rs),
        })
    out = {"batch": batch, "code": codes.pop(), "kernel": rows[0]["kernel"], "runs": rows, "configs": agg}
    with open(f"{batch}/summary.json", "w") as f:
        json.dump(out, f, indent=1)
    cols = ["config", "n", "base_mbps", "churn_mbps", "churn_mbps_range", "after_mbps",
            "base_conn_secs_med", "churn_conn_secs_med", "churn_conn_secs_max",
            "churn_clamped_pct", "reclaim_eff_pct", "vmp_flow_pressure_windows",
            "vmp_churn_pressure_windows", "sock_throttled", "TCPMemoryPressures",
            "base_sndbuf_med", "churn_sndbuf_med", "churn_gb", "churn_cpu_busy_pct", "oom_kill"]
    with open(f"{batch}/summary.md", "w") as f:
        f.write(f"# {batch}\n\nkernel {out['kernel']}, code {out['code']}, medians over reps (range where shown)\n\n")
        f.write("| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n")
        for r in agg:
            f.write("| " + " | ".join(str(r.get(c)) for c in cols) + " |\n")
        f.write("\n## Runs\n\n")
        rc = ["run", "base_mbps", "churn_mbps", "after_mbps", "churn_clamped_pct",
              "reclaim_eff_pct", "sock_throttled", "high_events", "max_events",
              "host_reclaim_eff_pct", "churn_gb", "min_rtt_us"]
        f.write("| " + " | ".join(rc) + " |\n|" + "---|" * len(rc) + "\n")
        for r in rows:
            f.write("| " + " | ".join(str(r.get(c)) for c in rc) + " |\n")
    print(open(f"{batch}/summary.md").read().split("## Runs")[0])


if __name__ == "__main__":
    for b in sys.argv[1:]:
        summarize(b.rstrip("/"))
