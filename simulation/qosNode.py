from router import *
from simulator import *


class QosPacket:
    # packet info
    # sequence number is dict key
    messageId: int
    source: int
    destination: int
    size: int

    # qos info
    sent: float  # time in seconds
    acked: float  # time in seconds when finally acked, -1 if never
    droppedCount: int  # number of times this packet was considered dropped
    # dropped: list[float]  # timings when this packet was considered dropped

    def send(self, packet: Packet):
        self.messageId = packet.message.id
        self.source = packet.message.source
        self.destination = packet.message.destination
        self.size = packet.size

        self.sent = simulator.time
        self.acked = -1
        self.droppedCount = 0
        # self.dropped = []
        return self

    def ack(self):
        self.acked = simulator.time
        return self

    def drop(self):
        self.droppedCount += 1
        # self.dropped.append(simulator.time)
        return self


class QosMessage:
    # message id is dict key
    start: float
    end: float
    source: int
    destination: int
    size: int

    def request(
        self,
        message: Message,
    ):
        self.start = simulator.time
        self.end = -1

        self.source = message.source
        self.destination = message.destination
        self.size = message.size
        return self

    def response(self):
        self.end = simulator.time
        return self


class QosNode(Host):
    # information for destructuring the server logs about packet qos
    # into client specific packet qos, not logging to server anymore
    # https://stackoverflow.com/questions/33533148/how-do-i-type-hint-a-method-with-the-type-of-the-enclosing-class
    # would have fixed the Process/Event thing too
    server: Self | None
    ip: int

    # logging
    # [map of destination IP to [map of sequence number to packet]]
    # for transport layer stats
    qosPackets: dict[int, dict[int, QosPacket]]
    # [map of message id to message], gets logged on client/requester side only
    # for application layer stats
    qosMessages: dict[int, QosMessage]

    def __init__(self, name, server: Self | None, ip: int):
        super().__init__(name)
        self.server = server
        self.ip = ip

        self.qosPackets = {}
        self.qosMessages = {}

    def saveLogs(self):
        super().saveLogs()

        if self.qosMessages:
            df = pandas.DataFrame(
                [m.__dict__ for m in self.qosMessages.values()],
                index=self.qosMessages.keys(),
            )
            df.index.name = "id"
            simulator.saveLog(df, f"{self.name}_messages")

        # destructure the server logged packets to the individual clients
        if self.server is not None and self.server.qosPackets:
            qosPackets = self.server.qosPackets[self.ip]
            df = pandas.DataFrame(
                [p.__dict__ for p in qosPackets.values()],
                index=qosPackets.keys(),
            )
            df.index.name = "sequenceNumber"
            simulator.saveLog(df, f"{self.name}_packets")

    def sendDirect(self, message):
        super().sendDirect(message)
        if message.command == Command.REQUEST:
            self.qosMessages[message.id] = QosMessage().request(message)

    def receiveDirect(self, message):
        super().receiveDirect(message)
        if message.command == Command.RESPONSE:
            if message.id in self.qosMessages:
                self.qosMessages[message.id].response()

    def sendIndirect(self, message):
        super().sendIndirect(message)
        if message.command == Command.REQUEST:
            self.qosMessages[message.id] = QosMessage().request(message)

    def receiveIndirect(self, message):
        super().receiveIndirect(message)
        if message.command == Command.RESPONSE:
            if message.id in self.qosMessages:
                self.qosMessages[message.id].response()
