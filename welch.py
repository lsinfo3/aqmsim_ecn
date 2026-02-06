from pathlib import *
from typing import *
import matplotlib.pyplot as plt
import pandas
import simulation.paths as paths
import read_cli as cli
import os


# https://stackoverflow.com/a/17390833
from matplotlib import rcParams

rcParams.update({"figure.autolayout": True, "font.size": 16, "figure.dpi": 300})


# straight from simtech bonus sheet lol
def welch(runs: list[list[Any]], window: int):
    length = len(runs[0])
    averages = []
    for i in range(length):
        avg = 0
        for run in runs:
            avg += run[i] / len(runs)
        averages.append(avg)

    movingAverage = []
    for i in range(1, window + 1):
        avg = 0
        for s in range(-(i - 1), i - 1):
            avg += averages[i + s] / (2 * i - 1)
        movingAverage.append(avg)

    for i in range(window + 1, length - window + 1):
        avg = 0
        for s in range(-window, window):
            avg += averages[i + s] / (2 * window + 1)
        movingAverage.append(avg)

    return movingAverage


def plotWelch(runs, window, cli: cli.Parameters):
    movingAverages = welch(runs, window)
    directory = f"{paths.dirPlot}/simulation/welch"
    os.makedirs(directory, exist_ok=True)

    plt.figure()
    plt.plot(movingAverages)
    plt.xlabel("Simulation time [s]")
    plt.ylabel("Average buffer health [s]")
    # plt.ylabel("Quality level")
    # plt.yticks([0, 1, 2, 3], ["360p", "480p", "720p", "1080p"])
    duration = parameters.duration * 10 - window
    ticks = list(range(0, duration, 1000))
    plt.xticks(ticks, [str(int(i / 10)) for i in ticks])
    plt.savefig(f"{directory}/{cli.shorthand}.png")
    print(f"saved {directory}/{cli.shorthand}.png")
    plt.close()


scenarios = cli.getRunsForScenarios("replicateDelete")
for scenario in scenarios:
    (parameters, directories) = scenario

    runs = []
    for directory in directories:
        pathBuffer = Path(f"{directory}/stream_logs_periodicBuffer.parquet")
        if not pathBuffer.exists():
            continue

        df = pandas.read_parquet(pathBuffer)
        values = df["buffer"]
        runs.append(list(values))

    if not runs:
        print(f"no data available for welch in {parameters.shorthand}")
    else:
        plotWelch(runs, 100, parameters)
