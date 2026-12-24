"""OMT 1.0, progressive VMX1 SDR only. PTS are expressed in 100 ns units."""
import ctypes as C
from pathlib import Path
import sys
import struct
import time

ROOT = Path(__file__).resolve().parent
CODEC_PATH = ROOT/'build'/('libarbo.dll' if sys.platform=='win32' else 'libarbo.so')
HEADER = struct.Struct("<BBqHI")
VIDEO = struct.Struct("<4siiiifii")
SUB = b'<OMTSubscribe Video="true" />\0'
HZ = 10_000_000
W, H = 1920, 1080
FORMATS = {480:640,720:1280,1080:1920,2160:3840}
RATES = (24,25,30,50,60)
MAX_PACKET = 10*1024*1024


def profile(height, fps):
    if height not in FORMATS or fps not in RATES or (height==2160 and fps>30):
        raise ValueError('Profil hors plage · UHD limité à 30 i/s')
    width=FORMATS[height]
    return width, VIDEO.pack(b'VMX1',width,height,fps,1,width/height,0,601 if height==480 else 709)


SIZE = W * H * 4
CAP = SIZE + 65536
INFO = VIDEO.pack(b'VMX1', W, H, 60, 1, W/H, 0, 709)
P, I = C.c_void_p, C.c_int


def native(lib, name, result, *args):
    f = getattr(lib, name)
    f.argtypes, f.restype = args, result
    return f


class Codec:
    def __init__(self, threads, width=W, height=H, color=709):
        lib = C.CDLL(str(CODEC_PATH))
        self.destroy = native(lib, 'VMX_Destroy', None, P)
        self.encode = native(lib, 'ar_encode', I, P, P, I, P, I)
        self.decode = native(lib, 'ar_decode', I, P, P, I, P, I)
        self.pattern = native(lib, 'ar_pattern', None, P, I, I, I, I, I)
        if color == 709:
            self.ctx = native(lib, 'ar_new', P, I, I, I)(width, height, threads)
        else:
            self.ctx = native(lib, 'ar_sd', P, I, I, I)(width, height, threads)
        if not self.ctx:
            raise RuntimeError("VMX indisponible")

    def close(self):
        if self.ctx:
            self.destroy(self.ctx)
            self.ctx = None


def exact(s, dst):
    view = memoryview(dst).cast('B')
    while view:
        count = s.recv_into(view)
        if not count:
            raise EOFError("Connexion fermée")
        view = view[count:]


def stamp(frame, fps=60):
    return frame * HZ // fps


def index(pts, fps=60):
    return (pts * fps + HZ//2) // HZ


def deadline(frame, fps=60):
    return frame * 1_000_000_000 // fps


def wait_until(target):
    # Wall time is shared by the hosts. Local intervals use monotonic clocks.
    while True:
        delta = target - time.time_ns()
        if delta <= 0:
            return
        if delta > 2_000_000_000:
            raise RuntimeError("Vérifier la synchronisation des horloges")
        time.sleep(delta / 1e9)


def parse_header(buf):
    version, kind, pts, extra, length = HEADER.unpack(buf)
    if version != 1 or kind not in (1, 2) or not 0 < length <= MAX_PACKET+32 or extra > length:
        raise ValueError("En-tête OMT invalide")
    if kind == 1 and length > 65536:
        raise ValueError("Métadonnées trop longues")
    if kind == 2 and length - extra <= VIDEO.size:
        raise ValueError("Vidéo vide")
    return kind, pts, extra, length
