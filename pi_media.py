"""OMT endpoints for the Pi. No subscription or camera capture at import."""
import ctypes as C
from pathlib import Path
import ipaddress
import os
import re
import shutil
import socket
import sys
import subprocess
import threading
import time

from bridge import Publisher
from common import OMT_PROFILES, omt_target, sampling_options
from common import CODEC_PATH, HEADER, VIDEO, SUB, MAX_PACKET, ROOT, camera_rate, camera_size, Codec, native, P, I, exact, parse_header


def endpoint(value):
    host, sep, port = value.strip().removeprefix('omt://').rpartition(':')
    if not sep or not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ValueError('Adresse attendue : 192.168.1.10:6501')
    if not re.fullmatch(r'[a-zA-Z0-9._-]{1,253}', host):
        raise ValueError('Nom ou adresse IPv4 invalide')
    return host, int(port)


def usb_modes(device):
    if not re.fullmatch(r'/dev/video\d+',device) or not shutil.which('v4l2-ctl'):
        return []
    info=subprocess.run(['v4l2-ctl','-d',device,'--list-formats-ext'],
                        capture_output=True,text=True,timeout=4)
    return parse_modes(info.stdout)


def parse_modes(info):
    modes=[]
    fmt=size=None
    for line in info.splitlines():
        tag=re.search(r"\[\d+\]: '(.{4})'",line)
        if tag:
            fmt=tag[1]
            size=None
        if 'Size:' in line:
            size=re.search(r'Size: Discrete (\d+)x(\d+)',line)
        rate=re.search(r'\(([0-9.]+) fps\)',line)
        if fmt and size and rate:
            modes.append((fmt,int(size[1]),int(size[2]),float(rate[1])))
    return modes


def cameras():
    devices = {}
    for path in sorted(Path('/sys/class/video4linux').glob('video*')):
        dev = '/dev/'+path.name
        info = subprocess.run(['v4l2-ctl','-d',dev,'-D'],capture_output=True,text=True,timeout=3).stdout
        if 'Video Capture' not in info.split('Device Caps')[-1]:
            continue
        if 'usb-' in info.lower() or 'uvcvideo' in info:
            devices[dev] = 'USB · '+path.joinpath('name').read_text().strip()+' · '+dev
        elif 'bcm2835 mmal' in info:
            devices[dev] = 'Nappe CSI · V4L2 · '+dev
    exe = shutil.which('rpicam-vid') or shutil.which('libcamera-vid')
    if exe:
        result = subprocess.run([exe,'--list-cameras'],capture_output=True,text=True,timeout=5)
        for i, name in re.findall(r'(?m)^\s*(\d+)\s*:\s*(\S+)',result.stdout+result.stderr):
            if not name.startswith(('USB','UVC')):
                devices['csi:'+i] = 'Nappe CSI · '+name
    return devices


USB_FORMATS={'MJPG':'mjpeg','YUYV':'yuyv422','NV12':'nv12','H264':'h264','UYVY':'uyvy422',
             'YV12':'yvu420p','YU12':'yuv420p','RGB3':'rgb24','BGR3':'bgr24','GREY':'gray'}

