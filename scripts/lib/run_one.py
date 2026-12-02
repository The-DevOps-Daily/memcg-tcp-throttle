#!/usr/bin/env python3
"""Run one configuration once on the lab host (as root) and record everything.

  run_one.py --config write-same-high --rep 1 --out results/runs --peer peer --lab-ip 10.114.0.2

Timeline: the flow starts at t=0 and lasts --seconds (60). Page-cache churn runs
from t=--churn-start (15) for --churn-seconds (30). A sampler in its own cgroup
reads the cgroup files, /proc/meminfo, /proc/vmstat and TcpExt every 100 ms, and
`ss -tmi` for the flow every second.
"""
import argparse
import fcntl
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CG = "/sys/fs/cgroup"
BASE = f"{CG}/cgtcp"
PORT = 5201
CHURN_DIR = "/var/tmp/cgtcp/churn"
FILL_DIR = "/var/tmp/cgtcp/fill"
DISK = os.environ.get("CGTCP_DISK", "253:0")  # MAJ:MIN of the disk under /var/tmp
MIB = 1 << 20

# where: which cgroup the lab end of the flow runs in.
#   same  = run/app, together with the churn
#   sink  = run/sink, a sibling of run/churn
#   root  = the root cgroup
# limit: (file, bytes) written to the cgroup that holds the churn.
# The main matrix (pattern fetch: the lab end opens one connection per 4 MiB
# object, like a proxy fetching cache misses from an origin; serve: the lab end
# sends 4 MiB to each new connection; long: one connection for the whole run).
# thrash = 400 MiB of anonymous memory + 256 MiB of hot mmapped file pages in a
# 512 MiB cgroup, the workload that made reclaim fail in the exploration runs.
T = "anon400+mmaphot"
H512 = ("memory.high", 512 * MIB)
MAIN = {
    "fetch-nochurn":       dict(dir="recv", pattern="fetch", where="same", churn=None, limit=H512),
    "fetch-write":         dict(dir="recv", pattern="fetch", where="same", churn="write", limit=H512),
    "fetch-read":          dict(dir="recv", pattern="fetch", where="same", churn="read", limit=H512),
    "fetch-thrash":        dict(dir="recv", pattern="fetch", where="same", churn=T, limit=H512, hot_files=1),
    "fetch-thrash-sibling": dict(dir="recv", pattern="fetch", where="sink", churn=T, limit=H512, hot_files=1),
    "fetch-thrash-root":   dict(dir="recv", pattern="fetch", where="root", churn=T, limit=H512, hot_files=1),
    "fetch-thrash-max":    dict(dir="recv", pattern="fetch", where="same", churn=T, limit=("memory.max", 512 * MIB), hot_files=1),
    "fetch-thrash-high2g": dict(dir="recv", pattern="fetch", where="same", churn=T, limit=("memory.high", 2048 * MIB), hot_files=1),
    "fetch-thrash-reserve": dict(dir="recv", pattern="fetch", where="same", churn=T, limit=H512, hot_files=1, reserve=4 * MIB),
    "fetch-thrash-rmem":   dict(dir="recv", pattern="fetch", where="same", churn=T, limit=H512, hot_files=1, rmem="1048576 4194304 16777216"),
    "fetch-write-nolimit": dict(dir="recv", pattern="fetch", where="same", churn="write", limit=None, prefill=True),
    "fetch-write-nolimit-root": dict(dir="recv", pattern="fetch", where="root", churn="write", limit=None, prefill=True),
    "serve-thrash":        dict(dir="send", pattern="serve", where="same", churn=T, limit=H512, hot_files=1),
    "serve-thrash-root":   dict(dir="send", pattern="serve", where="root", churn=T, limit=H512, hot_files=1),
    "long-thrash":         dict(dir="recv", pattern="long", where="same", churn=T, limit=H512, hot_files=1),
}

