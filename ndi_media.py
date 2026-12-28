"""Optional NDI runtime. No SDK code or binaries distributed."""
import ctypes as C
from functools import lru_cache
import os
import ipaddress
import re
import subprocess
import sys
import threading
import time
from common import ROOT, P, I, native, camera_size, camera_rate
from pi_media import prepare_capture, camera_frames, SendMeter, direct_size

S, B, L = C.c_char_p, C.c_bool, C.c_int64

class Source(C.Structure):
    _fields_ = [('name', S), ('url', S)]

class Receiver(C.Structure):
    _fields_ = [('source',Source),('color',I),('bandwidth',I),('fields',B),('name',S)]

class Sender(C.Structure):
    _fields_ = [('name',S),('groups',S),('clock_video',B),('clock_audio',B)]

class Video(C.Structure):
    _fields_ = [('width',I),('height',I),('format',I),('num',I),('den',I),
                ('aspect',C.c_float),('scan',I),('tc',L),('data',P),('stride',I),
                ('metadata',S),('pts',L)]

def fourcc(code):
    return int.from_bytes(code.encode('ascii'),'little')

@lru_cache(maxsize=1)
def runtime():
    paths = (['/usr/local/lib/libndi.dylib'] if sys.platform=='darwin' else
             [str(ROOT/'build/ndi/libndi.so.6'),'libndi.so.6'])
    if sys.platform=='win32':
        from win_media import ndi_paths
        paths=ndi_paths()
    if os.getenv('ARBO_NDI_LIBRARY'):
        paths=[os.environ['ARBO_NDI_LIBRARY']]
    for path in paths:
        try:
            lib=C.CDLL(path)
            for name, result, *args in [
                ('initialize',B),('find_create_v2',P,P),('find_destroy',None,P),
                ('find_wait_for_sources',B,P,I),
                ('find_get_current_sources',C.POINTER(Source),P,C.POINTER(C.c_uint)),
                ('recv_create_v3',P,C.POINTER(Receiver)),('recv_destroy',None,P),
                ('recv_capture_v2',I,P,C.POINTER(Video),P,P,I),
                ('recv_free_video_v2',None,P,C.POINTER(Video)),
                ('send_create',P,C.POINTER(Sender)),('send_destroy',None,P),
                ('send_get_no_connections',I,P,I),
                ('send_send_video_v2',None,P,C.POINTER(Video))]:
                setattr(lib,name,native(lib,'NDIlib_'+name,result,*args))
            if lib.initialize():
                return lib
        except (OSError,AttributeError):
            continue
    raise RuntimeError('Bibliothèque NDI absente ou incompatible')

class FindConfig(C.Structure):
    _fields_ = [('local', B), ('groups', S), ('extra_ips', S)]

# NDI pointers belong to the finder. Copy both strings before releasing it.
# A short-lived hint is only used for a source with one unambiguous endpoint.
_hints = {}
_hint_lock = threading.Lock()

