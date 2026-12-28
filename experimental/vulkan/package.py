"""Assemble experimental stations from a local stable build, without installing."""
import argparse
from pathlib import Path
import tarfile
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
VK = Path('experimental/vulkan')
COMMON = ['pi_media.py', 'vulkan_camera.py', str(VK/'camera.spv'), str(VK/'verify_camera.py'),
          str(VK/'camera_test.py'), 'pi_station.py', 'pi_app.py', 'ndi_media.py', 'vulkan_display.py',
          str(VK/'convert.spv'), str(VK/'screen.py')]


def package(arm, windows, output):
    output.mkdir(parents=True, exist_ok=True)
    pc = output/'Arborescence-Vulkan-Windows-x64.zip'
    if pc.resolve() == windows.resolve():
        raise ValueError('Choose a separate output directory')
    rt = 'Arborescence/runtime/'
    extra = {rt+name: ROOT/name for name in COMMON+['experimental/vulkan/convert.dll']}
    extra[rt+'win_media.py']=ROOT/'windows/win_media.py'
    extra['Arborescence/sources/windows/win_media.py']=ROOT/'windows/win_media.py'
    for name in ('camera.comp','CAMERA.md','convert.c','present.h','convert.comp','build.sh','AFFICHAGE.md'):
        extra['Arborescence/sources/experimental/vulkan/'+name] = ROOT/VK/name
    with ZipFile(windows) as base:
        for name in ('common.py','pi_display.py','win_display.py'):
            path = ROOT/'windows'/name if name.startswith('win_') else ROOT/name
            if base.read(rt+name)!=path.read_bytes():
                raise ValueError('Rebuild Windows station first: '+name)
        with ZipFile(pc,'w',ZIP_DEFLATED) as z:
            for info in base.infolist():
                if info.filename not in extra:
                    z.writestr(info, base.read(info))
            for name,path in extra.items():
                z.write(path,name)
    with ZipFile(pc) as z:
        if z.testzip() is not None:
            raise ValueError('Broken Windows archive')
    pi = output/'Arborescence-Vulkan-Pi4-arm64.tar.gz'
    with tarfile.open(pi,'w:gz') as t:
        for name in COMMON+['experimental/vulkan/CAMERA.md','pi/wayland.c','experimental/vulkan/AFFICHAGE.md']:
            t.add(ROOT/name,name)
        t.add(arm/'wayland.so','build/wayland.so')
        t.add(arm/'convert.so','experimental/vulkan/convert.so')
    with tarfile.open(pi) as t:
        for entry in t:
            if not entry.isfile() or not t.extractfile(entry).read():
                raise ValueError('Invalid Pi file: '+entry.name)
    print(pc, pi, sep='\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--arm', type=Path, required=True, help='Directory with both ARM64 shared objects')
    p.add_argument('--windows', type=Path, default=ROOT/'build/Arborescence-Windows-x64.zip')
    p.add_argument('--output', type=Path, default=ROOT/'build/vk/live')
    a = p.parse_args()
    package(a.arm,a.windows,a.output)
