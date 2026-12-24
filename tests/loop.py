"""Run a private Mac test. No mDNS, no external listener."""
import argparse
import signal
import subprocess
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument('--height',default='1080')
p.add_argument('--fps',default='60')
p.add_argument('--seconds', default='10')
p.add_argument('--count', type=int, choices=(1,2), default=2)
p.add_argument('--syphon', action='store_true')
p.add_argument('--detail', action='store_true')
a = p.parse_args()
procs = []
channels = [str(n+1) for n in range(a.count)]
try:
    for ch in channels:
        args = [sys.executable, 'bridge.py', '--channel', ch,'--height',a.height,'--fps',a.fps]
        if a.syphon:
            args.extend(['--source','@test'])
        if a.detail:
            args.append('--detail')
        proc = subprocess.Popen(args, cwd=root)
        procs.append(proc)
    time.sleep(1.5)
    if any(p.poll() is not None for p in procs):
        raise SystemExit('Émetteur indisponible')
    raise SystemExit(subprocess.call([sys.executable,'receiver.py','127.0.0.1',*channels,
                                      '--check','--seconds',a.seconds,'--height',a.height,'--fps',a.fps], cwd=root))
finally:
    for proc in procs:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
