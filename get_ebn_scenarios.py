import read_cli as cli
import argparse
from pathlib import Path

def ared_filter(parameters):
    if (
        parameters.aqm == "ARED"
        and parameters.aredBufferCapacity == 240000
        and parameters.aredMinTh == 50000
        and parameters.aredMaxTh == 150000
        and parameters.aredMaxP == 0.02
    ):
        return True

def droptail_filter(parameters):
    if (
        parameters.aqm =="DROPTAIL"
        and parameters.droptailBufferCapacity == 240000
        and parameters.routerAbrScheme == "NONE"
        and parameters.clientAbrScheme == "BUFFER"
    ):
        return True

def codel_filter(parameters):
    if (
        parameters.aqm == "CODEL"
        and parameters.codelBufferCapacity == 240000
        and parameters.codelInterval == 100
        and parameters.codelTarget == 5
    ):
        return True

def pie_filter(parameters):
    if (
        parameters.aqm == "PIE"
        and parameters.pieBufferCapacity == 240000
        and parameters.pieQdelay == 15
        and parameters.pieMaxBurst == 150
    ):
        return True

def morais_filter(parameters):
    if (
        parameters.aqm == "MORAIS"
        and int(parameters.moraisBufferCapacity) == 240000
        and int(parameters.moraisMinTh) == 20
        and int(parameters.moraisMaxTh) == 100
    ):
        return True
    
def all_filter(p):
    return ared_filter(p) or droptail_filter(p) or codel_filter(p) or pie_filter(p) or morais_filter(p)

def ebn_filter(parameters):
    if (
        parameters.routerAbrScheme != "NONE"
        and (
            parameters.ebnCooldown == 2
            and parameters.ebnMinTh == 0.3
            and parameters.ebnMaxTh == 0.8
        )
        or parameters.routerAbrScheme == "NONE"
    ):
        return True

def get_filtered_scenarios(aqm):
    # Fetch all scenarios
    scenarios: list[tuple[cli.Parameters, list[Path]]] = cli.getRunsForScenarios("replicateDelete")

    if aqm == "ARED":
        aqm_filter = ared_filter
    elif aqm == "CODEL":
        aqm_filter = codel_filter
    elif aqm == "PIE":
        aqm_filter = pie_filter
    elif aqm == "MORAIS":
        aqm_filter = morais_filter
    elif aqm == "DROPTAIL":
        aqm_filter = droptail_filter
    elif aqm == "ALL":
        aqm_filter = all_filter

    # Iterate over all scenario directories
    filtered_scenarios = []
    for scenario_tuple in scenarios:
        parameters = scenario_tuple[0]
        # == Filter scenarios ==
        # Global
        if (
            parameters.crosstraffic == True
            and (
                aqm_filter(parameters) and ebn_filter(parameters)
                or droptail_filter(parameters)
            )
        ):
            filtered_scenarios.append(scenario_tuple)

    counts = {"ared": 0, "droptail": 0, "codel": 0, "pie": 0, "morais": 0}
    for t in filtered_scenarios:
        counts[t[0].aqm.lower()] += 1
        print(t[0])
    print("Number of scenarios: " + str(len(filtered_scenarios)))
    print(counts)
    return filtered_scenarios
        
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("aqm")
    args = parser.parse_args()
    get_filtered_scenarios(args.aqm.upper())
        
