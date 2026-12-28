"""Windows backend for the shared station. No capture before a subscription."""
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parent
OMT='_omt._tcp.local.'

# mstcpip.h, TCP_INFO_v0. Explicit padding for BOOLEANs and 64-bit alignment.
_TCP_INFO = struct.Struct('<IIQB3x7I2Q5IB3x')
_TCP_NAMES = ('state','mss','connectionMs','timestamps','rttUs','minRttUs',
              'inFlight','cwnd','sndWnd','rcvWnd','rcvBuf','bytesOut','bytesIn',
              'bytesReordered','bytesRetrans','fastRetrans','dupAcksIn',
              'timeoutEpisodes','synRetrans')

def tcp_snapshot(sock):
    """Cumulative Winsock counters for this subscription only. Never block video on failure."""
    import ctypes as C
    try:
        handle=sock.fileno()
        if handle<0:
            return None
        version=C.c_uint32(0)
        used=C.c_uint32()
        data=C.create_string_buffer(_TCP_INFO.size)
        rc=C.windll.ws2_32.WSAIoctl(C.c_size_t(handle),C.c_uint32(0xD8000027),
            C.byref(version),C.sizeof(version),data,len(data),C.byref(used),None,None)
        if rc or used.value!=len(data):
            return None
        return dict(zip(_TCP_NAMES,_TCP_INFO.unpack(data.raw)))
    except (AttributeError,OSError,ValueError):
        return None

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

def capture_command(device,w,h,fps,fmt=''):
    from common import camera_rate
    idx,name=directshow(device)
    num,den=camera_rate(fps)
    options=[]
    if fmt:
        if not re.fullmatch(r'[a-z0-9_]+',fmt):
            raise ValueError('Format DirectShow invalide')
        options=['-vcodec' if fmt in ('mjpeg','h264','hevc','dvvideo') else '-pixel_format',fmt]
    return [ffmpeg(),'-nostdin','-v','error','-f','dshow','-video_device_number',idx,
            *options,'-video_size',f'{w}x{h}','-framerate',str(num) if den==1 else f'{num}/{den}',
            '-i','video='+name,'-an','-pix_fmt','yuv420p','-fps_mode','passthrough','-f','rawvideo','pipe:1']

def camera_commands(cam):
    """Only try the proven DirectShow profile by default. Never open a camera here."""
    setting=os.getenv('ARBO_MJPEG_QSV','auto')
    tested=(cam.device=='dshow:0:HD Camera' and
            ((cam.w,cam.h,cam.fps)==(1920,1080,30) or
             ((cam.w,cam.h,cam.fps)==(3840,2160,15) and getattr(cam,'fmt','')=='mjpeg')))
    if getattr(cam,'fmt','') in ('','mjpeg') and (setting=='1' or (setting=='auto' and tested)):
        pos=cam.command.index('-i')
        yield 'MJPEG QSV',cam.command[:pos]+['-c:v','mjpeg_qsv','-async_depth','1']+cam.command[pos:]
    yield 'CPU',cam.command

def read_frames(proc,stopped,raw,overlap,spare=None):
    """Keep the current buffer borrowed until the caller requests the next one."""
    import ctypes as C
    view=memoryview(raw).cast('B')
    if not overlap:
        while not stopped.is_set() and proc.stdout.readinto(view)==len(view):
            yield raw
        return
    # One UHD I420 frame is 12.4 MB. Drain the pipe into a second buffer
    # while VMX or NDI uses the first. Never enqueue more than one read.
    from concurrent.futures import ThreadPoolExecutor
    if spare is None:
        spare=C.create_string_buffer(len(view))
    other=memoryview(spare).cast('B')
    def read(buffer,dest):
        count=proc.stdout.readinto(dest)
        buffer.ready_at=time.monotonic()
        return count
    with ThreadPoolExecutor(max_workers=1,thread_name_prefix='USB-UHD') as pool:
        pending=pool.submit(read,raw,view)
        try:
            while not stopped.is_set() and pending.result()==len(view):
                if stopped.is_set():
                    break
                pending=pool.submit(read,spare,other)
                yield raw
                raw,spare=spare,raw
                view,other=other,view
        finally:
            # Unblock an outstanding read before waiting for the worker.
            if not pending.done() and proc.poll() is None:
                proc.kill()

