import os
from pathlib import *
from typing import *
from matplotlib.axes import Axes
import matplotlib.pyplot as plt
import numpy
import pandas
import scipy.stats
import simulation.paths as paths
import read_cli as cli

from matplotlib import rcParams

rcParams.update({"figure.autolayout": True, "font.size": 12, "figure.dpi": 300})

# source = "batchMeans"
# transientCutoff = 300
# batchSize = 240  # with autocorrelation.py, double for safety

source = "replicateDelete"
transientCutoff = 150
batchSize = 50


def splitBatches(parameters: cli.Parameters, df: pandas.DataFrame):
    # remove transient
    df = df.iloc[transientCutoff:]

    batches: list[pandas.DataFrame] = []
    batchCount = int((parameters.duration - transientCutoff) / batchSize)
    for i in range(batchCount):
        start = transientCutoff + batchSize * i
        end = transientCutoff + batchSize * (i + 1)
        batch = df[(df["time"] > start) & (df["time"] < end)]
        batches.append(batch)

    return batches


def statsStalling(parameters: cli.Parameters, directories: list[Path]):
    averageStallingDurations: list[float] = []
    averageStallingCounts: list[int] = []
    for directory in directories:
        pathBuffer = Path(f"{directory}/stream_logs_buffer.parquet")
        if not pathBuffer.exists():
            continue

        df = pandas.read_parquet(pathBuffer)
        batches = splitBatches(parameters, df)

        for batch in batches:
            #  https://stackoverflow.com/questions/43524953/find-index-where-elements-change-value-pandas-dataframe
            stallingValueDiff = batch["stalling"].diff()
            stallingValueChanges = stallingValueDiff[stallingValueDiff != 0].dropna()

            if stallingValueChanges.empty:
                if batch["stalling"].iloc[0]:
                    averageStallingCounts.append(1)
                    averageStallingDurations.append(batchSize)
                else:
                    averageStallingCounts.append(0)
                    averageStallingDurations.append(0)
            else:
                duration = 0
                counts = 0
                stalling = batch["stalling"].iloc[0]
                i = 0
                # handle batch starting with stalling
                if stalling:
                    counts += 1
                    end = stallingValueChanges.index[0]
                    duration += batch["time"].loc[end] - batch["time"].iloc[0]
                    i += 1

                # iterate over pairs of stalling value changes,
                # with the first change being a change to True, the second a change to False
                while i + 1 < len(stallingValueChanges):
                    counts += 1
                    start = stallingValueChanges.index[i]
                    end = stallingValueChanges.index[i + 1]
                    duration += batch["time"].loc[end] - batch["time"].loc[start]
                    i += 2

                # handle batch ending with stalling
                if i < len(stallingValueChanges):
                    counts += 1
                    start = stallingValueChanges.index[i]
                    duration += batch["time"].iloc[-1] - batch["time"].loc[start]

                averageStallingDurations.append(duration)
                averageStallingCounts.append(counts)

    return (averageStallingCounts, averageStallingDurations)


def statsQuality(parameters: cli.Parameters, directories: list[Path]):
    averageQualityLevel: list[float] = []
    averageQualityChanges: list[int] = []
    for directory in directories:
        pathBuffer = Path(f"{directory}/stream_logs_buffer.parquet")
        if not pathBuffer.exists():
            continue

        df = pandas.read_parquet(pathBuffer)
        batches = splitBatches(parameters, df)

        for batch in batches:
            #  https://stackoverflow.com/questions/43524953/find-index-where-elements-change-value-pandas-dataframe
            qualityValueDiff = batch["quality"].diff()
            qualityValueChanges = qualityValueDiff[qualityValueDiff != 0].dropna()

            if qualityValueChanges.empty:
                averageQualityChanges.append(0)
                averageQualityLevel.append(batch["quality"].iloc[0])
            else:
                averageQuality = 0
                changes = len(qualityValueChanges)
                i = 1

                # start to first change
                firstChange = qualityValueChanges.index[0]
                startTime = batch["time"].iloc[0]
                # normalize to time relative to batch size
                duration = batch["time"].loc[firstChange] - startTime
                normalize = duration / batchSize
                averageQuality += batch["quality"].iloc[0] * normalize

                while i < len(qualityValueChanges):
                    start = qualityValueChanges.index[i - 1]
                    end = qualityValueChanges.index[i]
                    duration = batch["time"].loc[end] - batch["time"].loc[start]
                    normalize = duration / batchSize
                    averageQuality += batch["quality"].loc[start] * normalize
                    i += 1

                # last change to end
                lastChange = qualityValueChanges.index[-1]
                endTime = batch["time"].iloc[-1]
                duration = endTime - batch["time"].loc[lastChange]
                normalize = duration / batchSize
                averageQuality += batch["quality"].iloc[-1] * normalize

                averageQualityLevel.append(averageQuality)
                averageQualityChanges.append(changes)

    return (averageQualityChanges, averageQualityLevel)


