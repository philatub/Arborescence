"""OMT 1.0, progressive VMX1 SDR only. PTS are expressed in 100 ns units."""
import ctypes as C
from pathlib import Path
from collections import deque
from statistics import median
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


OMT_PROFILES = ('LQ','SQ','HQ')
# libvmx 31724bb · VMX_BITRATE_TABLE, in Mibit/s at 60 fps.
OMT_TARGETS = ((2160,(200,300,600)),(1440,(120,300,450)),(1080,(86,200,260)),
               (720,(45,68,136)),(0,(24,36,72)))

def omt_target(height,fps,quality):
    row=next(row for floor,row in OMT_TARGETS if height>=floor)
    return round(row[OMT_PROFILES.index(quality)]*1.048576*fps/60,2)

def sampling_options(fmt):
    # Only offer 422 when the device supplies full chroma height.
    if fmt=='UYVY-CSI':
        return ['422']
    if fmt.lower() in ('yuyv','uyvy','uyvy422','yuyv422','yuv422p','rgb24','bgr24','bgra','bgr0'):
        return ['420','422']
    return ['420']

class Codec:
    def __init__(self, threads, width=W, height=H, color=709, quality=None):
        lib = C.CDLL(str(CODEC_PATH))
        self.destroy = native(lib, 'VMX_Destroy', None, P)
        self.encode = native(lib, 'ar_encode', I, P, P, I, P, I)
        self.decode = native(lib, 'ar_decode', I, P, P, I, P, I)
        self.pattern = native(lib, 'ar_pattern', None, P, I, I, I, I, I)
        if quality is not None:
            self.ctx = native(lib,'ar_camera',P,I,I,I,I)(width,height,threads,OMT_PROFILES.index(quality))
        elif color == 709:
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

# Wire values are frame counts, independent of the order of the UI labels.
# The automatic mode transmits its capacity, never its current target.
AUTO_CAP = 6
LATENCIES = (0, 1, 2, 4, AUTO_CAP)
LATENCY_LABELS = ('Ultra Low Latency · 0 image', 'Live · 1 image',
                  'Synchronisé · 2 images', 'Sécurisé · 4 images', 'Adaptatif · 1 à 6 images')

def latency_frames(route):
    # Prior to 0.3.2 the only buffered mode was the OMT clock checkbox.
    frames = route.get('latency', 4 if route.get('sync') and route.get('protocol','OMT')=='OMT' else 0)
    if type(frames) is not int or frames not in LATENCIES:
        raise ValueError('Réserve attendue · 0, 1, 2, 4 images ou Adaptatif')
    return frames