def usb_controls(text):
    labels={'brightness':'Luminosité','contrast':'Contraste','hue':'Teinte','saturation':'Saturation',
            'gamma':'Gamma','sharpness':'Netteté','gain':'Gain','auto_exposure':'Exposition',
            'exposure_auto':'Exposition','exposure_time_absolute':'Temps de pose (× 100 µs)',
            'exposure_absolute':'Temps de pose (× 100 µs)','white_balance_temperature':'Balance des blancs (K)',
            'white_balance_automatic':'Balance des blancs automatique','white_balance_temperature_auto':'Balance des blancs automatique',
            'focus_automatic_continuous':'Autofocus','focus_auto':'Autofocus','focus_absolute':'Mise au point',
            'zoom_absolute':'Zoom','backlight_compensation':'Contre-jour','power_line_frequency':'Antiscintillement'}
    items={}
    menu=None
    for line in text.splitlines():
        match=re.match(r'\s*(\w+)\s+0x[0-9a-fA-F]+\s+\((\w+)\)\s*:\s*(.*)',line)
        if match:
            name,kind,details=match.groups()
            menu=None
            if (kind not in ('int','bool','menu','intmenu') or 'read-only' in details or
                    'disabled' in details or 'write-only' in details):
                continue
            fields={k:int(v) for k,v in re.findall(r'(\w+)=(-?\d+)',details)}
            lo,hi=(0,1) if kind=='bool' else (fields.get('min'),fields.get('max'))
            if lo is None or hi is None or lo>=hi or 'value' not in fields:
                continue
            row=dict(key=name,label=labels.get(name,name.replace('_',' ').capitalize()),min=lo,max=hi,
                     step=max(1,fields.get('step',1)),value=fields['value'])
            if kind=='bool':
                row['choices']={'0':'Non','1':'Oui'}
            elif kind in ('menu','intmenu'):
                menu=row['choices']={}
            if 'inactive' in details:
                row['inactive']=True
            items[name]=row
        elif menu is not None:
            opt=re.match(r'\s*(-?\d+):\s+(.+)',line)
            if opt:
                menu[opt[1]]=opt[2].strip()
    for name,options,manual in [
            ('exposure_time_absolute',['auto_exposure','exposure_auto'],1),
            ('exposure_absolute',['auto_exposure','exposure_auto'],1),
            ('focus_absolute',['focus_automatic_continuous','focus_auto'],0),
            ('white_balance_temperature',['white_balance_automatic','white_balance_temperature_auto'],0)]:
        if name in items:
            for k in options:
                if k in items and str(manual) in items[k].get('choices',{}):
                    items[name].update(mode=k,manual=manual)
                    break
    return [c for c in items.values() if (not c.get('inactive') or 'mode' in c) and c.get('choices')!={}]

def csi_capabilities(index):
    from picamera2 import Picamera2
    from common import FORMATS, camera_modes
    camera=Picamera2(index)
    try:
        sensors=camera.sensor_modes
        cfg=camera.create_video_configuration(main=dict(size=(1920,1080),format='YUV420'))
        camera.configure(cfg)
        caps=camera.camera_controls
        rows=[]
        for h,w in FORMATS.items():
            for rate in [15,23.976,24,25,29.97,30,50,59.94,60]:
                if any(m['size'][0]>=w and m['size'][1]>=h and m['fps']+.01>=rate for m in sensors):
                    rows.append(('YUV420',w,h,rate))
        # Probe packed 422 without starting the sensor. Some ISPs silently
        # substitute a different format or pad the lines.
        for h,w in FORMATS.items():
            try:
                camera.configure(camera.create_video_configuration(main=dict(size=(w,h),format='UYVY')))
                actual=camera.camera_configuration()['main']
                if (actual['format']=='UYVY' and tuple(actual['size'])==(w,h)
                        and actual['stride']==w*2 and actual['framesize']==w*h*2):
                    rows.extend([('UYVY-CSI',w,h,r) for f,x,y,r in rows if (x,y)==(w,h)])
            except (ValueError,RuntimeError,KeyError):
                continue
        controls=[]
        for key,label,step in [('AeEnable','Exposition automatique',1),('ExposureTime','Temps de pose (µs)',1),
                ('AnalogueGain','Gain analogique',.01),('ExposureValue','Correction d’exposition (IL)',.1),
                ('AwbEnable','Balance des blancs automatique',1),('ColourTemperature','Température (K)',1),
                ('AfMode','Mise au point',1),('LensPosition','Position de l’objectif (δ)',.01),
                ('Brightness','Luminosité',.01),('Contrast','Contraste',.01),('Saturation','Saturation',.01),
                ('Sharpness','Netteté',.01)]:
            if key not in caps:
                continue
            lo,hi,value=caps[key]
            if key in ('AeEnable','AwbEnable'):
                lo,hi,value=0,1,1
            if lo is None or hi is None or hi<=lo:
                continue
            c=dict(key=key,label=label,min=float(lo),max=float(hi),step=step,
                   value=float(value if value is not None and lo<=value<=hi else lo))
            if key in ('AeEnable','AwbEnable'):
                c['choices']={'0':'Non','1':'Oui'}
            if key=='AfMode':
                c['choices']={str(i):v for i,v in enumerate(['Manuelle','Auto','Continue']) if lo<=i<=hi}
            controls.append(c)
        keys={c['key'] for c in controls}
        for c in controls:
            mode={'ExposureTime':'AeEnable','AnalogueGain':'AeEnable','ColourTemperature':'AwbEnable',
                  'LensPosition':'AfMode'}.get(c['key'])
            if mode in keys:
                c.update(mode=mode,manual=0)
        return dict(modes=camera_modes(rows),controls=controls,
                    note='CSI · Sorties calculées à partir des modes du capteur. Plages de référence en 1080p.')
    finally:
        camera.close()

