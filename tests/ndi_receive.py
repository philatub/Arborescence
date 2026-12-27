"""Measure a live NDI or OMT source without retaining pixels or changing its settings."""
import argparse
import json
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ndi_media import Stream
from pi_media import Stream as OmtStream


def summary(samples):
    if len(samples) < 3:
        raise ValueError("Mesure incomplète, moins de trois images décodées")
    formats = {r[2:] for r in samples}
    if len(formats) != 1:
        raise ValueError("Le format a changé pendant la mesure")
    width, height, num, den = formats.pop()
    elapsed = samples[-1][0] - samples[0][0]
    intervals = [(b[0] - a[0]) * 1000 for a, b in zip(samples, samples[1:])]
    # Both senders use 100 ns units. Timestamps can be absent or discontinuous.
    pts = [(b[1] - a[1]) / 10000 for a, b in zip(samples, samples[1:])]
    valid = all(r[1] > 0 for r in samples) and min(pts) > 0
    return dict(width=width, height=height, advertised=[num, den], frames=len(samples),
                seconds=round(elapsed, 3), fps=round(len(intervals) / elapsed, 3),
                arrivalP95Ms=round(statistics.quantiles(intervals, n=20, method='inclusive')[18], 2),
                arrivalMaxMs=round(max(intervals), 2),
                ptsGaps=sum(d > 1500 * den / num for d in pts) if valid else None)


def measure(name, seconds, preview=False, protocol='ndi'):
    if protocol not in ('ndi', 'omt') or (preview and protocol != 'ndi'):
        raise ValueError("Choisir NDI ou OMT. L’aperçu est réservé au NDI.")
    samples = []
    first = None

    def frame(buf, w, h, pts, n, d):
        nonlocal first
        now = time.monotonic()
        if first is None:
            first = now
        if now - first < 3:
            return
        samples.append((now, pts, w, h, n, d))
        if now - samples[0][0] >= seconds and len(samples) >= 3:
            stream.stop()

    stream = OmtStream(name, frame) if protocol == 'omt' else Stream(name, frame, preview=preview)
    try:
        stream.run()
    finally:
        stream.stop()
    return summary(samples)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Décoder et mesurer une source NDI ou OMT sur le LAN.")
    parser.add_argument("source", help="Nom NDI complet ou adresse OMT hôte:port")
    parser.add_argument("--protocol", choices=('ndi','omt'), default='ndi')
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("Durée positive requise")
    if args.preview and args.protocol != 'ndi':
        parser.error("L’aperçu est réservé au NDI")
    try:
        result = measure(args.source, args.seconds, args.preview, args.protocol)
    except (OSError, EOFError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{args.protocol.upper()} · mesure interrompue ({error})\n")
    print(json.dumps(result, indent=2))
