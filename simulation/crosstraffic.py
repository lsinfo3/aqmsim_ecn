from download import *


class Crosstraffic(Process):
    router: Router
    server: Node
    # list of all past and current instances
    instances: list[Download]

    def __init__(self, name, router, server):
        super().__init__(name)
        self.router = router
        self.server = server

        self.instances = []

    # instead of saving thousand of small files, group then save as one big file
    def saveLogs(self):
        super().saveLogs()

        packetLogs = []
        messageLogs = []
        for instance in self.instances:
            ip = instance.client.ip
            # destructure the server logged packets to the individual clients
            if ip in instance.server.qosPackets:
                qosPackets = self.server.qosPackets[ip]
                sequenceNumbers = list(qosPackets.keys())

                df = pandas.DataFrame([p.__dict__ for p in qosPackets.values()])
                df["sequenceNumber"] = sequenceNumbers
                df["name"] = instance.client.name
                packetLogs.append(df)

            messages = instance.client.qosMessages
            messageIds = list(messages.keys())
            df = pandas.DataFrame(
                [m.__dict__ for m in messages.values()], index=messageIds
            )
            df.index.name = "messsageId"
            df["name"] = instance.client.name

            if len(df.index) > 0:
                messageLogs.append(df)

        if packetLogs:
            df = pandas.concat(packetLogs)
            df = df.reindex()
            df.index.name = "index"
            simulator.saveLog(df, f"{self.name}_packets")
        if messageLogs:
            df = pandas.concat(messageLogs)
            df.index.name = "messageId"
            simulator.saveLog(df, f"{self.name}_messages")


# few, long running "downloads"
# # exponentially distributed start intervals with onstant volume each
class CrosstrafficSteady(Crosstraffic):

    # rng generator (optionally seeded)
    generator: random.Generator

    def __init__(self, name, router, server):
        super().__init__(name, router, server)

        self.generator = random.default_rng(simulator.seed)

        # delay start of crosstraffic
        start = simulator.time + self.getInterval()
        self.enqueue(Event(start))

    def getInterval(self):
        return self.generator.exponential(constants.trafficSteadyInterval)

    def process(self, event):
        self.enqueue(Event(simulator.time + self.getInterval()))

        name = f"traffic_steady/steady{len(self.instances)}"
        volume = constants.trafficSteadyVolume

        download = Download(name, self.router, self.server, volume).disableLogs()
        self.instances.append(download)

        # TODO: log active downloads and also for each the remaining volume
        # then visualize in a kind of layered step plot with fill and the number of active downloads in one plot


# many, short but bursty "website loads"
# with several parallel connections for each burst
# exponentially distributed interval with normal distributed total volume
# split into normal distributed number of requests with equal size
# TODO: I pulled those distributions out of my ass
# but exp IAT is usually decent and normal distributed should work reasonably fine for size/request count
class CrosstrafficBursty(Crosstraffic):
    # rng generator (optionally seeded)
    generator: random.Generator

    def __init__(self, name, router, server):
        super().__init__(name, router, server)

        self.generator = random.default_rng(simulator.seed)

        # delay start of crosstraffic
        start = simulator.time + self.getInterval()
        self.enqueue(Event(start))

    def getInterval(self):
        return self.generator.exponential(constants.trafficBurstyInterval)

    def getCount(self):
        loc = constants.trafficBurstyCountMean
        scale = constants.trafficBurstyCountStd
        # at least one request per burst
        return max(1, int(self.generator.normal(loc, scale)))

    def getVolume(self):
        loc = constants.trafficBurstyVolumeMean
        scale = constants.trafficBurstyVolumeStd
        # at least one full packet per request
        return max(constants.mtu, int(self.generator.normal(loc, scale)))

    def process(self, event):
        self.enqueue(Event(simulator.time + self.getInterval()))

        count = self.getCount()
        start = len(self.instances)

        bursts = [
            Download(
                f"traffic_bursty/burst{i}", self.router, self.server, self.getVolume()
            ).disableLogs()
            for i in range(start, start + count)
        ]

        self.instances.extend(bursts)