def inspect_camera(device):
    from common import camera_modes
    try:
        if sys.platform=='win32':
            from win_media import capabilities
            return capabilities(device)
        if re.fullmatch(r'csi:\d+',device):
            return csi_capabilities(int(device[4:]))
        if re.fullmatch(r'/dev/video\d+',device):
            rows=[row for row in usb_modes(device) if row[0] in USB_FORMATS]
            result=subprocess.run(['v4l2-ctl','-d',device,'--list-ctrls-menus'],capture_output=True,
                                  timeout=4,text=True,env={**os.environ,'LC_ALL':'C'})
            return dict(modes=camera_modes(rows),controls=usb_controls(result.stdout),note='USB · Modes V4L2 discrets.')
    except Exception as exc:
        print('Détection caméra',device,str(exc)[:180],file=sys.stderr)
    return dict(modes=[],controls=[],note='Interrogation du pilote impossible. Vérifier la connexion ou l’utilisation de la source.')

def configure_camera(cam,values):
    if not values:
        return
    if sys.platform=='win32':
        from win_media import apply_controls
        apply_controls(cam.device,values,cam.cap)
    elif cam.device.startswith('csi:'):
        if not cam.sensor:
            raise ValueError('Réglages CSI indisponibles avec ce mode')
        cam.sensor.set_controls({k:bool(v) if k.endswith('Enable') else v for k,v in values.items()})
    else:
        switches={c['mode'] for c in cam.cap['controls'] if 'mode' in c}
        for mode in [True,False]:
            args=[k+'='+str(v) for k,v in values.items() if (k in switches)==mode]
            if args:
                r=subprocess.run(['v4l2-ctl','-d',cam.device,'--set-ctrl='+','.join(args)],
                                 capture_output=True,timeout=3,text=True)
                if r.returncode:
                    raise ValueError('Réglage refusé par le pilote V4L2 · '+r.stderr[:100])

def apply_pending(cam):
    values=cam.pending_settings
    try:
        configure_camera(cam,values)
        cam.settings=values
        cam.result='Réglages transmis au pilote'
    except Exception as exc:
        cam.result='Réglage refusé · '+str(exc)[:140]
    finally:
        cam.pending_settings=None

def camera_frames(cam):
    cam.sensor=None
    csi=cam.device.startswith('csi:')
    if not csi:
        configure_camera(cam,cam.settings)
    frames=raw_frames(cam)
    if getattr(cam,'transform','direct')!='direct':
        from vulkan_camera import processed
        frames=processed(cam,frames)
    adjustment=None
    try:
        for raw in frames:
            if cam.pending_settings is not None:
                if csi:
                    apply_pending(cam)
                elif adjustment is None or not adjustment.is_alive():
                    # USB driver subprocesses must not stall the encoder.
                    adjustment=threading.Thread(target=apply_pending,args=(cam,),daemon=True)
                    adjustment.start()
            yield raw
    finally:
        frames.close()
        if adjustment is not None:
            adjustment.join()
        cam.sensor=None

