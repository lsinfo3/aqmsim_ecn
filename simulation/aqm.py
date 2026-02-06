from packets import *
import constants
import numpy.random as random
from simulator import *
# NEW
from math import *


# Active Queue Management schemes
# generic AQM interface for inheritance
class ActiveQueueManagement(Process):

    router: Process
    bufferCapacity: int

    def __init__(self):
        super().__init__("aqm")
        self.bufferCapacity = 0

    def bindRouter(self, router: Process):
        self.router = router

    def logBuffer(self, fill, arg):
        # only log router buffer for first run of replicate delete => visualize.py
        if not cli.batchMeans and simulator.run == 0:
            self.router.log(
                "buffer", {"time": simulator.time, "fill": fill, "arg": arg}
            )

    # packet mainly for debugging/meta info later on
    def mark(self, bufferFill: int, lastDeparture: float, packet: Packet):
        self.logBuffer(-1, -1)
        return False

    def markOnDequeue(self, bufferFill, lastDeparture, packet: Packet):
        return False
    
    def onDequeue(self, bufferFill, lastDeparture, packet):
        return


# Basic AQM DropTail
# dont drop any packets until the queue is full, then drop all exceeding capacity
# this performs surprisingly fine for steady throughput, with ~20% better throughput than ARED but ~6x delay
# TODO: test bursty + download if that makes droptail worse
class AqmDropTail(ActiveQueueManagement):

    avg: int
    count: int

    def __init__(self):
        super().__init__()
        self.bufferCapacity = constants.dropTailBufferCapacity
        self.avg = 0
        self.count = 0

    def bindRouter(self, router: Process):
        self.router = router

    def mark(self, bufferFill, lastDeparture, packet):
        # simple moving average
        self.avg = (self.avg * self.count + bufferFill) / (self.count + 1)
        self.count += 1

        self.logBuffer(bufferFill, self.avg)
        return False


# implements basic RED by Floyd and Jacobson
# https://www.icir.org/floyd/papers/early.twocolumn.pdf
# Figure 2 for specific implementation,
# I do not understand Section 11, which seems to be micro-optimizations
# TODO: values for RED are incredibly arbitrary, use ARED instead
# implements REDs gentle mode, as listed in https://www.icir.org/floyd/papers/adaptiveRed.pdf
# In RED’s gentle mode, which we employ here, the dropping rate increases linearly from maxP at an average queue size of maxTh to 1 at an average queue size of 2*maxTh
class AqmRed(ActiveQueueManagement):
    # active variables
    avg: float
    count: int
    # passive parameters
    minTh: int
    maxTh: int
    wq: float
    maxP: float

    generator: random.Generator

    def __init__(self):
        super().__init__()
        self.bufferCapacity = constants.redBufferCapacity

        self.avg = 0
        self.count = -1

        self.minTh = constants.redMinTh
        self.maxTh = constants.redMaxTh
        self.wq = constants.redWq
        self.maxP = constants.redMaxP

        self.generator = random.default_rng(simulator.seed)

    def mark(self, bufferFill, lastDeparture, packet):
        mark = False
        # calculate new average queue size
        if bufferFill > 0:
            self.avg = (1 - self.wq) * self.avg + self.wq * bufferFill
        # even if we have a steady stream of data, we sometimes get into situations where we have a huge queue for a short time but many packets
        # with avg rising above maxTh, thus blocking all packets
        # with no ACKs no stream of incoming packets, thus the moving avg is essentially stuck at maxTh
        else:
            s = constants.mtu / constants.routerBandwidth
            m = (simulator.time - lastDeparture) / s
            self.avg = ((1 - self.wq) ** m) * self.avg

        self.logBuffer(bufferFill, self.avg)

        # handle random marking
        if self.avg >= self.minTh and self.avg < self.maxTh:
            self.count += 1
            pb = self.maxP * (self.avg - self.minTh) / (self.maxTh - self.minTh)
            pa = pb / (1 - self.count * pb)

            if self.generator.random() < pa:
                mark = True
                self.count = 0
        # gentle mode high congestion
        elif self.avg >= self.maxTh and self.avg < 2 * self.maxTh:
            p = self.maxP + ((self.avg - self.maxTh) / self.maxTh) * (1 - self.maxP)

            if self.generator.random() < p:
                mark = True
                self.count = 0
        # extreme congestion
        elif self.avg >= 2 * self.maxTh:
            self.count = 0
            mark = True
        # handle low congestion
        else:
            self.count = -1

        return mark


