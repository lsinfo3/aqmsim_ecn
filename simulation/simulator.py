import glob
import os
import pathlib
from process import *
import cli
import numpy.random as random


generator = random.default_rng(cli.seed)


# aka the router
class Simulator:
    savedLogs: list[str]

    # per run, dynamic parameters, reset in reset()
    # https://stackoverflow.com/questions/38806202/whats-the-time-complexity-of-functions-in-heapq-library
    # https://stackoverflow.com/questions/3954530/how-to-make-heapq-evaluate-the-heap-off-of-a-specific-attribute
    # https://stackoverflow.com/questions/19979518/what-is-pythons-heapq-module
    events: list[tuple[int, Event, Process]]
    processes: list[Process]
    time: float

    # per run, constant parameters
    seed: int
    run: int
    dirRun: str

    def __init__(self):
        self.savedLogs = []

        # technically unnecessary but feels bad to not init every variable in constructor
        self.events = []
        self.processes = []
        self.time = -1

        self.run = -1
        self.dirRun = ""
        self.time = -1
        self.seed = -1

    def reset(self):
        self.run += 1
        self.dirRun = f"{cli.dirScenario}/run{self.run}"
        os.makedirs(self.dirRun, exist_ok=True)

        self.events = []
        self.processes = []
        self.time = 0
        # create new seed for each run
        # but as the generator for the seeds is itself seeded from CLI
        # the seeds will be consistent across runs
        self.seed = generator.integers(2**31, 2**32)

    def simulate(self, maxTime: float):
        while self.events:
            (time, event, process) = heapq.heappop(self.events)

            # simply skip canceled events
            if event.canceled:
                continue

            # This kills performance sadly, 2x slowdown
            # print(f"Simulated {event.time:.2f}s", end="\r")

            # stop simulation if event is outside time window
            if event.time > maxTime:
                return

            self.time = event.time
            process.process(event)

        print("Simulation out of events")

    def activateProcess(self, process: Process):
        # NOTE: this scales bad once we have more processes, pray we dont have duplicates
        # if process in self.active:
        #     raise Exception(f"{process.name} already active at {simulator.time}s")
        self.processes.append(process)

    def saveLogs(self):
        for process in self.processes:
            if not process.logsDisabled:
                process.saveLogs()

    # parquet
    def saveLog(self, df: pandas.DataFrame, name: str):
        path = f"{self.dirRun}/{name}.parquet"
        self.savedLogs.append(path)
        df.to_parquet(path)

    def cleanUntouchedLogs(self):
        filter = f"{cli.dirScenario}/**/*.parquet"
        for file in glob.glob(filter, recursive=True):
            file = pathlib.Path(file).as_posix()
            if file not in self.savedLogs:
                os.remove(file)


simulator = Simulator()
