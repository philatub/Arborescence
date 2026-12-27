"""Offline checks for process-scoped NDI transport preferences."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from pi_station import ndi_sender_profile


class Transport(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        for ctx in (patch.dict(os.environ,{},clear=True),patch('sys.platform','linux'),
                    patch.object(Path,'home',return_value=self.home)):
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_scoped_profile(self):
        with patch.object(Path,'read_bytes',return_value=b'Raspberry Pi 4 Model B Rev 1.1'):
            with self.assertRaisesRegex(RuntimeError,'arrêt'):
                with ndi_sender_profile() as name:
                    self.assertEqual(name,'tcp')
                    cfg=Path(os.environ['NDI_CONFIG_DIR'])/'ndi-config.v1.json'
                    data=json.loads(cfg.read_text())['ndi']
                    self.assertEqual(data,{k:{'send':{'enable':False}} for k in ['rudp','unicast','tcp']})
                    raise RuntimeError('arrêt')
        self.assertNotIn('NDI_CONFIG_DIR',os.environ)
        self.assertFalse(cfg.exists())

    def test_existing_settings_take_priority(self):
        with patch.object(Path,'read_bytes',return_value=b'Raspberry Pi 4 Model B'):
            for key,val in [('NDI_CONFIG_DIR','custom'),('ARBO_NDI_TRANSPORT','default')]:
                with patch.dict(os.environ,{key:val}):
                    with ndi_sender_profile() as name:
                        self.assertEqual(name,'default')
                    self.assertEqual(os.environ[key],val)
            cfg=self.home/'.ndi'/'ndi-config.v1.json'
            cfg.parent.mkdir()
            cfg.write_text('custom')
            with ndi_sender_profile() as name:
                self.assertEqual(name,'default')
                self.assertNotIn('NDI_CONFIG_DIR',os.environ)
            self.assertEqual(cfg.read_text(),'custom')

    def test_other_platforms(self):
        for model in [b'Raspberry Pi 5 Model B',b'PC']:
            with patch.object(Path,'read_bytes',return_value=model):
                with ndi_sender_profile() as name:
                    self.assertEqual(name,'default')
        with patch('sys.platform','win32'),patch.object(Path,'read_bytes',side_effect=AssertionError):
            with ndi_sender_profile() as name:
                self.assertEqual(name,'default')


class Reception(unittest.TestCase):
    def test_receivers_use_the_same_clock(self):
        import ndi_receive as probe
        for protocol, name in [('ndi','Stream'), ('omt','OmtStream')]:
            with patch.object(probe, name) as receiver, patch.object(probe, 'time') as clock:
                clock.monotonic.side_effect=[0, 2.99, 3, 3.5, 4]
                def emit():
                    deliver=receiver.call_args.args[1]
                    for i in range(5):
                        deliver(None,3840,2160,1+i*5000000,2,1)
                receiver.return_value.run.side_effect=emit
                result=probe.measure('source',1,protocol=protocol)
                self.assertEqual(result['frames'],3)
                self.assertEqual(result['fps'],2)
                self.assertEqual(result['ptsGaps'],0)
                self.assertTrue(receiver.return_value.stop.called)

    def test_no_preview_or_false_success_on_omt_timeout(self):
        import ndi_receive as probe
        with patch.object(probe, 'OmtStream') as receiver:
            with self.assertRaises(ValueError):
                probe.measure('source',1,True,'omt')
            receiver.assert_not_called()
            receiver.return_value.run.side_effect=TimeoutError
            with self.assertRaises(TimeoutError):
                probe.measure('source',1,protocol='omt')
            receiver.return_value.stop.assert_called_once()

    def samples(self, pts):
        return [(i/10, stamp, 3840, 2160, 15, 1) for i, stamp in enumerate(pts)]

    def test_measured_rate_and_pts_gaps(self):
        from ndi_receive import summary
        stats=summary(self.samples([100, 666767, 2000100]))
        self.assertEqual(stats['fps'],10)
        self.assertEqual(stats['advertised'],[15,1])
        self.assertEqual(stats['ptsGaps'],1)

    def test_invalid_pts_and_format_change(self):
        from ndi_receive import summary
        rows=self.samples([0,0,0])
        self.assertIsNone(summary(rows)['ptsGaps'])
        rows[-1]=(0.2,0,640,360,15,1)
        with self.assertRaises(ValueError):
            summary(rows)
