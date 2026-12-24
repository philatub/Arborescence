"""Two virtual outputs. No physical display, no camera, no LAN publishing."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import subprocess
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pi_app import W, Console, ROOT

app=W.QApplication([])
ui=Console()
ui.show()
procs=[]
try:
    for n in ('1','2'):
        procs.append(subprocess.Popen([sys.executable,str(ROOT/'bridge.py'),'--channel',n]))
    time.sleep(2)
    for n in [1,2]:
        if procs[n-1].poll() is not None:
            raise RuntimeError('Test publisher failed')
        ui.command(dict(op='receive',lane=n,address=f'127.0.0.1:{6500+n}',
                        screen=0,full=(n==2),sync=False))
    end=time.monotonic()+7
    while time.monotonic()<end:
        app.processEvents()
        time.sleep(.005)
    for n,lane in enumerate(ui.lanes[:2]):
        print(n,lane.state.text(),flush=True)
        assert lane.output and not lane.output.image.isNull()
        assert lane.output.isFullScreen()==bool(n)
        assert lane.output.image.width()==1920
        assert lane.output.image.height()==1080
    print('OK · double réception, fenêtre et plein écran simulés')
finally:
    ui.close()
    for p in procs:
        p.terminate()
        p.wait(timeout=5)
