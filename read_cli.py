import os
from pathlib import Path
import simulation.paths as paths
import json
from dataclasses import dataclass


@dataclass
class Parameters:
    batchMeans: bool  # batchMeans if true, replicateDelete if false
    shorthand: str
    seed: int
    duration: int
    buffer: int
    bandwidth: float
    aqm: str
    mtu: int
    crosstraffic: bool
    routerDelay: float
    droptailBufferCapacity: float
    aredDelayTarget: float
    aredMinTh: float
    aredMaxTh: float
    aredWq: float
    aredMaxP: float
    aredInterval: float
    aredTarget: float
    aredAlpha: float
    aredBeta: float
    aredBufferCapacity: float
    pieQdelay: float
    pieMaxBurst: float
    pieBufferCapacity: float
    codelTarget: float
    codelInterval: float
    codelBufferCapacity: float
    moraisMinTh: float
    moraisMaxTh: float
    moraisBufferCapacity: float
    clientAbrScheme: str
    routerAbrScheme: str
    ebnCooldown: int
    ebnMinTh: float
    ebnMaxTh: float

def getParameters(directory: str):
    with open(Path(f"{directory}/cli.json"), "r") as file:
        loaded = json.load(file)
        parameters = Parameters(**loaded)
        return parameters
    raise Exception(f"failed to retrieve CLI parameters from {directory}")


# https://stackoverflow.com/questions/57968829/what-is-the-fastest-way-to-check-whether-a-directory-is-empty-in-python
def dir_empty(dir_path):
    return not next(os.scandir(dir_path), None)


# "batchMeans" or "replicateDelete"
def getRunsForScenarios(subDirectory: str):
    scenarios: list[
        tuple[
            Parameters,
            list[Path],
        ]
    ] = []

    for pathScenario in sorted(Path(f"{paths.dirSimulation}/{subDirectory}").iterdir()):
        if not pathScenario.is_dir():
            print(f"{pathScenario} not scenario dir")
            continue

        parameters = getParameters(pathScenario)

        directories = []
    
        for directoryRun in sorted(pathScenario.iterdir()):
            if "cli.json" in directoryRun.name or ".done" in directoryRun.name:
                continue
            if not directoryRun.is_dir():
                print(f"{directoryRun} not run dir")
                continue
            if dir_empty(directoryRun):
                print(f"{directoryRun} empty run dir")
                continue

        directories.append(directoryRun)

        if directories:
            scenarios.append((parameters, directories))

    return scenarios