# Exploration before the main matrix (CLAIM.md part 2): long flows only.
EXPLORE = {
    "nochurn-same-high":       dict(dir="recv", where="same", churn=None,    limit=("memory.high", 512 * MIB)),
    "write-same-high":         dict(dir="recv", where="same", churn="write", limit=("memory.high", 512 * MIB)),
    "write-same-max":          dict(dir="recv", where="same", churn="write", limit=("memory.max", 512 * MIB)),
    "read-same-high":          dict(dir="recv", where="same", churn="read",  limit=("memory.high", 512 * MIB)),
    "write-sibling-high":      dict(dir="recv", where="sink", churn="write", limit=("memory.high", 512 * MIB)),
    "write-root-high":         dict(dir="recv", where="root", churn="write", limit=("memory.high", 512 * MIB)),
    "write-same-high2g":       dict(dir="recv", where="same", churn="write", limit=("memory.high", 2048 * MIB)),
    "write-same-high-reserve": dict(dir="recv", where="same", churn="write", limit=("memory.high", 512 * MIB), reserve=8 * MIB),
    "write-same-high-rmem":    dict(dir="recv", where="same", churn="write", limit=("memory.high", 512 * MIB), rmem="1048576 4194304 16777216"),
    "write-same-nolimit":      dict(dir="recv", where="same", churn="write", limit=None, prefill=True),
    "write-sibling-nolimit":   dict(dir="recv", where="sink", churn="write", limit=None, prefill=True),
    "write-root-nolimit":      dict(dir="recv", where="root", churn="write", limit=None, prefill=True),
    "write-same-high-send":    dict(dir="send", where="same", churn="write", limit=("memory.high", 512 * MIB)),
    "write-root-high-send":    dict(dir="send", where="root", churn="write", limit=("memory.high", 512 * MIB)),
    # exploration after the first smoke run (see CLAIM.md, part 2)
    "x-write-io50-same-high":  dict(dir="recv", where="same", churn="write", limit=("memory.high", 512 * MIB), io_wbps=50 * MIB),
    "x-write-hot-same-high":   dict(dir="recv", where="same", churn="write+hot", limit=("memory.high", 512 * MIB), hot_files=1),
    "x-write-same-high-nomglru": dict(dir="recv", where="same", churn="write", limit=("memory.high", 512 * MIB), lru_gen="n"),
    "x-anon400-mmaphot-same-high": dict(dir="recv", where="same", churn="anon400+mmaphot", limit=("memory.high", 512 * MIB), hot_files=1),
    "x-mmaphot-write-same-high": dict(dir="recv", where="same", churn="mmaphot+write", limit=("memory.high", 512 * MIB), hot_files=1),
    "x-anon400-write-same-high": dict(dir="recv", where="same", churn="anon400+write", limit=("memory.high", 512 * MIB)),
    # no limits anywhere: the writer is in a sibling cgroup and fills the host's
    # memory; the flow's cgroup only holds the flow and 256 MiB of hot mapped pages
    "x-mmaphot-same-nolimit-bgwrite": dict(dir="recv", where="same", churn="mmaphot+write@bg", limit=None, prefill=True, hot_files=1),
    "x-read-same-nolimit":     dict(dir="recv", where="same", churn="read", limit=None, prefill=True),
    "x-write-same-max-anon400": dict(dir="recv", where="same", churn="anon400+write", limit=("memory.max", 512 * MIB)),
    "x-write-io50-same-high-nomglru": dict(dir="recv", where="same", churn="write", limit=("memory.high", 512 * MIB), io_wbps=50 * MIB, lru_gen="n"),
}
CONFIGS = {**MAIN, **EXPLORE}

STAT_KEYS = ("anon", "file", "file_dirty", "file_writeback", "sock", "pgscan", "pgsteal",
             "pgscan_kswapd", "pgscan_direct", "pgsteal_kswapd", "pgsteal_direct",
             "workingset_refault_file", "active_file", "inactive_file")
VMSTAT_KEYS = ("pgscan_kswapd", "pgscan_direct", "pgsteal_kswapd", "pgsteal_direct",
               "allocstall_normal", "allocstall_movable", "nr_dirty", "nr_writeback")
MEMINFO_KEYS = ("MemFree", "MemAvailable", "Cached", "Dirty", "Writeback")
TCPEXT_KEYS = ("TCPMemoryPressures", "TCPMemoryPressuresChrono", "PruneCalled",
               "RcvPruned", "TCPRcvQDrop", "TCPOFODrop", "TCPRcvCollapsed")


def code_hash():
    h = hashlib.sha256()
    for p in sorted(glob.glob(os.path.join(HERE, "*.py"))):
        with open(p, "rb") as f:
            h.update(os.path.basename(p).encode() + b"\0" + f.read())
    return h.hexdigest()[:16]


def wr(path, val):
    with open(path, "w") as f:
        f.write(str(val))


