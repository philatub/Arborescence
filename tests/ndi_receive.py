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
from common import Playout


def timing_ms(seconds):
    values = [s * 1000 for s in seconds]
    return dict(mean=round(statistics.mean(values), 2),
                p95=round(statistics.quantiles(values, n=20, method='inclusive')[18], 2),
                maximum=round(max(values), 2))


def replay(samples, depth):
    """Schedule observed arrivals on a virtual clock. No screen or pixels."""
    player = Playout(depth)
    deadlines, waits = [], []
    now = 0
    player.now = lambda: now
    for arrival, pts, _, _, n, d in samples:
        now = round((arrival - samples[0][0]) * 1e9)
        target = player.due(pts, n, d)
        deadlines.append(target)
        waits.append((target - now) / 1e9)
    gaps = [(b-a) / 1e9 for a, b in zip(deadlines, deadlines[1:])]
    period = d/n
    return dict(intervalMs=timing_ms(gaps), waitMs=timing_ms(waits),
                gapsOver1p5=sum(t > 1.5*period for t in gaps),
                gapsUnder0p5=sum(t < .5*period for t in gaps))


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


def omt_stalls(samples, reads):
    """Compare arrival gaps with the current frame's read and source timing.

    The 300–320 ms band is a timing observation, not a TCP timeout counter.
    """
    if len(samples) != len(reads):
        raise ValueError("Il faut une durée de lecture par image OMT")
    pts_valid = samples[0][1] > 0 and all(b[1] > a[1] for a, b in zip(samples, samples[1:]))
    gaps = [i for i in range(1, len(samples))
            if round((samples[i][0] - samples[i-1][0]) * 1e9) > 100_000_000]
    return dict(payloadReads300To320Ms=sum(.300 <= t < .320 for t in reads),
                arrivalGapsOver100Ms=len(gaps),
                withPayloadReadOver100Ms=sum(reads[i] > .100 for i in gaps),
                withPtsGapOver100Ms=sum(samples[i][1] - samples[i-1][1] > 1_000_000
                                        for i in gaps) if pts_valid else None)


def measure(name, seconds, preview=False, protocol='ndi', details=False):
    if protocol not in ('ndi', 'omt') or (preview and protocol != 'ndi'):
        raise ValueError("Choisir NDI ou OMT. L’aperçu est réservé au NDI.")
    samples = []
    stages = []
    first = None

    def frame(buf, w, h, pts, n, d):
        nonlocal first
        now = time.monotonic()
        if first is None:
            first = now
        if now - first < 3:
            return
        samples.append((now, pts, w, h, n, d))
        if details and protocol == 'omt':
            stages.append(stream.last_timing)
        if now - samples[0][0] >= seconds and len(samples) >= 3:
            stream.stop()

    stream = OmtStream(name, frame) if protocol == 'omt' else Stream(name, frame, preview=preview)
    if protocol == 'omt':
        stream.measure = details
    try:
        stream.run()
    finally:
        stream.stop()
    result = summary(samples)
    if details:
        if stages:
            reads, decodes = zip(*stages)
            result.update(payloadReadMs=timing_ms(reads), vmxDecodeMs=timing_ms(decodes))
            result['omtStalls'] = omt_stalls(samples, reads)
        result['simulatedPlayout'] = {k: replay(samples, k) for k in (1, 2, 4, 6)}
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Décoder et mesurer une source NDI ou OMT sur le LAN.")
    parser.add_argument("source", help="Nom NDI complet ou adresse OMT hôte:port")
    parser.add_argument("--protocol", choices=('ndi','omt'), default='ndi')
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--details", action="store_true",
                        help="Mesurer la lecture et le décodage VMX, simuler les réserves NDI et OMT")
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("Durée positive requise")
    if args.preview and args.protocol != 'ndi':
        parser.error("L’aperçu est réservé au NDI")
    try:
        result = measure(args.source, args.seconds, args.preview, args.protocol, args.details)
    except (OSError, EOFError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{args.protocol.upper()} · mesure interrompue ({error})\n")
    print(json.dumps(result, indent=2))
