"""Private Windows benchmark. Camera only via --usb or --usb-uhd."""
import ctypes as C
import sys, time, statistics, subprocess
from common import I,P,ROOT,CODEC_PATH,MAX_PACKET,native
from win_media import ffmpeg

def perf(label,func,n=60):
    for i in range(5): func()
    t=time.process_time()
    start=time.perf_counter()
    samples=[]
    for i in range(n):
        a=time.perf_counter()
        func()
        samples.append((time.perf_counter()-a)*1000)
    print('%-19s wall %.2f ms  p95 %.2f ms  cpu %.2f ms'%(label,
        (time.perf_counter()-start)*1000/n,statistics.quantiles(samples,n=100)[94],
        (time.process_time()-t)*1000/n),flush=True)

def bench(path,name):
    lib=C.CDLL(str(path))
    create=native(lib,'ar_new',P,I,I,I)
    destroy=native(lib,'VMX_Destroy',None,P)
    pattern=native(lib,'ar_pattern',None,P,I,I,I,I,I)
    encode=native(lib,'ar_encode',I,P,P,I,P,I)
    yuv=native(lib,'ar_decode422',I,P,P,I,P,I)
    rgb=native(lib,'ar_decode',I,P,P,I,P,I)
    enc,dec=create(1920,1080,2),create(1920,1080,2)
    assert enc and dec
    try:
        pixels=C.create_string_buffer(1920*1080*4)
        buf=C.create_string_buffer(MAX_PACKET)
        out=C.create_string_buffer(len(pixels))
        copy=C.create_string_buffer(len(pixels))
        pattern(pixels,1920,1080,1,71,1)
        def pack():
            n=encode(enc,pixels,7680,buf,MAX_PACKET)
            assert n>0
            return n
        n=pack()
        def unpack():
            assert rgb(dec,buf,n,out,7680)
            C.memmove(copy,out,len(out))
        def unpack422():
            assert yuv(dec,buf,n,out,3840)
        unpack()
        check=copy.raw
        unpack422()
        check422=out.raw[:3840*1080]
        perf(name+' BGRX+copy',unpack)
        perf(name+' UYVY',unpack422)
        perf(name+' encode',pack,30)
        return check,check422
    finally:
        destroy(enc)
        destroy(dec)

def qsv():
    def run(args,data=None):
        p=subprocess.run([ffmpeg(),'-nostdin','-v','error',*args],input=data,
                          capture_output=True,timeout=18)
        if p.returncode:
            print('QSV error:',p.stderr.decode(errors='replace')[:260])
            return b''
        return p.stdout
    for codec,fmt in [('h264','h264'),('mjpeg','mjpeg')]:
        try:
            bitstream=run(['-f','lavfi','-i','testsrc2=s=1920x1080:r=30','-frames:v','8',
                           '-pix_fmt','nv12','-c:v',codec+'_qsv','-async_depth','1','-f',fmt,'pipe:1'])
            print(codec,'QSV encode',len(bitstream),'bytes')
            if bitstream:
                frames=run(['-c:v',codec+'_qsv','-async_depth','1','-f',fmt,'-i','pipe:0',
                            '-pix_fmt','nv12','-f','rawvideo','pipe:1'],bitstream)
                print(codec,'QSV decode',len(frames)//3110400,'/ 8')
        except subprocess.TimeoutExpired:
            print(codec,'QSV timeout')

def usb():
    from win_media import capture_command
    name='dshow:0:HD Camera'
    for mode in ('cpu','qsv'):
        cmd=capture_command(name,1920,1080,30)
        cmd[cmd.index('error')]='info'
        pos=cmd.index('-i')
        if mode=='qsv':
            cmd[pos:pos]=['-c:v','mjpeg_qsv','-async_depth','1']
        cmd[cmd.index('-an'):cmd.index('-an')]=['-frames:v','50']
        try:
            p=subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=12)
            text=p.stderr.decode(errors='replace')
            print('USB',mode,p.returncode)
            print('\n'.join(l[:140] for l in text.splitlines() if 'Video:' in l or ' -> ' in l)[:410])
            if p.returncode:print(text[-300:])
        except subprocess.TimeoutExpired: print('USB timeout')

