"""Renderer regression checks. No Vulkan loader, network or display needed."""
from collections import deque
import ctypes as C
import unittest
from unittest.mock import Mock, patch

import vulkan_display as vk


class Presentation(unittest.TestCase):
    def setUp(self):
        v = self.v = vk.Vulkan.__new__(vk.Vulkan)
        v.window = v.stall = v.shape = None
        v.ptr = 1
        v.warmup = False
        v.mapped = False
        v.flight = {}
        v.direct_frames = 0
        v.fallback = False
        v.slot = v.discarded = v.presented = v.dropped = 0
        v.playout = Mock(frames=1)
        v.playout.now.return_value = 10
        v.free, v.ready = deque(), deque()
        v.lib = Mock()
        v.lib.available.return_value = v.lib.present.return_value = 1
        self.buf = C.create_string_buffer(1)
        v.lib.buffer.return_value = C.addressof(self.buf)

    def test_latest_due_and_slot_rotation(self):
        v = self.v
        for t in (8, 10, 11):
            v.ready.append((t, C.create_string_buffer(bytes([t]), 1), t))
        self.assertEqual(v.pump(), 0)
        self.assertEqual((self.buf.raw, v.discarded, v.presented, v.slot), (b'\x0a', 1, 1, 1))
        self.assertEqual(len(v.free), 2)
        self.assertEqual(v.pump(), 0)
        v.lib.present.assert_called_once_with(1, 0)
        v.playout.now.return_value = 11
        self.assertEqual(v.pump(), 0)
        v.lib.present.assert_called_with(1, 1)
        self.assertEqual((v.slot, len(v.ready)), (0, 0))

    def test_busy_then_timeout(self):
        v = self.v
        v.ready.append((1, self.buf, 0))
        v.lib.available.return_value = 2
        with patch.object(vk.time,'monotonic',side_effect=[0, 2.1]):
            self.assertEqual(v.pump(), 0)
            self.assertFalse(v.fallback)
            self.assertEqual(v.pump(), -1)
        self.assertTrue(v.fallback)
        v.lib.buffer.assert_not_called()
        self.assertEqual((v.slot, len(v.ready)), (0, 1))

    def test_no_swap_image_then_error(self):
        v = self.v
        v.ready.append((1, C.create_string_buffer(1), 0))
        v.lib.present.side_effect = [2, 0]
        self.assertEqual(v.pump(), 0)
        self.assertEqual(v.pump(), -1)
        self.assertTrue(v.fallback)
        self.assertEqual(v.presented, 0)

    def test_direct_buffer_returned_after_fence(self):
        v=self.v
        v.mapped=True
        self.buf.slot=1
        v.ready.append((1,self.buf,0))
        v.lib.available.side_effect=[1,2,1]
        for expected in [0,0,1]:
            self.assertEqual(v.pump(),0)
            self.assertEqual(len(v.free),expected)
        v.lib.buffer.assert_not_called()
        v.lib.present.assert_called_once_with(1,1)
        self.assertIs(v.free[0],self.buf)
        self.assertEqual(v.direct_frames,1)

    def test_source_geometry(self):
        self.assertFalse(self.v.accept_size(1280, 720))
        with patch.object(vk.C,'create_string_buffer',return_value=self.buf):
            self.assertTrue(self.v.accept_size(3840, 2160))
        self.assertEqual(len(self.v.free), 4)
        self.assertFalse(self.v.accept_size(1920, 1080))
