from aqm import *


# interface for hosts
# makes sure no erroneous messages, packets, or headers get sent
class Host(Process):

    def checkIntSize(item: Message | Packet):
        # only allow integer byte length packets and message to avoid float errors
        if item.size != int(item.size):
            raise Exception(f"item {item.__dict__} not int size at {simulator.time}s")
        else:
            # and convert to int to reduce annoying float prints
            item.size = int(item.size)

    def sendDirect(self, message: Message):
        Host.checkIntSize(message)

    def receiveDirect(self, message: Message):
        Host.checkIntSize(message)

    def sendIndirect(self, message: Message):
        Host.checkIntSize(message)

    def receiveIndirect(self, message: Message):
        Host.checkIntSize(message)

    # receiving message body
    def receivePacket(self, packet: Packet):
        Host.checkIntSize(packet)

    # receiving message header, abstracted away because small
    def receiveExpectedPackets(self, message: Message, expectedPackets: list[Packet]):
        Host.checkIntSize(message)

        # be robust against empty messages
        if not expectedPackets:
            raise Exception(f"message {message.__dict__} empty at {simulator.time}s")
