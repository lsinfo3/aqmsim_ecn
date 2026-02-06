from node import *


# super dumb server, just receives requests with size and responds with the same size
class Server(Node):
    def __init__(self, name, router):
        super().__init__(name, None, router)

    def receiveDirect(self, message):
        super().receiveDirect(message)

        # NEW: in order for the router to distinguish streaming clients
        if "stream_server" in self.name:
            stream = True
        else:
            stream = False

        if message.command == Command.REQUEST:
            response = Message.response(message, message.size, stream=stream)
            self.sendIndirect(response)
