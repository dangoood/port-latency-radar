# Port Latency Radar

A zero-dependency Python CLI that measures DNS resolution time and TCP
connect latency for many `host:port` targets in parallel, then reports
min / median / p95 / max per target. Handy for comparing proxy nodes,
CDN edges, API endpoints, or any service you reach over TCP.

## Requirements

Python 3.9+ — standard library only, nothing to install.

## Usage

```bash
# a few targets (port defaults to 443)
python3 port_latency_radar.py example.com example.com:8443 1.1.1.1:53

# from a file, 10 rounds each
python3 port_latency_radar.py -f targets.txt -n 10

# pipe targets in, get JSON out
printf "example.com:443\ngithub.com:443\n" | python3 port_latency_radar.py --json

# also save a CSV report
python3 port_latency_radar.py example.com --csv report.csv
```

## Options

| Flag | Meaning | Default |
| --- | --- | --- |
| `-f, --file` | file with one target per line (`#` comments allowed) | — |
| `-n, --rounds` | probes per target | 5 |
| `-t, --timeout` | per-probe timeout, seconds | 3 |
| `-w, --workers` | parallel workers | 16 |
| `--json` | print JSON instead of a table | off |
| `--csv PATH` | also write results to CSV | — |

Targets may be written as `host`, `host:port`, `[ipv6]:port`, or a URL
(the scheme and path are ignored). Results are sorted fastest-first by
median latency; unreachable targets show the connection error.

Exit code is `0` when at least one target answered, `1` otherwise —
so it drops cleanly into scripts and health checks.

## License

MIT
