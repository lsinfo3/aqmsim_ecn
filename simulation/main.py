from server import Server
from simulator import *
from router import *
from stream import *
import cli
from timeit import default_timer as timer
from crosstraffic import *
import paths

# for manual downloads and multiple streams
# os.makedirs(f"{cli.dirScenario}/downloads", exist_ok=True)
# os.makedirs(f"{cli.dirScenario}/streams", exist_ok=True)
# downloads = [
#     Download(
#         f"downloads/download{i}",
#         router,
#         downloadServer,
#         # should keep this busy for the entire runtime
#         constants.routerBandwidth * cli.duration,
#         # delay=i * 0.5 * constants.second,
#     )
#     for i in range(0)
# ]

# streams = [
#     Stream(f"streams/stream{i}", router, streamServer, paths.fileFrameTrace)
#     for i in range(1)
# ]

for i in range(cli.runs):
    print(f"{cli.parameters['shorthand']}, run {i}: Starting")

    simulator.reset()

    # NEW: Choose between new aqm schemes
    aqm = ActiveQueueManagement()
    if cli.aqm == "DROPTAIL":
        aqm = AqmDropTail()
    elif cli.aqm == "ARED":
        aqm = AqmAred()
    elif cli.aqm == "PIE":
        aqm = AqmPIE()
    elif cli.aqm == "CODEL":
        aqm = AqmCoDel()
    elif cli.aqm == "MORAIS":
        aqm = AqmMorais()

    # NEW: choose router side abr scheme
    if cli.routerEbnScheme == "NONE":
        router = Router("router", aqm)
    elif cli.routerEbnScheme == "BUFFER":
        router = RouterBufferBasedABR("router", aqm)
    elif cli.routerEbnScheme == "AQM":
        router = RouterAQMBasedABR("router", aqm)
    elif cli.routerEbnScheme == "AQMDROP":
        router = RouterAQMBasedABRWithDrop("router", aqm)

    downloadServer = Server("download_server", router)
    streamServer = Server("stream_server", router)

    # NEW: choose client side abr scheme
    if cli.clientAbrScheme == "BUFFER":
        stream = Stream("stream", router, streamServer, paths.fileFrameTrace)
    elif cli.clientAbrScheme == "EBN":
        stream = RequestBasedABRStream("stream", router, streamServer, paths.fileFrameTrace)
    elif cli.clientAbrScheme == "HYBRID":
        stream = HybridABRStream("stream", router, streamServer, paths.fileFrameTrace)

    if cli.crosstraffic:
        steady = CrosstrafficSteady("traffic_steady", router, downloadServer)
        bursty = CrosstrafficBursty("traffic_bursty", router, downloadServer)

    processes: list[Process] = [
        router,
        downloadServer,
        streamServer,
        stream
    ]

    if cli.crosstraffic:
        processes.append(steady)
        processes.append(bursty)

    start = timer()

    simulator.simulate(cli.duration)
    end = timer()
    print(
        f"{cli.parameters['shorthand']}, run {i}: Simulated {simulator.time}s in {end-start:.2f}s"
    )

    simulator.saveLogs()

# same cleanup as for visualize
simulator.cleanUntouchedLogs()