def discover(seconds=2, extra_ip=None, *, peer_only=False):
    lib=runtime()
    extra_ip = extra_ip or os.getenv('ARBO_NDI_PEER')
    config=None
    if peer_only and not extra_ip:
        raise ValueError('Adresse requise pour la recherche ciblée')
    if extra_ip:
        ip=ipaddress.IPv4Address(extra_ip)
        if not ip.is_private or ip.is_unspecified or ip.is_loopback or ip.is_multicast:
            raise ValueError('Adresse privée de la source NDI requise')
        config=FindConfig(True,None,str(ip).encode())
    finder=lib.find_create_v2(C.byref(config) if config is not None else None)
    if not finder:
        raise RuntimeError('Découverte NDI indisponible')
    try:
        until=time.monotonic()+seconds
        while time.monotonic()<until:
            lib.find_wait_for_sources(finder,150)
        count=C.c_uint()
        rows=lib.find_get_current_sources(finder,C.byref(count))
        entries=[(rows[i].name,rows[i].url) for i in range(count.value) if rows[i].name]
        if extra_ip:
            # Keep recent endpoints from the other station during paired discovery.
            with _hint_lock:
                now=time.monotonic()
                matches=[]
                for key,(expires,endpoint) in list(_hints.items()):
                    if expires<=now or endpoint.partition(b':')[0]==config.extra_ips:
                        _hints.pop(key)
                for name in {name for name,_ in entries}:
                    urls={url for n,url in entries if n==name and url}
                    previous=_hints.get(name)
                    if len(urls)!=1 or (previous and previous[1] not in urls):
                        _hints.pop(name,None)
                    if len(urls)==1 and next(iter(urls)).partition(b':')[0]==config.extra_ips:
                        _hints[name]=(now+15,urls.pop())
                        matches.append(name.decode())
                if peer_only:
                    return matches
        return [name.decode() for name,_ in entries]
    finally:
        lib.find_destroy(finder)

def check_frame(f):
    if (not f.data or f.format not in (fourcc('BGRX'),fourcc('BGRA')) or
        f.scan!=1 or not 16<=f.width<=3840 or not 16<=f.height<=2160 or
        f.stride<f.width*4 or f.stride>65536 or f.den<=0 or not 0<f.num<=60*f.den or
        ((f.width>1920 or f.height>1080) and f.num>30*f.den)):
        raise ValueError('Flux NDI incompatible · vidéo progressive ≤ 1080p60 ou UHD 30')

class Stream:
    def __init__(self,value,deliver,direct=None,preview=False):
        self.preview=preview
        self.performance=None
        self.measure=False
        self.direct=direct
        if not value.strip() or '\0' in value or len(value)>512:
            raise ValueError('Choisir une source NDI')
        self.name=value.encode()
        self.deliver=deliver
        self.stopped=threading.Event()

    def stop(self):
        self.stopped.set()

    def run(self):
        lib=runtime()
        yuv=bool(self.direct and self.direct.yuv)
        with _hint_lock:
            expires,url=_hints.get(self.name,(0,None))
        # 1 requests packed UYVY for opaque video. Fastest may select a planar format.
        color=1 if yuv and getattr(self.direct,'packed_uyvy',False) else (100 if yuv else 0)
        cfg=Receiver(Source(None,url) if expires>time.monotonic() else Source(self.name,None),
                     color,0 if self.preview else 100,False,b'Arborescence')
        rx=lib.recv_create_v3(C.byref(cfg))
        if not rx:
            raise RuntimeError('Récepteur NDI indisponible')
        f=Video()
        try:
            last=time.monotonic()
            while not self.stopped.is_set():
                kind=lib.recv_capture_v2(rx,C.byref(f),None,None,150)
                if kind==4 or time.monotonic()-last>10 and kind!=1:
                    raise RuntimeError('Source NDI sans vidéo')
                if kind!=1:
                    continue
                try:
                    last=time.monotonic()
                    if self.direct:
                        if not direct_size(self.direct,f.width,f.height):
                            self.direct.fallback=True
                            raise ValueError('Définition incompatible avec le rendu direct')
                        if yuv:
                            if (not f.data or f.format!=fourcc('UYVY') or f.scan!=1 or not f.width*2<=f.stride<=65536
                                or f.den<=0 or not 0<f.num<=(30 if f.width>1920 else 60)*f.den):
                                self.direct.fallback=True
                                raise ValueError('NDI progressif UYVY attendu')
                        else:
                            check_frame(f)
                        self.direct.write(f.data,f.stride,f.pts,f.num,f.den)
                        continue
                    check_frame(f)
                    line=f.width*4
                    size=line*f.height
                    if f.stride==line:
                        buf=(C.c_ubyte*size).from_address(f.data)
                    else:
                        buf=C.create_string_buffer(size)
                        for y in range(f.height):
                            C.memmove(C.addressof(buf)+line*y,f.data+f.stride*y,line)
                    # Consumers must copy synchronously before free_video.
                    self.deliver(buf,f.width,f.height,f.pts,f.num,f.den)
                finally:
                    lib.recv_free_video_v2(rx,C.byref(f))
        finally:
            try:
                if self.measure and hasattr(lib,'NDIlib_recv_get_performance'):
                    total,lost=(C.c_int64*3)(),(C.c_int64*3)()
                    native(lib,'NDIlib_recv_get_performance',None,P,P,P)(rx,total,lost)
                    self.performance=dict(total=total[0],dropped=lost[0])
            finally:
                lib.recv_destroy(rx)

