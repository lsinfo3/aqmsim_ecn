import json
import argparse
from pathlib import Path
import pandas as pd
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import Queue
import threading
import os
from my_statistics import MyStatistics
from tqdm import tqdm

def log(msg: str):
    print(msg)

def log_listener(queue: Queue):
    while True:
        msg = queue.get()
        if msg is None:
            break
        tqdm.write(msg)


BASE_DIR = Path("results/data_simulation/replicateDelete")

PACKET_METRICS = [
    "packet_drop_rate",
    "relative_marked_packets",
    "mean_delay_ms",
    "jitter_ms",
    "avg_router_buffer_fill_bytes",
]

STREAM_METRICS = [
    "throughput_bps",
    "total_stalling_events",
    "mean_stalling_duration_ms",
    "total_quality_switches",
    "mode_quality_level",
]

ALL_METRICS = PACKET_METRICS + STREAM_METRICS


def load_cli_json(scenario_path: Path) -> dict:
    cli_path = scenario_path / "cli.json"
    if not cli_path.exists():
        return {}
    with open(cli_path, "r") as f:
        return json.load(f)


def collect_scenario_stats(scenario_path: Path) -> dict:
    log(f"Processing scenario {scenario_path.name} (pid {os.getpid()})")

    row = {"scenario": scenario_path.name}
    row.update(load_cli_json(scenario_path))

    run_dirs = sorted(
        p for p in scenario_path.iterdir()
        if p.is_dir() and p.name.startswith("run")
    )

    # ------------------------------------------------------------
    # Packet metrics → run0 only
    # ------------------------------------------------------------
    packet_metrics = {}
    run0 = scenario_path / "run0"

    if run0.exists():
        try:
            stats0 = MyStatistics(str(run0))
            packet_metrics = {
                "packet_drop_rate": stats0.packet_drop_rate(),
                "relative_marked_packets": stats0.relative_marked_packets(),
                "mean_delay_ms": stats0.mean_delay_ms(),
                "jitter_ms": stats0.jitter_ms(),
                "avg_router_buffer_fill_bytes": stats0.average_router_buffer_fill(),
            }
        except Exception as e:
            log(f"[WARN] Packet metrics failed for {scenario_path.name}: {e}")

    row.update(packet_metrics)

    # ------------------------------------------------------------
    # Stream metrics → all runs
    # ------------------------------------------------------------
    stream_rows = []
    failed_runs = 0

    for run_dir in run_dirs:
        try:
            stats = MyStatistics(str(run_dir))
            stream_rows.append({
                "throughput_bps": stats.throughput_bps(),
                "total_stalling_events": stats.total_stalling_events(),
                "mean_stalling_duration_ms": stats.mean_stalling_duration_ms(),
                "total_quality_switches": stats.total_quality_switches(),
                "mode_quality_level": stats.mode_quality_level(),
            })
        except Exception as e:
            failed_runs += 1
            log(f"[WARN] Packet metrics failed for {scenario_path.name}: {e}")

    if stream_rows:
        df = pd.DataFrame(stream_rows)
        row.update(df.mean(numeric_only=True).to_dict())

    row["num_runs"] = len(run_dirs)
    row["failed_runs"] = failed_runs
    row["has_packet_metrics"] = bool(packet_metrics)
    row["has_stream_metrics"] = bool(stream_rows)

    return row


def main():
    parser = argparse.ArgumentParser(
        description="Calculate statistics for a single scenario folder and export to csv"
    )
    parser.add_argument("scenario", help="Path to scenario folder")
    parser.add_argument(
        "--outdir",
        default="results/extra_scenario.csv",
        help="Directory to save generated csv file"
    )
    args = parser.parse_args()

    rows = []
    row = collect_scenario_stats(Path(args.scenario))
    rows.append(row)

    df = pd.DataFrame(rows)

    # Ensure all expected columns exist
    for col in ALL_METRICS + [
        "num_runs",
        "failed_runs",
        "has_packet_metrics",
        "has_stream_metrics",
    ]:
        if col not in df.columns:
            df[col] = pd.NA

    fixed = [
        "scenario",
        "num_runs",
        "failed_runs",
        "has_packet_metrics",
        "has_stream_metrics",
    ]
    other = [c for c in df.columns if c not in fixed + ALL_METRICS]

    df = df[fixed + sorted(other) + ALL_METRICS]
    df.sort_values("scenario", inplace=True)

    df.to_csv(args.outdir, index=False)
    print(f"Saved results to {args.outdir}")


if __name__ == "__main__":
    main()
