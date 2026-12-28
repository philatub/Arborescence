"""One independent sender per process. All network publication is opt-in."""
import argparse
from collections import deque
import ctypes as C
import ipaddress
from pathlib import Path
import signal
import re
import socket
import struct
import subprocess
import threading
import time
from common import (ROOT, Codec, native, FORMATS, RATES, MAX_PACKET, profile, HEADER, P, I,
                    exact, stamp, deadline, wait_until, parse_header)


def osc(channel, mode):
    path = f'/arborescence/{channel}/mode'.encode() + b'\0'
    return path.ljust((len(path)+3)//4*4, b'\0') + b',i\0\0' + struct.pack('>i', mode)


class Movie:
    """Loop a local SDR clip, never opening audio or a network protocol."""
    def __init__(self, path, w, h, fps):
        tools = ROOT/'build/tools/imageio_ffmpeg/binaries'
        ffmpeg = next(tools.glob('ffmpeg-macos-aarch64-*'), 'ffmpeg')
        self.process = subprocess.Popen([
            str(ffmpeg),'-nostdin','-loglevel','error','-protocol_whitelist','file',
            '-stream_loop','-1','-i',str(path.resolve(strict=True)), '-map','0:v:0',
            '-an','-sn','-dn','-vf',f'fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease:in_color_matrix=bt709,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2',
            '-pix_fmt','bgra','-f','rawvideo','pipe:1'], stdout=subprocess.PIPE)

    def read(self, buf):
        if self.process.stdout.readinto(memoryview(buf).cast('B')) != len(buf):
            raise RuntimeError('Lecture vidéo interrompue')

    def close(self):
        # This private decoder only writes pixels to the pipe. Do not drain
        # an unlimited loop into RAM or wait on a blocked writer at shutdown.
        self.process.kill()
        self.process.stdout.close()
        self.process.wait()


class Subscriber:
    """One writer per TCP stream. Never replace a partially written frame."""
    def __init__(self, sock):
        self.sock = sock
        self.active = False
        self.pending = deque()
        self.writing = None
        self.skipped = self.sent = 0
        self.since = time.monotonic()
        self.mbps = 0.0

    def complete(self, length):
        now = time.monotonic()
        self.sent += length
        if now - self.since >= 1:
            self.mbps = self.sent * 8e-6 / (now - self.since)
            self.sent = 0
            self.since = now


class Publisher:
    """Encode once, share immutable packets, bound memory and latency per viewer."""
    def __init__(self, host, port):
        self.condition = threading.Condition()
        self.peers = {}
        self.closed = False
        self.queue_limit = 1
        self.slots = threading.BoundedSemaphore(24)
        self.server = socket.create_server((host, port), backlog=24)
        self.server.settimeout(.3)

    def serve(self):
        while True:
            try:
                s, _ = self.server.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            if self.slots.acquire(False):
                threading.Thread(target=self.control, args=(s,), daemon=True).start()
            else:
                s.close()

    def control(self, s):
        peer = Subscriber(s)
        try:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            s.settimeout(4)
            with self.condition:
                if self.closed:
                    return
                self.peers[s] = peer
            head = bytearray(16)
            writer = None
            while True:
                exact(s, head)
                kind, _, _, length = parse_header(head)
                if kind != 1:
                    break
                msg = bytearray(length)
                exact(s, msg)
                match = re.search(rb"""\bVideo\s*=\s*["'](true|false)["']""", msg, re.I)
                if msg.lstrip().startswith(b'<OMTSubscribe ') and match:
                    s.settimeout(None)
                    with self.condition:
                        if self.closed:
                            break
                        peer.active = match[1].lower() == b'true'
                        if not peer.active:
                            peer.pending.clear()
                        elif writer is None:
                            writer = threading.Thread(target=self._write, args=(peer,),
                                                      daemon=True, name='OMT-TCP')
                            writer.start()
                        self.condition.notify_all()
        except (ValueError, EOFError, OSError):
            pass
        finally:
            with self.condition:
                self.peers.pop(s, None)
                self.condition.notify_all()
            self.shutdown(s)
            s.close()
            self.slots.release()

    @staticmethod
    def shutdown(sock):
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def write_packet(self, sock, packet):
        sock.sendall(packet)

    def _write(self, peer):
        s = peer.sock
        try:
            while True:
                with self.condition:
                    self.condition.wait_for(lambda: self.closed or s not in self.peers
                                            or peer.pending)
                    if self.closed or s not in self.peers:
                        return
                    peer.writing = time.monotonic()
                    while len(peer.pending) > 1 and peer.writing - peer.pending[0][0] > .065:
                        peer.pending.popleft()
                        peer.skipped += 1
                    _, packet = peer.pending.popleft()
                self.write_packet(s, packet)
                with self.condition:
                    peer.complete(len(packet))
                    peer.writing = None
                del packet
        except OSError:
            self.shutdown(s)

    @property
    def receivers(self):
        with self.condition:
            return sum(p.active for p in self.peers.values())

    def transport(self):
        with self.condition:
            active = [p for p in self.peers.values() if p.active]
            now = time.monotonic()
            return dict(receivers=len(active), skipped=sum(p.skipped for p in active),
                        mbps=round(sum(p.mbps for p in active if now-p.since < 2), 2))

    def publish_frame(self, packet):
        stalled = []
        with self.condition:
            now = time.monotonic()
            for peer in self.peers.values():
                if peer.writing is not None and now-peer.writing > 5:
                    stalled.append(peer.sock)
                elif peer.active:
                    if len(peer.pending) >= self.queue_limit:
                        peer.skipped += len(peer.pending)
                        peer.pending.clear()
                    peer.pending.append((now,packet))
            self.condition.notify_all()
        for sock in stalled:
            self.shutdown(sock)

    def close(self):
        with self.condition:
            self.closed = True
            sockets = list(self.peers)
            self.condition.notify_all()
        self.server.close()
        for sock in sockets:
            self.shutdown(sock)


class Sender(Publisher):
    def __init__(self, channel, host, port, source, height=1080, fps=30):
        self.w,self.info=profile(height,fps)
        self.h,self.fps=height,fps
        size=self.w*self.h*4
        super().__init__(host, port)
        self.channel = channel
        self.mode = 1 if source else 2
        self.osc = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.osc.bind(('127.0.0.1', port+100))
        self.osc.setblocking(False)
        self.codec = Codec(3,self.w,self.h,601 if height==480 else 709)
        self.raw = C.create_string_buffer(size)
        self.packet = C.create_string_buffer(MAX_PACKET)
        self.black = C.create_string_buffer(size)
        self.sy = None
        if source:
            self.sy = C.CDLL(str(ROOT/'build/syphon.dylib'))
            name = None if source == '@test' else source.encode()
            if not native(self.sy, 'ar_open', I, C.c_char_p, I, I)(name, self.w, self.h):
                raise RuntimeError('Source Syphon absente ou ambiguë')
            self.read = native(self.sy, 'ar_read', I, P, I, I)
            self.stop = native(self.sy, 'ar_stop', None)
            native(self.sy, 'ar_pump', None)

    def run(self, detail, source, movie=None):
        threading.Thread(target=self.serve, daemon=True).start()
        if movie:
            self.mode = 1
        modes = {osc(self.channel, n): n for n in (0, 1, 2) if n != 1 or self.sy or movie}
        last = None
        fresh = 0
        start = time.monotonic()
        sent = skipped = repeats = total = 0
        while True:
            now = time.time_ns() * self.fps // 1_000_000_000
            frame = max(now, last+1) if last is not None else now
            wait_until(deadline(frame,self.fps))
            for _ in range(32):
                try:
                    msg = self.osc.recv(512)
                except BlockingIOError:
                    break
                if msg in modes:
                    self.mode = modes[msg]
                    print(f'Canal {self.channel} · mode {self.mode}', flush=True)
            if not self.receivers:
                if self.sy:
                    self.sy.ar_pump()
                last = None
                start = time.monotonic()
                sent = skipped = repeats = total = 0
                time.sleep(.025)
                continue
            if last is not None:
                skipped += frame-last-1
            last = frame
            pixels = self.raw
            if self.mode == 2 or (source == '@test' and self.mode == 1):
                self.codec.pattern(pixels, self.w, self.h, self.channel, frame & 65535, detail)
                fresh = 0
            if movie and self.mode == 1:
                movie.read(pixels)
            elif self.mode == 1:
                result = self.read(pixels, self.w, self.h)
                if result < 0:
                    raise RuntimeError('Syphon perdu ou format différent du profil BGRA8 choisi')
                if result:
                    fresh = time.monotonic()
                else:
                    repeats += 1
                    if time.monotonic()-fresh > .5:
                        pixels = self.black
            elif self.mode == 0:
                pixels = self.black
            if self.sy and self.mode != 1:
                self.sy.ar_pump()
            n = self.codec.encode(self.codec.ctx, pixels, self.w*4, self.packet, MAX_PACKET)
            if not 0 < n <= MAX_PACKET:
                raise RuntimeError('Échec VMX')
            self.publish_frame(b''.join((HEADER.pack(1, 2, stamp(frame,self.fps), 0, n+32),
                                         self.info, memoryview(self.packet).cast('B')[:n])))
            sent += 1
            total += n+48
            elapsed = time.monotonic()-start
            if elapsed >= 5:
                print(f'Canal {self.channel} · {sent/elapsed:.2f} i/s · {8*total/elapsed/1e6:.1f} Mbit/s'
                      f' · sauts {skipped} · sans nouvelle texture {repeats}', flush=True)
                start = time.monotonic()
                sent = skipped = repeats = total = 0

    def close(self):
        super().close()
        self.osc.close()
        self.codec.close()
        if self.sy:
            self.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--channel', type=int, choices=range(1, 9), default=1)
    parser.add_argument('--lan', type=ipaddress.IPv4Address, help="IPv4 filaire du Mac")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument('--movie', type=Path, help='Fichier vidéo local SDR en boucle')
    inputs.add_argument('--source', help='Application/Nom Syphon ou @test pour une boucle privée')
    parser.add_argument('--height', type=int, choices=FORMATS, default=1080)
    parser.add_argument('--fps', type=int, choices=RATES, default=30)
    parser.add_argument('--detail', action='store_true')
    args = parser.parse_args()
    if args.list:
        native(C.CDLL(str(ROOT/'build/syphon.dylib')), 'ar_list', None)()
        return
    if args.lan and (args.lan.is_unspecified or args.lan.is_multicast or args.lan.is_loopback):
        parser.error('Adresse unicast locale requise')
    host = str(args.lan or '127.0.0.1')
    port = 6500+args.channel
    try:
        profile(args.height,args.fps)
    except ValueError as exc:
        parser.error(str(exc))
    sender = Sender(args.channel, host, port, args.source,args.height,args.fps)
    service = movie = None
    def terminate(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, terminate)
    try:
        if args.movie:
            movie = Movie(args.movie,sender.w,sender.h,sender.fps)
        if args.lan:
            node = re.sub('[^A-Z0-9-]', '', socket.gethostname().split('.')[0].upper())[:28] or 'MAC'
            name = f'{node} (Arborescence {args.channel:02d})'
            service = subprocess.Popen(['/usr/bin/dns-sd', '-R', name, '_omt._tcp', 'local.', str(port)])
        print(f'OMT {host}:{port} · OSC local {port+100}', flush=True)
        sender.run(args.detail, args.source, movie)
    except KeyboardInterrupt:
        pass
    finally:
        if movie:
            movie.close()
        if service:
            service.terminate()
            service.wait()
        sender.close()


if __name__ == '__main__':
    main()
