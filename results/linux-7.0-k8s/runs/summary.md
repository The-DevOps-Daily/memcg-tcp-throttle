# results/linux-7.0-k8s/runs

kernel 7.0.0-43-generic, code d03a9d6763db1ca9, medians over reps (range where shown)

| config | n | base_mbps | churn_mbps | churn_mbps_range | after_mbps | base_conn_secs_med | churn_conn_secs_med | churn_conn_secs_max | churn_clamped_pct | reclaim_eff_pct | vmp_flow_pressure_windows | vmp_churn_pressure_windows | sock_throttled | TCPMemoryPressures | base_sndbuf_med | churn_sndbuf_med | churn_gb | churn_cpu_busy_pct | oom_kill |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| k8s-same | 3 | 13.85 | 0.28 | 0.28 to 0.29 | 15.86 | 0.22 | 11.53 | 14.821 | 100.0 | 56.3 | 6900 | 6900 | 2137 | 0 | 87040.0 | 87040 | 0.0 | 74.4 | 0 |
| k8s-split | 3 | 16.28 | 15.21 | 12.33 to 15.71 | 15.78 | 0.22 | 0.22 | 0.901 | 0.0 | 67.3 | 0 | 4732 | 0 | 0 | 87040 | 87040 | 0.0 | 70.3 | 0 |

## Runs

| run | base_mbps | churn_mbps | after_mbps | churn_clamped_pct | reclaim_eff_pct | sock_throttled | high_events | max_events | host_reclaim_eff_pct | churn_gb | min_rtt_us |
|---|---|---|---|---|---|---|---|---|---|---|---|
| k8s-same-r1 | 16.05 | 0.29 | 16.19 | 100.0 | 54.8 | 2247 | 0 | 8248 | None | 0.0 | 20667 |
| k8s-same-r2 | 9.11 | 0.28 | 13.15 | 100.0 | 62.8 | 1715 | 0 | 7984 | None | 0.0 | 20668 |
| k8s-same-r3 | 13.85 | 0.28 | 15.86 | 100.0 | 56.3 | 2137 | 0 | 6895 | None | 0.0 | 20582 |
| k8s-split-r1 | 17.18 | 15.71 | 17.36 | 0.0 | 68.1 | 0 | 0 | 14317 | None | 0.0 | 20591 |
| k8s-split-r2 | 16.28 | 15.21 | 11.24 | 0.0 | 55.7 | 0 | 0 | 10988 | None | 0.0 | 20533 |
| k8s-split-r3 | 13.51 | 12.33 | 15.78 | 0.0 | 67.3 | 0 | 0 | 11076 | None | 0.0 | 20607 |
