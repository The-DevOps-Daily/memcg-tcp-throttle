#!/usr/bin/env python3
"""Run one Kubernetes pod variant on a k3s lab host (as root) and record it in the
same layout as scripts/lib/run_one.py, so scripts/30-summarize.py reads it.

  k8s/run_k8s.py --pod same --rep 1 --out results/linux-7.0/k8s --peer peer --peer-ip 10.135.0.15

The peer serves 4 MiB objects; the pod's flow fetches them for 60 s; the thrash
workload starts 15 s after the container. The host samples the containers'
cgroup files every 100 ms (found through /proc/<pid>/cgroup) and runs
detect/vmpressure.bt for the whole run.
"""
import argparse
import fcntl
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts", "lib"))
import run_one as R  # noqa: E402


def pids(pattern):
    r = subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True)
    return [int(p) for p in r.stdout.split()]


def cg_of(pid):
    try:
        for line in open(f"/proc/{pid}/cgroup"):
            if line.startswith("0::"):
                return R.CG + line[3:].strip()
    except OSError:
        return None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pod", choices=["same", "split"], required=True)
    ap.add_argument("--rep", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--peer", required=True)
    ap.add_argument("--peer-ip", required=True)
    a = ap.parse_args()

    lock = open("/run/cgtcp.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    run = f"k8s-{a.pod}-r{a.rep}"
    rdir = os.path.abspath(os.path.join(a.out, run))
    if os.path.exists(rdir):
        raise SystemExit(f"{rdir} exists")
    os.makedirs(rdir)
    manifest = open(os.path.join(HERE, f"pod-{a.pod}.yaml")).read()
    manifest = manifest.replace("PEER_IP", a.peer_ip).replace("OUT_DIR", rdir)
    name = f"cgtcp-{a.pod}"

    subprocess.run(["sync"], check=True)
    R.wr("/proc/sys/vm/drop_caches", 3)
    time.sleep(1)
    tracer = subprocess.Popen(["bpftrace", os.path.join(HERE, "..", "detect", "vmpressure.bt")],
                              stdout=open(f"{rdir}/vmpressure.txt", "w"), stderr=subprocess.STDOUT)
    for _ in range(200):
        if "Attached" in R.rd(f"{rdir}/vmpressure.txt"):
            break
        time.sleep(0.1)
    peer_out = f"/root/cgtcp/out/{run}.jsonl"
    peer = subprocess.Popen(["ssh", "-o", "BatchMode=yes", a.peer,
                             f"mkdir -p /root/cgtcp/out && python3 /root/cgtcp/flow.py serve --port 5201 "
                             f"--object-mib 4 --seconds 100 --out {peer_out}"])
    time.sleep(2)
    subprocess.run(["kubectl", "apply", "-f", "-"], input=manifest, text=True, check=True,
                   stdout=subprocess.DEVNULL)
    samples = open(f"{rdir}/samples.raw.jsonl", "w")
    cgs = {}
    limits = {}
    start = time.time()
    phase = ""
    while time.time() - start < 180:
        for key, pat in (("flow", "flow.py fetch"), ("churn", "churn.py")):
            for p in pids(pat):
                c = cg_of(p)
                if c and "kubepods" in c and key not in cgs:
                    cgs[key] = c
                    limits[key] = {f: R.rd(f"{c}/{f}").strip() for f in ("memory.high", "memory.max")}
                    limits[key + "_parent"] = {f: R.rd(f"{os.path.dirname(c)}/{f}").strip()
                                               for f in ("memory.high", "memory.max")}
        s = {"epoch": round(time.time(), 3),
             "meminfo": R.kv(R.rd("/proc/meminfo"), R.MEMINFO_KEYS),
             "vmstat": R.kv(R.rd("/proc/vmstat"), R.VMSTAT_KEYS),
             "tcpext": R.tcpext(),
             "cpu": [int(x) for x in R.rd("/proc/stat").splitlines()[0].split()[1:8]]}
        for key, c in cgs.items():
            if key == "churn" and c == cgs.get("flow"):
                continue
            if os.path.isdir(c):
                s[key] = R.cg_sample(c)
        samples.write(json.dumps(s) + "\n")
        r = subprocess.run(["kubectl", "get", "pod", name, "-o", "jsonpath={.status.phase}"],
                           capture_output=True, text=True) if int(time.time() * 10) % 10 == 0 else None
        if r is not None:
            phase = r.stdout
            if phase in ("Succeeded", "Failed"):
                break
        time.sleep(0.1)
    samples.close()
    pod_json = subprocess.run(["kubectl", "get", "pod", name, "-o", "json"], capture_output=True, text=True).stdout
    open(f"{rdir}/pod.json", "w").write(pod_json)
    subprocess.run(["kubectl", "delete", "pod", name, "--wait=true"], check=True, stdout=subprocess.DEVNULL)
    peer.wait(timeout=120)
    time.sleep(1.2)
    tracer.send_signal(2)
    tracer.wait(timeout=30)

    flow_start = json.loads(open(f"{rdir}/flow.jsonl").readline())["epoch"]
    with open(f"{rdir}/samples.jsonl", "w") as f:
        for line in open(f"{rdir}/samples.raw.jsonl"):
            s = json.loads(line)
            s["t"] = round(s["epoch"] - flow_start, 3)
            f.write(json.dumps(s) + "\n")
    os.remove(f"{rdir}/samples.raw.jsonl")
    ver = subprocess.run(["kubectl", "version", "-o", "json"], capture_output=True, text=True).stdout
    term = {c["name"]: c.get("state", {}).get("terminated", {}).get("exitCode")
            for c in json.loads(pod_json)["status"]["containerStatuses"]}
    meta = {"run": run, "config": f"k8s-{a.pod}", "rep": a.rep,
            "spec": {"dir": "recv", "pattern": "fetch", "pod": a.pod},
            "code": R.code_hash(), "kernel": os.uname().release, "t0_epoch": flow_start,
            "flow_cg": cgs.get("flow"), "churn_cg": cgs.get("churn"),
            "kubernetes": json.loads(ver).get("serverVersion", {}).get("gitVersion") if ver else None,
            "traced": True, "pod_phase": phase, "limits": limits,
            "exit": {"containers": list(term.values()), "peer": peer.returncode}}
    json.dump(meta, open(f"{rdir}/meta.json", "w"), indent=1)


if __name__ == "__main__":
    main()
