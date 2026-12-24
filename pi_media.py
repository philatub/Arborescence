"""OMT endpoints for the Pi. No subscription or camera capture at import."""
import ctypes as C
from pathlib import Path
import ipaddress
import re
import shutil
import socket
import subprocess
import threading
import time

from bridge import Publisher
from common import HEADER, VIDEO, SUB, MAX_PACKET, ROOT, profile, Codec, native, P, I, exact, parse_header


def endpoint(value):
    host, sep, port = value.strip().removeprefix('omt://').rpartition(':')
    if not sep or not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ValueError('Adresse attendue : 192.168.1.10:6501')
    if not re.fullmatch(r'[a-zA-Z0-9._-]{1,253}', host):
        raise ValueError('Nom ou adresse IPv4 invalide')
    return host, int(port)


def cameras():
    devices = {}
    for path in sorted(Path('/sys/class/video4linux').glob('video*')):
        dev = '/dev/'+path.name
        info = subprocess.run(['v4l2-ctl','-d',dev,'-D'],capture_output=True,text=True,timeout=3).stdout
        if 'Video Capture' not in info:
            continue
        if 'usb-' in info.lower() or 'uvcvideo' in info:
            devices[dev] = 'USB · '+path.joinpath('name').read_text().strip()+' · '+dev
        elif 'bcm2835 mmal' in info:
            devices[dev] = 'Nappe CSI · V4L2 · '+dev
    exe = shutil.which('rpicam-vid') or shutil.which('libcamera-vid')
    if exe:
        result = subprocess.run([exe,'--list-cameras'],capture_output=True,text=True,timeout=5)
        for i, name in re.findall(r'(?m)^\s*(\d+)\s*:\s*(\S+)',result.stdout+result.stderr):
            devices['csi:'+i] = 'Nappe CSI · '+name
    return devices


def capture_command(device,w,h,fps):
    if re.fullmatch(r'csi:\d+',device):
        return [shutil.which('rpicam-vid') or 'libcamera-vid','-n','-t','0','--camera',
                device[4:],'--width',str(w),'--height',str(h),'--framerate',str(fps),
                '--codec','yuv420','-o','-']
    if not re.fullmatch(r'/dev/video\d+',device):
        raise ValueError('Caméra inconnue')
    return ['ffmpeg','-nostdin','-v','error','-f','v4l2','-framerate',str(fps),
            '-video_size',f'{w}x{h}','-i',device,'-an','-vf',f'scale={w}:{h},fps={fps}',
            '-pix_fmt','yuv420p','-f','rawvideo','pipe:1']


def interfaces():
    import json
    result = subprocess.check_output(['ip','-j','-4','addr','show','up'],text=True,timeout=3)
    return [(v['local'], nic['ifname']) for nic in json.loads(result) for v in nic['addr_info']
            if v.get('scope') == 'global']


def publish(address, port, name):
    import dbus
    bus = dbus.SystemBus()
    def avahi(path, kind):
        return dbus.Interface(bus.get_object('org.freedesktop.Avahi',path),
                              'org.freedesktop.Avahi.'+kind)
    server = avahi('/', 'Server')
    group = avahi(server.EntryGroupNew(), 'EntryGroup')
    nic = next(n for ip,n in interfaces() if ip == address)
    try:
        group.AddService(socket.if_nametoindex(nic),0,0,name,'_omt._tcp','local.','',port,[])
        group.Commit()
        return group
    except Exception:
        group.Free()
        raise


def discover():
    """Run on a separate process, since dbus-python's GLib loop is global."""
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    server = dbus.Interface(bus.get_object('org.freedesktop.Avahi','/'),
                            'org.freedesktop.Avahi.Server')
    path = server.ServiceBrowserNew(-1,0,'_omt._tcp','local.',0)
    browser = dbus.Interface(bus.get_object('org.freedesktop.Avahi',path),
                             'org.freedesktop.Avahi.ServiceBrowser')
    services = {}
    def found(interface,proto,name,kind,domain,flags):
        try:
            row = server.ResolveService(interface,proto,name,kind,domain,0,0,timeout=1)
            services[f'{row[7]}:{row[8]}'] = str(name)
        except dbus.DBusException:
            pass
    browser.connect_to_signal('ItemNew',found)
    loop=GLib.MainLoop()
    GLib.timeout_add(1800,loop.quit)
    loop.run()
    browser.Free()
    return services


