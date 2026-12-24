import unittest
from bridge import osc
from common import HEADER, INFO, VIDEO, SUB, index, parse_header, stamp


class Protocol(unittest.TestCase):
    def test_grid(self):
        for frame in (0, 1, 2, 60, 106765432101, 106765432102):
            self.assertEqual(index(stamp(frame)), frame)
            self.assertEqual(stamp(frame+60)-stamp(frame), 10_000_000)

    def test_headers(self):
        self.assertEqual(HEADER.size,16)
        self.assertEqual(len(INFO),32)
        self.assertEqual(VIDEO.unpack(INFO)[:5],(b'VMX1',1920,1080,60,1))
        self.assertEqual(parse_header(HEADER.pack(1,1,0,0,len(SUB)))[0],1)
        for args in [(2,1,0,0,10),(1,2,0,0,32),(1,1,0,0,99999),(1,2,0,40,44)]:
            with self.assertRaises(ValueError):
                parse_header(HEADER.pack(*args))

    def test_osc(self):
        self.assertEqual(osc(2,1),b'/arborescence/2/mode\0\0\0\0,i\0\0\0\0\0\1')

class Session(unittest.TestCase):
    def test_patch(self):
        from regie import routes
        items = [{'channel': i, 'pattern':'bars'} for i in range(1,9)]
        self.assertEqual(len(routes({'version':1, 'outputs':items})), 8)
        for bad in [items+items[:1], [], [{'channel':0,'pattern':'bars'}]]:
            with self.assertRaises(ValueError):
                routes({'version':1, 'outputs':bad})
