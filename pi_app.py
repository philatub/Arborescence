#!/usr/bin/env python3
"""Arborescence · Qt5 console and SSH control for Raspberry Pi OS."""
import argparse
import ndi_media
try:
    import vulkan_display
except ModuleNotFoundError as e:
    if e.name != 'vulkan_display':
        raise
    vulkan_display = None
from pi_display import Direct
import ctypes as C
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from PyQt5 import QtCore as Q, QtGui as G, QtWidgets as W
from common import omt_target, OMT_PROFILES, sampling_options
from common import ROOT, FORMATS, RATES, validate_controls, AUTO_CAP, LATENCIES, LATENCY_LABELS, latency_frames, Playout
from pi_media import Camera, Stream, cameras, interfaces, endpoint, inspect_camera

STYLE = """
QWidget { background:#15191f; color:#f0f3f8; font:14px 'DejaVu Sans'; }
QGroupBox { background:#1e242c; border:1px solid #36414a; border-radius:12px;
 margin-top:14px; padding:22px 10px 8px; font-weight:bold; }
QGroupBox::title { subcontrol-origin:margin; left:14px; top:5px; color:#71e1cf; }
QLabel,QCheckBox { background:transparent; }
QLineEdit,QComboBox { background:#0f1318; padding:7px; border:1px solid #4a5863; border-radius:5px; }
QPushButton { background:#335056; border:1px solid #4f777c; border-radius:6px; padding:8px 14px; }
QPushButton:hover { background:#40686d; }
QPushButton:checked { background:#a83c36; color:white; }
QPushButton:disabled { background:#282f36; color:#93a1ae; }
QPushButton:focus,QComboBox:focus,QLineEdit:focus { border:1px solid #8ceadc; }
"""
def displays():
    if os.environ.get('ARBO_NO_SCREEN'):
        return []
    # The Pi desktop creates a placeholder output when both HDMI ports are unplugged.
    return [s for s in W.QApplication.screens() if not s.name().upper().startswith('NOOP-')]


def combo(items):
    box = W.QComboBox()
    box.addItems(items)
    box.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(5)
    return box


def has_vulkan():
    return vulkan_display is not None and vulkan_display.supported()


def camera_vulkan():
    try:
        import vulkan_camera
    except ModuleNotFoundError:
        return False
    return vulkan_camera.supported()


