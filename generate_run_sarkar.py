import numpy.random as random
import numpy
import numpy.typing
import pandas
import os
from timeit import default_timer as timer
import simulation.paths as paths

pathRun = f"{paths.dirRun}/paper_sarkar"
os.makedirs(pathRun, exist_ok=True)

# generator for consistency across machines, arbitrary number
generator = random.default_rng(2766490917)


# NOTE: Algorithm and parameters taken with modification from
# Modeling Full-Length Video Using Markov-Modulated Gamma-Based Framework
# by Sarkar et al
# https://ieeexplore.ieee.org/document/1224462 journal
# https://ieeexplore.ieee.org/document/965919 paper
# the paper generates values in bit, as the offset u is a "constant number of bits"

nFrames = 30 * 60 * 60 * 30  # number of frames to generate, here 30m@30fps
nStates = 7  # number of states per frame type, from paper
# state transition array, values from paper Table II
pA = numpy.array(
    [
        [0.95, 0.03, 0.01, 0.01, 0, 0, 0],
        [0.02, 0.89, 0.08, 0.01, 0, 0, 0],
        [0.01, 0.03, 0.79, 0.15, 0.02, 0, 0],
        [0, 0.01, 0.08, 0.77, 0.13, 0.01, 0],
        [0, 0, 0.01, 0.21, 0.65, 0.12, 0.01],
        [0, 0, 0, 0.02, 0.24, 0.61, 0.13],
        [0, 0, 0, 0, 0.02, 0.25, 0.73],
    ]
)
# values from paper Table I
# R = {I, B, P } (frame types)
# S = {i | i \in N0 and i < nStates} aka all the state indices
rsMatrixType = numpy.typing.NDArray[numpy.float64]
# RxS matrix for gamma offset u
offset = numpy.array(
    [
        [10824, 38, 103],
        [18157, 72, 2813],
        [19717, 203, 4704],
        [22355, 500, 6662],
        [25005, 868, 8769],
        [26222, 1563, 11675],
        [29891, 4128, 15274],
    ]
)
# RxS matrix for gamma mean mu
mu = numpy.array(
    [
        [19794.18, 555.11, 2989.74],
        [23583.11, 1107.36, 4969.10],
        [26562.41, 2157.11, 7211.88],
        [28954.57, 3753.84, 9399.43],
        [31574.16, 5905.07, 12292.38],
        [35222.84, 8720.97, 15921.50],
        [40294.68, 13427.61, 21236.11],
    ]
)
# RxS matrix for gamma standard deviation sigma
sigma = numpy.array(
    [
        [2111.30, 470.91, 988.49],
        [1933.77, 795.84, 1059.29],
        [2205.68, 1151.20, 1116.18],
        [2116.28, 1566.81, 1329.58],
        [2765.58, 2050.99, 1791.43],
        [3271.03, 2610.28, 2166.74],
        [4353.22, 4148.17, 3958.19],
    ]
)
# calculate alpha and beta from mu and sigma
# RxS matrix for gamma alpha, calculated as alpha = mu² / sigma
alpha = numpy.array(
    [[mu[s, f] ** 2 / sigma[s, f] for f in range(0, 3)] for s in range(0, nStates)]
)
# RxS matrix for gamma beta, calculated as beta = sigma / mu
beta = numpy.array(
    [[sigma[s, f] / mu[s, f] for f in range(0, 3)] for s in range(0, nStates)]
)


def drawGamma(a, b):
    return generator.gamma(a, 1 / b)


# ordering in the paper is I, B, P
def gopNumber(n, m, k):
    # I-Type
    if (k % n) == 0:
        return 0
    # P-Type
    elif (k % m) == 0:
        return 2
    # B-Type
    else:
        return 1


def gopString(gop: int):
    return "I" if gop == 0 else "B" if gop == 1 else "P"


