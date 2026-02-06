import pandas
import simulator
from typing import *
import heapq


# generic event object
class Event:
    time: float
    payload: any
    canceled: bool

    def __init__(self, time: float, payload=None):
        self.time = time
        self.payload = payload
        self.canceled = False

    # cancel and skip in processing
    def cancel(self):
        self.canceled = True

    # https://stackoverflow.com/questions/3954530/how-to-make-heapq-evaluate-the-heap-off-of-a-specific-attribute
    def __lt__(self, other: Self):
        return self.time < other.time


class Process:
    name: str

    _logs: dict[dict[str, list]]
    logsDisabled: bool

    def __init__(self, name: str):
        self.name = name
        self._logs = {}
        self.logsDisabled = False

        # automatically activate each new process
        self.activate()

    def disableLogs(self):
        self.logsDisabled = True
        return self

    def activate(self):
        simulator.simulator.activateProcess(self)
        return self

    def enqueue(self, event: Event):
        heapq.heappush(simulator.simulator.events, (event.time, event, self))

    def process(self, event: Event):
        pass

    def log(self, name: str, values: dict[str, any]):
        if not name in self._logs:
            self._logs[name] = {}

        logs = self._logs[name]
        for key in values:
            if not key in logs:
                logs[key] = []
            logs[key].append(values[key])

    def saveLogs(self):
        if self._logs:
            for name, logs in self._logs.items():
                df = pandas.DataFrame(logs)
                df.index.name = "index"
                simulator.simulator.saveLog(df, f"{self.name}_logs_{name}")
