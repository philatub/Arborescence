"""Local relay smoke test with a dummy server. No SSH, camera or LAN."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from PyQt5 import QtCore as Q,QtNetwork as N

root=Path(__file__).resolve().parents[1]
app=Q.QCoreApplication([])
server=N.QLocalServer()
with tempfile.TemporaryDirectory() as d:
    name=('arbo-'+Path(d).name) if os.name=='nt' else d+'/arbo'
    assert server.listen(name),server.errorString()
    proc=subprocess.Popen([sys.executable,'-c',
        'from windows.win_media import relay;import sys;relay(sys.argv[1],False,65536)',name],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=root)
    try:
        payload=b'{"op":"status"}\n'
        proc.stdin.write(payload)
        proc.stdin.close()
        assert server.waitForNewConnection(3000)[0]
        c=server.nextPendingConnection()
        if not c.canReadLine():
            assert c.waitForReadyRead(3000)
        assert bytes(c.readLine())==payload
        c.write(b'{"answer":true}\n')
        c.flush()
        assert proc.wait(4)==0 and proc.stdout.read()==b'{"answer":true}\n'
        print('OK relais JSON local Qt')
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        server.close()
