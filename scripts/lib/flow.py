#!/usr/bin/env python3
"""One TCP flow that samples its own TCP_INFO every 100 ms.

listen side (on the lab host, inside the cgroup under test):
  flow.py listen --port 5201 --role recv --seconds 60 --out samples.jsonl
connect side (on the peer):
  flow.py connect --host 10.0.0.2 --port 5201 --role send --seconds 60 --out peer.jsonl

--role recv reads as fast as it can, --role send writes as fast as it can.
--reserve N sets SO_RESERVE_MEM to N bytes on the socket (Linux 5.16+, needs a
memory cgroup), before any data moves.

Many short connections instead of one long one (an origin and a proxy):
  flow.py serve --port 5201 --object-mib 4 --seconds 62 --out serve.jsonl
  flow.py fetch --host 10.0.0.3 --port 5201 --seconds 60 --out fetch.jsonl
serve accepts connections one after another and sends --object-mib to each,
then closes. fetch connects, reads to EOF, records the fetch, and connects
again until --seconds is up. TCP_INFO of the current connection is sampled
every 100 ms as with listen/connect. serve always sends and fetch always
receives.
"""
import argparse
import json
import os
import socket
import struct
import sys
import threading
import time

SO_RESERVE_MEM = 73  # include/uapi/asm-generic/socket.h, x86_64

# struct tcp_info offsets, include/uapi/linux/tcp.h. Checked against `ss -ti`
# by scripts/15-check-tcpinfo.sh.
U32 = {
    "rto": 8, "snd_mss": 16, "rcv_mss": 20, "unacked": 24, "lost": 32, "retrans": 36,
    "pmtu": 60, "rcv_ssthresh": 64, "rtt_us": 68, "snd_ssthresh": 76,
    "snd_cwnd": 80, "advmss": 84, "rcv_rtt_us": 92, "rcv_space": 96,
    "total_retrans": 100, "notsent_bytes": 144, "min_rtt_us": 148,
    "snd_wnd": 228, "rcv_wnd": 232,
}
U64 = {
    "bytes_acked": 120, "bytes_received": 128, "rwnd_limited_us": 176,
    "sndbuf_limited_us": 184, "bytes_sent": 200,
}


def tcp_info(sock):
    raw = sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 256)
    out = {"tcpi_len": len(raw)}
    for k, off in U32.items():
        if off + 4 <= len(raw):
            out[k] = struct.unpack_from("I", raw, off)[0]
    for k, off in U64.items():
        if off + 8 <= len(raw):
            out[k] = struct.unpack_from("Q", raw, off)[0]
    out["rcvbuf"] = sock.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)
    out["sndbuf"] = sock.getsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["listen", "connect", "serve", "fetch"])
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=5201)
    ap.add_argument("--role", choices=["recv", "send"])
    ap.add_argument("--object-mib", type=float, default=4)
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--out", required=True)
    ap.add_argument("--reserve", type=int, default=0)
    ap.add_argument("--interval", type=float, default=0.1)
    ap.add_argument("--ready", help="file to write once listening")
    a = ap.parse_args()
    if a.mode in ("serve", "fetch"):
        return many(a)
    if not a.role:
        ap.error("--role is required for listen/connect")

    if a.mode == "listen":
        ls = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        ls.bind((a.host, a.port))
        ls.listen(1)
        if a.ready:
            with open(a.ready, "w") as f:
                f.write(f"{os.getpid()}\n")
        sock, peer = ls.accept()
        ls.close()
    else:
        sock = socket.create_connection((a.host, a.port), timeout=30)
        sock.settimeout(None)
        peer = (a.host, a.port)

    reserve_result = None
    if a.reserve:
        try:
            sock.setsockopt(socket.SOL_SOCKET, SO_RESERVE_MEM, a.reserve)
            reserve_result = sock.getsockopt(socket.SOL_SOCKET, SO_RESERVE_MEM)
        except OSError as e:
            reserve_result = f"error: {e}"

    state = {"bytes": 0, "done": False}
    t0 = time.time()
    out = open(a.out, "w")
    out.write(json.dumps({"kind": "start", "epoch": t0, "pid": os.getpid(),
                          "mode": a.mode, "role": a.role, "peer": list(peer),
                          "reserve_requested": a.reserve,
                          "reserve_result": reserve_result}) + "\n")

    def sampler():
        nxt = t0
        while not state["done"]:
            nxt += a.interval
            time.sleep(max(0.0, nxt - time.time()))
            try:
                info = tcp_info(sock)
            except OSError:
                break
            info.update({"kind": "s", "epoch": round(time.time(), 4),
                         "t": round(time.time() - t0, 4), "app_bytes": state["bytes"]})
            out.write(json.dumps(info) + "\n")

    th = threading.Thread(target=sampler, daemon=True)
    th.start()

    buf = bytearray(1 << 20)
    view = memoryview(buf)
    end = t0 + a.seconds
    try:
        if a.role == "recv":
            while True:
                n = sock.recv_into(view)
                if n == 0:
                    break
                state["bytes"] += n
        else:
            while time.time() < end:
                sock.sendall(view)
                state["bytes"] += len(view)
            sock.shutdown(socket.SHUT_WR)
            # drain until the peer closes so the last bytes are acked
            while sock.recv(65536):
                pass
    except (ConnectionResetError, BrokenPipeError) as e:
        out.write(json.dumps({"kind": "error", "error": str(e)}) + "\n")
    state["done"] = True
    th.join(timeout=1)
    out.write(json.dumps({"kind": "end", "epoch": time.time(),
                          "elapsed": time.time() - t0, "app_bytes": state["bytes"]}) + "\n")
    out.close()
    sock.close()