def camera_frames_win(cam,size):
    import ctypes as C
    import threading
    buffers=getattr(cam,'capture_buffers',None)
    raw=buffers[0] if buffers else C.create_string_buffer(size)
    if buffers and any(len(b)!=size for b in buffers):
        raise ValueError('Taille de tampon caméra incorrecte')
    overlap=bool(buffers) or (cam.w,cam.h)==(3840,2160)
    for engine,cmd in camera_commands(cam):
        if cam.stopped.is_set():
            return
        proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
        cam.process=proc
        # A driver can block inside the decoder before its first complete frame.
        watchdog=threading.Timer(5,proc.kill)
        watchdog.start()
        frames=read_frames(proc,cam.stopped,raw,overlap,buffers[1] if buffers else None)
        try:
            for frame in frames:
                watchdog.cancel()
                cam.engine=engine
                yield frame
        finally:
            watchdog.cancel()
            frames.close()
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

# DirectShow identity is the friendly name plus its zero-based occurrence.
def directshow(device):
    m=re.fullmatch(r'dshow:(\d+):([^\r\n\0]+)',device)
    if not m:
        raise ValueError('Caméra DirectShow invalide')
    return m.groups()

def parse_options(text):
    from common import camera_modes
    rows=[]
    for fmt,w,h,low,x,y,high in re.findall(
            r'(?:pixel_format|vcodec)=(\w+)\s+min s=(\d+)x(\d+) fps=([\d.]+)\s+max s=(\d+)x(\d+) fps=([\d.]+)',text):
        a,b=round(float(low),3),round(float(high),3)
        # Some drivers return 59.9999 or 60.0002 due to 100 ns units.
        for u,v in [(int(w),int(h)),(int(x),int(y))]:
            for rate in {a,b,5,10,15,20,23.976,24,25,29.97,30,50,59.94,60}:
                if a<=rate<=b:
                    rows.append((fmt,u,v,rate))
    return camera_modes(rows)

def direct_controls(text):
    labels=(['Panoramique','Inclinaison','Rotation','Zoom','Exposition (log₂ s)','Iris','Mise au point'],
            ['Luminosité','Contraste','Teinte','Saturation','Netteté','Gamma','Couleur',
             'Balance des blancs (K)','Contre-jour','Gain'])
    result=[]
    for line in text.splitlines():
        group,i,lo,hi,step,value,flags,current=map(int,line.split())
        key=f'ds{group}_{i}'
        label=labels[group][i]
        c=dict(key=key,label=label,min=lo,max=hi,step=max(1,step),value=value)
        if flags&1:
            c.update(mode=key+'_auto',manual=0)
            result.append(dict(key=c['mode'],label=label+' · Mode',min=0,max=1,step=1,
                               value=current&1,choices={'0':'Manuel','1':'Auto'}))
        result.append(c)
    return result

def driver(device,*args):
    return subprocess.run([str(ROOT/'arbo_camera.exe'),*directshow(device),*args],capture_output=True,
                          timeout=5,check=True,creationflags=subprocess.CREATE_NO_WINDOW).stdout.decode('ascii')

def capabilities(device):
    idx,name=directshow(device)
    p=subprocess.run([ffmpeg(),'-nostdin','-hide_banner','-f','dshow','-video_device_number',idx,
                      '-list_options','true','-i','video='+name],capture_output=True,timeout=8,
                     creationflags=subprocess.CREATE_NO_WINDOW)
    modes=parse_options(p.stderr.decode('utf-8','replace'))
    try:
        controls=direct_controls(driver(device))
    except (OSError,subprocess.SubprocessError):
        controls=[]
    return dict(modes=modes,controls=controls,note='DirectShow · Cadences proposées dans les plages du pilote.')

def apply_controls(device,values,cap):
    args=[]
    for c in cap['controls']:
        key=c['key']
        if key.endswith('_auto') or not (key in values or key+'_auto' in values):
            continue
        group,i=key[2:].split('_')
        args.extend([group,i,str(int(values.get(key,c['value']))),'1' if values.get(key+'_auto') else '2'])
    if args:
        try:
            driver(device,*args)
        except (OSError,subprocess.SubprocessError) as e:
            raise ValueError('Le pilote Windows refuse ces réglages. Vérifier la disponibilité de la source.') from e
