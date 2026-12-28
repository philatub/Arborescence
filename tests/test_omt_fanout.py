"""Loopback only. OMT fans out to independent unicast TCP connections."""
import socket
import threading
import time
import unittest

from bridge import Publisher
from common import HEADER, SUB, exact


class MultiReader(unittest.TestCase):
    def setUp(self):
        self.pub = Publisher('127.0.0.1', 0)
        self.addCleanup(self.pub.close)
        threading.Thread(target=self.pub.serve, daemon=True).start()

    def connect(self):
        s = socket.create_connection(self.pub.server.getsockname(), timeout=2)
        self.addCleanup(s.close)
        self.subscribe(s)
        return s

    def subscribe(self, s, msg=SUB):
        s.sendall(HEADER.pack(1,1,0,0,len(msg)) + msg)

    def wait_count(self, count):
        stop = time.monotonic() + 2
        while self.pub.receivers != count and time.monotonic() < stop:
            time.sleep(.005)
        self.assertEqual(self.pub.transport()['receivers'], count)

    def read(self,s,expected):
        data = bytearray(len(expected))
        exact(s,data)
        self.assertEqual(data, expected)

    def test_disconnect_and_resubscribe(self):
        readers = [self.connect() for _ in range(8)]
        self.wait_count(8)
        self.subscribe(readers[0])
        self.pub.publish_frame(b'frame1')
        for s in readers:
            self.read(s,b'frame1')
        self.subscribe(readers[0], b'<OMTSubscribe Video="false" />')
        self.wait_count(7)
        readers[-1].close()
        self.wait_count(6)
        self.pub.publish_frame(b'frame2')
        for s in readers[1:-1]:
            self.read(s,b'frame2')
        self.subscribe(readers[0])
        self.wait_count(7)
        self.pub.publish_frame(b'frame3')
        self.read(readers[0],b'frame3')
        self.pub.close()
        self.wait_count(0)

    def test_burst_limit(self):
        self.pub.queue_limit = 3
        reader = self.connect()
        self.wait_count(1)
        with self.pub.condition:
            for n in range(4):
                self.pub.publish_frame(bytes([n]))
            self.assertEqual(self.pub.transport()['skipped'],3)
        self.read(reader,bytes([3]))

    def test_stalled_reader_keeps_latest_complete_frame_only(self):
        slow, fast = self.connect(), self.connect()
        self.wait_count(2)
        port = slow.getsockname()[1]
        blocked, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        def write(sock, packet):
            if sock.getpeername()[1] == port:
                blocked.set()
                release.wait(timeout=3)
            sock.sendall(packet)
        self.pub.write_packet = write
        self.pub.publish_frame(b'A')
        self.assertTrue(blocked.wait(1))
        self.read(fast,b'A')
        for n in range(20):
            self.pub.publish_frame(bytes([n]))
            self.read(fast,bytes([n]))
        self.assertEqual(self.pub.transport()['skipped'],19)
        release.set()
        self.read(slow,b'A'+bytes([19]))