def many(a):
    """serve/fetch: one connection per object, back to back."""
    t0 = time.time()
    end = t0 + a.seconds
    out = open(a.out, "w")
    out.write(json.dumps({"kind": "start", "epoch": t0, "pid": os.getpid(), "mode": a.mode,
                          "object_mib": a.object_mib, "reserve_requested": a.reserve}) + "\n")
    state = {"sock": None, "n": 0, "bytes": 0, "done": False}

    def sampler():
        nxt = t0
        while not state["done"]:
            nxt += a.interval
            time.sleep(max(0.0, nxt - time.time()))
            sock = state["sock"]
            if sock is None:
                continue
            try:
                info = tcp_info(sock)
            except OSError:
                continue
            info.update({"kind": "s", "epoch": round(time.time(), 4), "t": round(time.time() - t0, 4),
                         "conn": state["n"], "app_bytes": state["bytes"]})
            out.write(json.dumps(info) + "\n")

    th = threading.Thread(target=sampler, daemon=True)
    th.start()
    buf = bytearray(1 << 20)
    view = memoryview(buf)
    size = int(a.object_mib * (1 << 20))
    if a.mode == "serve":
        ls = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        ls.bind((a.host, a.port))
        ls.listen(16)
        ls.settimeout(1.0)
        if a.ready:
            with open(a.ready, "w") as f:
                f.write(f"{os.getpid()}\n")
    while time.time() < end:
        ts = time.time()
        try:
            if a.mode == "serve":
                try:
                    sock, _ = ls.accept()
                except socket.timeout:
                    continue
                sock.settimeout(None)
            else:
                sock = socket.create_connection((a.host, a.port), timeout=10)
                sock.settimeout(None)
            reserve_result = None
            if a.reserve:
                try:
                    sock.setsockopt(socket.SOL_SOCKET, SO_RESERVE_MEM, a.reserve)
                    reserve_result = sock.getsockopt(socket.SOL_SOCKET, SO_RESERVE_MEM)
                except OSError as e:
                    reserve_result = f"error: {e}"
            state["n"] += 1
            state["sock"] = sock
            got = 0
            first = tcp_info(sock)
            if a.mode == "serve":
                left = size
                while left > 0:
                    n = sock.send(view[: min(left, len(view))])
                    left -= n
                    got += n
                    state["bytes"] += n
                sock.shutdown(socket.SHUT_WR)
                while sock.recv(65536):
                    pass
            else:
                while True:
                    n = sock.recv_into(view)
                    if n == 0:
                        break
                    got += n
                    state["bytes"] += n
            last = tcp_info(sock)
            state["sock"] = None
            sock.close()
            te = time.time()
            out.write(json.dumps({"kind": "conn", "conn": state["n"], "start": round(ts, 4),
                                  "end": round(te, 4), "secs": round(te - ts, 4), "bytes": got,
                                  "reserve_result": reserve_result,
                                  "rcv_ssthresh_end": last.get("rcv_ssthresh"),
                                  "sndbuf_end": last.get("sndbuf"), "advmss": last.get("advmss"),
                                  "min_rtt_us": last.get("min_rtt_us"),
                                  "total_retrans": last.get("total_retrans"),
                                  "rcvbuf_start": first.get("rcvbuf")}) + "\n")
        except (ConnectionError, OSError) as e:
            state["sock"] = None
            out.write(json.dumps({"kind": "error", "epoch": time.time(), "error": str(e)}) + "\n")
            time.sleep(0.2)
    state["done"] = True
    th.join(timeout=1)
    out.write(json.dumps({"kind": "end", "epoch": time.time(), "elapsed": time.time() - t0,
                          "conns": state["n"], "app_bytes": state["bytes"]}) + "\n")
    out.close()


if __name__ == "__main__":
    sys.exit(main())
