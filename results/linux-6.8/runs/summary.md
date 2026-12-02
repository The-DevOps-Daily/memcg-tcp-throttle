# results/linux-6.8/runs

kernel 6.8.0-149-generic, code d03a9d6763db1ca9, medians over reps (range where shown)

| config | n | base_mbps | churn_mbps | churn_mbps_range | after_mbps | base_conn_secs_med | churn_conn_secs_med | churn_conn_secs_max | churn_clamped_pct | reclaim_eff_pct | vmp_flow_pressure_windows | vmp_churn_pressure_windows | sock_throttled | TCPMemoryPressures | base_sndbuf_med | churn_sndbuf_med | churn_gb | churn_cpu_busy_pct | oom_kill |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fetch-nochurn | 3 | 15.43 | 15.48 | 14.01 to 16.4 | 12.72 | 0.25 | 0.23 | 1.374 | 0.0 | None | 0 | 0 | None | 0 | 87040.0 | 87040.0 | 0.0 | 6.5 | 0 |
| fetch-read | 3 | 14.01 | 12.38 | 11.13 to 13.1 | 12.73 | 0.23 | 0.24 | 1.468 | 0.0 | 100.0 | 0 | 0 | None | 0 | 87040.0 | 87040.0 | 17.23 | 44.3 | 0 |
| fetch-thrash-high2g | 3 | 16.75 | 10.06 | 7.36 to 10.28 | 12.76 | 0.22 | 0.27 | 1.639 | 0.0 | None | 0 | 0 | None | 0 | 87040 | 87040.0 | 0.0 | 60.1 | 0 |
| fetch-thrash-max | 3 | 15.29 | 0.28 | 0.27 to 0.28 | 15.79 | 0.22 | 14.36 | 15.102 | 99.6 | 51.0 | 734 | 734 | None | 0 | 87040 | 87040.0 | 0.0 | 32.0 | 0 |
| fetch-thrash | 3 | 14.92 | 0.27 | 0.27 to 0.28 | 14.23 | 0.24 | 13.46 | 14.971 | 100.0 | 50.8 | 788 | 788 | None | 0 | 87040.0 | 87040.0 | 0.0 | 30.8 | 0 |
| fetch-thrash-reserve | 3 | 13.95 | 12.47 | 12.36 to 15.1 | 13.3 | 0.23 | 0.24 | 1.2 | 0.0 | 50.8 | 642 | 642 | None | 0 | 87040 | 87040 | 0.0 | 35.5 | 0 |
| fetch-thrash-rmem | 3 | 12.71 | 0.28 | 0.28 to 0.28 | 13.95 | 0.22 | 12.52 | 15.145 | 100.0 | 50.4 | 620 | 620 | None | 0 | 87040.0 | 87040.0 | 0.0 | 32.7 | 0 |
| fetch-thrash-root | 3 | 14.18 | 13.24 | 13.06 to 14.16 | 14.46 | 0.24 | 0.24 | 1.543 | 0.0 | 50.7 | None | 701 | None | 0 | 87040 | 87040 | 0.0 | 36.8 | 0 |
| fetch-thrash-sibling | 3 | 11.42 | 11.43 | 11.29 to 13.19 | 11.84 | 0.23 | 0.25 | 1.583 | 0.0 | 50.7 | 0 | 706 | None | 0 | 87040.0 | 87040.0 | 0.0 | 34.4 | 0 |
| fetch-write-nolimit | 3 | 15.63 | 11.54 | 9.06 to 12.05 | 12.53 | 0.23 | 0.25 | 1.667 | 0.0 | 100.0 | 0 | 0 | None | 0 | 87040.0 | 87040 | 12.97 | 46.3 | 0 |
| fetch-write-nolimit-root | 3 | 14.01 | 11.79 | 9.68 to 13.75 | 13.99 | 0.23 | 0.25 | 1.654 | 0.0 | 100.0 | None | 0 | None | 0 | 87040 | 87040.0 | 13.15 | 44.4 | 0 |
| fetch-write | 3 | 15.16 | 11.82 | 9.1 to 13.49 | 14.12 | 0.24 | 0.24 | 1.54 | 0.0 | 100.0 | 0 | 0 | None | 0 | 87040.0 | 87040 | 15.07 | 54.1 | 0 |
| long-thrash | 3 | 80.82 | 0.28 | 0.27 to 21.42 | 93.02 | None | None | 0 | 100.0 | 51.2 | 610 | 610 | None | 0 | 87040.0 | 87040.0 | 0.0 | 34.6 | 0 |
| serve-thrash | 3 | 18.08 | 4.88 | 4.42 to 4.97 | 16.1 | 0.21 | 0.9 | 1.565 | 0.0 | 50.9 | 682 | 682 | None | 0 | 1283840.0 | 87040 | 0.0 | 31.3 | 0 |
| serve-thrash-root | 3 | 17.68 | 16.0 | 16.0 to 17.01 | 15.68 | 0.21 | 0.22 | 1.218 | 0.0 | 51.7 | None | 566 | None | 0 | 1148928 | 1083648.0 | 0.0 | 35.5 | 0 |

