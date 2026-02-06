import json
from pathlib import Path
import pandas as pd
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import Queue
import threading
import os
from my_statistics import MyStatistics
from tqdm import tqdm

def log(msg: str):
    log_queue.put(msg)

def log_listener(queue: Queue):
    while True:
        msg = queue.get()
        if msg is None:
            break
        tqdm.write(msg)

def worker_init(queue):
    global log_queue
    log_queue = queue


BASE_DIR = Path("results/data_simulation/replicateDelete")
OUTPUT_FILE = "results/simulation_statistics.csv"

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
    scenario_dirs = sorted(
        p for p in BASE_DIR.iterdir()
        if p.is_dir() and (p / ".done").exists()
    )

    rows = []

    # Use ~75% of available cores to avoid I/O thrashing
    max_workers = max(1, int(os.cpu_count() * 0.75))

    print(f"Processing {len(scenario_dirs)} scenarios using {max_workers} workers")

    # Start log listener
    log_queue = Queue()
    listener = threading.Thread(target=log_listener, args=(log_queue,), daemon=True)
    listener.start()

    with ProcessPoolExecutor(
        max_workers=max_workers,
        initializer=worker_init,
        initargs=(log_queue,)
    ) as executor:
        futures = {
            executor.submit(collect_scenario_stats, scenario): scenario
            for scenario in scenario_dirs
        }

        with tqdm(total = len(futures), position=0) as pbar:
            for future in as_completed(futures):
                scenario = futures[future]
                try:
                    finished_row = future.result()
                    rows.append(finished_row)
                    pbar.update(1)
                except Exception as e:
                    print(f"[ERROR] Scenario {scenario.name} crashed: {e}")

    # End log listener
    log_queue.put(None)
    listener.join()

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

    df.to_csv(OUTPUT_FILE, index=False)
    print(f"Saved results to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
