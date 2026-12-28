"""Byte-exact GPU checks on generated I420, with no camera or network."""
import ctypes as C
import os
from pathlib import Path
import sys
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from vulkan_camera import Processor


def reference(data,w,h,mode):
    result=bytearray()
    start=0
    for width,height in ((w,h),(w//2,h//2),(w//2,h//2)):
        if mode=='mirror':
            for j in range(start,start+width*height,width):
                result.extend(data[j:j+width][::-1])
        else:
            for j in range(start,start+width*height,2*width):
                a=data[j:j+width]
                b=data[j+width:j+width*2]
                result.extend((p+q+r+s+2)//4 for p,q,r,s in zip(a[::2],a[1::2],b[::2],b[1::2]))
        start+=width*height
    return result


if __name__=='__main__':
    for w,h,mode in ((1920,1080,'mirror'),(3840,2160,'mirror'),(3840,2160,'hd')):
        cam=SimpleNamespace(w=w,h=h,sampling='420',transform=mode)
        engine=Processor(cam)
        try:
            for slot in (0,1):
                data=os.urandom(w*h*3//2)
                raw=C.create_string_buffer(data,len(data))
                if slot:
                    raw=engine.inputs[slot]
                    C.memmove(raw,data,len(data))
                result=engine.convert(raw,slot)
                if reference(data,w,h,mode)!=bytes(result):
                    raise RuntimeError(f'Mismatch {w} {mode} {slot}')
            print(engine.name,w,mode,'both slots OK')
        finally:
            engine.close()
