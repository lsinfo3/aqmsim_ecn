import math
import cli

# NOTE: times all in second
# utility for easy conversions
thousand = 10**3
million = 10**6
billion = 10**9

second = 1
minute = 60 * second
hour = 60 * minute
day = 24 * hour
millisecond = second / 1000

# MTU and MSS is a very non-static thing because it depends on the entire node chain
# and also is very dynamic in nature
# given that QUIC on YouTube really seems to like 1294 use that eventually
mtu = 1294
# https://en.wikipedia.org/wiki/Maximum_segment_size
# approximation without headers, base multiple for congestion window
mss = mtu
maxPayload = mtu  # alias
# TCP retransmission timeout, has to be bigger than 2x latency
# theoretically has to be calculated dynamically: https://datatracker.ietf.org/doc/html/rfc6298
# but 1sec is a SHOULD minimum value
rto = 1 * second

# if the buffer is big (>2x BDP), then we reach relatively close to this bandwidth on the receiving end
# if it is small (<1x BDP), then we lose 20%+ of peak bandwidth TODO: Selective ACKS might improve this but honestly just increase output bandwidth
routerBandwidth = cli.bandwidth * million # byte/s
# constant so that packets arrive in the order they were sent in, but >0 because congestion control updates each RTT
# one sided delay but as we have an assymetric sender/receiver topology that doesnt matter
routerDelay = cli.routerDelay * millisecond
# bandwidth delay product divided by mtu is how big the window should be in theory, measured in full packets
bdp = routerBandwidth * (routerDelay * 2)

# when the buffer size is large in relation to BDP and because timers get restarted whenever an ACK is received
# we essentially contiously dump more data into the link and increase the CWND at the rate the bandwidth allows
# so we get a pretty much linear increase in CWND until the buffer is (potentially) eventually full
# maximum bytes of payload stored in router buffer
# TODO: Sensible values for buffer with more than one flow, something with BDP * sqrt(n)?
# TODO: bdp * 1 causes weird bursts of DUPACKs and timeouts sometimes during AIMD,
# does not happen with >1x sooo we just patch that with that
dropTailBufferCapacity = cli.droptailBufferCapacity

# RED https://www.icir.org/floyd/papers/early.twocolumn.pdf
redMinTh = bdp * 0.2
redMaxTh = bdp * 2.5
redWq = 0.0025  # often used value from paper
redMaxP = 1 / 50  # first value i found in paper
redBufferCapacity = max(redMaxTh, bdp * 1.5)

# ARED https://www.icir.org/floyd/papers/adaptiveRed.pdf
# constants according to Section 4.3
# TODO: we have a pretty insane delay target here
# because with reasonable (5-10ms) throughput suffers
aredDelayTarget = cli.aredDelayTarget * millisecond
aredMinTh = cli.aredMinTh
aredMaxTh = cli.aredMaxTh
aredWq = cli.aredWq
aredMaxP = cli.aredMaxP
aredInterval = cli.aredInterval * second
aredTarget = cli.aredTarget
aredAlpha = cli.aredAlpha
aredBeta = cli.aredBeta
aredBufferCapacity = cli.aredBufferCapacity

streamFramesPerSecond = 30
streamFrameTime = second / streamFramesPerSecond  # time each frame is displayed
streamRequestDuration = 5 * second  # playtime to be downloaded per request
streamRequestCount = streamRequestDuration * streamFramesPerSecond
streamLogPeriod = 0.1 * second

# crosstraffic parameters
# TODO: pulled those numbers out of my ass, possible sources
# https://arxiv.org/abs/2107.03272
# https://allendowney.com/research/filesize/
# https://www-sop.inria.fr/members/Giovanni.Neglia/publications/chuchuk22isgc.pdf
trafficSteadyVolume = 20 * million  # each steady crosstraffic download is 50 MB
trafficSteadyThroughput = 2 * million  # in Bytes per second on average
trafficSteadyInterval = trafficSteadyVolume / trafficSteadyThroughput

# TODO: sources for website average size
# TODO: sources for website average number HTTP requests
# assuming one load per minute per user
trafficBurstyThroughput = 2 * million  # in Bytes per second on average
trafficBurstyTotalVolumeMean = 2 * million  # depending on source average is 1.5-3MB
# even if we have way more requests, rather few different servers with http connection reuse seems fair
trafficBurstyCountMean = 20
trafficBurstyCountStd = 4  # 95% of requests between 12 and 28 URLs which seems fair
trafficBurstyInterval = trafficBurstyTotalVolumeMean / trafficBurstyThroughput

# each request is then normal distributed size such that the total mean still holds
trafficBurstyVolumeMean = trafficBurstyTotalVolumeMean / trafficBurstyCountMean
# the standard deviation is a little bit more funky to reason about
# because NORM x NORM != NORM
trafficBurstyVolumeStd = trafficBurstyVolumeMean / 4

# maximum requested data that can be pending at once
# optimization measure because extremely long queues dont scale well (~6x speedup)
downloadMaxSize = routerBandwidth * 4

# NEW: PIE
pieQdelay_ref = cli.pieQdelay * millisecond
pieMax_burst = cli.pieMaxBurst * millisecond
pieBufferCapacity = cli.pieBufferCapacity

# NEW: CoDel
codelTarget = cli.codelTarget * millisecond
codelInterval = cli.codelInterval * millisecond
codelBufferCapacity = cli.codelBufferCapacity

# NEW: Proposed method by Morais
moraisMinTh = cli.moraisMinTh * millisecond
moraisMaxTh = cli.moraisMaxTh * millisecond
moraisBufferCapacity = cli.moraisBufferCapacity

# NEW: AQM-Assisted ABR ebn
ebnCooldown = cli.ebnCooldown * second
ebnMinTh = cli.ebnMinTh
ebnMaxTh = cli.ebnMaxTh