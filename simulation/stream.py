import math
from simulator import *
from router import *
import constants
from timeit import default_timer as timer
from node import Node

## how is this supposed to work?
# initialize by loading a generated "video run"

# Request process
# a) request 5 seconds aka 30 * 5 frames
# b) save the index of the last requested frame
# c) assuming an ordered response, wait for that frame index to be received
# d) if stream is done, stop
# e) if bufferfill is <=30s of playback, immediately go to a)
#    otherwise, wait until buffer fill is 30s, then go to a)

# Playback process
# variables: stalling boolean, buffer FIFO list of frames
# 1) if stalling
# a) wait buffer to have a minimum length of 5s
# b) start playback
# 2) if playing back
# a) remove frame from buffer
# b) if buffer is not empty, wait frametime and go to a)
#    if buffer is empty, stall

# Quality Change process
# http://yuba.stanford.edu/~nickm/papers/sigcomm2014-video.pdf
# see algorithm 1, simplest form of the paper (which should suffice)
# 240s max buffer
# 90s reservoir
# 126s cushion with linear interpolation function
# 24s upper reservoir
# start with lowest quality
# options 20s, 75s, 240s for max buffer, then scale everything based on that

minimumPlaybackBuffer = 0.05 * cli.buffer  # arbitrary but reasonable
reservoir = 0.375 * cli.buffer
cushion = 0.525 * cli.buffer
maxBuffer = 1 * cli.buffer


class Frame:
    index: int
    size: int  # in bits
    # https://en.wikipedia.org/wiki/Group_of_pictures
    gop: str  # I, B, P

    def __init__(self, index, size, gop):
        self.index = index
        self.size = size
        self.gop = gop


eventPeriodic = "periodicBufferLog"
eventDelayedStart = "delayedStart"

# lazy load new frame traces
# but cache them for future use
loadedFrameTraces = {}


def getFrameTrace(file: str):
    # load frame traces from disk
    if file not in loadedFrameTraces:
        start = timer()
        frames = pandas.read_parquet(file)
        print(f"Read frame trace in {timer()-start:.2f}s from {file}")

        # convert to bytes from bit
        for quality in [1, 2, 4, 8]:
            column = f"size{quality}"
            frames[column] = (frames[column] / 8).astype(int)

        loadedFrameTraces[file] = frames

    # return saved frames
    return loadedFrameTraces[file]


