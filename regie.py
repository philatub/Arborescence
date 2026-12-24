"""Supervisor for independent Mac outputs and OSC mode commands."""
import argparse
import ipaddress
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
from bridge import osc
from common import ROOT, profile


def routes(config):
    if config.get('version') != 1 or not isinstance(config.get('outputs'),list):
        raise ValueError('Session v1 attendue')
    result = {}
    for item in config['outputs']:
        channel = item['channel']
        if type(channel) != int or channel not in range(1,9) or channel in result:
            raise ValueError('Chaque canal de 1 à 8 doit être unique')
        inputs = set(item)-{'channel','height','fps'}
        height,fps=item.get('height',1080),item.get('fps',30)
        profile(height,fps)
        command = [sys.executable, str(ROOT/'bridge.py'), '--channel', str(channel),'--height',str(height),'--fps',str(fps)]
        if inputs == {'source'} and isinstance(item['source'],str) and item['source']:
            command.extend(['--source',item['source']])
        elif inputs == {'movie'} and isinstance(item['movie'],str) and Path(item['movie']).is_file():
            command.extend(['--movie',item['movie']])
        elif inputs == {'pattern'} and item['pattern'] in ('detail','bars'):
            if item['pattern']=='detail':
                command.append('--detail')
        else:
            raise ValueError(f'Entrée invalide pour le canal {channel}')
        result[channel] = command
    if not result:
        raise ValueError('Session vide')
    return result


def mode(channel, value):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.sendto(osc(channel,value), ('127.0.0.1',6600+channel))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action',required=True)
    play = sub.add_parser('start')
    play.add_argument('config', type=Path)
    play.add_argument('--lan', type=ipaddress.IPv4Address)
    send = sub.add_parser('mode')
    send.add_argument('channel',type=int,choices=range(1,9))
    send.add_argument('value',type=int,choices=(0,1,2))
    args = parser.parse_args()
    if args.action == 'mode':
        mode(args.channel,args.value)
        return
    commands = routes(json.loads(args.config.read_text()))
    children = {}
    try:
        for ch,cmd in commands.items():
            if args.lan:
                cmd.extend(['--lan',str(args.lan)])
            children[ch] = subprocess.Popen(cmd)
        while children:
            time.sleep(.5)
            for ch,proc in list(children.items()):
                if proc.poll() is not None:
                    print(f'Sortie {ch} arrêtée, code {proc.returncode}',file=sys.stderr)
                    del children[ch]
        raise SystemExit(1)
    except KeyboardInterrupt:
        pass
    finally:
        for proc in children.values():
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == '__main__':
    main()