def usb_uhd(seconds=15):
    """Measure complete raw frames, including pipe transfer, without a network sender."""
    import threading
    from types import SimpleNamespace
    from win_media import camera_frames_win,capture_command
    cam=SimpleNamespace(device='dshow:0:HD Camera',w=3840,h=2160,fps=15,
                        fmt='mjpeg',stopped=threading.Event(),process=None,notify=print)
    cam.command=capture_command(cam.device,cam.w,cam.h,cam.fps,cam.fmt)
    def stop():
        cam.stopped.set()
        proc=cam.process
        if proc and proc.poll() is None:
            proc.kill()
    timer=threading.Timer(seconds+20,stop)
    timer.start()
    frames=camera_frames_win(cam,cam.w*cam.h*3//2)
    samples=[]
    engine=None
    try:
        for frame in frames:
            if engine!=cam.engine:
                engine=cam.engine
                samples.clear()
            samples.append(time.perf_counter())
            if len(samples)>31 and samples[-1]-samples[30]>=seconds:
                break
    finally:
        timer.cancel()
        frames.close()
    if len(samples)<=31 or samples[-1]-samples[30]<seconds:
        raise RuntimeError('Mesure UHD incomplète')
    samples=samples[30:]
    gaps=[1000*(b-a) for a,b in zip(samples,samples[1:])]
    print('USB 3840x2160 15/1',engine,len(samples),'images',
          round(len(gaps)/(samples[-1]-samples[0]),3),'i/s',
          'P95 ms',round(statistics.quantiles(gaps,n=20,method='inclusive')[18],2),
          'max ms',round(max(gaps),2))

def render():
    from PyQt5 import QtWidgets as W
    from win_display import Direct3D
    from pi_app import Output
    app=W.QApplication([])
    out=Output(1,app.primaryScreen(),False,gpu=True)
    app.processEvents()
    d=Direct3D(int(out.winId()))
    try:
        # Limited-range black and white halves, no camera or network.
        src=C.create_string_buffer((bytes([128,16,128,16])*480+bytes([128,235,128,235])*480)*1080)
        for i in range(32):
            d.write(C.addressof(src),3840,0,30,1)
            assert d.pump()==0
            app.processEvents()
            time.sleep(.017)
        print('D3D11 flip accepted',d.presented,'skipped',d.discarded)
        assert d.presented>0
    finally:
        d.close()
        out.close()

def levels():
    # Feed the exact same full-range MJPEG black/white pattern to both decoders.
    w,h=1920,1080
    src=(bytes(w//2)+bytes([255])*(w//2))*h+bytes([128])*(w*h)
    def ff(opts,data):
        r=subprocess.run([ffmpeg(),'-v','error',*opts],input=data,capture_output=True,timeout=12)
        if r.returncode:raise RuntimeError(r.stderr[:250])
        return r.stdout
    packet=ff(['-f','rawvideo','-pix_fmt','yuvj422p','-s','1920x1080','-i','pipe:0',
               '-frames:v','1','-c:v','mjpeg','-f','mjpeg','pipe:1'],src)
    for dec in ('mjpeg','mjpeg_qsv'):
        data=ff(['-c:v',dec,'-f','mjpeg','-i','pipe:0','-pix_fmt','yuv420p',
                 '-f','rawvideo','pipe:1'],packet)
        assert len(data)==3110400
        print(dec,'Y black/white',data[300],data[1500])

def pair(host,ndi_prefix,seconds):
    """Two private numbered network patterns, no publishing back to the LAN."""
    from PyQt5 import QtWidgets as W
    import psutil,ipaddress,ndi_media
    from pi_app import Lane,displays
    if not ipaddress.IPv4Address(host).is_private or not 5<=seconds<=60:
        raise ValueError('Private network test only')
    app=W.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    assert displays()
    def spin(sec):
        end=time.perf_counter()+sec
        while time.perf_counter()<end:
            app.processEvents()
            time.sleep(.001)
    for proto in ('OMT','NDI'):
        sources=[host+':6501',host+':6502']
        if proto=='NDI':
            found=ndi_media.discover(3)
            sources=[next((s for s in found if s.endswith(' ('+ndi_prefix+'-'+str(i)+')')),None) for i in [1,2]]
            if not all(sources):
                print('NDI test patterns missing')
                continue
        for direct in (False,True):
            lanes=[]
            try:
                for i,src in enumerate(sources):
                    lane=Lane(i+1)
                    lanes.append(lane)
                    lane.ndi=sources
                    lane.omt={}
                    lane.screen.addItem('Test')
                    lane.protocol.setCurrentIndex(int(proto=='NDI'))
                    lane.source.setEditText(src)
                    lane.action(True,allow_direct=direct)
                    if lane.output:lane.output.move(i*630,70)
                spin(3)
                assert all(l.job for l in lanes),[l.state.text() for l in lanes]
                stats=lambda:{i:(l.direct.presented,l.direct.discarded+l.direct.dropped) for i,l in enumerate(lanes) if l.direct}
                start=stats()
                t0=time.perf_counter()
                cpu=time.process_time()
                psutil.cpu_percent()
                spin(seconds)
                delta=time.perf_counter()-t0
                print(proto,'D3D' if direct else 'Qt','CPU %.2f cores'%( (time.process_time()-cpu)/delta),'system',psutil.cpu_percent(),'%')
                for i,l in enumerate(lanes):
                    pair=stats().get(i)
                    counts=[n-m for n,m in zip(pair,start[i])] if pair and i in start else []
                    print(i+1,l.state.text(),counts)
            finally:
                for l in lanes:
                    l.closing=True
                    l.stop()
                spin(.65)
                assert not any(l.job for l in lanes)
                for l in lanes:l.deleteLater()

if __name__=='__main__':
    if '--usb-uhd' in sys.argv:
        usb_uhd()
        sys.exit()
    if '--pair' in sys.argv:
        levels()
        pair(sys.argv[2],sys.argv[3],int(sys.argv[4]))
        sys.exit()
    import traceback
    def codec():
        old=ROOT/'build/before.dll'
        baseline=bench(old,'old') if old.exists() else None
        new=bench(CODEC_PATH,'new')
        if baseline:
            assert baseline==new,'Decoded frames differ'
            print('BGRX + UYVY identical')
    for test in [codec,render,qsv]+([usb] if '--usb' in sys.argv else []):
        try:test()
        except Exception:traceback.print_exc()
    print('END')
