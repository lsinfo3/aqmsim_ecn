import argparse
import os
import json
import paths
import platform
import math

# utility for easy conversions
thousand = 10**3
million = 10**6
billion = 10**9

second = 1
minute = 60 * second
hour = 60 * minute
day = 24 * hour
millisecond = second / 1000

def parametersToShorthand(parameters, param_names):
    shorthand = ""
    i = 0
    for parameter in parameters:
        shorthand += param_names[i]
        if isinstance(parameter, float):
            parameter = round(parameter, 4)
        shorthand += f"{parameter}"
        if i != len(parameters) - 1:
            shorthand += "_"
        i += 1
    return shorthand

def str2bool(l):
    if isinstance(l, str):
        v: str = l[0]
        if v.lower() in ("yes", "true", "t", "y", "1"):
            return True
        elif v.lower() in ("no", "false", "f", "n", "0"):
            return False
    raise argparse.ArgumentTypeError("Boolean value expected.")


parser = argparse.ArgumentParser(
    description="Simulates video streaming over TCP with crosstraffic",
)

parser.add_argument( "-a", "--affinity", type=int, help="Core affinity for multiple instances")
parser.add_argument( "-s", "--seed", type=int, help="Seed for random generator", default=13123151)
parser.add_argument( "-bm", "--batchMeans", type=str2bool, help="Batch-Mean if true, Replicate Delete if false", default=True)
parser.add_argument( "-d", "--duration", type=int, help="Duration (Simulation time) in seconds", default=120)
parser.add_argument( "-r", "--runs", type=int, help="Number of runs", default=1)

# NOTE: all the scenario options
# maximum buffer options
# YouTube mobile (Android) with mobile data seems to target 10 initially then slowly ramps up to 30ish once you actually keep watching
# probably in an effort to reduce wasted metered data => 20s for testing, VERY volatile
# YouTube Desktop (Browser) with high quality Ethernet targets ~75s
# Netflix targeted 240s at some point https://dl.acm.org/doi/10.1145/2740070.2626296
parser.add_argument("-bf", "--buffer", type=int, help="Maximum stream buffer in seconds of playtime", choices=[20, 75, 240], default=75)
parser.add_argument("-bw", "--bandwidth", type=float, help="Maximum network bandwidth in MBps", default=5)
parser.add_argument("-aqm", "--activeQueueManagement", type=str, help="DROPTAIL, ARED, PIE, CODEL, MORAIS", choices=["DROPTAIL", "ARED", "PIE", "CODEL", "MORAIS"], default=0)
parser.add_argument("-mtu", "--maximumTransmissionUnit", type=int, default=1294)
parser.add_argument("-rd", "--routerDelay", type=float, default=20)
parser.add_argument("-ct", "--crosstraffic", type=str2bool, help="Crosstraffic ON or OFF", default=True)

# NEW: output dir
parser.add_argument("-o", "--outputDir", type=str, help="Output directory", default=None)

# NEW: Adaptation Requests
parser.add_argument("-cabr", "--clientAbrScheme", type=str, help="BUFFER, EBN, HYBRID", choices=["BUFFER", "EBN", "HYBRID"], default="BUFFER")
parser.add_argument("-rebn", "--routerEbnScheme", type=str, help="NONE, BUFFER, AQM, AQMDROP", choices=["NONE", "BUFFER", "AQM", "AQMDROP"], default="NONE")
parser.add_argument("-acd", "--ebnCooldown", type=float, help="Cooldown for Adaptation Requests in seconds", default=1.0)
parser.add_argument("-armin", "--ebnMinTh", type=float, help="Minimum Buffer Threshold for Adaptation Requests", default = 0.3)
parser.add_argument("-armax", "--ebnMaxTh", type=float, help="Maximum Buffer Threshold for Adaptation Requests", default = 0.8)

