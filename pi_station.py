"""Local station. The only network control transport is the user's SSH session."""
import argparse
from contextlib import contextmanager
import tempfile
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import uuid

VERSION='0.7.1'
WINDOWS=sys.platform=='win32'
if WINDOWS:
    import win_media
    import hashlib
    FOLDER=Path(os.environ['LOCALAPPDATA'])/'Arborescence'
    FOLDER.mkdir(parents=True,exist_ok=True)
    SOCKET='arborescence-'+hashlib.sha256(str(FOLDER).lower().encode()).hexdigest()[:24]
else:
    FOLDER=Path.home()/'.config/arborescence'
    SOCKET=Path(os.environ.get('XDG_RUNTIME_DIR',f'/run/user/{os.getuid()}'))/'arborescence.sock'
MAX=65536

def relay(show=False):
    if WINDOWS:
        return win_media.relay(SOCKET,show,MAX)
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(15)
        s.connect(str(SOCKET))
        reader=s.makefile('rb')
        for line in ([b'{"op":"show"}\n'] if show else sys.stdin.buffer):
            if len(line)>MAX or not line.endswith(b'\n'):
                break
            try:
                obj=json.loads(line)
            except ValueError:
                break
            if not isinstance(obj,dict) or obj.get('op')=='quit':
                break
            s.sendall(line)
            reply=reader.readline(2**20)
            if not reply.endswith(b'\n'):
                raise ConnectionError('Station indisponible')
            if not show:
                sys.stdout.buffer.write(reply)
                sys.stdout.buffer.flush()

def save(path,data):
    path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
    os.chmod(temp,0o600)
    temp.replace(path)

def load(path,default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError):
        return default

def advertise(uid):
    if WINDOWS:
        return win_media.advertise(uid,VERSION)
    import dbus
    bus=dbus.SystemBus()
    def avahi(path,kind):
        return dbus.Interface(bus.get_object('org.freedesktop.Avahi',path),'org.freedesktop.Avahi.'+kind)
    group=avahi(avahi('/','Server').EntryGroupNew(),'EntryGroup')
    txt=dbus.Array([dbus.ByteArray(('id='+uid).encode()),dbus.ByteArray(('version='+VERSION).encode())],signature='ay')
    group.AddService(-1,0,0,socket.gethostname().split('.')[0][:48]+' · '+uid[:6],
                     '_arborescence._tcp','local.','',22,txt)
    group.Commit()
    return group

def query(*args):
    p=subprocess.run(args,capture_output=True,timeout=5,text=True,env={**os.environ,'LC_ALL':'C'})
    if p.returncode:
        raise ValueError(p.stderr.strip()[:250] or 'Commande refusée')
    return p.stdout.strip()

def modes():
    values={}
    for entry in json.loads(query('wlr-randr','--json')):
        if not entry.get('enabled') or not entry['name'].startswith('HDMI-'):
            continue
        def name(m):
            return f"{m['width']}x{m['height']}@{m['refresh']:.3f}Hz"
        items=entry['modes']
        values[entry['name']]=list(dict.fromkeys(name(m) for m in sorted(items,key=lambda m:not m.get('current'))))
    return values

def network():
    return {i['ifname']:a['local']+'/'+str(a['prefixlen']) for i in
            json.loads(query('ip','-j','-4','addr','show','up')) for a in i['addr_info']
            if a.get('scope')=='global'}

def ipv4_args(method,address,gateway,dns):
    if method=='auto':
        return ['ipv4.method','auto','ipv4.addresses','','ipv4.gateway','','ipv4.dns','']
    if method!='manual' or '/' not in address:
        raise ValueError('Adresse IPv4 et préfixe requis')
    host=ipaddress.IPv4Interface(address)
    if host.ip.is_unspecified or host.ip.is_multicast or host.ip.is_loopback or (host.network.prefixlen<31 and
        host.ip in (host.network.broadcast_address,host.network.network_address)):
        raise ValueError('Adresse IPv4 invalide')
    if gateway and ipaddress.IPv4Address(gateway) not in host.network:
        raise ValueError('Passerelle hors du sous-réseau')
    return ['ipv4.method','manual','ipv4.addresses',str(host),'ipv4.gateway',gateway,
            'ipv4.dns',','.join(str(ipaddress.IPv4Address(x)) for x in dns.replace(',',' ').split())]

