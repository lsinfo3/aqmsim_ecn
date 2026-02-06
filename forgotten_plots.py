# TODO: raw bandwidth, latency and "packet loss" all make absolutely zero sense


# i dont think latency how it is implemented here makes any sense
# cause sure we queue 1000 packets at second 0 and the last gets served at second 1
# but is 1s really the latency for the 1000th packet then?
def qosLatency(name, df: pandas.DataFrame):
    # only successfully transmitted packets
    packets = df[(df["handled"] == True) & (df["dropped"] == False)]

    latency = numpy.subtract(packets["timeResponse"], packets["timeRequest"])

    plt.figure()
    plt.step(packets["timeResponse"], latency, where="post")
    saveFigure(f"{destination}/{name}_latency.png")
    plt.close()


# ignoring last packet for bandwidth measurement
# either skip first or last but it doesnt really matter with the millions of packets
def qosBandwidth(name, df: pandas.DataFrame):
    # only successfully transmitted packets
    packets = df[(df["handled"] == True) & (df["dropped"] == False)]

    # intervals has n-1 items
    # to match the bandwidths on packet timers
    # we need to ignore the first size otherwise the interval for "burst end"
    # gets matched to a full packet
    # for time we arbitrarily choose start time, skipping last element
    intervals = numpy.diff(packets["timeResponse"])
    bandwidth = numpy.divide(packets["size"][1:], intervals)

    plt.figure()
    plt.step(packets["timeResponse"][:-1], bandwidth, where="post")
    saveFigure(f"{destination}/{name}_bandwidth.png")
    plt.close()


# downloads
if os.path.exists(f"{source}/download_process_logs_activeProcesses.parquet"):
    df = pandas.read_parquet(f"{source}/download_process_logs.parquet")
    plt.figure()
    plt.step(df["time"], df["active"], where="post")
    saveFigure(f"{destination}/download_process.png")
    plt.close()


# same as above just with messages instead of packets because that requires a LOT less processing
def plotQosThroughputMessages(name, df: pandas.DataFrame):
    # only successfully transmitted messages
    df = df[df["end"] != -1]

    throughput = df["size"].sum() / params.duration
    throughputRatio = 100 * throughput / (params.bandwidth * 10**6)
    print(f"{name}: average throughput {throughput:.0f} Bps, ratio {throughputRatio}%")

    lastTime = df["end"].max()
    maxTime = lastTime - (lastTime % smoothLarge)

    # remove non-complete smoothing intervals
    df = df[df["end"] < maxTime]
    df["time"] = pandas.to_datetime(df["end"], unit="s")
    if len(df.index) == 0:
        print(f"{name} is empty or incomplete interval, skipping smoothed plot")
        return

    # pick only time and size so we can sum up size only after resampling
    packets: pandas.DataFrame = df[["time", "size"]]

    # small = packets.resample(rule=f"{smoothSmall}s", on="time", closed="right").sum()
    # small["size"] = (small["size"] / smoothSmall) / 10**6
    # small.index = small.index.astype("int64") / 10**9

    medium = packets.resample(rule=f"{smoothMedium}s", on="time", closed="right").sum()
    medium["size"] = (medium["size"] / smoothMedium) / 10**6
    medium.index = medium.index.astype("int64") / 10**9

    large = packets.resample(rule=f"{smoothLarge}s", on="time", closed="right").sum()
    large["size"] = (large["size"] / smoothLarge) / 10**6
    large.index = large.index.astype("int64") / 10**9

    plt.figure()
    plt.xlabel("Simulation time [s]")
    plt.ylabel("Total throughput [MB/s]")
    plt.ylim(top=params.bandwidth * 2.5)

    plt.hlines(params.bandwidth, 0, params.duration, color="black", linewidth=2)
    plt.stairs(
        large["size"],
        large.index.union([maxTime]),
        baseline=None,
        color="red",
        linewidth=4,
    )
    plt.stairs(
        medium["size"],
        medium.index.union([maxTime]),
        baseline=None,
        color="green",
        linewidth=2,
    )
    # plt.stairs(
    #     small["size"],
    #     small.index.union([maxTime]),
    #     baseline=None,
    #     color="blue",
    #     linewidth=1,
    # )
    plt.ylim(bottom=0)
    saveFigure(f"{name}_throughput.png")
    plt.close()

    return throughputRatio
