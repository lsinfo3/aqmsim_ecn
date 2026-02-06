import constants
from collections import deque
from host import *


arrival = "arrival"  # event when a packet should be received at the other end
departure = "departure"  # event when a packet left the router
direct = "direct"  # event for modeling propagation delay for direct transports
# event for sending, so that
# sending starts only after everything is initialized
# AND to schedule next time for scheduling with round robin
send = "send"


# assume no preemption
class Router(Process):
    idle: bool  # controls whether sending event is queued or not
    # queue for direct messages so they also consider latency
    queueDirect: deque[Message]

    # routing table to properly redirect packets and manage queues
    routingTable: dict[int, Host]
    highestIp: int

    # AQM scheme
    aqm: ActiveQueueManagement

    # implements https://en.wikipedia.org/wiki/Deficit_round_robin
    # https://dl.acm.org/doi/10.1145/217391.217453
    queues: dict[int, deque[Packet]]
    quantums: dict[int, int]
    deficits: dict[int, int]
    totalBufferFill: int  # in bytes
    lastDeparture: float  # to handle idle queue times for RED

    def __init__(self, name, aqm: ActiveQueueManagement):
        super().__init__(name)
        # DO NOT TRY TO OPTIMIZE THOSE [] OUT OF THE INIT
        # as that will then be CLASS variables not object variables
        # and you get really funky reference problems

        self.idle = True
        self.queueDirect = deque()

        self.routingTable = {}
        self.highestIp = -1

        self.aqm = aqm
        self.aqm.bindRouter(self)

        self.queues = {}
        self.quantums = {}
        self.deficits = {}
        self.totalBufferFill = 0
        self.lastDeparture = 0

    # create IP and related data structures
    def openConnection(self, host: Host):
        ip = self.highestIp + 1
        self.highestIp = ip

        self.routingTable[ip] = host
        self.queues[ip] = deque()
        # basically normal round robin that handles partial packets better
        # TODO: eventually can add dynamic/varying quantums so we e.g. prioritize streams
        # investigate proper values maybe? should be fine tho
        self.quantums[ip] = constants.mtu
        self.deficits[ip] = 0

        return ip

    def isConnectionOpen(self, ip: int):
        return ip in self.routingTable

    # remove all traces of a connection
    def closeConnection(self, ip: int):
        self.routingTable.pop(ip)
        queue = self.queues.pop(ip)
        self.totalBufferFill -= sum([p.size for p in queue])
        self.quantums.pop(ip)
        self.deficits.pop(ip)

        for time, event, process in simulator.events:
            if process is not self:
                continue

            (category, payload) = event.payload

            message: Message
            if category == arrival:
                message = payload.message
            elif category == direct:
                message = payload
            else:
                continue

            if message.source == ip or message.destination == ip:
                event.cancel()

    # raises Exceptions and logs appropriately
    def checkRoutingEntry(self, ip: int):
        if ip not in self.routingTable:
            msg = f"failed to route to host with IP {ip}; available {list(self.routingTable.keys())}"
            raise Exception(msg)

    # send helper that handles timings
    def send(self):
        if self.totalBufferFill == 0:
            self.idle = True
            return

        time = simulator.time

        for ip in self.routingTable:
            queue = self.queues[ip]

            if queue:
                self.deficits[ip] += self.quantums[ip]
                while queue and self.deficits[ip] >= queue[0].size:
                    packet = queue.popleft()
                    self.deficits[ip] -= packet.size

                    transmissionDelay = packet.size / constants.routerBandwidth
                    departureTime = time + transmissionDelay
                    arrivalTime = departureTime + constants.routerDelay

                    # NEW: Drop on Dequeue (used by CoDel)
                    if self.aqm.markOnDequeue(self.totalBufferFill, time, packet):
                        self.totalBufferFill -= packet.size
                        continue

                    # schedule events for departure/arrival for this packet
                    self.enqueue(Event(departureTime, (departure, packet)))
                    self.enqueue(Event(arrivalTime, (arrival, packet)))

                    # update internal time to after departure
                    # so that when DRR wants to send multiple packets the proper timing is respected
                    time = departureTime
                if not queue:
                    self.deficits[ip] = 0

        self.enqueue(Event(time, (send, None)))

    # Router delay is one sided,
    # with 0s from sender to router and [routerDelay] from router to receiver
    # transmission delay is handled in send()
    # queuing delay can happen when senders queue more data than available bandwidth
    # due to infinite capacity on sender-router link
    def depart(self, packet: Packet):
        self.totalBufferFill -= packet.size
        self.lastDeparture = simulator.time

        # NEW: For certain AQMs
        self.aqm.onDequeue(self.totalBufferFill, self.lastDeparture, packet)

    def arrive(self, packet: Packet):
        host = self.routingTable[packet.message.destination]
        host.receivePacket(packet)

    def arriveDirect(self, message: Message):
        host = self.routingTable[message.destination]
        host.receiveDirect(message)

    def process(self, event: Event):
        (category, payload) = event.payload

        if category == departure:
            self.depart(payload)
        elif category == arrival:
            self.arrive(payload)
        elif category == direct:
            self.arriveDirect(payload)
        elif category == send:
            self.send()

    # respects end to end delay, but not transmission delay
    def transportDirect(self, message: Message):
        self.checkRoutingEntry(message.destination)

        self.queueDirect.append(message)
        self.enqueue(Event(simulator.time + constants.routerDelay, (direct, message)))

    def transportIndirect(self, packet: Packet):
        self.checkRoutingEntry(packet.message.destination)

        # NEW: Enqueue timestamp for AQM schemes that need it
        packet.timestamp = simulator.time

        # drop packets exceeding buffer capacity
        if self.totalBufferFill + packet.size > self.aqm.bufferCapacity:
            # TODO: more sensible ECNs maybe but this is a good start
            # self.transportDirect(Message.ecn(packet, severity=1))
            return

        # check if packet has to be marked
        if self.aqm.mark(self.totalBufferFill, self.lastDeparture, packet):
            # and apply marking strategy
            # TODO: currently marking just means dropping always -> ECN
            return

        self.queues[packet.message.destination].append(packet)
        self.totalBufferFill += packet.size

        if self.idle:
            self.enqueue(Event(simulator.time, (send, None)))
            self.idle = False

    def transportExpectedPackets(self, message: Message, expectedPackets: list[Packet]):
        self.checkRoutingEntry(message.destination)

        host = self.routingTable[message.destination]
        return host.receiveExpectedPackets(message, expectedPackets)


