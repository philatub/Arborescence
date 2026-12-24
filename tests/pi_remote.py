"""Non-capturing smoke test for the SSH protocol and Avahi discovery."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common import ROOT

env = dict(os.environ,QT_QPA_PLATFORM='offscreen',ARBO_NO_SCREEN='1')
p = subprocess.Popen([sys.executable,str(ROOT/'pi_app.py'),'--stdio'],
                     env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
try:
    time.sleep(5)
    for payload in [{'op':'status'},{'op':'receive','lane':1,'address':'127.0.0.1:6501',
                                    'screen':0,'full':False},{'op':'status'}]:
        p.stdin.write(json.dumps(payload)+'\n')
        p.stdin.flush()
        response=json.loads(p.stdout.readline())
        print(response['health'],len(response['cameras']),'caméra(s)',len(response['screens']),
              'écran(s)',response['error'])
        assert not any(l['active'] for l in response['lanes'])
        assert bool(response['error'])==(payload['op']=='receive')
finally:
    p.stdin.close()
    try:
        p.wait(timeout=6)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
    assert p.returncode==0
