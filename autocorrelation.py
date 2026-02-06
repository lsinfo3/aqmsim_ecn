# https://stackoverflow.com/questions/643699/how-can-i-use-numpy-correlate-to-do-autocorrelation
# version 5, seems readable and correct?
# for batch means batch size
import pandas
import numpy
import read_cli as cli

source = "batchMeans"
transientCutoff = 300


def autocorrelation(x, lags):
    """numpy.correlate, non partial"""
    mean = x.mean()
    var = numpy.var(x)
    xp = x - mean
    corr = numpy.correlate(xp, xp, "full")[len(x) - 1 :] / var / len(x)

    return corr[: len(lags)]


scenarios = cli.getRunsForScenarios(source)
for scenario in scenarios:
    (parameters, directories) = scenario
    if not directories:
        continue

    df = pandas.read_parquet(f"{directories[0]}/stream_logs_periodicBuffer.parquet")
    result = autocorrelation(df["buffer"], range(parameters.duration * 10))

    # TODO: we consider 0.2 autocorrelation as close to zero because buffer is controlled to stay relatively constant
    # so I think thats pretty fair, but still a bit scuffed nonetheless
    lowCorr = result[result < 0.2]
    print(f"batchSize for {parameters.shorthand}: {(len(result) - len(lowCorr))/10}s")