# NEW: AQM parameters
# DROPTAIL
parser.add_argument("-dbc", "--droptailBufferCapacity", type=float, default=None)
# ARED
parser.add_argument("-adt",  "--aredDelayTarget", type=float, default=None)
parser.add_argument("-amin", "--aredMinTh", type=float, default=None)
parser.add_argument("-amax", "--aredMaxTh", type=float, default=None)
parser.add_argument("-aw",   "--aredWq", type=float, default=None)
parser.add_argument("-amp",  "--aredMaxP", type=float, default=None)
parser.add_argument("-ai",   "--aredInterval", type=float, default=None)
parser.add_argument("-at",   "--aredTarget", type=float, default=None)
parser.add_argument("-aa",   "--aredAlpha", type=float, default=None)
parser.add_argument("-ab",   "--aredBeta", type=float, default=None)
parser.add_argument("-abc",  "--aredBufferCapacity", type=float, default=None)
# PIE
parser.add_argument("-pqd", "--pieQdelay", type=float, default=15) # milliseconds
parser.add_argument("-pmb", "--pieMaxBurst", type=float, default=150) # milliseconds
parser.add_argument("-pbc", "--pieBufferCapacity", type=float, default=None)
# CoDel
parser.add_argument("-cdt", "--codelTarget", type=float, default=5) # milliseconds
parser.add_argument("-cdi", "--codelInterval", type=float, default=100) # milliseconds
parser.add_argument("-cbc", "--codelBufferCapacity", type=float, default=None)
# Morais
parser.add_argument("-mmin", "--moraisMinTh", type=float, default=20) # milliseconds
parser.add_argument("-mmax", "--moraisMaxTh", type=float, default=100) # milliseconds
parser.add_argument("-mbc", "--moraisBufferCapacity", type=float, default=None)

args = parser.parse_args()
affinity: int = args.affinity
# Set affinity
# TODO: does not work on Windows
if affinity is not None:
    if platform.system() == "Linux":
        os.sched_setaffinity(0, {affinity})
    else:
        print(f"cannot set affinity on Windows")

seed: int = args.seed
batchMeans: bool = args.batchMeans
duration: int = args.duration
runs: int = args.runs
buffer: int = args.buffer
bandwidth: float = args.bandwidth
aqm: int = args.activeQueueManagement
mtu: int = args.maximumTransmissionUnit
crosstraffic: bool = args.crosstraffic
routerDelay: float = args.routerDelay

# NEW: Adaptation Requests
clientAbrScheme = args.clientAbrScheme
routerEbnScheme = args.routerEbnScheme
ebnCooldown = args.ebnCooldown
ebnMinTh = args.ebnMinTh
ebnMaxTh = args.ebnMaxTh

# NEW: AQMs
# Derive default aqm parameters
bdp = bandwidth * million * (routerDelay * millisecond * 2)
# DROPTAIL
droptailBufferCapacity : float = args.droptailBufferCapacity if args.droptailBufferCapacity is not None else bdp * 1.2
droptailParameters = [droptailBufferCapacity]
# ARED
aredDelayTarget     : float = args.aredDelayTarget    if args.aredDelayTarget    is not None else 20
aredMinTh           : float = args.aredMinTh          if args.aredMinTh          is not None else max(5 * mtu, aredDelayTarget * millisecond * bandwidth * million / 2)
aredMaxTh           : float = args.aredMaxTh          if args.aredMaxTh          is not None else 3 * aredMinTh
aredWq              : float = args.aredWq             if args.aredWq             is not None else 1 - math.e ** (-1 / (bandwidth * million / mtu))
aredMaxP            : float = args.aredMaxP           if args.aredMaxP           is not None else 1 / 50
aredInterval        : float = args.aredInterval       if args.aredInterval       is not None else 0.5
aredTarget          : float = args.aredTarget         if args.aredTarget         is not None else aredMinTh + 0.5 * (aredMaxTh - aredMinTh)
aredAlpha           : float = args.aredAlpha          if args.aredAlpha          is not None else min(0.01, aredMaxP / 4)
aredBeta            : float = args.aredBeta           if args.aredBeta           is not None else 0.9
aredBufferCapacity  : float = args.aredBufferCapacity if args.aredBufferCapacity is not None else max(aredMaxTh, bdp * 2)
aredParameters = [aredBufferCapacity, aredDelayTarget, aredMinTh, aredMaxTh, aredWq, aredMaxP, aredInterval, aredTarget, aredAlpha, aredBeta]
# PIE
pieQdelay: float = args.pieQdelay
pieMaxBurst: float = args.pieMaxBurst
pieBufferCapacity: float = args.pieBufferCapacity if args.pieBufferCapacity is not None else aredBufferCapacity
pieParameters = [pieQdelay, pieMaxBurst, pieBufferCapacity]
# CoDel
codelTarget: float = args.codelTarget
codelInterval: float = args.codelInterval
codelBufferCapacity: float = args.codelBufferCapacity if args.codelBufferCapacity is not None else aredBufferCapacity
codelParameters = [codelTarget, codelInterval, codelBufferCapacity]
# Morais
moraisMinTh: float = args.moraisMinTh
moraisMaxTh: float = args.moraisMaxTh
moraisBufferCapacity: float = args.moraisBufferCapacity if args.moraisBufferCapacity is not None else aredBufferCapacity
moraisParameters = [moraisMinTh, moraisMaxTh, moraisBufferCapacity]