# 0 -> BW, 1 -> BF, 2 -> AQM
factorNames = ["High bandwidth", "Conservative buffer", "AQM on"]
factorCount = len(factorNames)


def parameterToFactors(params: cli.Parameters):
    return [
        -1 if params.bandwidth == 5 else 1,
        -1 if params.buffer == 20 else 1,
        -1 if not params.aqm else 1,
    ]


# scenarios = cli.getRunsForScenarios(source)
import get_ebn_scenarios
scenarios = get_ebn_scenarios.get_filtered_scenarios("ARED")

stallings = []
stallingDurations = []

qualityChanges = []
qualityLevels = []


for scenario in scenarios:
    (parameters, directories) = scenario
    factors = parameterToFactors(parameters)

    count, duration = statsStalling(parameters, directories)
    changes, levels = statsQuality(parameters, directories)

    stallings.append((factors, count))
    stallingDurations.append((factors, duration))
    qualityChanges.append((factors, changes))
    qualityLevels.append((factors, levels))


def getEffects(data, factor):
    effects = [0 for i in range(len(data[0][1]))]
    normalization = 1 / (2 ** (factorCount - 1))
    for item in data:
        factors, results = item

        for i, result in enumerate(results):
            influence = normalization * factors[factor] * result
            effects[i] += influence

    return effects


destination = f"{paths.dirPlot}/simulation/statistics"
os.makedirs(destination, exist_ok=True)
savedFigures = []


def saveFigure(name: str):
    path = f"{destination}/{name}"
    savedFigures.append(path)
    print(f"saving figure {path}")
    plt.savefig(path)


# https://stackoverflow.com/questions/15033511/compute-a-confidence-interval-from-sample-data
def getConfidenceInterval(data, confidence=0.95):
    a = 1.0 * numpy.array(data)
    n = len(a)
    mean, standardError = numpy.mean(a), scipy.stats.sem(a)
    height = standardError * scipy.stats.t.ppf((1 + confidence) / 2.0, n - 1)

    return mean, height


# https://stackoverflow.com/questions/59747313/how-can-i-plot-a-confidence-interval-in-python
def plotConfidenceInterval(x, ci: tuple[int, int]):
    mean, height = ci
    plt.bar(x, mean)
    # https://stackoverflow.com/questions/18434492/matplotlib-errorbar-caps-missing
    plt.errorbar(
        x,
        mean,
        yerr=height,
        color="black",
        capsize=20,
        elinewidth=2,
        markeredgewidth=2,
    )


# https://stackoverflow.com/questions/10369681/how-to-plot-bar-graphs-with-same-x-coordinates-side-by-side-dodged
def plotConfidenceIntervalMultiple(
    x, axes: list[Axes], cis: list[tuple[int, int]], width: float
):
    alphas = numpy.linspace(1, 0, len(axes) + 1)
    for i, (mean, height) in enumerate(cis):
        axes[i].bar(x + i * width, mean, width=width, alpha=alphas[i])
        # https://stackoverflow.com/questions/18434492/matplotlib-errorbar-caps-missing
        axes[i].errorbar(
            x + i * width,
            mean,
            yerr=height,
            color="black",
            capsize=width * 100 / 2,
            elinewidth=2,
            markeredgewidth=2,
        )


# input is label + data, name is filename
def plotStatistic(name: str, input: list[tuple[str, list]]):
    fig = plt.figure(figsize=(16 / 9 * 4, 4))
    ax0 = fig.subplots()
    ax1 = ax0.twinx()

    axes = [ax0, ax1]

    for i, (label, _) in enumerate(input):
        axes[i].set_ylabel(label)

    barWidth = 0.4

    for factor in range(factorCount):
        effects = [getEffects(d, factor) for _, d in input]
        cis = [getConfidenceInterval(e) for e in effects]
        plotConfidenceIntervalMultiple(factor, axes, cis, barWidth)

        for i, (mean, height) in enumerate(cis):
            print(f"Effect {factorNames[factor]} on {input[i][0]}: {mean}, CI {height}")

    plt.xticks([i + barWidth / 2 for i in range(3)], factorNames)

    for ax in axes:
        # https://stackoverflow.com/questions/44864633/pythonic-way-to-find-maximum-absolute-value-of-list
        # python can do weird shit sometimes lol
        lim = abs(max(ax.get_ylim(), key=abs)) * 1.05
        ax.set_ylim(-lim, lim)

    saveFigure(f"{name}.png")
    plt.close()


plotStatistic(
    "qualityChange",
    [
        ("Quality change [#]", qualityChanges),
        ("Quality level [resolution steps]", qualityLevels),
    ],
)
print("\n----\n")
plotStatistic(
    "stalling",
    [("Stalling [#]", stallings), ("Stalling duration [s]", stallingDurations)],
)

# clean up untouched files
for file in Path(destination).rglob("*png"):
    if file.as_posix() not in savedFigures:
        os.remove(file)
