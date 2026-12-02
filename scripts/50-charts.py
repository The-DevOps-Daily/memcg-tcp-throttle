#!/usr/bin/env python3
"""Chart data for the post, from the summaries and the raw runs.

  scripts/50-charts.py results/linux-6.8/runs results/linux-7.0/runs > results/charts.json

- bars: churn-phase throughput per config, median of the repetitions, per kernel
- timeline: bytes per second over one run (rep 1) of fetch-thrash and
  fetch-nochurn on each kernel, with rcv_ssthresh <= 4 x advmss marked
"""
import gzip
import json
import os
import sys


def jl(path):
    for p in (path, path + ".gz"):
        if os.path.exists(p):
            op = gzip.open if p.endswith(".gz") else open
            with op(p, "rt") as f:
                return [json.loads(x) for x in f if x.strip()]
    raise FileNotFoundError(path)


def timeline(rdir):
    """MB/s per whole second, from the running byte count interpolated onto
    second boundaries (samples are ~100 ms apart; partial seconds are left out)."""
    meta = json.load(open(f"{rdir}/meta.json"))
    rows = [r for r in jl(f"{rdir}/flow.jsonl") if r.get("kind") == "s"]
    pts = [(r["epoch"] - meta["t0_epoch"], r["app_bytes"]) for r in rows]

    def at(t):
        for (t1, b1), (t2, b2) in zip(pts, pts[1:]):
            if t1 <= t <= t2:
                return b1 + (b2 - b1) * (t - t1) / (t2 - t1) if t2 > t1 else b1
        return None

    out = []
    for sec in range(int(pts[0][0]) + 1, int(pts[-1][0])):
        a, b = at(sec), at(sec + 1)
        if a is None or b is None:
            continue
        out.append({"t": sec, "mbps": round((b - a) / 1e6, 2)})
    clamp = {}
    for r in rows:
        clamp.setdefault(int(r["epoch"] - meta["t0_epoch"]), []).append(r["rcv_ssthresh"] <= 4 * r["advmss"])
    for o in out:
        c = clamp.get(o["t"], [])
        o["clamped"] = round(sum(c) / len(c), 2) if c else None
    return out


def main():
    charts = {"bars": {}, "timeline": {}}
    for batch in sys.argv[1:]:
        s = json.load(open(f"{batch}/summary.json"))
        k = s["kernel"]
        charts["bars"][k] = {c["config"]: {"base": c["base_mbps"], "churn": c["churn_mbps"],
                                           "range": c["churn_mbps_range"]} for c in s["configs"]}
        for cfg in ("fetch-thrash", "fetch-nochurn", "fetch-write-nolimit"):
            rdir = f"{batch}/{cfg}-r1"
            if os.path.isdir(rdir):
                charts["timeline"][f"{k} {cfg}"] = timeline(rdir)
    json.dump(charts, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
