"""Check the reporting window and counter units without a camera or GPU."""
import json
import unittest
from experimental.vulkan.analyze_multiview import FIELDS, read_reports, rows


def sample(seconds, decoded, updated, drawn, final=False):
    lane = dict(decoded=decoded, updated=updated, drawn=drawn, discarded=2,
                overwritten=1, late=0, over200=1)
    report = dict(seconds=seconds, ticks=seconds*15, both=updated-1,
                  protocol='OMT', lanes=[lane, lane])
    return ('MVRESULT ' if final else 'MVPROGRESS ') + json.dumps(report)


class ReportTests(unittest.TestCase):
    def test_intervals_and_total(self):
        logs = ['ignored', sample(60, 900, 899, 898), sample(61, 915, 913, 910, True)]
        results = [dict(zip(FIELDS, r)) for r in rows(1, read_reports(logs))]
        self.assertEqual(len(results), 6)
        self.assertEqual(results[2]['draw_fps'], 12)
        self.assertEqual(results[2]['update_fps'], 14)
        self.assertEqual(results[2]['decode_fps'], 15)
        self.assertEqual(results[4]['interval'], 'total')
        self.assertEqual(results[4]['overwritten'], 1)
        self.assertEqual(results[4]['decoded'], 915)

    def test_never_publish_partial_or_restarted_measurement(self):
        with self.assertRaises(ValueError):
            read_reports([sample(60, 899, 898, 897)])
        with self.assertRaises(ValueError):
            list(rows(1, read_reports([sample(60, 899, 898, 897),
                                       sample(120, 10, 10, 10, True)])))
