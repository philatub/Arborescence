import json
import plistlib
import tempfile
import unittest
from pathlib import Path
from pi_station import VERSION, ipv4_args, rates, load, save

class Station(unittest.TestCase):
    def test_bundled_station_version(self):
        info=Path(__file__).resolve().parents[1]/'mac'/'Info.plist'
        with info.open('rb') as f:
            self.assertEqual(VERSION,plistlib.load(f)['CFBundleShortVersionString'])

    def test_profile(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'settings'/'startup.json'
            self.assertEqual(load(path,[]),[])
            route=[dict(op='receive',lane=2,address='192.0.2.1:6502',display='HDMI-A-2',sync=True)]
            save(path,route)
            self.assertEqual(load(path,[]),route)
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            save(path,[])
            self.assertEqual(json.loads(path.read_text()),[])

    def test_network(self):
        args=ipv4_args('manual','192.0.2.45/24','192.0.2.1','192.0.2.10,192.0.2.11')
        self.assertIn('192.0.2.45/24',args)
        self.assertIn('192.0.2.10,192.0.2.11',args)
        for ip in ['0.0.0.0/0','127.0.0.1/8','192.0.2.0/24','192.0.2.255/24','bad','10.0.0.1/24']:
            with self.assertRaises(ValueError):
                ipv4_args('manual',ip,'192.0.2.1','')
        self.assertEqual(ipv4_args('auto','','','')[1],'auto')

    def test_cpu_and_bandwidth(self):
        m=rates((1,10,5,0,0),(3,410,105,25000000,3000000))
        self.assertEqual(m,dict(cpu=75.0,rx=100.0,tx=12.0))