## Runs

| run | base_mbps | churn_mbps | after_mbps | churn_clamped_pct | reclaim_eff_pct | sock_throttled | high_events | max_events | host_reclaim_eff_pct | churn_gb | min_rtt_us |
|---|---|---|---|---|---|---|---|---|---|---|---|
| fetch-nochurn-r1 | 15.43 | 14.01 | 11.87 | 0.0 | None | None | 0 | 0 | None | 0.0 | 20656 |
| fetch-nochurn-r2 | 15.91 | 15.48 | 15.25 | 0.0 | None | None | 0 | 0 | None | 0.0 | 20483 |
| fetch-nochurn-r3 | 13.87 | 16.4 | 12.72 | 0.0 | None | None | 0 | 0 | None | 0.0 | 20525 |
| fetch-read-r1 | 14.01 | 12.38 | 12.73 | 0.0 | 100.0 | None | 32850 | 0 | None | 17.23 | 20511 |
| fetch-read-r2 | 15.26 | 13.1 | 13.69 | 0.0 | 100.0 | None | 31933 | 0 | None | 16.74 | 20587 |
| fetch-read-r3 | 12.09 | 11.13 | 12.37 | 0.0 | 100.0 | None | 33963 | 0 | None | 17.81 | 20500 |
| fetch-thrash-high2g-r1 | 16.75 | 10.06 | 17.72 | 0.0 | None | None | 0 | 0 | None | 0.0 | 20486 |
| fetch-thrash-high2g-r2 | 16.82 | 10.28 | 11.33 | 0.0 | None | None | 0 | 0 | None | 0.0 | 20494 |
| fetch-thrash-high2g-r3 | 13.48 | 7.36 | 12.76 | 0.0 | None | None | 0 | 0 | None | 0.0 | 20583 |
| fetch-thrash-max-r1 | 15.29 | 0.28 | 15.79 | 99.6 | 51.1 | None | 0 | 24429 | None | 0.0 | 20531 |
| fetch-thrash-max-r2 | 16.75 | 0.28 | 16.65 | 99.6 | 50.6 | None | 0 | 23997 | None | 0.0 | 20535 |
| fetch-thrash-max-r3 | 13.91 | 0.27 | 14.88 | 99.6 | 51.0 | None | 0 | 22282 | None | 0.0 | 20625 |
| fetch-thrash-r1 | 12.16 | 0.27 | 9.6 | 100.0 | 50.2 | None | 20666 | 0 | None | 0.0 | 20695 |
| fetch-thrash-r2 | 16.28 | 0.28 | 16.91 | 99.6 | 51.5 | None | 25979 | 0 | None | 0.0 | 20473 |
| fetch-thrash-r3 | 14.92 | 0.27 | 14.23 | 100.0 | 50.8 | None | 21435 | 0 | None | 0.0 | 20497 |
| fetch-thrash-reserve-r1 | 13.95 | 15.1 | 16.33 | 0.0 | 50.8 | None | 20677 | 0 | None | 0.0 | 20539 |
| fetch-thrash-reserve-r2 | 12.24 | 12.36 | 12.83 | 0.0 | 51.3 | None | 21160 | 0 | None | 0.0 | 20523 |
| fetch-thrash-reserve-r3 | 16.49 | 12.47 | 13.3 | 0.0 | 50.6 | None | 18903 | 0 | None | 0.0 | 20529 |
| fetch-thrash-rmem-r1 | 12.71 | 0.28 | 13.95 | 100.0 | 50.2 | None | 23441 | 0 | None | 0.0 | 20541 |
| fetch-thrash-rmem-r2 | 15.55 | 0.28 | 13.56 | 100.0 | 50.4 | None | 23478 | 0 | None | 0.0 | 20491 |
| fetch-thrash-rmem-r3 | 11.23 | 0.28 | 15.22 | 100.0 | 50.6 | None | 21960 | 0 | None | 0.0 | 20661 |
| fetch-thrash-root-r1 | 12.62 | 13.24 | 12.06 | 0.0 | 50.3 | None | 20108 | 0 | None | 0.0 | 20559 |
| fetch-thrash-root-r2 | 15.25 | 14.16 | 14.87 | 0.0 | 50.8 | None | 19581 | 0 | None | 0.0 | 20521 |
| fetch-thrash-root-r3 | 14.18 | 13.06 | 14.46 | 0.0 | 50.7 | None | 19430 | 0 | None | 0.0 | 20478 |
| fetch-thrash-sibling-r1 | 15.2 | 11.43 | 15.05 | 0.0 | 50.8 | None | 20548 | 0 | None | 0.0 | 20519 |
| fetch-thrash-sibling-r2 | 11.42 | 11.29 | 11.34 | 0.0 | 50.6 | None | 18968 | 0 | None | 0.0 | 20516 |
| fetch-thrash-sibling-r3 | 11.42 | 13.19 | 11.84 | 0.0 | 50.7 | None | 20302 | 0 | None | 0.0 | 20499 |
| fetch-write-nolimit-r1 | 16.93 | 12.05 | 16.1 | 0.0 | 100.0 | None | 0 | 0 | 100.0 | 14.18 | 20483 |
| fetch-write-nolimit-r2 | 14.31 | 11.54 | 12.53 | 0.0 | 100.0 | None | 0 | 0 | 100.0 | 12.35 | 20499 |
| fetch-write-nolimit-r3 | 15.63 | 9.06 | 11.74 | 0.0 | 100.0 | None | 0 | 0 | 100.0 | 12.97 | 20523 |
| fetch-write-nolimit-root-r1 | 15.9 | 13.75 | 17.53 | 0.0 | 100.0 | None | 0 | 0 | 100.0 | 14.23 | 20469 |
| fetch-write-nolimit-root-r2 | 14.01 | 11.79 | 13.99 | 0.0 | 100.0 | None | 0 | 0 | 100.0 | 13.15 | 20567 |
| fetch-write-nolimit-root-r3 | 12.27 | 9.68 | 8.62 | 0.0 | 100.0 | None | 0 | 0 | 100.0 | 11.62 | 20558 |
| fetch-write-r1 | 14.98 | 11.82 | 14.14 | 0.0 | 100.0 | None | 31831 | 0 | None | 16.49 | 20470 |
| fetch-write-r2 | 16.49 | 13.49 | 12.4 | 0.0 | 100.0 | None | 29133 | 0 | None | 15.07 | 20495 |
| fetch-write-r3 | 15.16 | 9.1 | 14.12 | 0.0 | 100.0 | None | 27104 | 0 | None | 14.0 | 20538 |
| long-thrash-r1 | 80.82 | 0.28 | 99.95 | 100.0 | 50.2 | None | 23525 | 0 | None | 0.0 | 27642 |
| long-thrash-r2 | 67.94 | 21.42 | 93.02 | 59.2 | 51.3 | None | 18263 | 0 | None | 0.0 | 20894 |
| long-thrash-r3 | 96.89 | 0.27 | 74.87 | 100.0 | 51.2 | None | 21324 | 0 | None | 0.0 | 20922 |
| serve-thrash-r1 | 18.08 | 4.97 | 17.69 | 0.0 | 50.7 | None | 25585 | 0 | None | 0.0 | 20266 |
| serve-thrash-r2 | 19.07 | 4.42 | 14.72 | 0.0 | 50.9 | None | 18997 | 0 | None | 0.0 | 20294 |
| serve-thrash-r3 | 17.37 | 4.88 | 16.1 | 0.0 | 51.4 | None | 20417 | 0 | None | 0.0 | 20283 |
| serve-thrash-root-r1 | 19.07 | 17.01 | 15.68 | 0.0 | 52.0 | None | 21905 | 0 | None | 0.0 | 20261 |
| serve-thrash-root-r2 | 16.52 | 16.0 | 15.57 | 0.0 | 51.7 | None | 24047 | 0 | None | 0.0 | 20269 |
| serve-thrash-root-r3 | 17.68 | 16.0 | 17.98 | 0.0 | 51.7 | None | 24792 | 0 | None | 0.0 | 20256 |