shorthand = f"s{seed}_d{duration}_bf{buffer}_bw{bandwidth}_ct{crosstraffic}_aqm{aqm}"

if routerEbnScheme != "NONE":
    shorthand += f"_ebn{routerEbnScheme}_ebnMin{ebnMinTh}_ebnMax{ebnMaxTh}"
if clientAbrScheme != "BUFFER":
    shorthand += f"_abr{clientAbrScheme}_cooldown{ebnCooldown}"

if aqm == "DROPTAIL":
    param_names = ["buffCap"]
    shorthand += "_" + parametersToShorthand(droptailParameters, param_names)
elif aqm == "ARED":
    param_names = ["buffCap", "dt", "minTh", "maxTh", "Wq", "maxP", "i", "t", "a", "b"]
    shorthand += "_" + parametersToShorthand(aredParameters, param_names)
elif aqm == "PIE":
    param_names = ["qd", "maxb", "buffCap"]
    shorthand += "_" + parametersToShorthand(pieParameters, param_names)
elif aqm == "CODEL":
    param_names = ["t", "i", "buffCap"]
    shorthand += "_" + parametersToShorthand(codelParameters, param_names)
elif aqm == "MORAIS":
    param_names = ["minTh", "maxTh", "buffCap"]
    shorthand += "_" + parametersToShorthand(moraisParameters, param_names)

parameters = {
    "shorthand": shorthand,
    "batchMeans": batchMeans,
    "seed": seed,
    "duration": duration,
    "buffer": buffer,
    "bandwidth": bandwidth,
    "aqm": aqm,
    "mtu": mtu,
    "crosstraffic": crosstraffic,
    "routerDelay": routerDelay,
    "droptailBufferCapacity": droptailBufferCapacity,
    "aredDelayTarget": aredDelayTarget,
    "aredMinTh": aredMinTh,
    "aredMaxTh": aredMaxTh,
    "aredWq": aredWq,
    "aredMaxP": aredMaxP,
    "aredInterval": aredInterval,
    "aredTarget": aredTarget,
    "aredAlpha": aredAlpha,
    "aredBeta": aredBeta,
    "aredBufferCapacity": aredBufferCapacity,
    "pieQdelay" : pieQdelay,
    "pieMaxBurst": pieMaxBurst,
    "pieBufferCapacity" : pieBufferCapacity,
    "codelTarget" : codelTarget,
    "codelInterval" : codelInterval,
    "codelBufferCapacity" : codelBufferCapacity,
    "moraisMinTh" : moraisMinTh,
    "moraisMaxTh" : moraisMaxTh,
    "moraisBufferCapacity" : moraisBufferCapacity,
    "clientAbrScheme": clientAbrScheme,
    "routerAbrScheme": routerEbnScheme,
    "ebnCooldown": ebnCooldown,
    "ebnMinTh": ebnMinTh,
    "ebnMaxTh": ebnMaxTh,
}
print(f"CLI parameters set as {parameters}")

# NEW: output directory
dirScenario = args.outputDir
if dirScenario is None:
    dirScenario = f"{paths.dirSimulation}/{'batchMeans' if batchMeans else 'replicateDelete'}/{shorthand}"

os.makedirs(dirScenario, exist_ok=True)

# dump to json
with open(f"{dirScenario}/cli.json", "w") as file:
    json.dump(parameters, file, indent=2)