class Playout:
    """One producer per lane. Only an explicit OMT clock uses wall time."""
    def __init__(self, frames, clocked=False):
        self.frames = latency_frames({'latency':frames})
        self.adaptive = frames==AUTO_CAP
        if clocked and self.adaptive:
            raise ValueError('Le mode adaptatif utilise une horloge locale')
        self.clocked = clocked and frames>0
        self.target_frames = 1 if self.adaptive else frames
        self.rate = None
        self.waits = deque(maxlen=180)

    def submitted(self, ready):
        self.waits.append(time.monotonic_ns()-ready)

    def stats(self):
        if not self.waits:
            return {}
        samples = sorted(self.waits)
        return dict(queueSamples=len(samples),queueTarget=self.target_frames,queueMs=round(median(samples)/1e6,2),
                    queueP95=round(samples[(len(samples)*95-1)//100]/1e6,2))


    def now(self):
        return time.time_ns() if self.clocked else time.monotonic_ns()

    def adaptive_delay(self, now, step):
        # Peak-to-peak timing variation over roughly two seconds. Include
        # isolated late frames. A good run releases one frame every 3 s.
        offset = now-self.seq*step
        self.offsets.append(offset)
        spread = max(self.offsets)-min(self.offsets)
        demand = min(AUTO_CAP, 1+(spread+step//2)//step)
        if demand >= self.target_frames:
            self.target_frames = demand
            self.release_at = now+3_000_000_000
        elif now >= self.release_at:
            self.target_frames -= 1
            self.release_at = now+3_000_000_000
        # Move deadlines gradually. Never insert an extra whole frame or
        # skip a deadline solely because the target changed.
        delta = self.target_frames*step-self.delay
        self.delay += min(step//10,max(-step//32,delta))
        return self.delay

    def due(self, pts, num, den):
        if not self.frames:
            return 0
        if den<=0 or num<den or num>60*den:
            raise ValueError('Cadence incompatible avec la réserve')
        now = self.now()
        if self.clocked:
            pos = index(pts,num)
            if den!=1 or num not in RATES or stamp(pos,num)!=pts or abs(now-100*pts)>10**9:
                raise ValueError('Horloge incompatible. Désactiver le suivi ou recaler la station.')
            return deadline(pos+self.frames,num)
        # Keep a rational timeline. A late frame can spend its reserve without
        # moving the queue. After a stall, resume on the first available frame.
        # Only restart the entire reserve after a full second of silence beyond
        # the nominal frame period, or when the format changes.
        period = den*10**9
        if (self.rate!=(num,den) or
                now-self.last_arrival > 10**9+period//num):
            self.rate = (num,den)
            self.origin = now
            self.seq = 0
            self.origins = deque(maxlen=31)
            if self.adaptive:
                self.target_frames = 1
                self.delay = period//num
                self.offsets = deque(maxlen=max(4, (2*num+den-1)//den))
                self.release_at = now+3_000_000_000
        self.last_arrival = now
        # Discard startup bias and track slow sender/receiver clock drift.
        # Limit the slew to 0.25 ms per frame, even after a noisy arrival.
        self.origins.append(now-self.seq*period//num)
        if len(self.origins)==self.origins.maxlen:
            delta = median(self.origins)-self.origin
            self.origin += max(-250_000,min(250_000,delta))
        if self.adaptive:
            target = self.origin+self.seq*period//num+self.adaptive_delay(now,period//num)
        else:
            target = self.origin + (self.seq+self.frames)*period//num
        # Only shift the clock by the part of a burst that does not fit.
        # Clamping to a moving upper bound also keeps deadlines ordered.
        latest = now + (2*self.frames+1)*period//(2*num)
        bounded = min(latest, max(now, target))
        if bounded != target:
            self.origin += bounded-target
            self.origins.clear()
            target = bounded
        self.seq += 1
        return target

# Camera profiles are negotiated with the driver. Unlike the Mac generator
# they also include non-16:9 sizes and fractional video rates.
def camera_rate(fps):
    import fractions
    if type(fps) not in (int,float) or not 1 <= fps <= 60:
        raise ValueError('Cadence de capture hors plage')
    for base in (24,30,60):
        if abs(fps-base*1000/1001)<.001:
            return base*1000,1001
    r=fractions.Fraction(str(fps)).limit_denominator(10000)
    return r.numerator,r.denominator

def camera_size(w,h,fps):
    return (type(w) is int and type(h) is int and 16<=w<=3840 and 16<=h<=2160
            and not (w%2 or h%2) and type(fps) in (float,int)
            and 1<=fps<=(30 if w>1920 or h>1080 else 60))

def camera_modes(rows):
    modes={}
    for fmt,w,h,rate in rows:
        fps=round(rate,3)
        if camera_size(w,h,fps):
            modes.setdefault((fmt,w,h),set()).add(fps)
    return [dict(format=f,width=w,height=h,rates=sorted(r)) for (f,w,h),r in modes.items()]

def validate_controls(cap,values,fps):
    import math
    if not isinstance(values,dict):
        raise ValueError('Réglages de capture invalides')
    settings={}
    allowed={c['key']:c for c in cap.get('controls',[])}
    for k,v in values.items():
        c=allowed.get(k)
        if (not c or type(v) not in (float,int) or not c['min']<=v<=c['max']
                or not math.isclose((v-c['min'])/c['step'],round((v-c['min'])/c['step']),abs_tol=.00001)
                or (c.get('choices') and str(int(v)) not in c['choices'])):
            raise ValueError('Réglage non proposé par la source · '+str(k)[:60])
        if k=='ExposureTime' and v>1000000/fps:
            raise ValueError('Temps de pose supérieur à la durée d’une image')
        settings[k]=int(v) if c['step']>=1 else round(v,5)
    for k in list(settings):
        c=allowed[k]
        if c.get('mode'):
            if settings.setdefault(c['mode'],c['manual'])!=c['manual']:
                raise ValueError('Passer en manuel · '+c['label'])
    return settings
