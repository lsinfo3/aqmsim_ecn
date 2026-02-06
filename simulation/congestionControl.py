from router import *
from simulator import *
from qosNode import *

# congestion control according to https://datatracker.ietf.org/doc/html/rfc5681
phaseAimd = "additive increase multiplicate decrease"
phaseSlowStart = "slow start"
phaseConstant = "constant"  # constant CWND for debugging


# implements congestion control a la TCP
# - Slow Start + AIMD + Fast Retransmit/Recovery + NewReno
# go-back-n sliding window
# RTO with exponential backoff, defaulting to 1s without RTT estimation and subsequent RTO calculation
# this does NOT simulate connection handshaking for simplicity, because we assume long lived connections
class CongestionControl:
    node: QosNode
    qosPackets: dict[int, QosPacket]
    router: Router
    ip: int

    # sending info
    # packets that are queued to be sent
    # but didnt fit in the current congestion window
    # since we have a 1 to n architecture currently, head of line blocking and other multi-node issues dont occur
    queue: list[Packet]
    pending: list[Packet]

    # https://book.systemsapproach.org/direct/reliable.html#sliding-window
    # we use simple duplicate ACKs and no selective ACK or NAK or anything
    lastSeqQueued: int
    lastSeqAcked: int
    lastSeqSent: int
    lastRetransmitSeq: int  # ssthresh kept constant if retransmits time out

    # Retransmission handling RTO
    rto: int
    rtoEvent: Event | None
    # Fast Recovery with https://datatracker.ietf.org/doc/html/rfc6582
    dupAckSeq: int
    dupAckCount: int  # for duplicate ACK counting
    recover: int
    firstPartialAck: bool

    # congestion control
    phase: str
    iw: int  # initial window https://datatracker.ietf.org/doc/html/rfc5681#section-3.1
    cwnd: float  # congestion window, partial packets only during aimd
    ssthresh: int  # slow start threshold for when to switch to AIMD

    def __init__(self, node: Host, router: Router, ip: int):
        self.node = node
        self.router = router
        self.ip = ip
        # create qos logging map for this specific IP (destination)
        # only log detailed packet qos for first run of replicate delete => visualize.py
        self.qosPackets = {}
        if not cli.batchMeans and simulator.run == 0:
            self.node.qosPackets[ip] = self.qosPackets

        self.queue = []
        self.pending = []

        self.lastSeqQueued = -1
        self.lastSeqAcked = -1
        self.lastSeqSent = -1
        self.lastRetransmitSeq = -1

        self.rto = constants.rto
        self.rtoEvent = None

        self.dupAckSeq = -1
        self.dupAckCount = -1
        # https://datatracker.ietf.org/doc/html/rfc6582#section-3.2
        # 1) the first send seq will always be 0
        self.recover = 0
        self.firstPartialAck = True

        self.phase = phaseSlowStart
        self.iw = 3  # see https://datatracker.ietf.org/doc/html/rfc5681#section-3.1
        self.cwnd = self.iw
        self.ssthresh = 2**40  # essentially infinite

    def logCongestionControl(self):
        return
        self.node.log(
            "congestionControl",
            {
                "time": simulator.time,
                "ip": self.ip,
                "cwnd": self.cwnd,
                "ssthresh": self.ssthresh,
            },
        )

    def logTimeout(self, rto: bool, dupack3: bool):
        return
        self.node.log(
            "timeouts",
            {"time": simulator.time, "ip": self.ip, "dupack3": dupack3, "rto": rto},
        )

    def flightSize(self):
        return self.lastSeqSent - self.lastSeqAcked

    # LFS - LAR <= SWS from https://book.systemsapproach.org/direct/reliable.html#sliding-window
    # thus, seq <= lastSeqAcked + cwnd
    def slidingWindowMaximum(self):
        return self.lastSeqAcked + self.cwnd

    # actually transports queued packets to the router
    # according to congestion control
    # https://book.systemsapproach.org/congestion/tcpcc.html
    def dispatchPackets(self):
        maxSeq = self.slidingWindowMaximum()

        count = 0
        for packet in self.queue:
            # assuming our local queue is always in order,
            # stop sending if we exceed the sliding window
            if packet.sequenceNumber > maxSeq:
                break

            self.sendPacket(packet)
            self.pending.append(packet)
            count += 1

        del self.queue[:count]

        # detect idle connection -> restart CWND with slow start
        # https://datatracker.ietf.org/doc/html/rfc5681#section-4.1
        # TODO: technically only after an RTO, but this dramatically improves handling of short pauses/idle intervals too
        if not self.queue:
            self.cwnd = self.iw
            self.phase = phaseSlowStart

    # handle RTO and send to router
    def sendPacket(self, packet: Packet):
        if packet.sequenceNumber > self.lastSeqSent:
            self.lastSeqSent = packet.sequenceNumber

        self.router.transportIndirect(packet)
        self.rtoSentPacket(packet.sequenceNumber)

        # create packet QoS log, check needs to exist for retransmissions
        # only log detailed packet qos for first run of replicate delete => visualize.py
        if not cli.batchMeans and simulator.run == 0:
            if packet.sequenceNumber not in self.qosPackets:
                self.qosPackets[packet.sequenceNumber] = QosPacket().send(packet)

    # RTO handling according to https://datatracker.ietf.org/doc/html/rfc6298#section-5
    def rtoSentPacket(self, sequenceNumber):
        if self.rtoEvent is None:
            self.rtoEvent = Event(simulator.time + self.rto, (self.ip, sequenceNumber))
            self.node.enqueue(self.rtoEvent)

    def rtoReceivedAck(self):
        self.rtoEvent.cancel()
        self.rtoEvent = None

        # reset RTO to default, which is similar to what would happen on a recalculation
        self.rto = constants.rto

        if self.pending:
            nextSeq = self.pending[0].sequenceNumber
            self.rtoEvent = Event(simulator.time + self.rto, (self.ip, nextSeq))
            self.node.enqueue(self.rtoEvent)

    def rtoTimedOut(self):
        self.rtoEvent = None
        self.rto = self.rto * 2

        # NOTE: we use go back n here, but selective repeat is doable with quite a bit of trouble
        # then flag all current pending packets as dropped
        # in a go-back-n fashion
        dropped = self.pending.copy()
        self.pending.clear()

        # insert all dropped packets in order at start of queue
        # because the pending queue is taken from the start of the queue
        self.queue = dropped + self.queue

        # retransmit lost packet
        self.dispatchPackets()

    def timeout(self, sequenceNumber: int):
        self.logTimeout(rto=True, dupack3=False)

        # TODO: not super nice because still happens, but probably nothing to worry about
        # if self.cwnd == 1:
        #     print(f"ip: {self.ip} timeout {sequenceNumber} at {simulator.time}, already at 1")

        self.cwnd = 1
        self.phase = phaseSlowStart

        # if retransmit times out, keep congestion threshold constant
        if sequenceNumber <= self.lastRetransmitSeq:
            self.ssthresh = self.ssthresh
        else:
            # equation 4 of https://datatracker.ietf.org/doc/html/rfc5681#section-3.1
            self.ssthresh = max(int(self.flightSize() / 2), 2)
            self.lastRetransmitSeq = sequenceNumber

        # https://datatracker.ietf.org/doc/html/rfc6582#section-3.2
        # 4) Retransmit timeouts:
        # set recover and leave fast recovery
        self.recover = self.lastSeqSent
        self.dupAckCount = 0
        self.firstPartialAck = True

        self.rtoTimedOut()

        self.logCongestionControl()
        if sequenceNumber in self.qosPackets:
            self.qosPackets[sequenceNumber].drop()

    def receiveAck(self, sequenceNumber: int):
        # ACK new data
        if sequenceNumber > self.lastSeqAcked:
            # remove pending packets, and mislabeled/resent packets in queue too
            nextPendingIndex = 0
            for p in self.pending:
                if p.sequenceNumber > sequenceNumber:
                    break
                nextPendingIndex += 1

                # update QoS for all pending packets that got ACKed
                if p.sequenceNumber in self.qosPackets:
                    self.qosPackets[p.sequenceNumber].ack()
            del self.pending[:nextPendingIndex]

            nextQueueIndex = 0
            for p in self.queue:
                if p.sequenceNumber > sequenceNumber:
                    break
                nextQueueIndex += 1

                # update QoS for all pending packets that got ACKed
                if p.sequenceNumber in self.qosPackets:
                    self.qosPackets[p.sequenceNumber].ack()
            del self.queue[:nextQueueIndex]

            # https://datatracker.ietf.org/doc/html/rfc5681#section-3.2
            # 6. deflate CWND after new data is ACKed
            if self.dupAckCount >= 3:
                self.cwnd = self.ssthresh
                # https://datatracker.ietf.org/doc/html/rfc6582#section-3.2
                # 3) Full acknowledgments:
                if sequenceNumber >= self.recover:
                    self.cwnd = min(
                        self.ssthresh,
                        max(self.flightSize(), 1) + 1,
                    )

                    # leave fast recovery
                    self.lastSeqAcked = sequenceNumber
                    self.dupAckCount = 0
                    self.firstPartialAck = True
                    self.rtoReceivedAck()
                # 3) Partial acknowledgments:
                else:
                    if not self.pending:
                        # TODO: I dont know if this is a problem but ehh lol
                        print(
                            f"ERROR NewReno: ip {self.ip}, lostPacket {sequenceNumber} doesnt exist, cwnd {self.cwnd} at {simulator.time}"
                        )
                        # print(
                        #     f"pending {len(self.pending)}: {[p.sequenceNumber for p in self.pending[:5]]}"
                        # )
                        # print(f"last seq sent: {self.lastSeqSent}")
                        return

                    lostPacket = self.pending[0]

                    #  retransmit the first unacknowledged segment
                    self.sendPacket(lostPacket)

                    # Deflate the congestion window
                    newDataAcked = sequenceNumber - self.lastSeqAcked
                    self.cwnd -= newDataAcked
                    # always ACKed at least one SMSS because we ACK packets
                    self.cwnd += 1

                    # stay in fast recovery but push sequence number forward
                    self.lastSeqAcked = sequenceNumber
                    self.dispatchPackets()

                    # if first partial ACK during fast recovery, reset RTO
                    if self.firstPartialAck:
                        self.rtoReceivedAck()
                        self.firstPartialAck = False

            # normal congestion control https://datatracker.ietf.org/doc/html/rfc5681#section-3.1
            else:
                self.lastSeqAcked = sequenceNumber
                self.dupAckCount = 0
                self.firstPartialAck = True

                if self.phase == phaseSlowStart:
                    if self.cwnd >= self.ssthresh:
                        self.phase = phaseAimd
                    else:
                        # exponential increase
                        self.cwnd += 1
                if self.phase == phaseAimd:
                    # additive increase
                    self.cwnd += 1 * 1 / int(self.cwnd)

                self.rtoReceivedAck()

            self.logCongestionControl()

            self.dispatchPackets()

        # DUPACK
        else:
            # https://datatracker.ietf.org/doc/html/rfc6582#section-4.1
            if sequenceNumber < self.recover:
                # skip fast retransmit
                if sequenceNumber - self.lastSeqAcked > 4:
                    return
            # Fast retransmit and recovery according to
            # https://datatracker.ietf.org/doc/html/rfc5681#section-3.2
            self.dupAckCount += 1

            # 1. send packets beyond congestion window since packets in the sliding window left the network
            if (
                self.queue
                and self.dupAckCount < 3
                and self.flightSize() < self.cwnd + 2
            ):
                packet = self.queue[0]
                self.queue.remove(packet)
                self.pending.append(packet)
                self.sendPacket(packet)
            # 2. set ssthresh according to equation 4 of https://datatracker.ietf.org/doc/html/rfc5681#section-3.1
            if self.dupAckCount == 3:
                # https://datatracker.ietf.org/doc/html/rfc6582#section-3.2
                # 2) dont cover recover, do not enter fast retransmit
                # see note about step 2, it covers recover if it acks the last packet
                if sequenceNumber < self.recover:
                    # do not enter fast retransmit, do not reset ssthresh
                    self.lastSeqAcked = sequenceNumber + 1
                    self.dupAckCount = 0
                    return
                # 2) otherwise continue with fast retransmit and set recover
                self.recover = self.lastSeqSent

                self.ssthresh = max(int(self.flightSize() / 2), 2)

                # 3. retransmit lost packet and set cwnd
                lostPacket = next(
                    (p for p in self.pending if p.sequenceNumber == sequenceNumber + 1),
                    None,
                )
                # basically, a triple DUPACK appears somehow after its next packet has been ACKED
                # which is impossible if ACKs are monotone increasing
                # this does not seem to happen anymore, but keeping logging just in case
                if lostPacket == None:
                    print(
                        f"ERROR: ip {self.ip}, lostPacket {sequenceNumber} doesnt exist, cwnd {self.cwnd} at {simulator.time}"
                    )
                    print(
                        f"pending {len(self.pending)}: {[p.sequenceNumber for p in self.pending[:5]]}"
                    )
                    return

                self.cwnd = self.ssthresh + 3
                if lostPacket.sequenceNumber > self.lastRetransmitSeq:
                    self.lastRetransmitSeq = lostPacket.sequenceNumber

                self.sendPacket(lostPacket)
                self.dispatchPackets()

                self.logTimeout(rto=False, dupack3=True)
                self.logCongestionControl()
                if sequenceNumber in self.qosPackets:
                    self.qosPackets[sequenceNumber].drop()

            # 4. inflate CWND
            if self.dupAckCount > 3 and self.dupAckCount < 8:
                self.cwnd += 1
                # send packets
                self.dispatchPackets()
