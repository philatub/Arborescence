"""Build the portable Windows station. Invoke from repository root."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
import pefile
w=Path(os.environ['W'])
archive=Path('build/Arborescence-Windows-x64.zip')
dest=Path(tempfile.mkdtemp(dir=w))/'Arborescence'
rt=dest/'runtime'
(rt/'build').mkdir(parents=True)
files=['pi_station','pi_app','pi_display','pi_media','ndi_media','bridge','common']
for f in files:
    shutil.copy(f+'.py',rt)
for f in ('win_media.py','win_display.py','diagnostic.py','bench_x64.py'):
    shutil.copy(Path('windows',f),rt)
shutil.copy(w/'out/Arborescence.exe',dest)
shutil.copy(w/'out/libarbo.dll',rt/'build')
shutil.copy(w/'out/arbo_render.dll',rt/'build')
shutil.copy(w/'out/arbo_camera.exe',rt)
shutil.copy('build/VMX.txt',dest)
shutil.copy('LICENSE',dest)
shutil.copy('windows/LISEZ-MOI.txt',dest)
shutil.copytree('windows',dest/'sources/windows',ignore=shutil.ignore_patterns('__pycache__'))
shutil.copy('codec.cpp',dest/'sources')
assert hashlib.sha256((w/'python.zip').read_bytes()).hexdigest()=='76f238f606250c87c6beac75dccd35ee99070a13490555936abb6cb64ecce3d0'
pins={line.split('sha256:')[1] for line in Path('windows/requirements.txt').read_text().splitlines()}
assert {hashlib.sha256(f.read_bytes()).hexdigest() for f in (w/'wheels').glob('*.whl')}==pins
with ZipFile(w/'python.zip') as z:
    z.extractall(rt)
for wheel in sorted((w/'wheels').glob('*.whl')):
    with ZipFile(wheel) as z:
        for i in z.namelist():
            if i.startswith('PyQt5/'):
                if not (i in ['PyQt5/'+m for m in ['__init__.py','QtCore.pyd','QtGui.pyd','QtNetwork.pyd','QtWidgets.pyd','sip.cp313-win_amd64.pyd']] or
                    i.startswith(('PyQt5/Qt5/bin/msvcp','PyQt5/Qt5/plugins/platforms/qwindows.dll')) or
                    i in ['PyQt5/Qt5/bin/Qt5'+m+'.dll' for m in ('Core','Gui','Network','Widgets')]):
                    continue
            z.extract(i,rt)
(rt/'qt.conf').write_text('[Paths]\nPrefix = PyQt5/Qt5\nPlugins = plugins\n')
for name,cmd in [('station','pi_station.py relay'),('Diagnostic','diagnostic.py'),('Console','pi_station.py run')]:
    script='@echo off\ncd /d "%~dp0runtime" || exit /b 1\n".\\python.exe" -u '+cmd+'\n'
    if name!='station':
        script+='pause\n'
    (dest/(name+'.cmd')).write_bytes(script.replace('\n','\r\n').encode('ascii'))
imports=set()
bins={p.name.lower():p for p in dest.rglob('*') if p.suffix.lower() in ('.pyd','.exe','.dll')}
assert {'qtcore.pyd','sip.cp313-win_amd64.pyd','qwindows.dll','python313.dll','python3.dll','qt5network.dll','arborescence.exe','libarbo.dll'}<=bins.keys()
for f in bins.values():
    pe=pefile.PE(str(f),fast_load=True)
    assert pe.FILE_HEADER.Machine==0x8664,f
    pe.parse_data_directories(directories=[0,1])
    imports.update(i.dll.decode().lower() for i in getattr(pe,'DIRECTORY_ENTRY_IMPORT',()))
    if f.name=='libarbo.dll':
        assert {b'ar_new',b'ar_encode',b'ar_pattern',b'ar_decode',b'ar_encode420',b'ar_sd',b'VMX_Destroy'}<={s.name for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    pe.close()
missing={i for i in imports-bins.keys() if not i.startswith(('api-ms-','ext-ms-'))}
print(len(bins),'PE x64. System DLLs:',sorted(missing),flush=True)
assert not any(i.startswith(('qt','python','vcruntime','msvcp','libgcc','libstdc++','libwinpthread')) for i in missing)
tmp=archive.with_suffix('.partial')
with ZipFile(tmp,'w',ZIP_DEFLATED,compresslevel=5) as z:
    for f in sorted(dest.rglob('*')):
        if f.is_file():
            z.write(f,f.relative_to(dest.parent))
with ZipFile(tmp) as z:
    assert z.testzip() is None
tmp.replace(archive)
print(archive,archive.stat().st_size,hashlib.sha256(archive.read_bytes()).hexdigest())