# implements adaptive RED by Floyd and Jacobson
# https://www.icir.org/floyd/papers/adaptiveRed.pdf
# Figure 10 for implementation
# with automatic maxTh and wq according to Section 4.3 (constants)
class AqmAred(AqmRed):

    # parameters
    interval: float
    target: float
    alpha: float
    beta: float

    def __init__(self):
        super().__init__()
        self.bufferCapacity = constants.aredBufferCapacity

        self.minTh = constants.aredMinTh
        self.maxTh = constants.aredMaxTh
        self.wq = constants.aredWq
        self.maxP = constants.aredMaxP

        self.interval = constants.aredInterval
        self.target = constants.aredTarget
        self.alpha = constants.aredAlpha
        self.beta = constants.aredBeta

        self.enqueue(Event(simulator.time + self.interval))

    # every interval adapt parameters
    # yes even if we have constant traffic there might be holes due to timeouts
    # so this being a process makes sense
    def process(self, event):
        self.enqueue(Event(simulator.time + self.interval))

        if self.avg > self.target and self.maxP <= 0.5:
            self.maxP += self.alpha
        elif self.avg < self.target and self.maxP >= 0.01:
            self.maxP *= self.beta

# ================
# NEW: AQM SCHEMES
# ================

class AqmMorais(ActiveQueueManagement):

    # parameters
    minTh: int
    maxTh: int

    def __init__(self):
        super().__init__()
        self.generator = random.default_rng(simulator.seed)
        self.minTh = constants.moraisMinTh
        self.maxTh = constants.moraisMaxTh
        self.bufferCapacity = constants.moraisBufferCapacity
        
        self.avg = 0
        self.count = 0

    def mark(self, bufferFill, lastDeparture, packet):
        # simple moving average
        self.avg = (self.avg * self.count + bufferFill) / (self.count + 1)
        self.count += 1
        self.logBuffer(bufferFill, self.avg)

        expectedTimeInQueue = (bufferFill / constants.routerBandwidth)
        if expectedTimeInQueue < self.minTh:
            return False
        elif self.minTh <= expectedTimeInQueue and expectedTimeInQueue <= self.maxTh:
            p = expectedTimeInQueue / self.maxTh
            if self.generator.random() < p:
                return True
            else:
                return False
        elif expectedTimeInQueue > self.maxTh:
            return True

# https://www.rfc-editor.org/rfc/rfc8033#section-4    
class AqmPIE(ActiveQueueManagement):

    # configurable parameters
    QDELAY_REF: float # AQM Latency target in milliseconds
    MAX_BURST: float # AQM Max Burst Allowance in milliseconds

    # internal parameters
    alpha = 1/8
    beta = 1 + 1/4
    T_UPDATE = 15 * constants.millisecond

    # status variables
    burst_allowance_: float # current burst allowance in milliseconds
    drop_prob_: float # current drop probability
    qdelay_old_: float # previous queue delay
    current_qdelay_: float

    def __init__(self):
        super().__init__()
        self.QDELAY_REF = constants.pieQdelay_ref
        self.MAX_BURST = constants.pieMax_burst
        self.bufferCapacity = constants.pieBufferCapacity
        self.burst_allowance_ = self.MAX_BURST
        self.drop_prob_ = 0.0
        self.qdelay_old_ = 0.0 # milliseconds
        self.current_qdelay_ = 0.0
        
        self.avg = 0
        self.count = 0

        self.generator = random.default_rng(simulator.seed)

        self.enqueue(Event(simulator.time + self.T_UPDATE))

    def drop_early(self, bufferFill):
        if (self.qdelay_old_ < self.QDELAY_REF/2 and self.drop_prob_ < 0.2) or (bufferFill <= 2 * constants.mtu):
            return False
        u = self.generator.random()
        if u < self.drop_prob_:
            return True
        else:
            return False

    def mark(self, bufferFill, lastDeparture, packet):
        # simple moving average
        self.avg = (self.avg * self.count + bufferFill) / (self.count + 1)
        self.count += 1
        self.logBuffer(bufferFill, self.avg)

        if self.drop_prob_ == 0 and self.current_qdelay_ < self.QDELAY_REF/2 and self.qdelay_old_ < self.QDELAY_REF/2:
            self.burst_allowance_ = self.MAX_BURST
        if self.burst_allowance_ == 0 and self.drop_early(bufferFill):
            return True
        else:
            return False
    
    def onDequeue(self, bufferFill, lastDeparture, packet):
        self.current_qdelay_ = lastDeparture - packet.timestamp
    
    def calculate_drop_prob(self):
        p = self.alpha * (self.current_qdelay_ - self.QDELAY_REF) + self.beta * (self.current_qdelay_ - self.qdelay_old_)
        if self.drop_prob_ < 0.000001:
            p /= 2048
        elif self.drop_prob_ < 0.00001:
            p /= 512
        elif self.drop_prob_ < 0.0001:
            p /= 128
        elif self.drop_prob_ < 0.001:
            p /= 32
        elif self.drop_prob_ < 0.01:
            p /= 8
        elif self.drop_prob_ < 0.1:
            p /= 2
        else:
            p = p

        self.drop_prob_ += p

        # Exponentially decay drop prob when congestion goes away
        if self.current_qdelay_ == 0 and self.qdelay_old_ == 0:
            self.drop_prob_ *= 0.98

        # Bound drop probability
        if self.drop_prob_ < 0.0:
            self.drop_prob_ = 0.0
        if self.drop_prob_ > 1.0:
            self.drop_prob_ = 1.0
        
        self.qdelay_old_ = self.current_qdelay_

        self.burst_allowance_ = max(0, self.burst_allowance_ - self.T_UPDATE)

    def process(self, event):
        self.calculate_drop_prob()
        self.enqueue(Event(simulator.time + self.T_UPDATE))

    
