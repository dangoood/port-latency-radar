#!/usr/bin/env python3
"""Port Latency Radar — zero-dependency TCP/DNS latency checker.

Probe one or many host:port targets, report min/median/p95/max connect
latency plus DNS resolution time, and optionally export JSON or CSV.
Only the Python standard library is used.
"""
import argparse
import csv
import json
import socket
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed


def parse_target(raw):
    raw = raw.strip()
    if not raw or raw.startswith("#"):
        return None
    if "://" in raw:
        raw = raw.split("://", 1)[1].split("/", 1)[0]
    if raw.startswith("["):  # [ipv6]:port
        host, _, rest = raw[1:].partition("]")
        port = int(rest.lstrip(":") or 443)
        return host, port
    if ":" in raw:
        host, _, port = raw.rpartition(":")
        return host, int(port)
    return raw, 443


def resolve(host):
    start = time.perf_counter()
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
        ips = sorted({info[4][0] for info in infos})
        return ips, (time.perf_counter() - start) * 1000, None
    except OSError as exc:
        return [], (time.perf_counter() - start) * 1000, str(exc)


def probe_once(host, port, timeout):
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return (time.perf_counter() - start) * 1000, None
    except OSError as exc:
        return None, str(exc)


def percentile(values, pct):
    if not values:
        return None
    ordered = sorted(values)
    rank = max(0, min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1))))
    return ordered[rank]


def check_target(target, rounds, timeout):
    host, port = target
    ips, dns_ms, dns_err = resolve(host)
    samples, errors = [], []
    for _ in range(rounds):
        ms, err = probe_once(host, port, timeout)
        if ms is not None:
            samples.append(round(ms, 2))
        elif err:
            errors.append(err)
    result = {
        "host": host,
        "port": port,
        "ips": ips,
        "dns_ms": round(dns_ms, 2),
        "ok": len(samples),
        "rounds": rounds,
        "samples_ms": samples,
        "min_ms": min(samples) if samples else None,
        "median_ms": round(statistics.median(samples), 2) if samples else None,
        "p95_ms": round(percentile(samples, 95), 2) if samples else None,
        "max_ms": max(samples) if samples else None,
        "error": dns_err or (errors[0] if errors and not samples else None),
    }
    return result


def load_targets(args):
    raw = list(args.targets)
    if args.file:
        with open(args.file, encoding="utf-8") as fh:
            raw.extend(fh.read().splitlines())
    if not raw and not sys.stdin.isatty():
        raw.extend(sys.stdin.read().splitlines())
    targets = []
    for item in raw:
        parsed = parse_target(item)
        if parsed:
            targets.append(parsed)
    return targets


def print_table(results):
    header = f"{'TARGET':<38} {'OK':>6} {'DNS':>8} {'MIN':>8} {'MED':>8} {'P95':>8} {'MAX':>8}"
    print(header)
    print("-" * len(header))
    for r in sorted(results, key=lambda x: (x["median_ms"] is None, x["median_ms"] or 0)):
        def fmt(v):
            return f"{v:.1f}" if isinstance(v, (int, float)) else "-"
        target = f"{r['host']}:{r['port']}"
        print(f"{target:<38} {r['ok']}/{r['rounds']:<4} {fmt(r['dns_ms']):>8} "
              f"{fmt(r['min_ms']):>8} {fmt(r['median_ms']):>8} "
              f"{fmt(r['p95_ms']):>8} {fmt(r['max_ms']):>8}"
              + (f"  ! {r['error']}" if r["error"] else ""))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Zero-dependency TCP/DNS latency checker")
    parser.add_argument("targets", nargs="*", help="host[:port] targets (default port 443)")
    parser.add_argument("-f", "--file", help="file with one target per line")
    parser.add_argument("-n", "--rounds", type=int, default=5, help="probes per target (default 5)")
    parser.add_argument("-t", "--timeout", type=float, default=3.0, help="timeout seconds (default 3)")
    parser.add_argument("-w", "--workers", type=int, default=16, help="parallel workers (default 16)")
    parser.add_argument("--json", action="store_true", help="output JSON instead of a table")
    parser.add_argument("--csv", metavar="PATH", help="also write results to a CSV file")
    args = parser.parse_args(argv)

    targets = load_targets(args)
    if not targets:
        parser.error("no targets given (pass host:port, --file, or pipe via stdin)")

    results = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = [pool.submit(check_target, t, args.rounds, args.timeout) for t in targets]
        for fut in as_completed(futures):
            results.append(fut.result())

    if args.csv:
        fields = ["host", "port", "ok", "rounds", "dns_ms", "min_ms", "median_ms", "p95_ms", "max_ms", "error"]
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(results)

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print_table(results)
    return 0 if any(r["ok"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
