import glob
import pathlib
import simulation.paths as paths
import matplotlib.pyplot as plt
import pandas
import os

from matplotlib import rcParams

rcParams.update({"figure.autolayout": True, "font.size": 16, "figure.dpi": 300})


pathRun = f"{paths.dirRun}/paper_sarkar"
pathPlot = f"{paths.dirPlot}/paper_sarkar"
os.makedirs(pathPlot, exist_ok=True)


# input run bandwidth distribution
def plotBandwidth(frames: pandas.DataFrame, suffix: str):
    fps = 30
    groupSize = 15

    start = 5 * 60 * fps
    end = 25 * 60 * fps
    frames = frames.iloc[start:end]

    # group GOP and aggregate size
    frames = frames["size8"].groupby(frames.index // (fps * groupSize)).sum()

    frames = frames / (1000 * 1000)

    plt.figure()

    plt.ylabel("Video Bandwidth [Mbit/s]")
    plt.xlabel("Time [minute]")
    plt.xticks([])
    plt.yticks([])

    # cant have tick labels or we have different image aspect ratios
    # because y axes labels are different between videos
    # ticks = list(60 * min for min in range(5, 30, 5))
    # plt.xticks(ticks, [str(int(tick / 60)) for tick in ticks])

    plt.plot(frames.index * groupSize, frames / groupSize)
    plt.savefig(
        f"{pathPlot}/video_bandwidth{suffix}.png",
        bbox_inches="tight",
    )
    plt.close()


# clean up untouched files
for file in glob.glob(f"{pathRun}/*.parquet"):
    file = pathlib.Path(file).as_posix()
    suffix = file.split("generated")[-1].split(".")[0]
    df = pandas.read_parquet(file)
    plotBandwidth(df, suffix)