# calculates the next state
# based on probability matrix p and current state s
def nextstate(s, p, nS):
    r = generator.random()
    sum = 0
    i = -1  # overcompensate for do while
    while i < nS:
        sum += p[s, i]
        i += 1
        if r < sum:
            break
    # then return last one that worked
    return i


# algorithm a from paper
# modified variable names for easier readability
# most variables are global anyways so taking them from definitions at the top
def generate_a(
    n: int,  # GOP
    m: int,  # GOP
    nFrames: int,  # number of frames
):
    state = generator.integers(0, nStates - 1)  # random initial state
    frames = []  # generated frames

    while len(frames) < nFrames:
        # https://stackoverflow.com/questions/6169217/replace-console-output-in-python
        if len(frames) % 10000 == 0:
            print(f"{len(frames)}/{nFrames}", end="\r")

        # generate one GOP at a time
        for k in range(0, n):
            type = gopNumber(n, m, k)  # 0:I, 1: P, 2: B
            f = round(
                drawGamma(alpha[state, type], beta[state, type]) + offset[state, type]
            )

            # assuming the paper uses 1080p as the default resolution (which is pretty reasonable)
            # and 720p, 480p, 360p each being approximately half the bitrate of the previous
            # https://support.google.com/youtube/answer/78358?hl=en
            # just multiply the frame sizes

            # append frame index, state, type and size to result
            frames.append((gopString(type), f, int(f / 2), int(f / 4), int(f / 8)))

        state = nextstate(state, pA, nStates)

    return frames


# algorithm a from paper, but modified to roll new state every I and P frame
# modified variable names for easier readability
# most variables are global anyways so taking them from definitions at the top
def generate_a_modified(
    n: int,  # GOP
    m: int,  # GOP
    nFrames: int,  # number of frames
):
    state = generator.integers(0, nStates - 1)  # random initial state
    frames = []  # generated frames

    while len(frames) < nFrames:
        # https://stackoverflow.com/questions/6169217/replace-console-output-in-python
        if len(frames) % 10000 == 0:
            print(f"{len(frames)}/{nFrames}", end="\r")

        # generate one GOP at a time
        for k in range(0, n):
            type = gopNumber(n, m, k)  # 0:I, 1: P, 2: B
            f = drawGamma(alpha[state, type], beta[state, type]) + offset[state, type]

            # assuming the paper uses 1080p as the default resolution (which is pretty reasonable)
            # and 720p, 480p, 360p each being approximately half the bitrate of the previous
            # https://support.google.com/youtube/answer/78358?hl=en
            # just multiply the frame sizes

            # append frame index, state, type and size to result
            frames.append((gopString(type), int(f), int(f / 2), int(f / 4), int(f / 8)))

            # randomly pick next state from pA
            # MODIFICATION: reroll every 6 frames, as original paper
            if len(frames) % 6 == 0:
                state = nextstate(state, pA, nStates)

    return frames


columns = ["type", "size8", "size4", "size2", "size1"]

start = timer()
result_6_3 = generate_a(6, 3, nFrames)
print(f"Generated (6,3) video in {timer()-start:.2f}s")
dataframe = pandas.DataFrame(result_6_3, columns=columns)
dataframe.index.rename("index", inplace=True)
dataframe.to_parquet(f"{pathRun}/generated_6_3.parquet", index=False)

start = timer()
result_150_3 = generate_a(150, 3, nFrames)
print(f"Generated (150,3) video in {timer()-start:.2f}s")
dataframe = pandas.DataFrame(result_150_3, columns=columns)
dataframe.index.rename("index", inplace=True)
dataframe.to_parquet(f"{pathRun}/generated_150_3.parquet", index=False)

start = timer()
result_modified_150_3 = generate_a_modified(150, 3, nFrames)
print(f"Generated modified (150,3) video in {timer()-start:.2f}s")
dataframe = pandas.DataFrame(result_modified_150_3, columns=columns)
dataframe.index.rename("index", inplace=True)
dataframe.to_parquet(f"{pathRun}/generated_modified_150_3.parquet", index=False)