def telemetry():
    data = {}
    try:
        data['temp'] = int(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000
        data['mhz'] = int(Path('/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq').read_text())//1000
        data['flags'] = int(subprocess.check_output(['vcgencmd','get_throttled'],text=True,
                                                   timeout=1).split('=')[1],16)
    except (OSError,ValueError,subprocess.SubprocessError,IndexError):
        pass
    return data


class Output(W.QWidget):
    stopped = Q.pyqtSignal()
    def __init__(self, number, screen, full, gpu=False):
        super().__init__()
        self.gpu=gpu
        if gpu:
            self.setAttribute(Q.Qt.WA_PaintOnScreen)
            self.setAttribute(Q.Qt.WA_NoSystemBackground)
        self.setWindowTitle(f'Arborescence · Sortie {number}')
        self.setStyleSheet('background:black')
        self.image = G.QImage()
        self.resize(640,360)
        self.winId()
        self.windowHandle().setScreen(screen)
        self.move(screen.availableGeometry().center()-self.rect().center())
        self.showFullScreen() if full else self.show()

    def paintEngine(self):
        return None if self.gpu else super().paintEngine()

    def paintEvent(self, event):
        if self.gpu:
            return
        p = G.QPainter(self)
        p.fillRect(self.rect(), Q.Qt.black)
        if not self.image.isNull():
            size=self.image.size().scaled(self.size(),Q.Qt.KeepAspectRatio)
            box=Q.QRect(Q.QPoint(0,0),size)
            box.moveCenter(self.rect().center())
            p.drawImage(box,self.image)

    def keyPressEvent(self,event):
        if event.key()==Q.Qt.Key_Escape:
            self.close()
        elif event.key()==Q.Qt.Key_F:
            self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def closeEvent(self,event):
        self.stopped.emit()
        super().closeEvent(event)


class Job(Q.QObject):
    # The worker may finish while another request is arriving. Keep a single owner.
    done = Q.pyqtSignal(str)
    note = Q.pyqtSignal(str)
    def __init__(self, worker, parent):
        super().__init__(parent)
        self.worker = worker
        self.thread = threading.Thread(target=self.run,daemon=True)

    def run(self):
        message = 'Arrêté'
        try:
            self.worker.run()
        except Exception as exc:
            if not self.worker.stopped.is_set():
                message = 'Erreur · '+(str(exc) or 'Connexion fermée')
        self.done.emit(message)


class Lane(W.QGroupBox):
    def __init__(self, number):
        super().__init__('RECEIVE   /   '+str(number) if number else 'SEND   /   Caméra')
        self.n = number
        self.job = self.output = self.direct = None
        self.restart_window=False
        self.vk_failed=self.retry_auto=False
        self.closing=False
        self.pending = deque(maxlen=6)
        self.timer = Q.QTimer(self)
        self.timer.timeout.connect(self.present)
        self.timer.setTimerType(Q.Qt.PreciseTimer)
        self.source = combo([])
        self.source.setAccessibleName('Source vidéo')
        self.protocol = combo(['OMT','NDI'])
        self.protocol.setAccessibleName('Protocole vidéo')
        self.omt,self.ndi={},[]
        self.screen = combo([])
        self.toggle = W.QPushButton('Recevoir' if number else 'Émettre')
        self.toggle.setCheckable(True)
        self.toggle.clicked.connect(self.action)
        self.state = W.QLabel('Arrêté')
        self.state.setWordWrap(True)
        self.state.setStyleSheet('color:#adbcc9')
        grid = W.QGridLayout(self)
        grid.setHorizontalSpacing(10)
        grid.setColumnStretch(0,4)
        grid.setColumnStretch(1,2)
        grid.setColumnStretch(2,2)
        if number:
            self.source.setEditable(True)
            self.source.lineEdit().setPlaceholderText('Adresse:port')
            self.mode = combo(['Fenêtre','Plein écran'])
            grid.addWidget(self.mode,1,2)
            self.latency = combo(list(LATENCY_LABELS))
            self.latency.setAccessibleName('Latence de réception')
            self.latency.setToolTip('Réserve locale à la cadence de la source. Pour un calage commun, activer aussi l’horloge OMT.')
            self.sync = W.QCheckBox('Horloge Arborescence')
            self.sync.setToolTip('OMT horodaté uniquement · horloges synchronisées requises')
            self.latency.currentIndexChanged.connect(self.latency_changed)
            self.sync.toggled.connect(self.sync_changed)
            grid.addWidget(self.latency,2,0)
            grid.addWidget(self.sync,2,1,1,2)
            self.preview=combo(['NDI · Principal','NDI · Aperçu'])
            self.preview.setAccessibleName('Bande passante NDI')
            grid.addWidget(self.preview,2,1,1,2)
            self.preview.hide()
            self.engine=combo(['Auto','Vulkan'])
            self.engine.setAccessibleName('Moteur de rendu')
            self.engine.setToolTip('Vulkan expérimental · plein écran 1080p, flux principal')
            self.engine.setVisible(has_vulkan())
            self.engine.currentIndexChanged.connect(self.engine_changed)
            self.mode.currentIndexChanged.connect(self.check_engine)
            self.preview.currentIndexChanged.connect(self.check_engine)
            grid.addWidget(self.engine,2,3)
        else:
            self.mode,self.rate=combo([]),combo([])
            self.sampling=combo([])
            self.quality=combo(['LQ · Économique','SQ · Standard','HQ · Haute qualité'])
            self.quality.setCurrentIndex(1)
            self.threads=combo(['Threads · Auto','1 thread','2 threads','3 threads','4 threads'])
            self.target=W.QLabel()
            self.transform=combo(['Direct','Vulkan · miroir','Vulkan · UHD → HD'])
            self.transform.setAccessibleName('Traitement caméra')
            self.transform.setVisible(camera_vulkan())
            grid.addWidget(self.transform,2,3)
            self.transform.currentIndexChanged.connect(self.update_target)
            self.sampling.currentIndexChanged.connect(self.update_target)
            self.sampling.setAccessibleName('Échantillonnage avant encodage')
            self.quality.setAccessibleName('Profil OMT')
            self.threads.setAccessibleName('Threads d’encodage OMT')
            for n,widget in enumerate([self.quality,self.threads,self.sampling,self.target]):
                grid.addWidget(widget,3,n)
            self.rate.currentIndexChanged.connect(self.update_target)
            self.quality.currentIndexChanged.connect(self.update_target)
            self.capabilities={}
            self.settings={}
            self.source.currentIndexChanged.connect(self.camera_changed)
            self.mode.currentIndexChanged.connect(self.limit_rate)
            self.name = W.QLineEdit('Caméra PC' if sys.platform=='win32' else 'Caméra Pi')
            self.name.setMaxLength(26)
            grid.addWidget(self.mode,1,2)
            grid.addWidget(self.rate,2,2)
            grid.addWidget(self.name,2,0)
            self.port=W.QLabel('TCP 6510 · i/s →')
            grid.addWidget(self.port,2,1)
        for i,title in enumerate(['Source','Écran du bureau','Affichage'] if number else
                                 ['Caméra','Interface réseau','Définition']):
            grid.addWidget(W.QLabel(title),0,i)
        selection=W.QHBoxLayout()
        selection.setSpacing(6)
        selection.addWidget(self.protocol)
        selection.addWidget(self.source,1)
        grid.addLayout(selection,1,0)
        self.protocol.currentIndexChanged.connect(self.protocol_changed)
        grid.addWidget(self.screen,1,1)
        grid.addWidget(self.toggle,1,3)
        grid.addWidget(self.state,3 if number else 4,0,1,4)
        self.frames = self.dropped = 0

    def engine_changed(self):
        if self.engine.currentIndex():
            self.mode.setCurrentIndex(1)
            self.preview.setCurrentIndex(0)

    def check_engine(self):
        if not self.mode.currentIndex() or self.preview.currentIndex():
            self.engine.setCurrentIndex(0)

    def latency_changed(self):
        if LATENCIES[self.latency.currentIndex()] in (0,AUTO_CAP):
            self.sync.setChecked(False)

        self.sync.setEnabled(not self.protocol.currentIndex() and LATENCIES[self.latency.currentIndex()]!=AUTO_CAP)

    def sync_changed(self,on):
        if on and LATENCIES[self.latency.currentIndex()] in (0,AUTO_CAP):
            self.latency.setCurrentIndex(LATENCIES.index(4))

    def protocol_changed(self):
        ndi=self.protocol.currentIndex()==1
        if self.n:
            self.preview.setVisible(ndi)
            self.sync.setVisible(not ndi)
            self.sync.setEnabled(not ndi and LATENCIES[self.latency.currentIndex()]!=AUTO_CAP)
            if ndi:
                self.sync.setChecked(False)
            self.source.lineEdit().setPlaceholderText('Nom NDI complet' if ndi else 'adresse:port')
            self.fill_sources()
        else:
            self.quality.setVisible(not ndi)
            self.threads.setVisible(not ndi)
            self.update_target()
            self.screen.setEnabled(not ndi)
            self.port.setText('NDI · i/s →' if ndi else 'TCP 6510 · i/s →')
            self.screen.setToolTip('Choix automatique par NDI' if ndi else '')

    def fill_sources(self,keep=False):
        if self.job:
            return
        old=self.source.currentText() if keep else ''
        self.source.clear()
        if self.protocol.currentIndex():
            for name in self.ndi:
                self.source.addItem(name,name)
        else:
            for addr,label in self.omt.items():
                self.source.addItem(label+' · '+addr,addr)
        if old:
            idx=self.source.findText(old)
            if idx>=0:
                self.source.setCurrentIndex(idx)
            elif ' · ' not in old:
                self.source.setEditText(old)
        elif self.source.count():
            self.source.setCurrentIndex(min(self.n-1,self.source.count()-1))

    def camera_changed(self,*_):
        self.settings={}
        cap=self.capabilities.get(self.source.currentData(),{})
        modes=cap.get('modes') or [dict(width=FORMATS[h],height=h,format='',
                rates=[r for r in RATES if h!=2160 or r<=30]) for h in (1080,720,480,2160)]
        self.mode.clear()
        for m in modes:
            self.mode.addItem(f"{m['width']} × {m['height']}  {m['format']}".strip(),m)
        best=min(range(len(modes)),key=lambda i:(modes[i]['height']!=1080,30 not in modes[i]['rates']))
        self.mode.setCurrentIndex(best)

    def update_target(self,*_):
        m=self.mode.currentData()
        fps=self.rate.currentData()
        ready=bool(m and self.sampling.currentData()=='420' and
                   (m['width'],m['height']) in ((1920,1080),(3840,2160)))
        self.transform.model().item(1).setEnabled(ready)
        self.transform.model().item(2).setEnabled(ready and m['height']==2160)
        if not self.transform.model().item(self.transform.currentIndex()).isEnabled():
            self.transform.setCurrentIndex(0)
        if self.protocol.currentIndex():
            self.target.setText('NDI · Auto')
        elif m and fps:
            target=omt_target(1080 if self.transform.currentIndex()==2 else m['height'],fps,OMT_PROFILES[self.quality.currentIndex()])
            self.target.setText(f'≈ {target:.1f} Mbit/s')
        else:
            self.target.clear()

    def limit_rate(self,idx):
        old=self.rate.currentData()
        self.rate.clear()
        if idx<0:
            return
        m=self.mode.itemData(idx)
        self.sampling.clear()
        for code in sampling_options(m['format']):
            self.sampling.addItem(':'.join(code),code)
        rates=m['rates']
        for r in rates:
            self.rate.addItem(f'{r:g}',r)
        self.rate.setCurrentIndex(rates.index(old) if old in rates else min(range(len(rates)),key=lambda i:abs(rates[i]-30)))

    def select_capture(self,d):
        h,fps=d['height'],d['fps']
        w=d.get('width',FORMATS.get(h))
        fmt=d.get('format','')
        for i in range(self.mode.count()):
            m=self.mode.itemData(i)
            if ((w,h)==(m['width'],m['height']) and fps in m['rates']
                    and (not fmt or fmt==m['format'])):
                cap=self.capabilities.get(self.source.currentData(),{})
                choices=sampling_options(m['format'])
                sample=choices.index(d.get('sampling',choices[0]))
                threads=d.get('threads',0)
                if type(threads)!=int or not 0<=threads<=4:
                    raise ValueError('Nombre de threads invalide')
                self.quality.setCurrentIndex(OMT_PROFILES.index(d.get('quality','SQ')))
                self.threads.setCurrentIndex(threads)
                self.settings=validate_controls(cap,d.get('settings',{}),fps)
                self.mode.setCurrentIndex(i)
                self.rate.setCurrentIndex(m['rates'].index(fps))
                self.sampling.setCurrentIndex(sample)
                effect=['direct','mirror','hd'].index(d.get('transform','direct'))
                if effect and (not camera_vulkan() or not self.transform.model().item(effect).isEnabled()):
                    raise ValueError('Traitement Vulkan caméra incompatible avec ce profil')
                self.transform.setCurrentIndex(effect)
                return
        raise ValueError('Profil absent de cette source. Actualiser les sources.')

    def receive(self,buf,w,h,pts,num,den):
        # The decoder reuses its buffer immediately. One detached copy per frame.
        img = G.QImage(C.addressof(buf),w,h,4*w,G.QImage.Format_RGB32).copy()
        if len(self.pending)==self.pending.maxlen:
            self.dropped+=1
        self.pending.append((self.playout.due(pts,num,den),img,time.monotonic_ns()))

    def present(self):
        if self.direct:
            d=self.direct
            try:
                status=d.pump()
            except RuntimeError:
                status=-1
            if status:
                self.restart_window=status==2
                if d.fallback and not getattr(d,'renderer',None):
                    self.retry_qt=True
                if d.fallback and getattr(d,'renderer',None):
                    self.retry_auto=True
                self.stop()
                return
            elapsed=time.monotonic()-self.since
            if elapsed>=2:
                fps=(d.presented-self.frames)/elapsed
                missed=d.discarded+d.dropped
                label=('soumises · '+d.renderer if getattr(d,'renderer',None) else
                       'soumises · D3D11' if self.output else 'présentées · DMA-BUF')
                if self.vk_failed:
                    label+=' · repli Auto'
                self.state.setText(f'{fps:.1f} i/s {label} · {missed-self.dropped} écartées')
                self.frames,self.dropped=d.presented,missed
                self.since=time.monotonic()
            return
        if not self.output:
            return
        target = self.playout.now()
        item = None
        while self.pending and self.pending[0][0]<=target:
            if item is not None:
                self.dropped+=1
            item=self.pending.popleft()
        if item:
            self.playout.submitted(item[2])
            self.output.image=item[1]
            self.output.update()
            self.frames+=1
        elapsed=time.monotonic()-self.since
        if elapsed>=2:
            self.state.setText(f'{self.frames/elapsed:.1f} i/s soumises · {self.dropped} remplacées'+(' · repli Auto' if self.vk_failed else ''))
            self.frames=self.dropped=0
            self.since=time.monotonic()

    def action(self, enable, allow_direct=True, tcp_mode=None, skip_vk=False):
        if not enable:
            self.stop()
            return
        if self.job or self.closing:
            return
        try:
            if self.n:
                value=self.source.currentText()
                if value==self.source.itemText(self.source.currentIndex()):
                    value=self.source.currentData() or value
                worker=(ndi_media.Stream if self.protocol.currentIndex() else Stream)(value,self.receive)
                if self.protocol.currentIndex():
                    worker.preview=bool(self.preview.currentIndex())
                    if worker.preview:
                        allow_direct=False
                sid=self.screen.currentIndex()
                screens=displays()
                if not 0<=sid<len(screens):
                    raise ValueError('Aucun écran actif')
                self.delay_frames=LATENCIES[self.latency.currentIndex()]
                self.pending=deque(maxlen=10 if self.delay_frames==AUTO_CAP else 6)
                self.clocked=not self.protocol.currentIndex() and self.sync.isChecked() and self.delay_frames>0
                self.playout=Playout(self.delay_frames,self.clocked)
                screen=screens[sid]
                self.started_address=value
                self.started_display=screen.name()
                full=self.mode.currentIndex()==1
                self.retry_qt=False
                self.vk_failed=skip_vk or bool(self.engine.currentIndex() and not allow_direct)
                if self.engine.currentIndex() and not skip_vk and allow_direct:
                    self.vk_failed=True
                    if (full and has_vulkan() and not os.getenv('ARBO_QT_ONLY') and
                        screen.size()*screen.devicePixelRatio()==Q.QSize(1920,1080)):
                        try:
                            hwnd=None
                            if sys.platform=='win32':
                                self.output=Output(self.n,screen,True,gpu=True)
                                hwnd=int(self.output.winId())
                            self.direct=vulkan_display.Vulkan(screen.name(),self.clocked,self.delay_frames,hwnd)
                            if self.output:
                                self.output.stopped.connect(self.stop)
                            self.vk_failed=False
                        except (AttributeError,RuntimeError,ValueError,OSError,MemoryError):
                            if self.output:
                                self.output.close()
                                self.output.deleteLater()
                                self.output=None
                if not self.direct and sys.platform=='win32' and allow_direct and not os.getenv('ARBO_QT_ONLY'):
                    try:
                        from win_display import Direct3D
                        self.output=Output(self.n,screen,full,gpu=True)
                        self.direct=Direct3D(int(self.output.winId()),self.clocked,frames=self.delay_frames)
                        self.output.stopped.connect(self.stop)
                    except (ImportError,RuntimeError,OSError,AttributeError,MemoryError):
                        if self.output:
                            self.output.close()
                            self.output.deleteLater()
                            self.output=None
                if (not self.direct and allow_direct and full and os.environ.get('WAYLAND_DISPLAY') and
                        W.QApplication.platformName().startswith('wayland') and
                        screen.size()==Q.QSize(1920,1080) and screen.devicePixelRatio()==1 and
                        screen.name().startswith('HDMI-') and not os.getenv('ARBO_QT_ONLY')):
                    try:
                        self.direct=Direct(screen.name(),self.clocked,frames=self.delay_frames,yuv=True,planar=not self.protocol.currentIndex(),
                                           hz=screen.refreshRate() if not os.getenv('ARBO_NO_PHASE') else 0)
                    except (RuntimeError,OSError,AttributeError):
                        self.direct=None
                if self.direct:
                    worker.direct=self.direct
                else:
                    self.output=Output(self.n,screen,full)
                    self.output.stopped.connect(self.stop)
                self.since=time.monotonic()
                self.frames=self.dropped=0
                self.timer.setTimerType(Q.Qt.PreciseTimer if self.direct else Q.Qt.CoarseTimer)
                self.timer.start((1 if self.direct.align else 2) if self.direct else 5)
            else:
                ndi=self.protocol.currentIndex()==1
                if not self.source.currentData() or (not ndi and not self.screen.currentData()):
                    raise ValueError('Choisir la caméra et, en OMT, son interface réseau')
                m=self.mode.currentData()
                cap=self.capabilities.get(self.source.currentData(),{})
                fps=self.rate.currentData()
                settings=validate_controls(cap,self.settings,fps)
                args=(self.source.currentData(),m['width'],m['height'],fps,
                      self.name.text().strip(),lambda text:self.job.note.emit(text),m['format'],settings,cap)
                sample=self.sampling.currentData()
                worker=(ndi_media.Camera(*args,sampling=sample) if ndi else
                        Camera(self.screen.currentData(),6510,*args,quality=OMT_PROFILES[self.quality.currentIndex()],
                               threads=self.threads.currentIndex(),sampling=sample,tcp_mode=tcp_mode))
                worker.transform=['direct','mirror','hd'][self.transform.currentIndex()]
                if worker.transform!='direct':
                    try:
                        from vulkan_camera import configure
                        configure(worker)
                    except Exception:
                        worker.stop()
                        raise
            self.job=Job(worker,self)
            self.job.done.connect(self.finish)
            self.job.note.connect(self.state.setText)
            self.toggle.setText('Arrêter')
            self.toggle.setChecked(True)
            self.state.setText('Connexion…')
            self.controls(False)
            self.job.thread.start()
        except Exception as e:
            self.finish('Erreur · '+str(e))

    def controls(self,on):
        for widget in [self.protocol,self.source,self.screen,self.mode]+([self.latency,self.sync,self.preview,self.engine] if self.n else [self.name,self.rate,self.quality,self.threads,self.sampling,self.transform]):
            widget.setEnabled(on)
        if on and self.n and LATENCIES[self.latency.currentIndex()]==AUTO_CAP:
            self.sync.setEnabled(False)
        if on and self.protocol.currentIndex():
            (self.sync if self.n else self.screen).setEnabled(False)

    def stop(self):
        self.timer.stop()
        if self.job:
            self.toggle.setEnabled(False)
            self.job.worker.stop()

    def finish(self,msg):
        self.timer.stop()
        retry=self.restart_window or getattr(self,'retry_qt',False)
        self.retry_qt=False
        if self.restart_window:
            self.mode.setCurrentIndex(0)
            self.restart_window=False
        retry_auto=self.retry_auto
        self.retry_auto=False
        if self.direct:
            if self.direct.fallback and self.job and not self.job.worker.stopped.is_set():
                if getattr(self.direct,'renderer',None):
                    retry_auto=True
                else:
                    retry=True
            self.direct.close()
            self.direct=None
        if self.output:
            self.output.stopped.disconnect()
            self.output.close()
            self.output.deleteLater()
            self.output=None
        if self.job:
            self.job.deleteLater()
        self.job=None
        self.pending.clear()
        self.toggle.setEnabled(True)
        self.toggle.setChecked(False)
        self.toggle.setText('Recevoir' if self.n else 'Émettre')
        self.controls(True)
        self.state.setText(msg)
        if not self.closing:
            if retry:
                self.action(True,allow_direct=False)
            elif retry_auto:
                self.action(True,skip_vk=True)


def setup():
    devices=cameras()
    return dict(cameras=devices,interfaces=interfaces(),capture={k:inspect_camera(k) for k in devices})


class Console(W.QWidget):
    request = Q.pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self.setWindowTitle('Arborescence · Vidéo sur IP')
        self.resize(880,700)
        self.setStyleSheet(STYLE.replace('DejaVu Sans','Segoe UI') if sys.platform=='win32' else STYLE)
        layout=W.QVBoxLayout(self)
        layout.setContentsMargins(22,16,22,14)
        top=W.QHBoxLayout()
        title=W.QLabel('Arborescence')
        title.setStyleSheet('font-size:25px; font-weight:bold')
        top.addWidget(title)
        if Q.QCoreApplication.applicationVersion():
            version=W.QLabel(Q.QCoreApplication.applicationVersion())
            version.setStyleSheet('font-size:14px;color:#aab8c5')
            top.addWidget(version)
        top.addStretch()
        self.health=W.QLabel()
        top.addWidget(self.health)
        layout.addLayout(top)
        bar=W.QHBoxLayout()
        self.summary=W.QLabel('Recherche des sources…')
        bar.addWidget(self.summary)
        bar.addStretch()
        self.scan=W.QPushButton('Actualiser les sources')
        self.scan.clicked.connect(self.refresh)
        bar.addWidget(self.scan)
        layout.addLayout(bar)
        self.lanes=[Lane(i) for i in [1,2,0]]
        for lane in self.lanes:
            layout.addWidget(lane)
        footer=W.QLabel('F   Fenêtre / plein écran      Échap   Fermer la sortie      ·      Caméra inactive avant abonnement')
        footer.setStyleSheet('font-size:12px;color:#aab8c5')
        layout.addWidget(footer)
        self.info={}
        self.sources={}
        self.ndi=[]
        self.ndi_ready=False
        self.request.connect(self.command)
        self.ticker=Q.QTimer(self)
        self.ticker.timeout.connect(self.update_health)
        self.ticker.start(3000)
        self.update_health()
        self.resources=Q.QProcess(self)
        self.discovery=Q.QProcess(self)
        self.ndi_scan=Q.QProcess(self)
        self.ndi_scan.finished.connect(self.ndi_done)
        self.resources.finished.connect(self.resources_ready)
        self.discovery.finished.connect(self.discovery_ready)
        self.refresh()

    def update_health(self):
        if sys.platform=='win32':
            import psutil
            self.health.setText(f'Windows x64   ·   CPU {psutil.cpu_percent():.0f} %')
            return
        self.info=telemetry()
        text=f"{round(self.info['temp'],1) if 'temp' in self.info else '—'} °C    {self.info.get('mhz','—')} MHz"
        flags=self.info.get('flags')
        if flags is None:
            text+='   Alimentation inconnue'
        elif flags&15:
            text+='   '+('Sous-tension' if flags&1 else 'Limitation active')
        elif flags>>16:
            text+='   Incident passé'
        self.health.setText(text)
        self.health.setStyleSheet('color:#ffaa78' if flags and flags&15 else 'color:#a8e8d9')

    def refresh(self):
        self.scan.setEnabled(False)
        self.summary.setText('Recherche des sources OMT et NDI…')
        self.scanning={'OMT','NDI'}
        self.ndi_scan.start(sys.executable,[str(ROOT/'ndi_media.py')])
        for i,lane in enumerate(self.lanes[:2]):
            if not lane.job:
                lane.screen.clear()
                lane.screen.addItems([f'{n+1} · {s.name()}' for n,s in enumerate(displays())])
                lane.screen.setCurrentIndex(min(i,lane.screen.count()-1))
        if not self.lanes[2].job and self.resources.state()==Q.QProcess.NotRunning:
            self.resources.start(sys.executable,[str(ROOT/'pi_app.py'),'--devices'])
        self.discovery.start(sys.executable,[str(ROOT/'pi_media.py')])

    def resources_ready(self,code,*_):
        lane=self.lanes[2]
        if lane.job:
            return
        if code:
            lane.state.setText('Détection indisponible · vérifier DirectShow' if sys.platform=='win32' else 'Détection indisponible · vérifier v4l2-ctl')
            return
        try:
            d=json.loads(bytes(self.resources.readAllStandardOutput()))
        except ValueError:
            lane.state.setText('Réponse de détection invalide')
            return
        previous=lane.source.currentData(),lane.screen.currentData()
        lane.capabilities=d['capture']
        lane.source.clear()
        lane.screen.clear()
        for key,label in d['cameras'].items():
            lane.source.addItem(label,key)
        for ip,nic in d['interfaces']:
            lane.screen.addItem(nic+' · '+ip,ip)
        for box,key in zip((lane.source,lane.screen),previous):
            if key and box.findData(key)>=0:
                box.setCurrentIndex(box.findData(key))
        lane.state.setText('Prêt · émission sur demande' if lane.source.count() else 'Aucune caméra détectée')

    def discovery_ready(self,code,*_):
        self.sources={} if code else json.loads(bytes(self.discovery.readAllStandardOutput()) or b'{}')
        self.omt_ready=not code
        self.scanning.discard('OMT')
        self.finish_scan()

    def ndi_done(self,code,*_):
        self.ndi=[] if code else json.loads(bytes(self.ndi_scan.readAllStandardOutput()) or b'[]')
        self.ndi_ready=not code
        self.scanning.discard('NDI')
        self.finish_scan()

    def finish_scan(self):
        if self.scanning:
            return
        self.scan.setEnabled(True)
        for lane in self.lanes[:2]:
            lane.omt,lane.ndi=self.sources,self.ndi
            lane.fill_sources(keep=True)
        omt=f'{len(self.sources)} source(s) OMT' if self.omt_ready else 'OMT · adresse manuelle'
        ndi=f'{len(self.ndi)} source(s) NDI' if self.ndi_ready else 'NDI · bibliothèque indisponible'
        self.summary.setText(omt+'   /   '+ndi)

    def command(self,d):
        # The SSH side accepts only structured commands. No shell is involved.
        try:
            op=d['op']
            if op=='quit':
                self.close()
                return
            if op=='refresh' and self.scan.isEnabled():
                self.refresh()
            if op=='adjust':
                lane=self.lanes[2]
                if not lane.job or lane.job.worker.device!=d.get('camera'):
                    raise ValueError('Cette source n’est plus en émission')
                worker=lane.job.worker
                if worker.pending_settings is not None:
                    raise ValueError('Réglage déjà en attente')
                values=validate_controls(worker.cap,d['settings'],worker.fps)
                worker.result=''
                worker.pending_settings=values
            if op in ('receive','stop','send'):
                idx=int(d.get('lane',3))-1
                if idx not in (0,1,2):
                    raise ValueError('Sortie inconnue')
                lane=self.lanes[idx]
                if op=='stop':
                    lane.stop()
                elif lane.job:
                    raise ValueError('Arrêter la voie avant de la modifier')
                elif op=='receive' and idx<2:
                    proto=['OMT','NDI'].index(d.get('protocol','OMT'))
                    if not proto:
                        endpoint(d['address'])
                    elif not self.ndi_ready:
                        raise ValueError('NDI indisponible')
                    if type(d.get('vulkan',False)) is not bool:
                        raise ValueError('Moteur de rendu invalide')
                    if d.get('vulkan') and (not d.get('full') or (proto and d.get('preview'))):
                        raise ValueError('Vulkan requiert le plein écran et le flux principal')
                    frames=latency_frames(d)
                    if frames==AUTO_CAP and d.get('sync'):
                        raise ValueError('Désactiver l’horloge OMT en mode adaptatif')
                    lane.protocol.setCurrentIndex(proto)
                    screen=int(d['screen'])
                    if not 0<=screen<lane.screen.count():
                        raise ValueError('Écran absent')
                    lane.source.setEditText(d['address'])
                    lane.mode.setCurrentIndex(int(bool(d['full'])))
                    lane.screen.setCurrentIndex(screen)
                    lane.latency.setCurrentIndex(LATENCIES.index(frames))
                    lane.sync.setChecked(not proto and frames>0 and bool(d.get('sync')))
                    lane.preview.setCurrentIndex(int(bool(proto and d.get('preview'))))
                    lane.engine.setCurrentIndex(int(d.get('vulkan',False)))
                    lane.action(True)
                elif op=='send' and idx==2:
                    proto=['OMT','NDI'].index(d.get('protocol','OMT'))
                    if proto and not self.ndi_ready:
                        raise ValueError('NDI indisponible')
                    lane.protocol.setCurrentIndex(proto)
                    for widget,key in [(lane.source,'camera'),(lane.screen,'ip')][:1 if proto else 2]:
                        j=widget.findData(d[key])
                        if j<0:
                            raise ValueError('Caméra ou interface absente')
                        widget.setCurrentIndex(j)
                    lane.select_capture(d)
                    lane.action(True,tcp_mode=d.get('tcpMode'))
                else:
                    raise ValueError('Commande invalide')
            self.report()
        except (ValueError,TypeError,KeyError) as exc:
            self.report(str(exc))

    def status_data(self,error=''):
        tx=self.lanes[2]
        d=dict(health=self.health.text(),error=error,sources=self.sources,ndi=self.ndi,ndiReady=self.ndi_ready,
               screens=[s.name() for s in displays()],
               cameras={tx.source.itemData(i):tx.source.itemText(i) for i in range(tx.source.count())},
               interfaces=[tx.screen.itemData(i) for i in range(tx.screen.count())],
               lanes=[dict(active=bool(lane.job),state=lane.state.text()) for lane in self.lanes])
        d['capture']=tx.capabilities
        d['vulkanAvailable']=has_vulkan()
        d['cameraVulkan']=camera_vulkan()
        d['videoOptions']=True
        d['adaptivePlayout']=True
        if sys.platform=='win32':
            d['tcpPacing']=True
            d['tcpAdaptive']=True
        if tx.job:
            w=tx.job.worker
            d["videoStats"]=w.stats
            d["transport"]=w.transport()
            d['captureResult']='En attente de la prochaine image' if w.pending_settings is not None else w.result
        return d

    def report(self,error=''):
        print(json.dumps(self.status_data(error)),flush=True)

    def listen(self):
        try:
            for line in sys.stdin:
                try:
                    d=json.loads(line)
                    if isinstance(d,dict):
                        if d.get("op") == "quit":
                            break
                        self.request.emit(d)
                except ValueError:
                    pass
        finally:
            self.request.emit({'op':'quit'})

    def closeEvent(self,event):
        for lane in self.lanes:
            lane.closing=True
            lane.stop()
        for lane in self.lanes:
            if lane.job:
                lane.job.thread.join(timeout=5)
                if lane.direct and not lane.job.thread.is_alive():
                    lane.direct.close()
                    lane.direct=None
        for proc in (self.discovery,self.ndi_scan,self.resources):
            if proc.state()!=Q.QProcess.NotRunning:
                proc.kill()
                proc.waitForFinished(1000)
        event.accept()
        W.QApplication.quit()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--devices',action='store_true')
    p.add_argument('--stdio',action='store_true')
    p.add_argument('--snapshot')
    args=p.parse_args()
    if len(sys.argv)==1 and (Path.home()/'.config/systemd/user/arborescence.service').exists():
        os.execv('/bin/bash',['bash',str(ROOT/'pi/station.sh'),'show'])
    if args.devices:
        print(json.dumps(setup()))
        sys.exit()
    # XWayland can map both fullscreen windows to the first HDMI output.
    if sys.platform=='linux' and os.environ.get('WAYLAND_DISPLAY'):
        os.environ.setdefault('QT_QPA_PLATFORM','wayland;xcb')
    app=W.QApplication([sys.argv[0]])
    ui=Console()
    signal.signal(signal.SIGTERM,lambda *_:ui.close())
    signal.signal(signal.SIGINT,lambda *_:ui.close())
    if args.stdio:
        app.setQuitOnLastWindowClosed(False)
        threading.Thread(target=ui.listen,daemon=True).start()
    else:
        ui.show()
    if args.snapshot:
        def save():
            ui.grab().save(args.snapshot)
            ui.close()
        Q.QTimer.singleShot(4500,save)
    sys.exit(app.exec_())