class RouterBufferBasedABR(Router):    
    
    def transportDirect(self, message: Message):
        self.checkRoutingEntry(message.destination)

        # NEW: send EBN based on buffer fill
        if message.stream:
            # send ebn request if buffer surpasses threshold
            if self.totalBufferFill < constants.ebnMinTh * self.aqm.bufferCapacity:
                self.transportDirect(Message.explicitBufferNotification(source=message.destination, destination=message.source, direction=EBNType.BUFFER_AVAILABLE))
            elif self.totalBufferFill > constants.ebnMaxTh * self.aqm.bufferCapacity:
                self.transportDirect(Message.explicitBufferNotification(source=message.destination, destination=message.source, direction=EBNType.BUFFER_DEPLETING))
            else:
                self.transportDirect(Message.explicitBufferNotification(source=message.destination, destination=message.source, direction=EBNType.BUFFER_STABLE))

        self.queueDirect.append(message)
        self.enqueue(Event(simulator.time + constants.routerDelay, (direct, message)))


class RouterAQMBasedABR(Router):

    def transportIndirect(self, packet: Packet):
        self.checkRoutingEntry(packet.message.destination)
        packet.timestamp = simulator.time

        if self.totalBufferFill + packet.size > self.aqm.bufferCapacity:
            return

        # check if packet has to be marked
        if self.aqm.mark(self.totalBufferFill, self.lastDeparture, packet):
            if packet.message.stream:
                # Ask client to choose lower quality level
                self.transportDirect(Message.explicitBufferNotification(source=packet.message.source, destination=packet.message.destination, direction=EBNType.BUFFER_DEPLETING))
            else:
                return
        elif self.totalBufferFill < constants.ebnMinTh * self.aqm.bufferCapacity and packet.message.stream:
            # Offer client to choose higher quality level
            self.transportDirect(Message.explicitBufferNotification(source=packet.message.source, destination=packet.message.destination, direction=EBNType.BUFFER_AVAILABLE))
        elif packet.message.stream:
            self.transportDirect(Message.explicitBufferNotification(source=packet.message.source, destination=packet.message.destination, direction=EBNType.BUFFER_STABLE))

        self.queues[packet.message.destination].append(packet)
        self.totalBufferFill += packet.size

        if self.idle:
            self.enqueue(Event(simulator.time, (send, None)))
            self.idle = False


class RouterAQMBasedABRWithDrop(Router):

    def transportIndirect(self, packet: Packet):
        self.checkRoutingEntry(packet.message.destination)
        packet.timestamp = simulator.time

        if self.totalBufferFill + packet.size > self.aqm.bufferCapacity:
            return

        # check if packet has to be marked
        if self.aqm.mark(self.totalBufferFill, self.lastDeparture, packet):
            if packet.message.stream:
                # Ask client to choose lower quality level
                self.transportDirect(Message.explicitBufferNotification(source=packet.message.source, destination=packet.message.destination, direction=EBNType.BUFFER_DEPLETING))
            # Drop packet
            return
        elif self.totalBufferFill < constants.ebnMinTh * self.aqm.bufferCapacity and packet.message.stream:
            # Offer client to choose higher quality level
            self.transportDirect(Message.explicitBufferNotification(source=packet.message.source, destination=packet.message.destination, direction=EBNType.BUFFER_AVAILABLE))
        elif packet.message.stream:
            self.transportDirect(Message.explicitBufferNotification(source=packet.message.source, destination=packet.message.destination, direction=EBNType.BUFFER_STABLE))

        self.queues[packet.message.destination].append(packet)
        self.totalBufferFill += packet.size

        if self.idle:
            self.enqueue(Event(simulator.time, (send, None)))
            self.idle = False