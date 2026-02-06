from congestionControl import *
from qosNode import *
import math
from collections.abc import Callable


# TCP/QUIC endpoint implmenting sending to n and receiving from 1 other node
# using congestion control according to various TCP RFCs
# do not inherit but instead use as member variable, add to simulator, bind response callback
class Node(QosNode):
    # routing info
    router: Router
    ip: int

    # manage a sending stream to each receiver
    congestionControl: dict[int, CongestionControl]

    # receiving info
    # because we have a 1:n architecture with 1 server/sender handling n clients/receivers
    # we only need to track one transmission
    # map of message id -> list of packets that we are still waiting to arrive
    expectedPackets: dict[int, deque[Packet]]
    highestSeq: int  # overall highest seq received to handle end of message
    onReceiveIndirect: Callable[[Message], None]
    
    # NEW: to pass EBN to stream
    onReceiveDirect: Callable[[Message], None]

    def __init__(self, name, server: QosNode, router: Router):
        self.ip = router.openConnection(self)
        super().__init__(name, server, self.ip)
        # print(f"IP {self.ip}: {name}")

        self.router = router
        self.onReceiveIndirect = lambda: None
        
        # NEW: to pass EBN to stream
        self.onReceiveDirect = lambda: None

        self.congestionControl = {}

        self.expectedPackets = {}
        self.highestSeq = -1

    # close connection to client
    def close(self, client: Self):
        self.router.closeConnection(client.ip)

        self.congestionControl.pop(client.ip, None)
        for time, event, process in simulator.events:
            if process is self and event.payload[0] == client.ip:
                event.cancel()

    def logEcn(self, severity):
        self.log(
            "ecn",
            {
                "time": simulator.time
                - constants.routerDelay,  # remove transport delay in post
                "severity": severity,
            },
        )

    # bypasses all of TCP and just assumes everything arrives without transmission delay in perfect condition
    def sendDirect(self, message: Message):
        super().sendDirect(message)
        self.router.transportDirect(message)

    # implemented in inheriting classes
    def receiveDirect(self, message: Message):
        super().receiveDirect(message)

        if message.command == Command.ACK:
            self.congestionControl[message.source].receiveAck(message.payload)
        if message.command == Command.ECN:
            self.logEcn(severity=1)
    
        # New: to pass EBN to stream
        if message.command == Command.EBN:
            self.onReceiveDirect(message)

    # this is the sender endpoint for TCP,
    # so handle congestion window and queueing
    # ignore sending/receive(flow) control
    # also handles segmenting and rebuilding messages
    def sendIndirect(self, message: Message):
        super().sendIndirect(message)

        # create "connection" if it does not yet exist
        ip = message.destination
        if ip not in self.congestionControl:
            self.congestionControl[ip] = CongestionControl(self, self.router, ip)

        congestionControl = self.congestionControl[ip]
        # segmentize a big message into packets of size <= MTU
        sequenceNumber = congestionControl.lastSeqQueued + 1
        fullPackets = math.floor(message.size / constants.mtu)
        queue = [
            Packet(sequenceNumber + i, constants.mtu, message)
            for i in range(fullPackets)
        ]
        remaining = message.size - fullPackets * constants.mtu
        if remaining > 0:
            queue.append(Packet(sequenceNumber + fullPackets, remaining, message))

        # essentially header, assumed to be small enough to be ignored
        self.router.transportExpectedPackets(message, queue)

        # try and put as many packets on the line within the congestion window
        congestionControl.queue.extend(queue)
        congestionControl.lastSeqQueued += len(queue)
        congestionControl.dispatchPackets()

    def sendAck(self, packet: Packet, ack: int):
        self.router.transportDirect(Message.acknowledgement(packet, ack))

    def receiveExpectedPackets(self, message, expectedPackets):
        super().receiveExpectedPackets(message, expectedPackets)
        self.expectedPackets[message.id] = deque(expectedPackets)

    # handles removing packets from receive window (expectedPackets)
    # and go-back-n using ACKs
    def receivePacket(self, packet: Packet):
        super().receivePacket(packet)

        # handle end of message and empty queue ACK
        self.highestSeq = max(self.highestSeq, packet.sequenceNumber)

        # if the message already handled, do nothing
        if packet.message.id not in self.expectedPackets:
            return

        expected = self.expectedPackets[packet.message.id]

        # if the packet already received, do nothing
        if packet not in expected:
            return

        # then only if we actually received new data
        # update queues and send ACK
        # to avoid duplicate ACKs for old data => only send ACKs for new data
        expected.remove(packet)

        # and then at most once actually notify the receiver about a complete message
        if len(expected) == 0:
            self.expectedPackets.pop(packet.message.id)
            self.receiveIndirect(packet.message)

            # stop here if connection is closed,
            # otherwise we still try and send data on a closed link
            if not self.router.isConnectionOpen(self.ip):
                return

        # if there are still pending messages,
        # send an ACK for the last in order packet received
        if self.expectedPackets:
            # get the minimum of all expected sequence numbers
            exp = min(e[0].sequenceNumber for e in self.expectedPackets.values() if e)

            # and then send an ACK for the seq just before that,
            # which must be the highest in order packet received
            # due to reordering and stuff we cant just send an ACK for the current packet
            self.sendAck(packet, exp - 1)
        # otherwise send ACK for the highest seq we ever saw
        # which corresponds to the end of the last message
        else:
            self.sendAck(packet, self.highestSeq)

    def setOnReceiveIndirect(self, onReceiveIndirect: Callable):
        self.onReceiveIndirect = onReceiveIndirect

    def setOnReceiveDirect(self, onReceiveDirect: Callable):
        self.onReceiveDirect = onReceiveDirect

    # implemented in inheriting classes
    def receiveIndirect(self, message: Message):
        super().receiveIndirect(message)

        self.onReceiveIndirect(message)

    def process(self, event):
        (ip, sequenceNumber) = event.payload
        self.congestionControl[ip].timeout(sequenceNumber)
