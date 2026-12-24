"""Check actual decoded pixels before/after OSC, then disconnect and rejoin."""
import sys
import subprocess
import time
from pathlib import Path
root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from regie import mode
from receiver import Feed, code

proc = subprocess.Popen([sys.executable,'bridge.py','--channel','8',*sys.argv[1:]],cwd=root)
try:
    time.sleep(.8)
    assert proc.poll() is None
    for attempt in range(2):
        f = Feed('127.0.0.1',8,2,6,False)
        try:
            f.thread.start()
            for value in (2,0,1 if len(sys.argv)>1 else 2):
                mode(8,value)
                time.sleep(.5)
                with f.lock:
                    assert not f.error and f.frames
                    pic = f.frames[max(f.frames)]
                    if value == 0:
                        assert max(pic[:3]) < 8 and code(pic)==0
                    elif value == 2:
                        assert code(pic)>>16==8
                    else:
                        assert max(pic[:1920*4:4])>60
        finally:
            f.close()
        time.sleep(.4)
    print('OK · mire, noir, retour, reconnexion')
finally:
    proc.terminate()
    proc.wait(timeout=5)
