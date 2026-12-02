#!/usr/bin/env python3
"""Page-cache churn: rewrite (or re-read) a set of files in a loop.

  churn.py write --dir /var/tmp/cgtcp-churn --files 24 --size-mib 256 --seconds 30 --out churn.jsonl
  churn.py read  --dir /var/tmp/cgtcp-churn --files 24 --size-mib 256 --seconds 30 --out churn.jsonl

  churn.py mmaphot --dir /var/tmp/cgtcp/fill --files 1 --seconds 30 --out churn.jsonl
  churn.py anon --size-mib 400 --seconds 30 --out churn.jsonl

write: open with O_TRUNC and write 1 MiB chunks, no fsync, so the page cache
fills with dirty pages that writeback has to clean before reclaim can drop them.
read: read files that already exist; clean page cache only.
mmaphot: mmap --files files read-only and touch one byte per page, over and
over, so the pages stay mapped and referenced (like a program's code or an
mmapped index).
anon: allocate --size-mib of private anonymous memory, touch it, and keep
touching it once a second (with no swap, reclaim cannot take it).
One JSON line per second with the bytes moved (or pages touched x 4096) in that second.
"""
import mmap
import argparse
import json
import os
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["write", "read", "mmaphot", "anon"])
    ap.add_argument("--dir", required=True)
    ap.add_argument("--files", type=int, default=24)
    ap.add_argument("--size-mib", type=int, default=256)
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    chunk = b"\x5a" * (1 << 20)
    t0 = time.time()
    end = t0 + a.seconds
    last = t0
    moved = 0
    total = 0
    i = 0
    with open(a.out, "w") as log:
        log.write(json.dumps({"kind": "start", "epoch": t0, "pid": os.getpid(), "mode": a.mode}) + "\n")
        if a.mode in ("mmaphot", "anon"):
            if a.mode == "anon":
                maps = [mmap.mmap(-1, a.size_mib << 20)]
            else:
                maps = []
                for k in range(a.files):
                    with open(os.path.join(a.dir, f"f{k:03d}"), "rb") as f:
                        maps.append(mmap.mmap(f.fileno(), 0, prot=mmap.PROT_READ))
            pages = 0
            while time.time() < end:
                for m in maps:
                    for off in range(0, len(m), 4096):
                        if a.mode == "anon":
                            m[off] = 1
                        else:
                            m[off]
                        pages += 1
                now = time.time()
                if now - last >= 1.0:
                    log.write(json.dumps({"kind": "s", "epoch": round(now, 3), "bytes": pages * 4096}) + "\n")
                    total += pages * 4096
                    pages = 0
                    last = now
                if a.mode == "anon":
                    time.sleep(max(0.0, min(1.0, end - time.time())))
            total += pages * 4096
            log.write(json.dumps({"kind": "end", "epoch": time.time(), "total_bytes": total, "files_touched": len(maps)}) + "\n")
            return
        while time.time() < end:
            path = os.path.join(a.dir, f"f{i % a.files:03d}")
            i += 1
            if a.mode == "write":
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
            else:
                fd = os.open(path, os.O_RDONLY)
            try:
                for _ in range(a.size_mib):
                    if a.mode == "write":
                        n = os.write(fd, chunk)
                    else:
                        n = len(os.read(fd, 1 << 20))
                        if n == 0:
                            break
                    moved += n
                    now = time.time()
                    if now - last >= 1.0:
                        log.write(json.dumps({"kind": "s", "epoch": round(now, 3), "bytes": moved}) + "\n")
                        total += moved
                        moved = 0
                        last = now
                    if now >= end:
                        break
            finally:
                os.close(fd)
        total += moved
        log.write(json.dumps({"kind": "end", "epoch": time.time(), "total_bytes": total, "files_touched": i}) + "\n")


if __name__ == "__main__":
    main()
