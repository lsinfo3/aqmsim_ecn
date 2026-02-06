from simulator import *
from router import *
import constants
from node import *


class Download(Process):
    server: Node
    client: Node

    volume: int  # data in bytes that should be downloaded in total
    remaining: int  # data in bytes that are not requested yet
    progress: int  # data in bytes that was succesfully received

    def __init__(self, name, router: Router, server: Node, volume: int, delay=0):
        super().__init__(name)
        self.server = server
        self.client = Node(f"{name}_node", server, router)
        self.client.setOnReceiveIndirect(self.onReceiveIndirect)

        self.server = server
        self.volume = volume
        self.remaining = volume
        self.progress = 0

        self.enqueue(Event(simulator.time + delay))

    # handling delayed start
    def process(self, event):
        # by sending two requests initiall
        # and requesting again once its finished in receiveIndirect
        # we always have one request buffered on the sender
        # so that transmission never dries out, but we dont dump all in the queue at once
        self.request(constants.downloadMaxSize)
        self.request(constants.downloadMaxSize)

    def request(self, maxSize: int):
        # stop if we dont have any more data to request
        if self.remaining <= 0:
            return

        # cap message size to an amount of packets thats OK complexity wise for the system
        size = min(maxSize, self.remaining)
        self.remaining -= size

        message = Message.request(self.client.ip, self.server.ip, size)
        self.client.sendDirect(message)

    def onReceiveIndirect(self, message: Message):
        self.progress += message.size
        self.request(constants.downloadMaxSize)

        if self.progress == self.volume:
            self.close()
            # print(f"{self.name} finished at {simulator.time}s")

    def close(self):
        self.server.close(self.client)

    def disableLogs(self):
        super().disableLogs()
        self.client.disableLogs()
        return self