def capture_command(device,w,h,fps,fmt=''):
    num,den=camera_rate(fps)
    if re.fullmatch(r'csi:\d+',device):
        return [shutil.which('rpicam-vid') or 'libcamera-vid','-n','-t','0','--camera',
                device[4:],'--width',str(w),'--height',str(h),'--framerate',str(fps),
                '--codec','yuv420','-o','-']
    if not re.fullmatch(r'/dev/video\d+',device):
        raise ValueError('Caméra inconnue')
    formats=[] if fmt else usb_modes(device)
    input_opts=[]
    if fmt:
        input_opts=['-input_format',USB_FORMATS[fmt]]
    elif formats:
        matches={k for k,x,y,rate in formats if (x,y)==(w,h) and abs(rate-fps)<.1}
        if not matches:
            raise ValueError(f'La caméra ne propose pas {w} × {h} à {fps} i/s')
        for tag,fmt in [('MJPG','mjpeg'),('YUYV','yuyv422'),('NV12','nv12'),('H264','h264')]:
            if tag in matches:
                input_opts=['-input_format',fmt]
                break
    return ['ffmpeg','-nostdin','-v','error','-f','v4l2',*input_opts,'-framerate',str(num) if den==1 else f'{num}/{den}',
            '-video_size',f'{w}x{h}','-i',device,'-an','-vf',f'scale={w}:{h}',
            '-fps_mode','passthrough','-pix_fmt','yuv420p','-f','rawvideo','pipe:1']


def prepare_capture(cam,sampling):
    if sampling not in sampling_options(cam.fmt):
        raise ValueError('Échantillonnage incompatible avec la source')
    cam.sampling=sampling
    cam.stats=None
    cam.sequence=None
    cam.command=capture_command(cam.device,cam.w,cam.h,cam.fps,cam.fmt)
    if sampling=='422' and not cam.device.startswith('csi:'):
        cam.command[cam.command.index('-pix_fmt')+1]='uyvy422'

