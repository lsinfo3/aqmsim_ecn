import hashlib
import os
import subprocess
from tqdm import tqdm
from concurrent.futures import ThreadPoolExecutor, as_completed

RESULTS_DIR = "results/data_simulation/replicateDelete"
MAX_JOBS = 8

os.makedirs(RESULTS_DIR, exist_ok=True)

duration = 600
runs = 30
routerDelay = 20  # milliseconds
batchMeans = False
mtu = 1294

def sha1_hash(s):
    return hashlib.sha1(s.encode()).hexdigest()

def run_scenario(scenario_id, extra_args):
    scenario_hash = sha1_hash(scenario_id + "\n") # \n for backwards compatibility with bash script, because echo pipe adds newline
    outdir = os.path.join(RESULTS_DIR, scenario_hash)

    done_file = os.path.join(outdir, ".done")
    if os.path.isfile(done_file):
        tqdm.write(f"✔ Skipping done: {scenario_id}")
        return

    os.makedirs(outdir, exist_ok=True)
    tqdm.write(f"▶ Running: {scenario_id}")

    # Run simulation
    proc = subprocess.Popen(
        ["python3", "-u", "simulation/main.py", "--outputDir", outdir] + extra_args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True
    )

    # Print each stdout line as it arrives
    for line in proc.stdout:
        tqdm.write(line.rstrip())

    proc.wait()
    if proc.returncode == 0:
        open(done_file, "w").close()

