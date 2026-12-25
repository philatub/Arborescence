"""Windows backend for the shared station. No capture before a subscription."""
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parent
OMT='_omt._tcp.local.'

def ffmpeg():
    return str(next(ROOT.glob('imageio_ffmpeg/binaries/ffmpeg*.exe')))

def parse_devices(text):
    result={}
    for line in text.splitlines():
        match=re.search(r'"(.+)"\s+\(video\)\s*$',line)
        if match:
            name=match.group(1)
            index=sum(label==name or label.startswith(name+' · ') for label in result.values())
            result[f'dshow:{index}:{name}']=name if not index else f'{name} · {index+1}'
    return result

def cameras():
    proc=subprocess.run([ffmpeg(),'-nostdin','-hide_banner','-list_devices','true',
                         '-f','dshow','-i','dummy'],capture_output=True,timeout=10,
                        creationflags=subprocess.CREATE_NO_WINDOW)
    return parse_devices(proc.stderr.decode('utf-8','replace'))

def capture_command(device,w,h,fps):
    match=re.fullmatch(r'dshow:(\d+):([^\r\n\0]+)',device)
    if not match:
        raise ValueError('Caméra DirectShow invalide')
    return [ffmpeg(),'-nostdin','-v','error','-f','dshow','-video_device_number',match[1],
            '-video_size',f'{w}x{h}','-framerate',str(fps),'-i','video='+match[2],
            '-an','-pix_fmt','yuv420p','-fps_mode','passthrough','-f','rawvideo','pipe:1']

def camera_commands(cam):
    """Only try the proven DirectShow profile by default. Never open a camera here."""
    setting=os.getenv('ARBO_MJPEG_QSV','auto')
    tested=(cam.device=='dshow:0:HD Camera' and (cam.w,cam.h,cam.fps)==(1920,1080,30))
    if setting=='1' or (setting=='auto' and tested):
        pos=cam.command.index('-i')
        yield 'MJPEG QSV',cam.command[:pos]+['-c:v','mjpeg_qsv','-async_depth','1']+cam.command[pos:]
    yield 'CPU',cam.command

def camera_frames_win(cam,size):
    import ctypes as C
    import threading
    raw=C.create_string_buffer(size)
    view=memoryview(raw).cast('B')
    for engine,cmd in camera_commands(cam):
        if cam.stopped.is_set():
            return
        proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
        cam.process=proc
        # A driver can block inside the decoder before its first complete frame.
        watchdog=threading.Timer(5,proc.kill)
        watchdog.start()
        try:
            while not cam.stopped.is_set():
                if proc.stdout.readinto(view)!=size:
                    break
                watchdog.cancel()
                cam.engine=engine
                yield raw
        finally:
            watchdog.cancel()
            if proc.poll() is None:
                proc.kill()
            proc.stdout.close()
            proc.wait()
            cam.process=None
        if cam.stopped.is_set():
            return
        if engine!='CPU':
            cam.notify('Quick Sync indisponible · reprise CPU')
    raise RuntimeError('Capture interrompue · vérifier le format')

def interfaces():
    import psutil
    stats=psutil.net_if_stats()
    return [(v.address,n) for n,rows in psutil.net_if_addrs().items()
            if n in stats and stats[n].isup for v in rows if v.family==socket.AF_INET
            and not v.address.startswith(('127.','169.254.','0.'))]

def ndi_paths():
    filename='Processing.NDI.Lib.x64.dll'
    paths=[Path(os.environ[k]) for k in ('NDI_RUNTIME_DIR_V6','NDI_RUNTIME_DIR_V5') if os.getenv(k)]
    root=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'NDI'
    for v in (6,5):
        paths.extend([root/f'NDI {v} Runtime'/f'v{v}',root/f'NDI {v} Runtime',root/f'NDI {v} Tools'/'Runtime'])
    return [str(d/filename) for d in paths if d.is_absolute()]

class Publication:
    def __init__(self,ips,port,name,kind,properties):
        from zeroconf import Zeroconf,ServiceInfo,IPVersion
        self.z=Zeroconf(interfaces=ips,ip_version=IPVersion.V4Only)
        self.info=ServiceInfo(kind,name+'.'+kind,port=port,properties=properties,
                              addresses=[socket.inet_aton(ip) for ip in ips],
                              server=socket.gethostname().split('.')[0]+'.local.')
        try:
            self.z.register_service(self.info,allow_name_change=True)
        except Exception:
            self.z.close()
            raise
    def Free(self):
        try:
            self.z.unregister_service(self.info)
        finally:
            self.z.close()
    def GetState(self):
        return 2

def publish(address,port,name):
    return Publication([address],port,name,OMT,{})

def advertise(uid,version):
    import psutil
    if psutil.win_service_get('sshd').status()!='running':
        return None
    ips=[ip for ip,_ in interfaces()]
    if ips:
        return Publication(ips,22,socket.gethostname().split('.')[0][:36]+' · Windows',
                           '_arborescence._tcp.local.',dict(id=uid,version=version,os='windows'))

def discover():
    from zeroconf import Zeroconf,ServiceBrowser,IPVersion
    found={}
    class Listener:
        def add_service(self,z,kind,name):
            info=z.get_service_info(kind,name,timeout=750)
            if info:
                for addr in info.parsed_addresses(IPVersion.V4Only):
                    found[f'{addr}:{info.port}']=name.removesuffix('.'+kind)
        update_service=add_service
        def remove_service(self,z,kind,name):
            pass
    with Zeroconf(ip_version=IPVersion.V4Only) as z:
        browser=ServiceBrowser(z,OMT,Listener())
        time.sleep(2)
        browser.cancel()
    return found

def rate_sample():
    import psutil
    cpu=psutil.cpu_times()
    net=psutil.net_io_counters()
    return (time.monotonic(),cpu.user+cpu.system+cpu.idle,cpu.idle,net.bytes_recv,net.bytes_sent)

def relay(pipe,show,limit):
    from PyQt5 import QtCore as Q,QtNetwork as N
    app=Q.QCoreApplication([sys.argv[0]])
    client=N.QLocalSocket()
    client.connectToServer(pipe)
    if not client.waitForConnected(3000):
        raise SystemExit('Ouvrir Arborescence.exe dans la session Windows du même utilisateur.')
    for line in ([b'{"op":"show"}\n'] if show else sys.stdin.buffer):
        if len(line)>limit or not line.endswith(b'\n'):
            break
        if client.write(line)!=len(line):
            raise ConnectionError()
        client.flush()
        while not client.canReadLine():
            if client.bytesAvailable()>2**20 or not client.waitForReadyRead(15000):
                raise ConnectionError('Station Windows indisponible')
        reply=bytes(client.readLine())
        if not show:
            sys.stdout.buffer.write(reply)
            sys.stdout.buffer.flush()
