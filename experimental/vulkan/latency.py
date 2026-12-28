"""One publisher, one or two pre-staged receivers, monotonic clocks over SSH."""
import argparse
import concurrent.futures
import json
import math
from pathlib import Path
import re
import secrets
import subprocess as sp
import sys
import threading
import time
from source import private

clock = time.perf_counter


def probe(proc):
    points = []
    for _ in range(12):
        before = clock()
        proc.stdin.write('ping\n')
        proc.stdin.flush()
        remote = float(proc.stdout.readline())
        after = clock()
        points.append((after-before, remote, remote-(before+after)/2))
    return min(points)


def latency(rows, tx, first, last):
    dt0, t0, offset0 = first
    dt1, t1, offset1 = last
    if t1 <= t0:
        raise ValueError('Non-monotonic clock')
    delays = []
    for remote, index in rows:
        offset = offset0+(offset1-offset0)*(remote-t0)/(t1-t0)
        delays.append(1000*(remote-offset-tx[str(index)]))
    delays.sort()
    return dict(latency50_ms=round(delays[math.ceil(.5*len(delays))-1], 2),
                latency95_ms=round(delays[math.ceil(.95*len(delays))-1], 2),
                half_rtt_ms=round(500*max(dt0, dt1), 2),
                drift_ms=round(1000*(offset1-offset0), 2))


def receiver(a, station, source, options, timeout):
    label, alias, addr = station
    if label == 'pc':
        cmd = rf'Arborescence\runtime\python.exe {a.folder}\bench.py'
    else:
        cmd = f'cd /tmp/{a.folder} && PYTHONPATH=$HOME/Arborescence python3 bench.py'
    cmd += ' --trace --protocol '+a.protocol+' --source '+source+' '+' '.join(options)
    cmd += ' --seconds '+str(a.seconds)+' --modes '+' '.join(a.modes)
    ssh = ['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
           '-o', 'ConnectTimeout=6', '-o', 'ClearAllForwardings=yes']
    if a.config:
        ssh += ['-F', a.config]
    sync, metrics, trace = [], [], None
    with sp.Popen(ssh+['--', alias, cmd], stdin=sp.PIPE, stdout=sp.PIPE, text=True) as proc:
        timer = threading.Timer(timeout, proc.kill)
        timer.start()
        try:
            for line in proc.stdout:
                if line.strip() == 'SYNC':
                    sync.append(probe(proc))
                elif line.startswith('{'):
                    row = json.loads(line)
                    if 'trace' in row:
                        trace = row['trace']
                    elif 'mode' in row:
                        metrics.append(row)
                    elif 'gpu' in row:
                        print(label, line.strip(), flush=True)
                elif line.strip() != 'closed':
                    print(label, line.strip(), file=sys.stderr)
        except BaseException:
            proc.kill()
            raise
        finally:
            timer.cancel()
    if proc.returncode or len(sync)!=2 or not trace or len(metrics)!=len(a.modes):
        raise RuntimeError(f'{label} incomplete, exit {proc.returncode}')
    return label, metrics, trace, sync


def station(value):
    kind, alias, addr = value.split(',')
    if kind not in ('pc', 'pi') or not re.fullmatch(r'[A-Za-z0-9_.-]+', alias):
        raise ValueError('Expected pc or pi, SSH alias, private IP')
    return kind, alias, private(addr)


def run(a):
    name = 'ArboVulkan-'+secrets.token_hex(5)
    options = ['--height', str(a.height), '--fps', str(a.fps)]
    lifetime = (a.seconds+3)*len(a.modes)+24
    target = name if a.protocol=='NDI' else a.ip+':16651'
    cmd = [sys.executable, '-u', str(Path(__file__).with_name('source.py')), a.protocol,
           *options, '--ip', a.ip, '--name', name, '--trace', '--seconds', str(lifetime),
           '--stop-on-disconnect']
    for _, _, ip in a.station:
        cmd.extend(['--peer', ip])
    if a.detail:
        cmd.append('--detail')
    with sp.Popen(cmd, stdout=sp.PIPE, text=True) as pub:
        try:
            if pub.stdout.readline().strip() != 'READY':
                raise RuntimeError('Source failed')
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                tasks = [pool.submit(receiver, a, st, target, options, lifetime+12) for st in a.station]
            lines = pub.communicate(timeout=8)[0].splitlines()
            if pub.returncode:
                raise RuntimeError('Publisher failed')
            tx = json.loads(lines[0])
            print(lines[1], flush=True)
            for task in tasks:
                label, metrics, trace, sync = task.result()
                for row in metrics:
                    row.update(latency(trace[row['mode']], tx, *sync))
                    print(label, json.dumps(row), flush=True)
        finally:
            if pub.poll() is None:
                pub.terminate()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('protocol', choices=['OMT', 'NDI'])
    p.add_argument('--ip', type=private, required=True)
    p.add_argument('--station', action='append', type=station, required=True)
    p.add_argument('--config')
    p.add_argument('--folder', default='arbo-vk')
    p.add_argument('--height', type=int, choices=[1080, 2160], default=1080)
    p.add_argument('--fps', type=int, choices=[15, 30, 60], default=30)
    p.add_argument('--seconds', type=int, default=10)
    p.add_argument('--detail', action='store_true')
    p.add_argument('--modes', nargs='+', choices=['raw','cpu','vk','overlap'], default=['raw','overlap'])
    a = p.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', a.folder) or not 1<=a.seconds<=180:
        p.error('Check test directory or duration')
    if len(set(a.modes))!=len(a.modes) or 'overlap' in a.modes[:-1]:
        p.error('Unique modes only, overlap last')
    if len({s[0] for s in a.station})!=len(a.station):
        p.error('One station per type')
    run(a)