def generate_scenarios():
    scenarios = []

    for buffer in [20]:
        for baseBandwidth in [0.5]:
            for crosstraffic in [True, False]:
                bandwidth = baseBandwidth * 10 if crosstraffic else baseBandwidth
                for factor in [1.0, 1.2, 1.5, 3.0]:
                    bdp = bandwidth * 1_000_000 * (routerDelay * 0.001 * 2)
                    aqmBufferCapacity = bdp * factor

                    # === DROPTAIL ===
                    scenario_id = f"aqm=DROPTAIL bf={buffer} bw={bandwidth} ct={crosstraffic} cap={aqmBufferCapacity}"
                    extra_args = [
                        "-r", str(runs), "-d", str(duration), "-bm", str(batchMeans),
                        "-bf", str(buffer), "-bw", str(bandwidth), "-aqm", "DROPTAIL",
                        "-ct", str(crosstraffic),
                        "--droptailBufferCapacity", str(aqmBufferCapacity)
                    ]
                    scenarios.append((scenario_id, extra_args))

                    # === PIE ===
                    for pieQdelay in [10, 15, 20]:
                        for pieMaxBurst in [100, 150, 200]:
                            scenario_id = (f"aqm=PIE bf={buffer} bw={bandwidth} ct={crosstraffic} "
                                           f"cap={aqmBufferCapacity} qd={pieQdelay} mb={pieMaxBurst}")
                            extra_args = [
                                "-r", str(runs), "-d", str(duration), "-bm", str(batchMeans),
                                "-bf", str(buffer), "-bw", str(bandwidth), "-aqm", "PIE",
                                "-ct", str(crosstraffic),
                                "--pieQdelay", str(pieQdelay),
                                "--pieMaxBurst", str(pieMaxBurst),
                                "--pieBufferCapacity", str(aqmBufferCapacity)
                            ]
                            scenarios.append((scenario_id, extra_args))

                    # === CODEL ===
                    for codelTarget in [2, 5, 10]:
                        for codelInterval in [100, 150, 200]:
                            scenario_id = (f"aqm=CODEL bf={buffer} bw={bandwidth} ct={crosstraffic} "
                                           f"cap={aqmBufferCapacity} codt={codelTarget} codi={codelInterval}")
                            extra_args = [
                                "-r", str(runs), "-d", str(duration), "-bm", str(batchMeans),
                                "-bf", str(buffer), "-bw", str(bandwidth), "-aqm", "CODEL",
                                "-ct", str(crosstraffic),
                                "--codelTarget", str(codelTarget),
                                "--codelInterval", str(codelInterval),
                                "--codelBufferCapacity", str(aqmBufferCapacity)
                            ]
                            scenarios.append((scenario_id, extra_args))

                    # === MORAIS ===
                    for moraisMinTh in [20, 30, 50]:
                        for moraisMaxTh in [100, 150, 200]:
                            scenario_id = (f"aqm=MORAIS bf={buffer} bw={bandwidth} ct={crosstraffic} "
                                           f"cap={aqmBufferCapacity} mmin={moraisMinTh} mmax={moraisMaxTh}")
                            extra_args = [
                                "-r", str(runs), "-d", str(duration), "-bm", str(batchMeans),
                                "-bf", str(buffer), "-bw", str(bandwidth), "-aqm", "MORAIS",
                                "-ct", str(crosstraffic),
                                "--moraisMinTh", str(moraisMinTh),
                                "--moraisMaxTh", str(moraisMaxTh),
                                "--moraisBufferCapacity", str(aqmBufferCapacity)
                            ]
                            scenarios.append((scenario_id, extra_args))

                    # === ARED ===
                    delayTarget = 0.02
                    interval = 0.5
                    minTh1 = max(5*mtu, delayTarget*bandwidth*1_000_000/2)
                    minTh2 = aqmBufferCapacity / 6
                    for minTh in [minTh1, minTh2]:
                        maxTh1 = 3 * minTh
                        maxTh2 = aqmBufferCapacity
                        for maxTh in [maxTh1, maxTh2]:
                            for maxP in [0.02, 0.04]:
                                wq = 1 - 2.718281828459045**(-1/(bandwidth*1_000_000/mtu))
                                scenario_id = (
                                    f"aqm=ARED bf={buffer} bw={bandwidth} ct={crosstraffic} "
                                    f"cap={aqmBufferCapacity} adt={delayTarget} ai={interval} "
                                    f"amin={minTh} amax={maxTh} ap={maxP} aw={wq}"
                                )
                                extra_args = [
                                    "-r", str(runs), "-d", str(duration), "-bm", str(batchMeans),
                                    "-bf", str(buffer), "-bw", str(bandwidth), "-aqm", "ARED",
                                    "-ct", str(crosstraffic),
                                    "--aredBufferCapacity", str(aqmBufferCapacity),
                                    "--aredDelayTarget", str(delayTarget),
                                    "--aredInterval", str(interval),
                                    "--aredMinTh", str(minTh),
                                    "--aredMaxTh", str(maxTh),
                                    "--aredMaxP", str(maxP),
                                    "--aredWq", str(wq)
                                ]
                                scenarios.append((scenario_id, extra_args))

                    # === DROPTAIL with EBN ===
                    for routerEbnScheme in ["BUFFER"]:
                        for clientAbrScheme in ["EBN", "HYBRID"]:
                            for ebnCooldown in [2, 3]:
                                for ebnMinTh in [0.3, 0.5]:
                                    for ebnMaxTh in [0.7, 0.8]:
                                        scenario_id = (f"aqm=DROPTAIL bf={buffer} bw={bandwidth} ct={crosstraffic} "
                                                       f"cap={aqmBufferCapacity} rebn={routerEbnScheme} "
                                                       f"abr={clientAbrScheme} cd={ebnCooldown} "
                                                       f"min={ebnMinTh} max={ebnMaxTh}")
                                        extra_args = [
                                            "-r", str(runs), "-d", str(duration), "-bm", str(batchMeans),
                                            "-bf", str(buffer), "-bw", str(bandwidth), "-aqm", "DROPTAIL",
                                            "-ct", str(crosstraffic),
                                            "--droptailBufferCapacity", str(aqmBufferCapacity),
                                            "--routerEbnScheme", routerEbnScheme,
                                            "--clientAbrScheme", clientAbrScheme,
                                            "--ebnCooldown", str(ebnCooldown),
                                            "--ebnMinTh", str(ebnMinTh),
                                            "--ebnMaxTh", str(ebnMaxTh)
                                        ]
                                        scenarios.append((scenario_id, extra_args))

                    # === ARED/PIE/CODEL/MORAIS with EBN ===
                    for aqm_scheme in ["ARED", "PIE", "CODEL", "MORAIS"]:
                        # EBN parameters vary per scheme
                        routerEbnSchemes = ["BUFFER", "AQM", "AQMDROP"]
                        clientAbrSchemes = ["EBN", "HYBRID"]
                        ebnCooldowns = [2, 3]
                        ebnMinThs = [0.3, 0.5]
                        ebnMaxThs = [0.7, 0.8]

                        for routerEbnScheme in routerEbnSchemes:
                            for clientAbrScheme in clientAbrSchemes:
                                for ebnCooldown in ebnCooldowns:
                                    for ebnMinTh in ebnMinThs:
                                        for ebnMaxTh in ebnMaxThs:
                                            scenario_id = (
                                                f"aqm={aqm_scheme} bf={buffer} bw={bandwidth} "
                                                f"ct={crosstraffic} cap={aqmBufferCapacity} "
                                                f"rebn={routerEbnScheme} cabr={clientAbrScheme} "
                                                f"cd={ebnCooldown} emin={ebnMinTh} emax={ebnMaxTh}"
                                            )
                                            extra_args = [
                                                "-r", str(runs), "-d", str(duration), "-bm", str(batchMeans),
                                                "-bf", str(buffer), "-bw", str(bandwidth), "-aqm", aqm_scheme,
                                                "-ct", str(crosstraffic),
                                                "--routerEbnScheme", routerEbnScheme,
                                                "--clientAbrScheme", clientAbrScheme,
                                                "--ebnCooldown", str(ebnCooldown),
                                                "--ebnMinTh", str(ebnMinTh),
                                                "--ebnMaxTh", str(ebnMaxTh)
                                            ]
                                            # Add buffer capacity argument depending on scheme
                                            if aqm_scheme == "ARED":
                                                extra_args.append("--aredBufferCapacity")
                                            elif aqm_scheme == "PIE":
                                                extra_args.append("--pieBufferCapacity")
                                            elif aqm_scheme == "CODEL":
                                                extra_args.append("--codelBufferCapacity")
                                            elif aqm_scheme == "MORAIS":
                                                extra_args.append("--moraisBufferCapacity")
                                            extra_args.append(str(aqmBufferCapacity))
                                            scenarios.append((scenario_id, extra_args))

    return scenarios

def main():
    scenarios = generate_scenarios()

    with tqdm(total = len(scenarios), position=0) as pbar:
        with ThreadPoolExecutor(max_workers=MAX_JOBS) as executor:
            futures = [executor.submit(run_scenario, sid, args) for sid, args in scenarios]
            for i, future in enumerate(as_completed(futures), 1):
                future.result()
                pbar.update(1)

if __name__ == "__main__":
    main()