class Publisher:
    def __init__(self,name):
        self.lib=runtime()
        self.cfg=Sender(name.encode(),None,False,False)
        self.tx=self.lib.send_create(C.byref(self.cfg))
        if not self.tx:
            raise RuntimeError('Émetteur NDI indisponible')

    def connected(self,ms=0):
        self.count=max(0,self.lib.send_get_no_connections(self.tx,ms))
        return self.count>0

    def send(self,buf,w,h,fps,fmt='I420'):
        if fmt not in ('I420','UYVY','BGRX') or len(buf)<w*h*{'I420':3,'UYVY':4,'BGRX':8}[fmt]//2:
            raise ValueError('Tampon NDI invalide')
        f=Video(w,h,fourcc(fmt),*camera_rate(fps),w/h,1,2**63-1,C.addressof(buf),
                w*{'I420':1,'UYVY':2,'BGRX':4}[fmt],None,0)
        self.lib.send_send_video_v2(self.tx,C.byref(f))

    def close(self):
        if self.tx:
            self.lib.send_destroy(self.tx)
            self.tx=None

class Camera:
    def __init__(self,device,w,h,fps,name,notify,fmt="",settings=None,cap=None,sampling="420"):
        if not camera_size(w,h,fps) or not re.fullmatch(r'[\w .-]{1,26}',name):
            raise ValueError('Nom ou profil NDI invalide')
        self.device=device
        # A linear CPU copy is cheaper than repeated SDK reads from the Pi GPU mapping.
        self.cache_uhd_output=device.startswith('csi:') and (w,h)==(3840,2160)
        self.fmt,self.settings,self.cap=fmt,settings or {},cap or {}
        self.pending_settings,self.result=None,''
        self.w,self.h,self.fps=w,h,fps
        prepare_capture(self,sampling)
        self.name,self.notify=name,notify
        self.stopped=threading.Event()
        self.process=None

    def transport(self):
        return dict(receivers=getattr(getattr(self,'publisher',None),'count',0))

    def stop(self):
        self.stopped.set()
        proc=self.process
        if proc and proc.poll() is None:
            proc.kill()

    def run(self):
        pub=self.publisher=Publisher(self.name)
        try:
            while not self.stopped.is_set():
                self.stats=None
                self.notify('NDI en attente · '+self.name)
                while not pub.connected(150):
                    if self.stopped.wait(.05):
                        return
                if self.stopped.is_set():
                    break
                self.notify('Caméra active · NDI')
                meter=SendMeter(self)
                frames=camera_frames(self)
                try:
                    for raw in frames:
                        if self.stopped.is_set() or not pub.connected():
                            break
                        begin=time.monotonic()
                        pub.send(raw,*getattr(self,'tx_size',(self.w,self.h)),self.fps,'UYVY' if self.sampling=='422' else 'I420')
                        meter.add(0,begin,begin,getattr(raw,"sequence",self.sequence),getattr(raw,"ready_at",None))
                finally:
                    frames.close()
        finally:
            pub.close()

if __name__=='__main__':
    import json
    try:
        print(json.dumps(discover()))
    except RuntimeError as err:
        sys.exit(str(err))