def rd(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""


def kv(text, keys=None):
    out = {}
    for line in text.splitlines():
        p = line.split()
        if len(p) >= 2 and (keys is None or p[0].rstrip(":") in keys):
            try:
                out[p[0].rstrip(":")] = int(p[1])
            except ValueError:
                pass
    return out


def psi(text):
    out = {}
    for line in text.splitlines():
        p = line.split()
        if p and p[0] in ("some", "full"):
            out[p[0]] = int(p[-1].split("=")[1])
    return out


def tcpext():
    lines = rd("/proc/net/netstat").splitlines()
    for i in range(0, len(lines) - 1, 2):
        if lines[i].startswith("TcpExt:"):
            names = lines[i].split()[1:]
            vals = lines[i + 1].split()[1:]
            return {n: int(v) for n, v in zip(names, vals) if n in TCPEXT_KEYS}
    return {}


def cg_sample(path):
    return {
        "current": int(rd(f"{path}/memory.current") or 0),
        "events": kv(rd(f"{path}/memory.events")),
        "stat": kv(rd(f"{path}/memory.stat"), STAT_KEYS),
        "psi": psi(rd(f"{path}/memory.pressure")),
    }


def kill_tree(cg):
    if os.path.isdir(cg):
        try:
            wr(f"{cg}/cgroup.kill", 1)
        except OSError:
            pass


def rm_cg(cg):
    for _ in range(50):
        try:
            for sub in sorted(glob.glob(f"{cg}/*/"), reverse=True):
                os.rmdir(sub)
            os.rmdir(cg)
            return
        except FileNotFoundError:
            return
        except OSError:
            time.sleep(0.1)
    raise SystemExit(f"could not remove {cg}")


def in_cgroup(cg):
    def f():
        wr(f"{cg}/cgroup.procs", 0)
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, choices=sorted(CONFIGS))
    ap.add_argument("--rep", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--peer", required=True, help="ssh name of the peer host")
    ap.add_argument("--lab-ip", required=True, help="lab address the peer connects to")
    ap.add_argument("--peer-ip", help="peer address the lab connects to (fetch pattern)")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--churn-start", type=float, default=15)
    ap.add_argument("--churn-seconds", type=float, default=30)
    ap.add_argument("--fill-files", type=int, default=13)
    a = ap.parse_args()
    c = CONFIGS[a.config]

    # one driver per host: two drivers would kill each other's cgroups
    lock = open("/run/cgtcp.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("another run_one.py is running on this host")

    run = f"{a.config}-r{a.rep}"
    rdir = os.path.join(a.out, run)
    if os.path.exists(rdir):
        raise SystemExit(f"{rdir} exists; refusing to overwrite a recorded run")
    os.makedirs(rdir)

    # cgroup layout
    if "io" not in rd(f"{CG}/cgroup.subtree_control").split():
        wr(f"{CG}/cgroup.subtree_control", "+io")  # for io.max; enabled for every run
    if not os.path.isdir(BASE):
        os.mkdir(BASE)
    wr(f"{BASE}/cgroup.subtree_control", "+memory +io")
    drv = f"{BASE}/driver"
    if not os.path.isdir(drv):
        os.mkdir(drv)
    wr(f"{drv}/cgroup.procs", os.getpid())
    rcg = f"{BASE}/run"
    kill_tree(rcg)
    time.sleep(0.3)
    rm_cg(rcg)
    os.mkdir(rcg)
    wr(f"{rcg}/cgroup.subtree_control", "+memory +io")
    if c["where"] == "same":
        app = f"{rcg}/app"
        os.mkdir(app)
        flow_cg, churn_cg = app, app
    else:
        churn_cg = f"{rcg}/churn"
        os.mkdir(churn_cg)
        if c["where"] == "sink":
            flow_cg = f"{rcg}/sink"
            os.mkdir(flow_cg)
        else:
            flow_cg = CG
    bg_cg = None
    if c["churn"] and "@bg" in c["churn"]:
        # an unlimited sibling cgroup for work that is not the cgroup under test
        bg_cg = f"{rcg}/bg"
        os.mkdir(bg_cg)
    fill_cg = f"{BASE}/fill"
    if not os.path.isdir(fill_cg):
        os.mkdir(fill_cg)

    old_rmem = rd("/proc/sys/net/ipv4/tcp_rmem").strip()
    old_lru = rd("/sys/kernel/mm/lru_gen/enabled").strip()
    procs = []
    try:
        subprocess.run(["sync"], check=True)
        wr("/proc/sys/vm/drop_caches", 3)
        time.sleep(1)
        if c.get("rmem"):
            wr("/proc/sys/net/ipv4/tcp_rmem", c["rmem"])
        if c.get("prefill"):
            # fill the host's page cache with clean, cold file pages charged to
            # cgtcp/fill so the churn meets global reclaim straight away
            files = sorted(glob.glob(f"{FILL_DIR}/f*"))[: a.fill_files]
            subprocess.run(["cat"] + files, stdout=subprocess.DEVNULL, check=True,
                           preexec_fn=in_cgroup(fill_cg))
        if "lru_gen" in c:
            wr("/sys/kernel/mm/lru_gen/enabled", c["lru_gen"])
        if c["limit"]:
            wr(f"{churn_cg}/{c['limit'][0]}", c["limit"][1])
        if c.get("io_wbps"):
            wr(f"{churn_cg}/io.max", f"{DISK} wbps={c['io_wbps']}")

        tracer = None
        if os.environ.get("CGTCP_TRACE", "1") == "1":
            # replays vmpressure()'s window decision; same overhead in every run
            tracer = subprocess.Popen(["bpftrace", os.path.join(HERE, "..", "..", "detect", "vmpressure.bt")],
                                      stdout=open(f"{rdir}/vmpressure.txt", "w"),
                                      stderr=subprocess.STDOUT, preexec_fn=in_cgroup(drv))
            for _ in range(200):
                if "Attached" in rd(f"{rdir}/vmpressure.txt"):
                    break
                time.sleep(0.1)
            time.sleep(1)
        ready = f"{rdir}/ready"
        pattern = c.get("pattern", "long")
        peer_out = f"/root/cgtcp/out/{run}.jsonl"
        peer_cmd = f"mkdir -p /root/cgtcp/out && python3 /root/cgtcp/flow.py "
        if pattern == "fetch":
            # the peer is the origin; the lab end opens one connection per object
            peer_cmd += (f"serve --port {PORT} --object-mib {c.get('object_mib', 4)} "
                         f"--seconds {a.seconds + 5} --out {peer_out}")
            peer = subprocess.Popen(["ssh", "-o", "BatchMode=yes", a.peer, peer_cmd])
            procs.append(peer)
            time.sleep(2)
            flow_args = [sys.executable, f"{HERE}/flow.py", "fetch", "--host", a.peer_ip,
                         "--port", str(PORT), "--seconds", str(a.seconds),
                         "--out", f"{rdir}/flow.jsonl"]
        else:
            mode = "serve" if pattern == "serve" else "listen"
            flow_args = [sys.executable, f"{HERE}/flow.py", mode, "--port", str(PORT),
                         "--seconds", str(a.seconds), "--out", f"{rdir}/flow.jsonl", "--ready", ready]
            if pattern == "serve":
                flow_args += ["--object-mib", str(c.get("object_mib", 4))]
            else:
                flow_args += ["--role", c["dir"]]
        if c.get("reserve"):
            flow_args += ["--reserve", str(c["reserve"])]
        flow = subprocess.Popen(flow_args, preexec_fn=in_cgroup(flow_cg))
        procs.append(flow)
        if pattern != "fetch":
            for _ in range(100):
                if os.path.exists(ready):
                    break
                time.sleep(0.05)
            else:
                raise SystemExit("flow did not start listening")
            if pattern == "serve":
                peer_cmd += (f"fetch --host {a.lab_ip} --port {PORT} --seconds {a.seconds + 0.5} "
                             f"--out {peer_out}")
            else:
                peer_role = "send" if c["dir"] == "recv" else "recv"
                peer_cmd += (f"connect --host {a.lab_ip} --port {PORT} --role {peer_role} "
                             f"--seconds {a.seconds + 0.5} --out {peer_out}")
            peer = subprocess.Popen(["ssh", "-o", "BatchMode=yes", a.peer, peer_cmd])
            procs.append(peer)
        t0 = time.time()

        cgs = {"flow": flow_cg if flow_cg != CG else None, "churn": churn_cg, "bg": bg_cg}
        churn = None
        churn_started = None
        samples = open(f"{rdir}/samples.jsonl", "w")
        ss_log = open(f"{rdir}/ss.txt", "w")
        nxt = t0
        tick = 0
        while True:
            now = time.time()
            t = now - t0
            if c["churn"] and churn is None and t >= a.churn_start:
                churn = []
                for i, mode in enumerate(c["churn"].split("+")):
                    target = churn_cg
                    if mode.endswith("@bg"):
                        mode, target = mode[:-3], bg_cg
                    args = [sys.executable, f"{HERE}/churn.py", mode, "--dir", CHURN_DIR,
                            "--seconds", str(a.churn_seconds), "--out", f"{rdir}/churn{i}.jsonl"]
                    if mode in ("hot", "mmaphot"):
                        args = [sys.executable, f"{HERE}/churn.py",
                                "read" if mode == "hot" else "mmaphot", "--dir", FILL_DIR,
                                "--files", str(c.get("hot_files", 1)), "--seconds",
                                str(a.churn_seconds), "--out", f"{rdir}/churn{i}.jsonl"]
                    elif mode.startswith("anon"):
                        args = [sys.executable, f"{HERE}/churn.py", "anon", "--dir", "/",
                                "--size-mib", mode[4:], "--seconds", str(a.churn_seconds),
                                "--out", f"{rdir}/churn{i}.jsonl"]
                    churn.append(subprocess.Popen(args, preexec_fn=in_cgroup(target)))
                procs.extend(churn)
                churn_started = time.time() - t0
            s = {"t": round(t, 3), "epoch": round(now, 3),
                 "meminfo": kv(rd("/proc/meminfo"), MEMINFO_KEYS),
                 "vmstat": kv(rd("/proc/vmstat"), VMSTAT_KEYS),
                 "tcpext": tcpext(),
                 "psi_host": psi(rd("/proc/pressure/memory")),
                 "cpu": [int(x) for x in rd("/proc/stat").splitlines()[0].split()[1:8]]}
            for k, path in cgs.items():
                if path and not (k == "churn" and path == cgs["flow"]):
                    s[k] = cg_sample(path)
            samples.write(json.dumps(s) + "\n")
            if tick % 10 == 0:
                r = subprocess.run(["ss", "-tnmi", "--cgroup", "state", "established",
                                    f"( sport = :{PORT} or dport = :{PORT} )"],
                                   capture_output=True, text=True)
                ss_log.write(f"### t={t:.1f}\n{r.stdout}")
            tick += 1
            if flow.poll() is not None and (churn is None or all(p.poll() is not None for p in churn)):
                if t > a.seconds:
                    break
            if t > a.seconds + 20:
                break
            nxt += 0.1
            time.sleep(max(0.0, nxt - time.time()))
        samples.close()
        ss_log.close()
        flow.wait(timeout=30)
        peer.wait(timeout=30)
        if tracer:
            time.sleep(1.2)
            tracer.send_signal(2)
            tracer.wait(timeout=30)
        for p in churn or []:
            p.wait(timeout=30)
        subprocess.run(["scp", "-q", "-o", "BatchMode=yes", f"{a.peer}:{peer_out}",
                        f"{rdir}/peer.jsonl"], check=True)

        final = {k: {"events": kv(rd(f"{p}/memory.events")),
                     "events_local": kv(rd(f"{p}/memory.events.local")),
                     "stat": kv(rd(f"{p}/memory.stat"))}
                 for k, p in cgs.items() if p}
        with open(f"{rdir}/final.json", "w") as f:
            json.dump(final, f, indent=1)
        meta = {"run": run, "config": a.config, "rep": a.rep, "spec": c,
                "code": code_hash(), "kernel": os.uname().release,
                "t0_epoch": t0, "churn_started_t": churn_started,
                "churn_start": a.churn_start, "churn_seconds": a.churn_seconds,
                "seconds": a.seconds, "flow_cg": flow_cg, "churn_cg": churn_cg,
                "tcp_rmem": rd("/proc/sys/net/ipv4/tcp_rmem").strip(),
                "lru_gen": rd("/sys/kernel/mm/lru_gen/enabled").strip(),
                "traced": tracer is not None,
                "exit": {"flow": flow.returncode, "peer": peer.returncode,
                         "churn": [p.returncode for p in churn] if churn else None}}
        with open(f"{rdir}/meta.json", "w") as f:
            json.dump(meta, f, indent=1)
        if os.path.exists(ready):
            os.remove(ready)
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
        wr("/proc/sys/net/ipv4/tcp_rmem", old_rmem)
        if old_lru and rd("/sys/kernel/mm/lru_gen/enabled").strip() != old_lru:
            wr("/sys/kernel/mm/lru_gen/enabled", "y" if old_lru != "0x0000" else "n")
        kill_tree(rcg)
        if flow_cg == CG:
            try:
                flow.kill()
            except Exception:
                pass
        kill_tree(fill_cg)
        time.sleep(0.3)
        rm_cg(rcg)
        if os.path.isdir(fill_cg):
            try:
                os.rmdir(fill_cg)
            except OSError:
                pass


if __name__ == "__main__":
    main()
