#!/usr/bin/env python3
"""On a lab host, as root: check flow.py's TCP_INFO offsets against `ss -ti`.

Receives 3 s of data from the peer, then, with the socket idle, prints our
decode and ss's view of the same socket and compares the fields both show.
  python3 scripts/15-check-tcpinfo.py <lab-ip> > results/<kernel>/15-tcpinfo.txt
"""
import os
import re
import socket
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
from flow import tcp_info  # noqa: E402

lab_ip = sys.argv[1]
ls = socket.socket()
ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
ls.bind(("0.0.0.0", 5299))
ls.listen(1)
peer = subprocess.Popen(["ssh", "-o", "BatchMode=yes", "peer",
                         f"python3 /root/cgtcp/flow.py connect --host {lab_ip} --port 5299 "
                         "--role send --seconds 3 --out /dev/null"])
s, _ = ls.accept()
buf = bytearray(1 << 20)
n = 0
while True:
    k = s.recv_into(buf)
    if not k:
        break
    n += k
time.sleep(0.5)
ours = tcp_info(s)
port = s.getsockname()[1]
ss = subprocess.run(["ss", "-tni", "state", "all", f"( sport = :{port} )"],
                    capture_output=True, text=True).stdout
print(f"received {n} bytes\n--- ss -tni\n{ss}--- flow.tcp_info\n{ours}\n--- compare")
pairs = {"rcv_ssthresh": r"rcv_ssthresh:(\d+)", "advmss": r"advmss:(\d+)",
         "rcv_space": r"rcv_space:(\d+)", "pmtu": r"pmtu:(\d+)", "rcv_mss": r"rcvmss:(\d+)",
         "snd_cwnd": r"cwnd:(\d+)", "bytes_received": r"bytes_received:(\d+)",
         "snd_wnd": r"snd_wnd:(\d+)", "rcv_wnd": r"rcv_wnd:(\d+)"}
bad = 0
for k, rx in pairs.items():
    m = re.search(rx, ss)
    if not m:
        print(f"{k:15} ss: (not shown)  ours: {ours.get(k)}")
        continue
    ok = int(m.group(1)) == ours.get(k)
    bad += not ok
    print(f"{k:15} ss: {m.group(1):>10}  ours: {ours.get(k)!s:>10}  {'OK' if ok else 'MISMATCH'}")
print("RESULT", "PASS" if bad == 0 else f"FAIL ({bad} mismatches)")
s.close()
peer.wait()