# if stream bandwidth (~3mbit/s) is relatively close to (available) router bandwidth
# then stream buffer starts looking a bit irregular due to the source file not being constant bandwidth
class Stream(Process):
    server: Node
    client: Node  # separate stream process from its TCP client

    requestsInFlight: int

    # playback
    currentFrame: int  # frame to be played out next
    stalling: bool

    # NEW: handle EBN from router
    lastExplicitBufferNotification: EBNType | None
    ebnCooldown: float
    lastAdaptationTimestamp: float

    # frame data
    frames: pandas.DataFrame
    downloaded: int
    # bandwidth multiplication factor
    # can change over time
    # available are 8=1080p, 4=720p, 2=480p, 1=360p
    quality: int

    def __init__(self, name, router: Router, server: Node, frameTraceFile: str):
        super().__init__(name)
        self.server = server
        self.client = Node(f"{name}_node", server, router)
        self.client.setOnReceiveIndirect(self.onReceiveIndirect)
        
        # NEW: handle EBN from router
        self.client.setOnReceiveDirect(self.onReceiveDirect)
        self.lastExplicitBufferNotification = None
        self.ebnCooldown = constants.ebnCooldown
        self.lastAdaptationTimestamp = 0

        self.requestsInFlight = 0

        self.currentFrame = 0
        self.stalling = True

        self.frames = getFrameTrace(frameTraceFile)
        self.downloaded = 0
        self.quality = 1

        self.logBuffer()
        self.periodicBufferLog()

        # delay first start using global simulator generator
        self.enqueue(Event(simulator.time + generator.uniform(0, 10)))

    def buffer(self):
        return (self.downloaded - self.currentFrame) * constants.streamFrameTime

    # log buffer health periodically for easier transient state detection
    # because otherwise we have varying timestamps and getting periodicity out of that again is a PITA
    def periodicBufferLog(self):
        self.log(
            "periodicBuffer",
            {
                "time": simulator.time,
                "buffer": self.buffer(),
                "quality": math.log2(self.quality),
                "playtime": self.currentFrame / constants.streamFramesPerSecond,
                "stalling": self.stalling,
            },
        )
        self.enqueue(Event(simulator.time + constants.streamLogPeriod, eventPeriodic))

    def logBuffer(self):
        self.log(
            "buffer",
            {
                "time": simulator.time,
                "buffer": self.buffer(),
                "quality": math.log2(self.quality),
                "playtime": self.currentFrame / constants.streamFramesPerSecond,
                "stalling": self.stalling,
            },
        )

    def needRequest(self):
        bufferEmptying = self.buffer() < maxBuffer
        everythingDownloaded = self.downloaded == self.frames.size
        return bufferEmptying and self.requestsInFlight < 2 and not everythingDownloaded

    # http://yuba.stanford.edu/~nickm/papers/sigcomm2014-video.pdf Algorithm 1
    # TODO: currently this only tries to change quality once a request completed
    # but during very sudden and ongoing congestion (aka connection drop)
    # completing the higher quality requests might take longer than a request for super low quality
    # add that "re-requesting" if we want but probably a bit overkill rn
    def getQuality(self, ratePrev, bufferNow):
        # there is no rate limiting based on current throughput,
        # otherwise stream is too smart to have impact on buffer
        # approved by prof/Frank

        rates = [1, 2, 4, 8]
        rateMax = max(rates)
        rateMin = min(rates)

        ratePlus = rateMax
        if ratePrev != rateMax:
            ratePlus = ratePrev * 2

        rateMinus = rateMin
        if ratePrev != rateMin:
            rateMinus = ratePrev / 2

        rateNext = rateMin
        # 0 to reservoir: 1
        # reservoir to reservoir + cushion/2: 2
        # reservoir + cushion/2 to reservoir + cushion: 3
        # reservoir + cushion to max: 4

        fBufferNow = 2 ** ((bufferNow - reservoir) / (cushion / 2) + 1)
        if bufferNow <= reservoir:
            rateNext = rateMin
        elif bufferNow >= reservoir + cushion:
            rateNext = rateMax
        elif fBufferNow >= ratePlus:
            rateNext = max(rate for rate in rates if rate < fBufferNow)
        elif fBufferNow <= rateMinus:
            rateNext = min(rate for rate in rates if rate > fBufferNow)
        else:
            rateNext = ratePrev

        return rateNext

    def request(self):
        self.requestsInFlight += 1

        self.quality = self.getQuality(self.quality, self.buffer())
        nextIndex = self.downloaded
        quality = self.frames[f"size{self.quality}"]
        frames = quality[nextIndex : nextIndex + constants.streamRequestCount]
        size = frames.sum()

        # NEW: stream=True for router to identify streaming clients
        message = Message.request(self.client.ip, self.server.ip, size, stream=True)

        self.client.sendDirect(message)

    def onReceiveIndirect(self, message: Message):
        self.requestsInFlight -= 1

        # always the same number of frames per chunk
        self.downloaded += constants.streamRequestCount

        # restart playback if possible
        if self.canResumePlayback():
            self.stalling = False
            self.playFrame()

            nextFrameTime = simulator.time + constants.streamFrameTime
            self.enqueue(Event(nextFrameTime))
        else:
            self.logBuffer()

        # if buffer dropped below threshold immediately download next chunk
        while self.needRequest():
            self.request()

    # NEW: handle EBN from router
    def onReceiveDirect(self, message: Message):
        if message.command != Command.EBN:
            return
        self.lastExplicitBufferNotification = message.payload

    def canContinuePlayback(self):
        return self.currentFrame < self.downloaded

    def canResumePlayback(self):
        return self.stalling and self.buffer() >= minimumPlaybackBuffer

    def playFrame(self):
        self.currentFrame += 1
        self.logBuffer()

    # Playback Process
    def process(self, event: Event):
        if event.payload == eventPeriodic:
            self.periodicBufferLog()
            return
        if event.payload == eventDelayedStart:
            # kickstart with first request
            # same trick as with downloads, having two requests running in parallel
            # keeps the TCP pipe from running empty and falling back to slow start
            self.request()
            self.request()
            return

        self.playFrame()

        if self.canContinuePlayback():
            nextFrameTime = simulator.time + constants.streamFrameTime
            self.enqueue(Event(nextFrameTime))
        else:
            self.stalling = True
            self.logBuffer()

        # we request new frames if we drop below a buffer threshold
        if self.needRequest():
            self.request()


class RequestBasedABRStream(Stream):

    def getQuality(self, ratePrev, bufferNow):

        rates = [1, 2, 4, 8]
        rateMax = max(rates)
        rateMin = min(rates)
        
        # New: handle EBN from router
        if simulator.time >= self.lastAdaptationTimestamp + self.ebnCooldown and self.lastExplicitBufferNotification:
            if self.lastExplicitBufferNotification == EBNType.BUFFER_AVAILABLE:
                rateNext =  int(min(ratePrev * 2, rateMax))
            elif self.lastExplicitBufferNotification == EBNType.BUFFER_DEPLETING:
                rateNext =  int(max(ratePrev / 2, rateMin))
            elif self.lastExplicitBufferNotification == EBNType.BUFFER_STABLE:
                rateNext = ratePrev

            self.lastExplicitBufferNotification = None
            self.lastAdaptationTimestamp = simulator.time
            return rateNext
        return ratePrev


class HybridABRStream(Stream):

    def getQuality(self, ratePrev, bufferNow):

        rates = [1, 2, 4, 8]
        rateMax = max(rates)
        rateMin = min(rates)
        
        # New: handle EBN from router
        if simulator.time >= self.lastAdaptationTimestamp + self.ebnCooldown and self.lastExplicitBufferNotification:
            if self.lastExplicitBufferNotification == EBNType.BUFFER_AVAILABLE:
                rateNext = int(min(ratePrev * 2, rateMax))
            elif self.lastExplicitBufferNotification == EBNType.BUFFER_DEPLETING:
                rateNext = int(max(ratePrev / 2, rateMin))
            elif self.lastExplicitBufferNotification == EBNType.BUFFER_STABLE:
                rateNext = super().getQuality(ratePrev, bufferNow)

            self.lastExplicitBufferNotification = None
            self.lastAdaptationTimestamp = simulator.time
            return rateNext
        return ratePrev