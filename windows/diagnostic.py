"""Offline local Windows test. Does not open any camera or publish video."""
import ctypes as C
import sys
import subprocess
from common import Codec, MAX_PACKET
from PyQt5 import QtCore, QtWidgets, QtNetwork
import psutil
import zeroconf
from win_media import ffmpeg, interfaces, cameras
import ndi_media
import pi_station
import pi_app

def test_codec():
    w,h=1920,1080
    encoder=Codec(2,w,h)
    decoder=Codec(2,w,h)
    try:
        pixels=C.create_string_buffer(w*h*4)
        packet=C.create_string_buffer(MAX_PACKET)
        output=C.create_string_buffer(len(pixels))
        encoder.pattern(pixels,w,h,1,1,0)
        size=encoder.encode(encoder.ctx,pixels,w*4,packet,len(packet))
        if not (0<size<=MAX_PACKET and decoder.decode(decoder.ctx,packet,size,output,w*4)):
            raise RuntimeError('VMX1')
        if output.raw[4*50]<180 or output.raw[4*(w-50)]>80:
            raise RuntimeError('Mire VMX1 invalide')
        print('OMT / VMX1 1920 x 1080 OK',size,'octets')
    finally:
        encoder.close()
        decoder.close()

if __name__=='__main__':
    print('Arborescence',pi_station.VERSION,sys.version)
    test_codec()
    app=QtWidgets.QApplication([])
    print('Qt',QtCore.qVersion(),[(s.name(),s.size().width(),s.size().height(),s.refreshRate()) for s in app.screens()])
    print('Interfaces',interfaces())
    subprocess.run([ffmpeg(),'-version'],stdout=subprocess.DEVNULL,check=True)
    print('DirectShow',list(cameras().values()))
    try:
        ndi_media.runtime()
        print('NDI OK')
    except RuntimeError as err:
        print('Option NDI',err)
    print('Diagnostic termine')
