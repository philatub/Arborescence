"""Private test publisher: only a specific Pi can subscribe. No Bonjour."""
import argparse
import ipaddress
import sys
import signal
import time
import subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bridge import Sender


class Restricted(Sender):
    def control(self, s):
        if s.getpeername()[0] != args.pi:
            s.close()
            self.slots.release()
            return
        super().control(s)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('host')
    p.add_argument('pi')
    p.add_argument('--channel',type=int,choices=[1,2])
    p.add_argument('--fps',type=int,default=30)
    p.add_argument('--height',type=int,default=1080)
    p.add_argument('--seconds',type=int,default=300)
    p.add_argument('--bars',action='store_true')
    args=p.parse_args()
    for addr in [args.host,args.pi]:
        if not ipaddress.IPv4Address(addr).is_private or addr=='0.0.0.0':
            p.error('Adresse privée attendue')
    if args.channel:
        pub = Restricted(args.channel,args.host,6500+args.channel,None,args.height,args.fps)
        try:
            pub.run(not args.bars, None)
        finally:
            pub.close()
    else:
        procs=[]
        def finish(*_): raise SystemExit()
        signal.signal(signal.SIGINT,finish)
        signal.signal(signal.SIGTERM,finish)
        try:
            for n in ('1','2'):
                procs.append(subprocess.Popen([sys.executable,*sys.argv,'--channel',n]))
            for i in range(args.seconds):
                if any(c.poll() is not None for c in procs):
                    sys.exit('Échec émetteur')
                time.sleep(1)
        finally:
            for proc in procs:
                proc.terminate()
                proc.wait()
