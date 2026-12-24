"""Opt-in OMT and NDI UI exercise. Only the synthetic NDI pattern is advertised."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import subprocess
import sys
import time
import uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pi_app import W, Console, ROOT

def pump(seconds):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        app.processEvents()
        time.sleep(.005)

app=W.QApplication([])
name='Arbo-Mix-'+uuid.uuid4().hex[:8]
procs=[]
ui=None
try:
    procs.append(subprocess.Popen([sys.executable,str(ROOT/'tests/compare.py'),'publish',
                                   'NDI','--name',name,'--seconds','40']))
    procs.append(subprocess.Popen([sys.executable,str(ROOT/'bridge.py'),'--channel','1']))
    pump(1.5)
    ui=Console()
    ui.show()
    for attempt in range(3):
        if attempt:
            ui.refresh()
        until=time.monotonic()+6
        while ui.scanning and time.monotonic()<until:
            pump(.05)
        assert not ui.scanning, 'Délai de découverte dépassé'
        assert all(p.poll() is None for p in procs)
        found=[n for n in ui.ndi if name in n]
        if found:
            break
        print(ui.summary.text(),flush=True)
    assert len(found)==1, 'Mire NDI introuvable'
    ui.command(dict(op='receive',lane=1,protocol='OMT',address='127.0.0.1:6501',
                    screen=0,full=False,sync=True))
    ui.command(dict(op='receive',lane=2,protocol='NDI',address=found[0],
                    screen=0,full=True,sync=True))
    pump(6)
    for i,lane in enumerate(ui.lanes[:2]):
        assert lane.output and not lane.output.image.isNull(),lane.state.text()
        assert lane.output.isFullScreen()==bool(i)
        assert lane.clocked==(i==0)
        assert lane.output.image.width()==1920
        print(lane.protocol.currentText(),lane.state.text())
        lane.stop()
    until=time.monotonic()+5
    while any(lane.job for lane in ui.lanes) and time.monotonic()<until:
        pump(.05)
    assert all(not lane.job for lane in ui.lanes)
    tx=ui.lanes[2]
    tx.protocol.setCurrentIndex(1)
    assert not tx.screen.isEnabled()
    tx.rate.setCurrentIndex(4)
    tx.mode.setCurrentIndex(3)
    assert tx.rate.currentText()=='30' and not tx.rate.model().item(4).isEnabled()
    tx.protocol.setCurrentIndex(0)
    assert tx.screen.isEnabled()
    print('OK · double réception OMT et NDI, réglages caméra sans capture')
finally:
    if ui:
        ui.close()
    for proc in procs:
        proc.terminate()
        proc.wait(timeout=5)