def raw_frames(cam):
    """Borrow one camera buffer until the synchronous encoder returns."""
    packed=getattr(cam,'sampling','420')=='422'
    size=cam.w*cam.h*(4 if packed else 3)//2
    fmt='UYVY' if packed else 'YUV420'
    if sys.platform=='win32':
        from win_media import camera_frames_win
        yield from camera_frames_win(cam,size)
        return
    if (cam.device.startswith('csi:') and (cam.settings or cam.fmt or not os.getenv('ARBO_CAMERA_PIPE'))):
        try:
            from picamera2 import Picamera2, MappedArray
        except ImportError:
            pass
        else:
            camera=Picamera2(int(cam.device[4:]))
            try:
                cfg=camera.create_video_configuration(
                    main=dict(size=(cam.w,cam.h),format=fmt),
                    controls={'FrameRate':float(cam.fps)},buffer_count=5,queue=True)
                camera.configure(cfg)
                info=camera.camera_configuration()['main']
                if (info['stride']==cam.w*(2 if packed else 1) and info['format']==fmt
                        and tuple(info['size'])==(cam.w,cam.h) and info['framesize']==size):
                    cam.sensor=camera
                    configure_camera(cam,cam.settings)
                    camera.start(show_preview=False)
                    # For UHD NDI, hand the CSI request back to libcamera before
                    # the GPU and NDI consume the frame. The Vulkan producer owns
                    # these alternating input slots until its fence signals.
                    inputs=(getattr(cam,'capture_buffers',None)
                            if getattr(cam,'cache_uhd_output',False)
                            and getattr(cam,'transform','direct')=='mirror' else None)
                    slot=0
                    while not cam.stopped.is_set():
                        request=camera.capture_request()
                        try:
                            cam.sequence=getattr(request.request,'sequence',None)
                            with MappedArray(request,'main',reshape=False,write=False) as mapped:
                                if mapped.array.nbytes<size:
                                    raise RuntimeError('Tampon CSI incomplet')
                                if inputs:
                                    buf=inputs[slot]
                                    if len(buf)!=size:
                                        raise RuntimeError('Taille de tampon CSI incorrecte')
                                    buf.ready_at=time.monotonic()
                                    C.memmove(buf,mapped.array.ctypes.data,size)
                                else:
                                    yield (C.c_ubyte*size).from_address(mapped.array.ctypes.data)
                        finally:
                            request.release()
                        if inputs:
                            slot^=1
                            yield buf
                    return
            finally:
                camera.close()
    if (packed or cam.settings) and cam.device.startswith("csi:"):
        raise ValueError("Format CSI incompatible avec les réglages demandés")
    raw=C.create_string_buffer(size)
    cam.process=subprocess.Popen(cam.command,stdout=subprocess.PIPE,
                                 creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    try:
        while not cam.stopped.is_set():
            if cam.process.stdout.readinto(memoryview(raw).cast('B'))!=size:
                if cam.stopped.is_set():
                    return
                raise RuntimeError('Capture interrompue · vérifier le format')
            yield raw
    finally:
        cam.process.kill()
        cam.process.stdout.close()
        cam.process.wait()
        cam.process=None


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


class SendMeter:
    # Count encoded OMT frames or completed NDI calls. CSI gaps are sequence numbers; USB only exposes
    # raw bytes, so report its cadence deficit explicitly as an estimate.
    def __init__(self,cam,tcp_probe=None,tcp_mode='direct'):
        self.cam=cam
        self.tcp_probe=tcp_probe
        self.tcp_mode=tcp_mode
        self.last=None
        self.ready=None
        self.total=self.lost=0
        self.start=None
        self.reset()

    def reset(self):
        self.frames=self.nbytes=self.encode=self.send=0
        self.timing=[]

    def add(self,size,begin,encoded,sequence,ready=None,writing=None):
        now=time.monotonic()
        cam=self.cam
        if ready is not None and self.ready is not None:
            # Frame completion at FFmpeg stdout, not sensor exposure.
            self.timing.append((ready-self.ready,begin-ready,encoded-begin,
                                (writing or encoded)-encoded,now-(writing or encoded)))
        self.ready=ready
        if self.start is None:
            self.start=self.first=now
            self.last=sequence
            return
        if self.last is not None and sequence is not None:
            gap=(sequence-self.last) & 0xffffffff
            if 1<gap<0x80000000:
                self.lost+=gap-1
        self.last=sequence
        self.total+=1
        self.frames+=1
        self.nbytes+=size
        self.encode+=encoded-begin
        self.send+=now-encoded
        elapsed=now-self.start
        if elapsed<2:
            return
        estimated=sequence is None
        lost=max(0,round((now-self.first)*cam.fps)-self.total) if estimated else self.lost
        fps=self.frames/elapsed
        metrics=dict(fps=round(fps,2),frames=self.total+1,lost=lost,estimated=estimated,
                     lossPct=round(100*lost/(self.total+1+lost),2),sampling=cam.sampling,
                     sendMs=round(1000*self.send/self.frames,2))
        w,h=getattr(cam,'tx_size',(cam.w,cam.h))
        text=f'{fps:.2f} i/s · {w} × {h}'
        if getattr(cam,'processing',None):
            metrics['processing']=cam.processing
            text+=f" · Vulkan {cam.processing['meanMs']} ms"
        if size:
            if self.tcp_probe:
                metrics['tcp']=self.tcp_probe()
                metrics['tcpMode']=self.tcp_mode
            raw=w*h*(2 if cam.sampling=='422' else 1.5)
            metrics.update(mbps=round(8e-6*self.nbytes/elapsed,2),
                           ratio=round(raw*self.frames/self.nbytes,2),
                           target=omt_target(h,cam.fps,cam.quality),threads=cam.threads,
                           quality=cam.quality,encodeMs=round(1000*self.encode/self.frames,2))
            text+=f" · {cam.quality} × {cam.threads} · {metrics['mbps']} Mbit/s · {metrics['ratio']}∶1 · {metrics['encodeMs']} ms"
        if self.timing:
            phases=('captureInterval','captureWait','encode','writeWait','write') if size else (
                'captureInterval','captureWait',None,None,'ndiCall')
            metrics['timingMs']={}
            for name,values in zip(phases,zip(*self.timing)):
                if name:
                    v=sorted(values)
                    metrics['timingMs'][name]=[round(1000*x,2) for x in
                        (sum(v)/len(v),v[(95*len(v)-1)//100],v[-1])]
        cam.stats=metrics
        cam.notify(text+f" · {'Déficit estimé' if estimated else 'Pertes CSI'} {lost} ({metrics['lossPct']} %)"+(' · '+cam.engine if hasattr(cam,'engine') else ''))
        self.start=now
        self.reset()


def remote_peer(sock):
    try:
        return sock.getpeername()[0]!=sock.getsockname()[0]
    except OSError:
        return False


TCP_BLOCKS={'spread':32768,'balanced':16384,'paced':8192}

def tcp_policy(width,height,fps,quality,mode):
    eligible=sys.platform=='win32' and (width,height,fps)==(3840,2160,15)
    if mode is not None:
        if not eligible or mode not in ('direct','adaptive',*TCP_BLOCKS):
            raise ValueError('Mode TCP réservé à OMT UHD 15 i/s sous Windows')
        return mode
    if not eligible:
        return 'direct'
    setting=os.getenv('ARBO_OMT_PACING')
    if setting=='1':
        return 'paced'
    return 'balanced' if quality=='HQ' and setting!='0' else 'direct'

def write_payload(sock,data,paced):
    if not paced:
        sock.sendall(data)
        return
    # Aim for 22 ms per typical HQ frame (44 ms in the fine-grained mode).
    # No second queue and no accumulated credit after a stall.
    block=TCP_BLOCKS[paced]
    interval=min(.00055 if paced=='spread' else .000275,
                 (.045 if paced=='paced' else .023)*block/len(data))
    due=time.monotonic()
    for pos in range(0,len(data),block):
        if pos:
            due+=interval
            remaining=due-time.monotonic()
            if remaining>0:
                time.sleep(remaining)
            elif remaining < -interval:
                due=time.monotonic()
        sock.sendall(data[pos:pos+block])


class AdaptiveTCP:
    """One controller per Windows subscriber, used by that socket's writer only."""

    def __init__(self):
        self.target_ms=24
        self.last=None
        self.next_probe=0.
        self.clean=0
        self.changes=0
        self.slow_writes=0
        self.block=16384
        self.samples=0
        self.mss=0
        self.recent_stall=False
        self.hold_medium=0

    def observe(self, sample):
        if not sample:
            return
        if 512<=sample.get('mss',0)<=9000:
            self.mss=int(sample['mss'])
        prev,self.last=self.last,sample
        self.samples+=1
        if prev is None:
            return
        sent=sample['bytesOut']-prev['bytesOut']
        retrans=sample['bytesRetrans']-prev['bytesRetrans']
        timeouts=sample['timeoutEpisodes']-prev['timeoutEpisodes']
        if sent<=0 or retrans<0 or timeouts<0:
            self.clean=0
            return
        # React promptly to a timeout. Ease back only after three quiet probes.
        before=self.target_ms
        self.recent_stall=bool(timeouts or retrans*100>=sent)
        if timeouts or retrans*100>=sent or sample['rttUs']>12000:
            self.target_ms=min(42,before+6)
            self.clean=0
        elif retrans*500>=sent or sample['rttUs']>5000:
            self.target_ms=min(42,before+2)
            self.clean=0
        else:
            self.clean+=1
            if self.clean>=3:
                self.target_ms=max(16,before-2)
                self.clean=0
        self.changes+=int(self.target_ms!=before)

    def send(self,sock,packet,probe):
        start=time.monotonic()
        if start>=self.next_probe:
            self.observe(probe(sock))
            self.next_probe=start+.5
        # Include the 48-byte header in the first block. Rebase after a blocked
        # write so that a stall never creates credit for the following frame.
        view=memoryview(packet)
        block=self.block
        # Avoid short tail segments on each paced write. Never carry a delay
        # from a previous packet into the current packet.
        if self.mss:
            limit=6144 if self.recent_stall and block==8192 else block
            block=max(1,limit//self.mss)*self.mss
        self.last_block=block
        count=(len(view)+block-1)//block
        interval=self.target_ms*.001/max(1,count-1)
        # Absolute deadlines absorb normal Windows timer jitter. If a
        # write blocks, move the base forward instead of sending a burst.
        # Leave at least one third of an interval between adjacent starts.
        base=previous=time.monotonic()
        for i,pos in enumerate(range(0,len(view),block)):
            if i:
                now=time.monotonic()
                target=base+i*interval
                if now-target>interval:
                    base+=now-target
                    target=now
                delay=max(target,previous+interval/3)-now
                if delay>0:
                    time.sleep(delay)
                previous=time.monotonic()
            sock.sendall(view[pos:pos+block])
        elapsed=time.monotonic()-start
        if elapsed>.055:
            self.slow_writes+=1
            self.block=32768
            # A fine timer can still overshoot on Windows. Settle at the
            # intermediate size for 2 s instead of oscillating every frame.
            self.hold_medium=30
        elif elapsed<.048:
            if self.hold_medium:
                self.hold_medium-=1
                self.block=16384
            else:
                self.block=8192 if self.target_ms>=32 and self.block!=32768 else 16384

    def stats(self):
        return dict(pacingTargetMs=self.target_ms,pacingChanges=self.changes,
                    pacingBlock=getattr(self,'last_block',self.block),pacingSamples=self.samples,slowWrites=self.slow_writes)


class Camera(Publisher):
    def __init__(self,address,port,device,w,h,fps,name,notify,fmt="",settings=None,cap=None,quality="SQ",threads=0,sampling="420",tcp_mode=None):
        self.requested_tcp_mode=tcp_mode
        self.tcp_mode=tcp_policy(w,h,fps,quality,tcp_mode)
        if not camera_size(w,h,fps):
            raise ValueError('Profil caméra invalide')
        if not re.fullmatch(r'[\w .-]{1,26}',name):
            raise ValueError('Nom de 1 à 26 caractères')
        self.fmt,self.settings,self.cap=fmt,settings or {},cap or {}
        self.pending_settings,self.result=None,''
        if quality not in OMT_PROFILES or type(threads)!=int or threads not in (0,1,2,3,4):
            raise ValueError('Profil OMT ou nombre de threads invalide')
        self.device,self.w,self.h,self.fps=device,w,h,fps
        prepare_capture(self,sampling)
        self.quality=quality
        self.requested_threads=threads
        self.threads=threads or min(os.cpu_count() or 1,4 if w*h>1920*1080 else 2)
        super().__init__(address,port)
        # DirectShow may deliver a short burst after opening a USB device.
        # Drain immediately, keeping at most three compressed images per socket.
        if sys.platform == 'win32' and h <= 1080 and fps >= 25:
            self.queue_limit = 3
        elif self.tcp_mode=='adaptive':
            self.queue_limit = 2
        self.address, self.port, self.name = address, self.server.getsockname()[1], name
        self.notify = notify
        self.stopped = threading.Event()
        self.process = None

    def write_packet(self,sock,packet):
        if self.tcp_mode == 'direct' or not remote_peer(sock):
            sock.sendall(packet)
        elif self.tcp_mode == 'adaptive':
            from win_media import tcp_snapshot
            with self.condition:
                peer=self.peers.get(sock)
                if not peer:
                    return
                if not hasattr(peer,'pacer'):
                    peer.pacer=AdaptiveTCP()
            peer.pacer.send(sock,packet,tcp_snapshot)
        else:
            sock.sendall(packet[:48])
            write_payload(sock,memoryview(packet)[48:],self.tcp_mode)

    def tcp_sample(self):
        from win_media import tcp_snapshot
        with self.condition:
            readers=[p for p in self.peers.values() if p.active]
        if len(readers)!=1:
            return None
        peer=readers[0]
        stats=tcp_snapshot(peer.sock)
        if stats and hasattr(peer,'pacer'):
            stats.update(peer.pacer.stats(),skippedPackets=peer.skipped)
        return stats

    def stop(self):
        self.stopped.set()
        self.close()
        process = self.process
        if process and process.poll() is None:
            process.kill()

    def run(self):
        w,h = getattr(self,"tx_size",(self.w,self.h))
        color = 601 if h <= 480 else 709
        codec = Codec(self.threads,w,h,color,self.quality)
        enc = native(C.CDLL(str(CODEC_PATH)),'ar_encode'+self.sampling,I,P,P,I,I,P,I)
        buf = C.create_string_buffer(MAX_PACKET)
        info = VIDEO.pack(b'VMX1',w,h,*camera_rate(self.fps),w/h,0,color)
        service = None
        try:
            label = f'{socket.gethostname().split(".")[0][:22].upper()} ({self.name})'
            if not ipaddress.ip_address(self.address).is_loopback:
                service = publish(self.address,self.port,label)
            threading.Thread(target=self.serve,daemon=True).start()
            while not self.stopped.is_set():
                self.stats=None
                self.notify(f'En attente · {self.address}:{self.port}')
                while not self.receivers:
                    if self.stopped.wait(.15):
                        return
                probe=self.tcp_sample if sys.platform=='win32' else None
                meter=SendMeter(self,probe,self.tcp_mode)
                self.notify('Caméra active · '+label)
                frames=camera_frames(self)
                try:
                    for raw in frames:
                        if not self.receivers or self.stopped.is_set():
                            break
                        pts = time.time_ns()//100
                        begin=time.monotonic()
                        size = enc(codec.ctx,raw,w,h,buf,MAX_PACKET)
                        encoded=time.monotonic()
                        if not 0<size<=MAX_PACKET:
                            raise RuntimeError('Erreur VMX')
                        # A single copy detaches the encoded bytes from the reusable VMX buffer.
                        packet=b''.join((HEADER.pack(1,2,pts,0,size+32),info,
                                         memoryview(buf).cast('B')[:size]))
                        self.publish_frame(packet)
                        meter.add(size,begin,encoded,getattr(raw,"sequence",self.sequence),getattr(raw,"ready_at",None),encoded)
                finally:
                    frames.close()
        finally:
            self.close()
            codec.close()
            if service:
                service.Free()


def direct_size(output,w,h):
    # Wayland DMA-BUF surfaces remain fixed at 1080p.
    size=getattr(output,'accept_size',None)
    return size(w,h) if size else (w,h)==(1920,1080)


class Stream:
    """Latest-frame reader. Keep network I/O off the Qt GUI thread."""
    def __init__(self,value,deliver,direct=None):
        self.direct=direct
        self.target = endpoint(value)
        self.deliver = deliver
        self.stopped = threading.Event()
        self.sock = None
        self.measure = False
        self.last_timing = None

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
                    if self.measure:
                        started=time.monotonic()
                    exact(s,data[:length])
                    if self.measure:
                        received=time.monotonic()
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
                        if self.direct is None:
                            pixels=C.create_string_buffer(w*h*4)
                        elif ((getattr(self.direct,'bt709_only',False) and color!=709) or
                              not direct_size(self.direct,w,h)):
                            self.direct.fallback=True
                            raise ValueError('Profil incompatible avec le rendu direct')
                        shape=w,h,color
                    if self.direct is not None:
                        if self.measure:
                            self.last_timing=(received-started,0)
                        self.direct.write(C.byref(packet,32),0,pts,num,den,codec,length-32-extra)
                        continue
                    if self.measure:
                        decoding=time.monotonic()
                    if not codec.decode(codec.ctx,C.byref(packet,32),length-32-extra,pixels,w*4):
                        raise ValueError('Image VMX invalide')
                    if self.measure:
                        self.last_timing=(received-started,time.monotonic()-decoding)
                    self.deliver(pixels,w,h,pts,num,den)
        finally:
            if codec:
                codec.close()


if sys.platform=='win32':
    from win_media import cameras, capture_command, interfaces, publish, discover

if __name__=='__main__':
    import json
    print(json.dumps(discover()))
