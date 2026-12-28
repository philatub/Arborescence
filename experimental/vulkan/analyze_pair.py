"""Analyse the timing-only traces of mac/dual_receive.py. No host identifiers."""
import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from common import LATENCIES
from mac.dual_receive import stats
from mac.dual_playout import replay


def detailed_stats(rows, seconds):
    result = stats(rows, 0, seconds)
    samples = [r for r in rows if 0 <= r[0] < seconds]
    stalls = [(a, b) for a, b in zip(samples, samples[1:]) if b[0]-a[0] > .2]
    result['over200WithPtsOver100'] = (sum(b[1]-a[1] > 1_000_000 for a, b in stalls)
                                       if result['ptsOver100'] is not None else None)
    if 'readMs' in result:
        result.update(over200WithReadOver100=sum(b[2] > .1 for _, b in stalls),
                      readMaxMs=round(1000*max(r[2] for r in samples), 2),
                      decodeMaxMs=round(1000*max(r[3] for r in samples), 2))
    return result, [(a[0], b[0]) for a, b in stalls]


def analyze(trace):
    seconds = trace['duration']
    lanes = trace['lanes']
    if type(seconds) is not int or not 1 <= seconds <= 600 or len(lanes) != 2:
        raise ValueError('Trace double de 1 à 600 s attendue')
    for lane in lanes:
        if (not all(len(row) == 4 and math.isfinite(row[0]) and -30 <= row[0] <= seconds+6
                    for row in lane) or any(b[0] < a[0] for a, b in zip(lane, lane[1:]))):
            raise ValueError('Trace invalide ou non chronologique')
    results, pauses = zip(*(detailed_stats(lane, seconds) for lane in lanes))
    # Count pairs with at least 100 ms of silence in common.
    overlap = sum(min(b, d)-max(a, c) >= .1 for a, b in pauses[0] for c, d in pauses[1])
    minutes = [[stats(lane, t, 60) for lane in lanes] for t in range(0, seconds-59, 60)]
    return dict(seconds=seconds, lanes=results, overlappingStalls=overlap, minutes=minutes,
                simulatedPlayout={n:replay(lanes, seconds, n) for n in LATENCIES})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(json.loads(args.trace.read_text())), indent=2))