def network_save(d):
    nic=d['nic']
    if nic not in network() or not re.fullmatch(r'(eth|en)[A-Za-z0-9._-]+',nic):
        raise ValueError('Interface Ethernet active requise')
    profile=query('nmcli','-g','GENERAL.CON-UUID','device','show',nic)
    uuid.UUID(profile)
    args=ipv4_args(d['method'],d.get('address',''),d.get('gateway',''),d.get('dns',''))
    # Edit the saved Ethernet profile only. Never take down the control connection.
    query('nmcli','connection','modify','uuid',profile,*args)

def rate_sample():
    if WINDOWS:
        return win_media.rate_sample()
    cpu=list(map(int,Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    rx=tx=0
    for p in Path('/sys/class/net').glob('*'):
        if p.name!='lo':
            try:
                rx+=int((p/'statistics/rx_bytes').read_text())
                tx+=int((p/'statistics/tx_bytes').read_text())
            except OSError:
                pass
    return (time.monotonic(),sum(cpu),sum(cpu[3:5]),rx,tx)

def rates(prev,cur):
    t,total,idle,rx,tx=(a-b for a,b in zip(cur,prev))
    return dict(cpu=round(100*(1-idle/max(total,1)),1),
                rx=round(max(0,rx)*8e-6/max(.001,t),2),tx=round(max(0,tx)*8e-6/max(.001,t),2))

@contextmanager
def ndi_sender_profile():
    """Only override the Pi 4 station sender, before the first NDI initialization."""
    if (not sys.platform.startswith("linux") or "NDI_CONFIG_DIR" in os.environ
            or os.environ.get("ARBO_NDI_TRANSPORT","auto")=="default"
            or (Path.home()/".ndi"/"ndi-config.v1.json").exists()):
        yield "default"
        return
    try:
        model=Path("/proc/device-tree/model").read_bytes()
    except OSError:
        model=b""
    if not model.startswith(b"Raspberry Pi 4 Model B"):
        yield "default"
        return
    # The SDK falls back to native TCP when RUDP, multi-TCP and UDP/FEC
    # are disabled for send. Leave recv, groups and codec settings untouched.
    options={key:{"send":{"enable":False}} for key in ("rudp","tcp","unicast")}
    with tempfile.TemporaryDirectory(prefix="arbo-ndi-") as folder:
        (Path(folder)/"ndi-config.v1.json").write_text(json.dumps({"ndi":options}),encoding="utf-8")
        os.environ["NDI_CONFIG_DIR"]=folder
        try:
            yield "tcp"
        finally:
            os.environ.pop("NDI_CONFIG_DIR",None)


def run(ndi_transport="default"):
    from PyQt5 import QtCore as Q,QtWidgets as W,QtNetwork as N
    from pi_app import Console,displays
    from pi_display import phase
    import signal
    os.umask(0o077)
    app=W.QApplication([sys.argv[0]])
    app.setApplicationVersion(VERSION)
    app.setQuitOnLastWindowClosed(False)
    lock=Q.QLockFile(str(FOLDER/'station.lock') if WINDOWS else str(SOCKET)+'.lock')
    if not lock.tryLock(0):
        raise SystemExit('Station déjà ouverte')
    N.QLocalServer.removeServer(str(SOCKET))
    server=N.QLocalServer()
    server.setSocketOptions(N.QLocalServer.UserAccessOption)
    if not server.listen(str(SOCKET)):
        raise RuntimeError(server.errorString())
    class Station(Console):
        def __init__(self):
            super().__init__()
            self.identity=load(FOLDER/'id.json',None)
            if not self.identity:
                self.identity=uuid.uuid4().hex
                save(FOLDER/'id.json',self.identity)
            self.group=None
            self.prev=rate_sample()
            self.stats=dict(cpu=0,rx=0,tx=0)
            self.message=''
            self.pending_mode=None
            self.config=load(FOLDER/'startup.json',[])
            self.waiting=list(self.config)
            self.retry_at={}
            self.booted=time.monotonic()
            self.closing=False
            self.snapshot=None
            self.clients=set()
            self.screen_modes={}
            self.network={}
            self.last_setup=0
            self.tick=Q.QTimer(self)
            self.tick.timeout.connect(self.maintain)
            self.tick.start(2000)
            self.maintain()
            platform='Windows x64' if WINDOWS else 'Raspberry Pi'
            self.setWindowTitle(f'Arborescence {VERSION} · Station {platform}')
            if not WINDOWS:
                self.summary.setToolTip('Fermer la fenêtre masque les commandes et laisse les flux actifs.')
            self.restore=W.QPushButton('Mémoriser les réceptions au démarrage')
            self.restore.clicked.connect(self.save_from_desktop)
            self.layout().addWidget(self.restore)
        def save_from_desktop(self):
            self.execute({'op':'remember'})
            self.summary.setText(self.message)
        def maintain(self):
            now=time.monotonic()
            sample=rate_sample()
            self.stats=rates(self.prev,sample)
            self.prev=sample
            if now-self.last_setup>15:
                self.last_setup=now
                try:
                    if WINDOWS:
                        self.network={n:ip for ip,n in win_media.interfaces()}
                    else:
                        self.screen_modes=modes()
                        self.network=network()
                except Exception as e:
                    self.message=str(e)
                try:
                    if self.group and self.group.GetState() in (3,4):
                        self.group.Free()
                        self.group=None
                except Exception:
                    self.group=None
            if not self.group and (not WINDOWS or now>=getattr(self,'next_ad',0)):
                self.next_ad=now+30
                try:
                    self.group=advertise(self.identity)
                except Exception as e:
                    print('Bonjour',e,file=sys.stderr,flush=True)
            if self.pending_mode and now>self.pending_mode[2]:
                self.rollback()
            if now-self.booted>3 and self.scan.isEnabled():
                for route in list(self.waiting):
                    idx=route['lane']-1
                    lane=self.lanes[idx]
                    if lane.job:
                        if getattr(lane,'started_address',None)!=route['address']:
                            self.waiting.remove(route)
                        continue
                    if idx in self.retry_at and lane.state.text()=='Arrêté':
                        self.waiting.remove(route)
                        continue
                    if now>=self.retry_at.get(idx,0) and route['display'] in [s.name() for s in displays()]:
                        self.retry_at[idx]=now+12
                        cmd=dict(route)
                        cmd['screen']=[s.name() for s in displays()].index(route['display'])
                        self.command(cmd)
        def rollback(self):
            if not self.pending_mode:
                return
            name,old,_=self.pending_mode
            self.pending_mode=None
            try:
                query('wlr-randr','--output',name,'--mode',old)
                self.screen_modes=modes()
            except Exception as e:
                self.message=str(e)
        def closeEvent(self,event):
            if WINDOWS and not self.closing:
                self.closing=True
                server.close()
                if self.group:
                    self.group.Free()
            if self.closing:
                super().closeEvent(event)
            else:
                self.hide()
                event.ignore()
        def shutdown(self,*_):
            self.closing=True
            self.rollback()
            server.close()
            if self.group:
                try:
                    self.group.Free()
                except Exception:
                    pass
            self.close()
        def route(self,i,lane):
            if not lane.job:
                return {}
            if not lane.n:
                worker=lane.job.worker
                return dict(op='send',lane=3,protocol=lane.protocol.currentText(),
                            camera=lane.source.currentData() or '',ip=lane.screen.currentData() or '',
                            width=worker.w,height=worker.h,fps=worker.fps,format=worker.fmt,settings=worker.settings,
                            transform=getattr(worker,'transform','direct'),sampling=worker.sampling,quality=getattr(worker,'quality',None),
                            threads=getattr(worker,'requested_threads',None),
                            tcpMode=getattr(worker,'requested_tcp_mode',None))
            return dict(op='receive',lane=i,protocol=lane.protocol.currentText(),
                        address=lane.started_address,display=lane.started_display,
                        full=bool(lane.mode.currentIndex()),sync=lane.clocked,latency=lane.delay_frames,
                        preview=bool(lane.preview.currentIndex()),vulkan=bool(lane.engine.currentIndex()))
        def report(self,error=''):
            snap=self.status_data(error)
            for i,lane in enumerate(self.lanes,1):
                snap['lanes'][i-1].update(route=self.route(i,lane),frames=lane.direct.presented if lane.direct else 0,
                    dropped=(lane.direct.discarded+lane.direct.dropped) if lane.direct else 0)
                if lane.n and lane.job:
                    queue=lane.direct.playout if lane.direct else lane.playout
                    renderer=('D3D11' if WINDOWS else 'DMA-BUF') if lane.direct else 'Qt'
                    renderer=getattr(lane.direct,'renderer',renderer)
                    snap['lanes'][i-1].update(renderer=renderer,vulkanFallback=lane.vk_failed,
                        gpu=getattr(lane.direct,'gpu',''),**queue.stats())
            snap.update(ndiSendPolicy=ndi_transport,serverNs=time.time_ns(),version=VERSION,uid=self.identity,hostname=socket.gethostname(),
                        startup=self.config,network=self.network,modes=self.screen_modes,
                        confirming=bool(self.pending_mode),notice=self.message,
                        phase={k:v/1e6 for k,v in phase.offset.items()},**self.stats)
            self.snapshot=snap
        def execute(self,d):
            self.snapshot=None
            try:
                op=d['op']
                if WINDOWS and op in ('mode','network','confirm','undo'):
                    raise ValueError('Utiliser les paramètres Windows sur le PC')
                if op=='show':
                    self.showNormal()
                    self.raise_()
                elif op=='remember':
                    self.config=[self.route(i,l) for i,l in enumerate(self.lanes[:2],1) if l.job]
                    save(FOLDER/'startup.json',self.config)
                    self.waiting.clear()
                    self.message=f'{len(self.config)} réception(s) mémorisée(s) au démarrage'
                elif op=='clear':
                    save(FOLDER/'startup.json',[])
                    self.config=[]
                    self.waiting.clear()
                    self.message='Rappel au démarrage désactivé'
                elif op=='mode':
                    if self.pending_mode or any(l.job for l in self.lanes[:2]):
                        raise ValueError('Arrêter les réceptions et terminer la confirmation HDMI')
                    name,mode=d['display'],d['mode']
                    old=modes()[name]
                    if mode not in old:
                        raise ValueError('Mode absent de cet écran')
                    query('wlr-randr','--output',name,'--mode',mode)
                    self.pending_mode=(name,old[0],time.monotonic()+25)
                    self.screen_modes=modes()
                    self.refresh()
                elif op=='confirm':
                    self.pending_mode=None
                    self.message='Mode conservé pour cette session graphique'
                elif op=='undo':
                    self.rollback()
                elif op=='network':
                    network_save(d)
                    self.message='Profil Ethernet enregistré pour la prochaine reconnexion'
                elif op in ('receive','send','stop','refresh','status','adjust'):
                    if op=='receive' and d.get('display'):
                        names=[s.name() for s in displays()]
                        if d['display'] not in names:
                            raise ValueError('Écran débranché')
                        d['screen']=names.index(d['display'])
                    if op in ('receive','stop'):
                        self.waiting=[r for r in self.waiting if r['lane']!=d.get('lane')]
                    self.command(d)
                else:
                    raise ValueError('Commande inconnue')
                if self.snapshot is None:
                    self.report()
            except Exception as exc:
                self.report(str(exc)[:240])
            return self.snapshot
        def accept(self):
            while server.hasPendingConnections():
                client=server.nextPendingConnection()
                self.clients.add(client)
                client.setReadBufferSize(MAX+1)
                def read(c=client):
                    while c.canReadLine():
                        try:
                            data=json.loads(bytes(c.readLine()))
                            result=self.execute(data)
                            c.write(json.dumps(result).encode()+b'\n')
                        except Exception:
                            c.abort()
                            return
                    if c.bytesAvailable()>MAX or c.bytesToWrite()>2**20:
                        c.abort()
                client.readyRead.connect(read)
                client.disconnected.connect(lambda c=client:self.clients.discard(c))
                client.disconnected.connect(client.deleteLater)
                read()
    station=Station()
    server.newConnection.connect(station.accept)
    station.accept()
    signal.signal(signal.SIGTERM,station.shutdown)
    signal.signal(signal.SIGINT,station.shutdown)
    if WINDOWS:
        station.show()
    sys.exit(app.exec_())

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['run','relay','show'])
    a=p.parse_args()
    if a.action=='run':
        with ndi_sender_profile() as transport:
            run(transport)
    else:
        relay(a.action=='show')
