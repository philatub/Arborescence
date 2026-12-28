"""Offline instrumentation checks. Run with unittest discover -s experimental/vulkan."""
import unittest
from bench import summary
from latency import latency


class Metrics(unittest.TestCase):
    def test_rollover(self):
        rows = [(i/30, frame, .002, .004, .001)
                for i, frame in enumerate((65535, 0, 3, 3, 2))]
        data = summary(rows, 5/30, .1, 30)
        self.assertEqual((data['missed'], data['duplicates'], data['backwards']), (2, 1, 1))
        self.assertEqual(data['rate'], 30)
        self.assertEqual(data['cpu_pct'], 60)
        self.assertEqual(data['gpu_duty_pct'], 3)
        self.assertEqual(data['p95_ms'], 2)
        self.assertEqual(data['late'], 0)

    def test_jitter(self):
        data = summary([(0, 1, 0, 0, -1), (.06, 2, 0, 0, -1)], .1, .01, 30)
        self.assertIsNone(data['gpu_duty_pct'])
        self.assertEqual(data['late'], 1)
        self.assertEqual(data['interval95_ms'], 60)

    def test_clock_mapping(self):
        t0, t1 = (.002, 20, 10), (.004, 30, 10.001)
        data = latency([(25, 4), (29, 5)], {'4':14.9895, '5':18.9791}, t0, t1)
        self.assertEqual(data, dict(latency50_ms=10, latency95_ms=20, half_rtt_ms=2, drift_ms=1))
        with self.assertRaises(ValueError):
            latency([(25, 4)], {'4':14.9895}, t1, t0)
        with self.assertRaises(KeyError):
            latency([(25, 4)], {}, t0, t1)
