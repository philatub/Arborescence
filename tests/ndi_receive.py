"""Measure one live NDI source without retaining pixels or changing its settings."""
import argparse
import json
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ndi_media import Stream


def summary(samples):
    formats = {r[2:] for r in samples}
    if len(formats) != 1:
        raise ValueError("Le format a changé pendant la mesure")
    width, height, num, den = formats.pop()
    elapsed = samples[-1][0] - samples[0][0]
    intervals = [(b[0] - a[0]) * 1000 for a, b in zip(samples, samples[1:])]
    # NDI timestamps are in 100 ns units. They can be absent or discontinuous.
    pts = [(b[1] - a[1]) / 10000 for a, b in zip(samples, samples[1:])]
    valid = all(r[1] > 0 for r in samples) and min(pts) > 0
    return dict(width=width, height=height, advertised=[num, den], frames=len(samples),
                seconds=round(elapsed, 3), fps=round(len(intervals) / elapsed, 3),
                arrivalP95Ms=round(statistics.quantiles(intervals, n=20, method='inclusive')[18], 2),
                arrivalMaxMs=round(max(intervals), 2),
                ptsGaps=sum(d > 1500 * den / num for d in pts) if valid else None)


def measure(name, seconds, preview):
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

    stream = Stream(name, frame, preview=preview)
    stream.run()
    return summary(samples)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Décoder et mesurer une source NDI sur le LAN.")
    parser.add_argument("source", help="Nom NDI complet donné par python3 ndi_media.py")
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("Durée positive requise")
    print(json.dumps(measure(args.source, args.seconds, args.preview), indent=2))