# https://www.rfc-editor.org/rfc/rfc8289
class AqmCoDel(ActiveQueueManagement):

    # constants
    TARGET: int # target queue delay (milliseconds)
    INTERVAL: int # sliding-minimum window

    # instance variables
    first_above_time_: int # Time to declare sojourn time above TARGET (milliseconds)
    drop_next_: int # Time to drop next packet (milliseconds)
    count_: int # packets dropped in drop state
    lastcount_: int # count from previous iteration
    dropping_: bool # set to true if in drop state

    def __init__(self):
        super().__init__()
        self.TARGET = constants.codelTarget
        self.INTERVAL = constants.codelInterval
        self.bufferCapacity = constants.codelBufferCapacity
        self.first_above_time_ = 0
        self.drop_next_ = 0
        self.count_ = 0
        self.lastcount_ = 0
        self.dropping_ = False
        
        self.avg = 0
        self.count = 0

    def ok_to_drop(self, bufferFill, sojourn_time) -> bool:
        if sojourn_time < self.TARGET or bufferFill <= constants.mtu:
            self.first_above_time_ = 0
        else:
            if self.first_above_time_ == 0:
                self.first_above_time_ = simulator.time + self.INTERVAL
            elif simulator.time >= self.first_above_time_:
                return True
        return False
    
    def mark(self, bufferFill, lastDeparture, packet):
        # simple moving average
        self.avg = (self.avg * self.count + bufferFill) / (self.count + 1)
        self.count += 1
        self.logBuffer(bufferFill, self.avg)
        return False

    def markOnDequeue(self, bufferFill, lastDeparture, packet: Packet):
        now = simulator.time
        sojourn_time = now - packet.timestamp
        ok_to_drop = self.ok_to_drop(bufferFill, sojourn_time)

        # In dropping state
        if self.dropping_:
            if not ok_to_drop:
                # sojourn time below TARGET - leave drop state
                self.dropping_ = False
            # Time for the next drop
            if now >= self.drop_next_:
                self.count_ += 1
                self.drop_next_ = now + self.INTERVAL / sqrt(self.count_)
                return True

        # Not in dropping state, but ok_to_drop -> enter drop state
        elif ok_to_drop:
            self.dropping_ = True
            delta = self.count_ - self.lastcount_
            self.count_ = 1
            if delta > 1 and now - self.drop_next_ < 16*self.INTERVAL:
                self.count_ = delta
            self.drop_next_ = now + self.INTERVAL / sqrt(self.count_)
            self.lastcount_ = self.count_
        return False