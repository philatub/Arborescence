"""Receive a private H.264 elementary stream on stdin. Decode to null, keep timestamps only."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--times',type=Path,help='Horodatages uniquement')
    opts=parser.parse_args()
    times=[]
    tools=Path(__file__).resolve().parents[1]/'build/tools/imageio_ffmpeg/binaries'
    binary=next(tools.glob('ffmpeg-macos-aarch64-*'),'ffmpeg')
    cmd=[str(binary),'-hide_banner','-nostats','-loglevel','info','-probesize','65536',
         '-analyzeduration','0','-flags','low_delay','-threads','2','-f','h264','-i','pipe:0',
         '-an','-vf','showinfo=checksum=0','-fps_mode','passthrough','-f','null','-']
    with subprocess.Popen(cmd,stdin=sys.stdin.buffer,stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE,text=True,errors='replace') as p:
        for line in p.stderr:
            if 'Video: h264' in line:
                print(line.strip(),flush=True)
            if 'showinfo' in line and re.search(r'\bn:\s*\d+',line) and 's:1920x1080' in line:
                times.append(time.time())
                if len(times)==1:
                    print('1080p reçu',flush=True)
        status=p.wait()
    if status or len(times)<2:
        raise SystemExit('Échec du décodage H.264 sur le Mac')
    if opts.times:
        opts.times.write_text(json.dumps(times))
    print(len(times),'images,',round((len(times)-1)/(times[-1]-times[0]),2),'i/s')

if __name__=='__main__':
    main()
