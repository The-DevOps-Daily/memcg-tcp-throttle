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
    meta = json.load(open(f"{rdir}/meta.json"))
    rows = [r for r in jl(f"{rdir}/flow.jsonl") if r.get("kind") == "s"]
    per = {}
    for r in rows:
        sec = int(r["epoch"] - meta["t0_epoch"])
        per.setdefault(sec, []).append(r)
    out = []
    prev = None
    for sec in sorted(per):
        last = per[sec][-1]
        if prev is not None:
            out.append({"t": sec, "mbps": round((last["app_bytes"] - prev) / 1e6, 2),
                        "clamped": sum(1 for r in per[sec] if r["rcv_ssthresh"] <= 4 * r["advmss"]) / len(per[sec])})
        prev = last["app_bytes"]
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
