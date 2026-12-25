"""One numbered 1080p30 feed per idle test station. Explicit, private LAN only."""
import argparse
import hashlib
import ipaddress
import json
from pathlib import Path
import secrets
import select
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
FOLDER=Path.home()/'Library/Application Support/Arborescence'

def private(addr):
    if not ipaddress.IPv4Address(addr).is_private:
        raise ValueError('Adresse LAN requise')
    return addr

class Remote:
    def __init__(self,entry):
        self.ip=private(entry['host'])
        self.label='PC' if entry.get('windows') else 'Pi'
        self.uid=entry['uid']
        target=entry['user']+'@'+self.ip
        sock=FOLDER/('s-'+hashlib.sha256(target.encode()).hexdigest()[:20])
        command=(r'cmd.exe /d /c Arborescence\station.cmd' if entry.get('windows')
                 else 'cd ~/Arborescence && bash pi/remote.sh')
        self.p=subprocess.Popen(['ssh','-T','-S',str(sock),'-o','BatchMode=yes',
            '-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=15','-o','ControlMaster=auto',
            '-o','ControlPersist=120','-o','ForwardAgent=no','-o','ClearAllForwardings=yes',
            '-o',f'UserKnownHostsFile="{FOLDER}/known_hosts" ~/.ssh/known_hosts','--',target,command],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        self.own=None

    def request(self,op='status',**kw):
        self.p.stdin.write(json.dumps(dict(op=op,**kw))+'\n')
        self.p.stdin.flush()
        if not select.select([self.p.stdout],[],[],22)[0]:
            raise TimeoutError(self.label)
        snap=json.loads(self.p.stdout.readline())
        if not self.uid or snap['uid']!=self.uid or snap['error']:
            raise RuntimeError((self.label,snap['error'] or 'Identifiant différent'))
        return snap

    def check(self):
        s=self.request()
        if any(l['active'] for l in s['lanes']) or s['confirming'] or not s['screens'] or s['startup']:
            raise RuntimeError(self.label+' indisponible')
        self.screen=s['screens'][0]
        print(self.label,s['version'],self.screen,flush=True)

    def stop(self):
        if not self.own:return
        s=self.request()['lanes'][0]
        if s['active'] and s['route'].get('address')==self.own:
            self.request('stop',lane=1)
            for _ in range(40):
                time.sleep(.1)
                if not self.request()['lanes'][0]['active']:break
            else:raise RuntimeError('Arrêt incomplet')
        self.own=None

def run(a):
    rows=json.loads((FOLDER/'stations.json').read_text())
    stations=[]
    pubs=[]
    label='ArboLat'+secrets.token_hex(4)
    try:
        for host in a.station:
            entry,=[e for e in rows if e['host']==host]
            st=Remote(entry)
            stations.append(st)
            st.check()
        def publish(*args):
            pubs.append(subprocess.Popen([sys.executable,*args],cwd=ROOT,stdout=subprocess.DEVNULL))
        if 'OMT' in a.protocol:
            for i,st in enumerate(stations,1):
                publish('tests/lan.py',a.mac,st.ip,'--channel',str(i))
        if 'NDI' in a.protocol:
            publish('tests/compare.py','publish','NDI','--name',label,'--seconds','250')
        sys.path.insert(0,str(ROOT))
        import ndi_media
        time.sleep(1)
        for proto in a.protocol:
            if proto=='NDI':
                found=[n for n in ndi_media.discover(4) if n.endswith(' ('+label+'-1)')]
                if len(found)!=1:raise RuntimeError('Mire NDI absente ou ambiguë sur le Mac')
                for st in stations:st.ndi=found[0]
            for depth in a.depth:
                if any(p.poll()!=None for p in pubs):raise RuntimeError('Émetteur arrêté')
                for i,st in enumerate(stations,1):
                    addr=st.ndi if proto=='NDI' else a.mac+':'+str(6500+i)
                    st.own=addr
                    lane=st.request('receive',lane=1,protocol=proto,address=addr,display=st.screen,
                                    full=True,sync=False,latency=depth)['lanes'][0]
                    if lane['route'].get('latency')!=depth:raise RuntimeError(lane)
                for tick in range(a.warmup):
                    time.sleep(1)
                    if a.trace:
                        for st in stations:
                            v=st.request()['lanes'][0]
                            print(st.label,proto,depth,'warmup',tick+1,v['frames'],v['dropped'],flush=True)
                for st in stations:
                    st.before=st.request()['lanes'][0]
                    st.start=time.monotonic()
                time.sleep(a.seconds)
                for st in stations:
                    end=st.request()['lanes'][0]
                    duration=time.monotonic()-st.start
                    if not end['active'] or end['route'].get('address')!=st.own:raise RuntimeError(end)
                    frames=end['frames']-st.before['frames']
                    print(json.dumps(dict(machine=st.label,proto=proto,reserve=depth,frames=frames,
                        seconds=round(duration,3),fps=round(frames/duration,2),
                        drops=end['dropped']-st.before['dropped'],renderer=end['renderer'],
                        samples=end.get('queueSamples'),median=end.get('queueMs'),p95=end.get('queueP95'))),flush=True)
                for st in stations:st.stop()
    finally:
        for st in stations:
            try:st.stop()
            except Exception as e:print('Vérifier la voie',st.label,e,file=sys.stderr)
        for p in pubs:
            if p.poll() is None:p.terminate()
            p.wait()
        for st in stations:
            try:
                print(st.label,'fin', [l['active'] for l in st.request()['lanes']],flush=True)
            except Exception as exc:
                print('Vérifier la station',st.label,exc,file=sys.stderr)
            finally:
                st.p.stdin.close()
                try:st.p.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    st.p.terminate()
                    st.p.wait()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mac',type=private)
    parser.add_argument('station',type=private,nargs='+')
    parser.add_argument('--seconds',type=int,choices=range(6,21),default=10)
    parser.add_argument('--protocol',nargs='+',choices=['OMT','NDI'],default=['OMT','NDI'])
    parser.add_argument('--depth',type=int,nargs='+',choices=[0,1,2,4],default=[0,1,2,4])
    parser.add_argument('--warmup',type=int,choices=range(3,11),default=3)
    parser.add_argument('--trace',action='store_true')
    args=parser.parse_args()
    if not 1<=len(args.station)<=2 or len(set(args.station))!=len(args.station):
        parser.error('Une ou deux stations distinctes')
    run(args)
