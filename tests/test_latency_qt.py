"""Offscreen receiver checks, no camera, network or display required."""
import ctypes as C
import os
import unittest
from unittest.mock import patch,Mock
from common import Playout, LATENCIES
try:
    from PyQt5 import QtWidgets as W
except ImportError:
    W=None

@unittest.skipUnless(W,'Qt5 requis sur la station')
class QtPlayback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        cls.app=W.QApplication.instance() or W.QApplication([])

    def test_controls(self):
        from pi_app import Lane
        lane=Lane(1)
        self.assertEqual(lane.latency.count(),5)
        lane.sync.setChecked(True)
        self.assertEqual(lane.latency.currentIndex(),3)
        lane.latency.setCurrentIndex(0)
        self.assertFalse(lane.sync.isChecked())
        for proto in (0,1):
            lane.protocol.setCurrentIndex(proto)
            for i,depth in enumerate(LATENCIES):
                lane.latency.setCurrentIndex(i)
                lane.controls(False)
                self.assertFalse(lane.latency.isEnabled())
                lane.controls(True)
                self.assertTrue(lane.latency.isEnabled())
                self.assertEqual(lane.sync.isEnabled(),not proto and depth!=6)
                self.assertEqual(lane.latency.currentIndex(),i)
        lane.close()

    def test_wait_and_submit(self):
        import time
        from pi_app import Lane
        lane=Lane(1)
        lane.output=Mock()
        lane.since=time.monotonic()
        buf=C.create_string_buffer(16*16*4)
        for depth in LATENCIES:
            lane.playout=Playout(depth)
            with patch.object(lane.playout,'now',return_value=10**9):
                lane.receive(buf,16,16,0,30,1)
            target=10**9+(1 if depth==6 else depth)*10**9//30
            if depth:
                with patch.object(lane.playout,'now',return_value=target-1):
                    lane.present()
                    self.assertEqual(len(lane.pending),1)
            with patch.object(lane.playout,'now',return_value=target):
                lane.present()
                self.assertFalse(lane.pending)
                self.assertEqual(lane.playout.stats()['queueSamples'],1)
        self.assertEqual(lane.output.update.call_count,len(LATENCIES))
        lane.close()

    @patch('pi_app.camera_vulkan',return_value=True)
    def test_vulkan_send_profiles(self,available):
        from pi_app import Lane
        lane=Lane(0)
        lane.capabilities={'csi:0':dict(modes=[
            dict(width=1920,height=1080,format='YUV420',rates=[15,30]),
            dict(width=3840,height=2160,format='YUV420',rates=[15])])}
        lane.source.addItem('Test','csi:0')
        for i in [0,1]:
            lane.protocol.setCurrentIndex(i)
            lane.select_capture(dict(height=2160,fps=15,transform='hd'))
            self.assertEqual(lane.transform.currentIndex(),2)
            self.assertEqual(lane.mode.currentData()['height'],2160)
            lane.controls(False)
            self.assertFalse(lane.transform.isEnabled())
            lane.controls(True)
            lane.select_capture(dict(height=1080,fps=30,transform='mirror'))
            self.assertEqual(lane.transform.currentIndex(),1)
            with self.assertRaises(ValueError):
                lane.select_capture(dict(height=1080,fps=30,transform='hd'))
            lane.select_capture(dict(height=1080,fps=30))
            self.assertEqual(lane.transform.currentIndex(),0)
        lane.close()