class Camera(Publisher):
    def __init__(self,address,port,device,w,h,fps,name,notify):
        if profile(h,fps)[0]!=w:
            raise ValueError('Profil caméra invalide')
        if not re.fullmatch(r'[\w .-]{1,26}',name):
            raise ValueError('Nom de 1 à 26 caractères')
        super().__init__(address,port)
        self.address, self.port, self.name = address, self.server.getsockname()[1], name
        self.command = capture_command(device,w,h,fps)
        self.w,self.h,self.fps = w,h,fps
        self.notify = notify
        self.stopped = threading.Event()
        self.process = None

    def stop(self):
        self.stopped.set()
        self.close()
        process = self.process
        if process and process.poll() is None:
            process.kill()

    def run(self):
        w,h = self.w,self.h
        color = 601 if h <= 480 else 709
        codec = Codec(2,w,h,color)
        enc = native(C.CDLL(str(ROOT/'build/libarbo.so')),'ar_encode420',I,P,P,I,I,P,I)
        raw = C.create_string_buffer(w*h*3//2)
        buf = C.create_string_buffer(MAX_PACKET)
        info = VIDEO.pack(b'VMX1',w,h,self.fps,1,w/h,0,color)
        service = None
        try:
            label = f'{socket.gethostname().split(".")[0][:22].upper()} ({self.name})'
            if not ipaddress.ip_address(self.address).is_loopback:
                service = publish(self.address,self.port,label)
            threading.Thread(target=self.serve,daemon=True).start()
            while not self.stopped.is_set():
                self.notify(f'En attente · {self.address}:{self.port}')
                while not self.video:
                    if self.stopped.wait(.15):
                        return
                s = self.video
                if s is None:
                    continue
                count = 0
                start = time.monotonic()
                self.notify('Caméra active · '+label)
                self.process = subprocess.Popen(self.command,stdout=subprocess.PIPE)
                try:
                    while self.video is s and not self.stopped.is_set():
                        if self.process.stdout.readinto(memoryview(raw).cast('B'))!=len(raw):
                            if self.stopped.is_set():
                                break
                            raise RuntimeError('Capture interrompue. Vérifier le format et la caméra.')
                        pts = time.time_ns()//100
                        size = enc(codec.ctx,raw,w,h,buf,MAX_PACKET)
                        if not 0<size<=MAX_PACKET:
                            raise RuntimeError('Erreur VMX')
                        try:
                            s.sendall(HEADER.pack(1,2,pts,0,size+32)+info)
                            s.sendall(memoryview(buf).cast('B')[:size])
                        except OSError:
                            break
                        count += 1
                        delta = time.monotonic()-start
                        if delta>=2:
                            self.notify(f'Envoi · {count/delta:.1f} i/s · {w} × {h}')
                            start,count = time.monotonic(),0
                finally:
                    process = self.process
                    process.kill()
                    process.stdout.close()
                    process.wait()
                    self.process = None
                    if self.video is s:
                        self.disconnect()
        finally:
            self.close()
            codec.close()
            if service:
                service.Free()


class Stream:
    """Latest-frame reader. Keep network I/O off the Qt GUI thread."""
    def __init__(self,value,deliver):
        self.target = endpoint(value)
        self.deliver = deliver
        self.stopped = threading.Event()
        self.sock = None

    def stop(self):
        self.stopped.set()
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def run(self):
        codec = None
        shape = None
        head = bytearray(16)
        packet = C.create_string_buffer(MAX_PACKET+32)
        data = memoryview(packet).cast('B')
        try:
            with socket.create_connection(self.target,timeout=4) as s:
                self.sock = s
                s.sendall(HEADER.pack(1,1,0,0,len(SUB))+SUB)
                while not self.stopped.is_set():
                    exact(s,head)
                    kind,pts,extra,length=parse_header(head)
                    exact(s,data[:length])
                    if kind==1:
                        continue
                    tag,w,h,num,den,ratio,flags,color=VIDEO.unpack_from(data)
                    if (tag!=b'VMX1' or flags & (1|8|16) or not 16<=w<=3840 or
                        not 16<=h<=2160 or w%2 or h%2 or den<=0 or not 0<num<=60*den
                        or ((w>1920 or h>1080) and num>30*den) or color not in (0,601,709)):
                        raise ValueError('Profil incompatible · VMX1 progressif SDR ≤ 1080p60 ou UHD 30')
                    if shape!=(w,h,color):
                        if codec:
                            codec.close()
                        codec=Codec(2,w,h,color or 601)
                        pixels=C.create_string_buffer(w*h*4)
                        shape=w,h,color
                    if not codec.decode(codec.ctx,C.byref(packet,32),length-32-extra,pixels,w*4):
                        raise ValueError('Image VMX invalide')
                    self.deliver(pixels,w,h,pts,num,den)
        finally:
            if codec:
                codec.close()


if __name__=='__main__':
    import json
    print(json.dumps(discover()))
