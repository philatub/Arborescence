"""Export interval and full-run counters from the Mac app's --measure-pair."""
import argparse
import csv
import json
import math
from pathlib import Path
import sys

COUNTERS = ('decoded', 'updated', 'drawn', 'discarded', 'overwritten', 'late', 'over200')
FIELDS = ('run', 'protocol', 'lane', 'interval', 'seconds', 'ticks', 'both',
          'paired_pct', *COUNTERS, 'decode_fps', 'update_fps', 'draw_fps',
          'mean_work_ms', 'over_budget')


def read_reports(lines):
    reports = []
    finished = False
    for line in lines:
        if not line.startswith(('MVPROGRESS ', 'MVRESULT ')):
            continue
        if finished:
            raise ValueError('One run per file expected')
        marker, payload = line.split(' ', 1)
        report = json.loads(payload)
        if (report['protocol'] not in ('OMT', 'NDI') or len(report['lanes']) != 2 or
                (reports and reports[0]['protocol'] != report['protocol'])):
            raise ValueError('Expected two lanes and a single protocol')
        reports.append(report)
        finished = marker == 'MVRESULT'
    if not finished:
        raise ValueError('Measurement did not finish')
    return reports


def rows(run, reports):
    previous = None
    for i, current in enumerate(reports + [reports[-1]]):
        total = i == len(reports)
        if total:
            previous = None
        dt = current['seconds'] - (previous['seconds'] if previous else 0)
        ticks, both = (current[k] - (previous[k] if previous else 0)
                       for k in ('ticks', 'both'))
        if not math.isfinite(dt) or dt <= 0 or not 0 <= both <= ticks:
            raise ValueError('Inconsistent time or cycle counters')
        for index, lane in enumerate(current['lanes']):
            old = previous['lanes'][index] if previous else {}
            values = [lane[k] - old.get(k, 0) for k in COUNTERS]
            if min(values) < 0 or values[1] < both or values[4] > values[3]:
                raise ValueError('Inconsistent frame counters')
            # OMT times VMX decoding. NDI times only the copy after the SDK
            # delivers the frame. Older reports have neither time counter.
            work_ms = missed = ''
            if 'workMs' in lane and 'overBudget' in lane:
                work = lane['workMs'] - old.get('workMs', 0)
                missed = lane['overBudget'] - old.get('overBudget', 0)
                if not math.isfinite(work) or work < 0 or not 0 <= missed <= values[0]:
                    raise ValueError('Inconsistent processing counters')
                if values[0]:
                    work_ms = round(work / values[0], 4)
            yield (run, current['protocol'], 'AB'[index], 'total' if total else i+1,
                   round(dt, 6), ticks, both, round(100*both/ticks, 3) if ticks else '',
                   *values, *(round(n/dt, 4) for n in values[:3]), work_ms, missed)
        previous = current


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logs', type=Path, nargs='+')
    logs = parser.parse_args().logs
    # Export an ordinal only, never a path, device name, address or raw log.
    writer = csv.writer(sys.stdout, delimiter='\t', lineterminator='\n')
    writer.writerow(FIELDS)
    for n, path in enumerate(logs, 1):
        with path.open(encoding='utf-8') as stream:
            writer.writerows(rows(n, read_reports(stream)))
