import pandas as pd
import numpy as np
from pathlib import Path


class MyStatistics:
    def __init__(self, base_path: str):
        self.base_path = Path(base_path)

        self._cache = {}

    # ------------------------------------------------------------------
    # Loading helpers
    # ------------------------------------------------------------------

    def _load_optional(self, filename: str) -> pd.DataFrame | None:
        path = self.base_path / filename
        if not path.exists():
            return None

        df = pd.read_parquet(path)

        for col in ["time", "sent", "start"]:
            if col in df.columns:
                df = df.sort_values(col)
                break

        return df.reset_index(drop=True)

    @property
    def packets(self):
        if "packets" not in self._cache:
            self._cache["packets"] = self._load_optional("stream_node_packets.parquet")
        return self._cache["packets"]

    @property
    def router_buffer(self):
        if "router_buffer" not in self._cache:
            self._cache["router_buffer"] = self._load_optional("router_logs_buffer.parquet")
        return self._cache["router_buffer"]

    @property
    def messages(self):
        if "messages" not in self._cache:
            self._cache["messages"] = self._load_optional("stream_node_messages.parquet")
        return self._cache["messages"]

    @property
    def stream_buffer_periodic(self):
        if "stream_buffer_periodic" not in self._cache:
            self._cache["stream_buffer_periodic"] = self._load_optional(
                "stream_logs_periodicBuffer.parquet"
            )
        return self._cache["stream_buffer_periodic"]

    # ------------------------------------------------------------------
    # Packet-level metrics (run0 only)
    # ------------------------------------------------------------------

    def packet_drop_rate(self) -> float | None:
        # Prepare dataframe
        if self.packets is None:
            return None
        df = self.packets
        df = df[df["acked"] >= 0] # Remove sentinal values

        # Calculate drop rate
        total_dropped = df["droppedCount"].sum()
        total_sent = len(df)
        drop_rate = total_dropped / total_sent
        return drop_rate

    def relative_marked_packets(self) -> float | None:
        return self.packet_drop_rate()

    def mean_delay_ms(self) -> float | None:
        # Prepare dataframe
        if self.packets is None:
            return None
        df = self.packets
        df = df[df["acked"] >= 0] # Remove sentinal values

        # Calculate delay
        mean_delay_seconds = (df["acked"] - df["sent"]).mean()
        return mean_delay_seconds * 1000

    def jitter_ms(self) -> float | None:
        # Prepare dataframe
        if self.packets is None:
            return None
        df = self.packets
        df = df[df["acked"] >= 0] # Remove sentinal values

        # Calculate jitter
        delays = (df["acked"] - df["sent"]).values
        jitter_seconds = np.mean(np.abs(np.diff(delays))) if len(delays) > 1 else 0.0
        return jitter_seconds * 1000

    def average_router_buffer_fill(self) -> float | None:
        if self.router_buffer is None:
            return None

        df = self.router_buffer
        times = df["time"].values
        fills = df["fill"].values

        if len(times) < 2:
            return fills.mean()

        durations = np.diff(times)
        return np.sum(fills[:-1] * durations) / np.sum(durations) # fills[:-1] ignores last sample

    # ------------------------------------------------------------------
    # Stream-level metrics (all runs)
    # ------------------------------------------------------------------

    def throughput_bps(self) -> float:
        # Prepare dataframe
        if self.messages is None or self.messages.empty:
            return 0.0
        df = self.messages
        df = df[df["end"] >= 0]

        # Calculate throughput
        total_bytes = df["size"].sum()
        duration_s = df["end"].max() - df["start"].min()
        return (total_bytes * 8) / duration_s if duration_s > 0 else 0.0

    def _stalling_events(self):
        df = self.stream_buffer_periodic
        if df is None:
            return []

        events = []
        in_stall = False
        start_time = None

        for _, row in df.iterrows():
            if row["stalling"] and not in_stall:
                in_stall = True
                start_time = row["time"]
            elif not row["stalling"] and in_stall:
                events.append(row["time"] - start_time)
                in_stall = False
        if in_stall: # In case simulation ended while stalling
            events.append(df["time"].iloc[-1] - start_time)

        return events

    def total_stalling_events(self) -> int:
        return len(self._stalling_events())

    def mean_stalling_duration_ms(self) -> float:
        events = self._stalling_events()
        return float(np.mean(events)) if events else 0.0

    def total_quality_switches(self) -> int:
        df = self.stream_buffer_periodic
        if df is None:
            return 0

        switches = 0
        last_q = None

        for q in df["quality"]:
            if q == 0:
                continue
            if last_q is not None and q != last_q:
                switches += 1
            last_q = q

        return switches

    def mode_quality_level(self) -> int:
        df = self.stream_buffer_periodic
        if df is None:
            return 0

        times = df["time"].values
        qualities = df["quality"].values
        durations = np.diff(times)

        quality_time = {}
        for i, q in enumerate(qualities[:-1]):
            if q == 0:
                continue
            quality_time[q] = quality_time.get(q, 0) + durations[i]

        return max(quality_time, key=quality_time.get) if quality_time else 0