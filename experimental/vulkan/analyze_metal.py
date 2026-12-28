"""Reduce paired render traces to anonymous per-minute timing counters."""
import argparse
import csv
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from mac.dual_receive import stats
from mac.paired_clock import pct


def minute_rows(data, protocol):
    timeline=data['paired']
    if (not timeline or len(data['lanes'])!=2 or protocol not in ('NDI','OMT') or
            data['duration']%60 or not 60<=data['duration']<=600):
        raise ValueError('Trace double Metal en minutes entières attendue')
    if any(a[0]>b[0] for a,b in zip(timeline,timeline[1:])):
        raise ValueError('Échéances non ordonnées')
    for start in range(0,data['duration'],60):
        ticks=[t for t in timeline if start<=t[0]<start+60]
        if not ticks or any(t[1] not in (0,1,2,3) for t in ticks):
            raise ValueError('Chronologie incomplète')
        pairs=[t for t in ticks if t[1]==3]
        gpu=[t[5] for t in ticks if t[1]]
        for i,lane in enumerate(data['lanes']):
            raw=stats(lane,start,60)
            done=[t[0] for t in ticks if t[1] & (1<<i)]
            gaps=[(b-a)*1000 for a,b in zip(done,done[1:])]
            yield dict(protocol=protocol,source=('Pi 4','PC Intel')[i],minute=start//60+1,
                       decoded=raw['frames'],fps=raw['fps'],decoded_over200=raw['over200'],
                       decoded_max_ms=raw['maxMs'],updated=len(done),
                       updated_over200=sum(g>200 for g in gaps),
                       updated_max_ms=round(max(gaps),2) if gaps else None,
                       ticks=len(ticks),both=len(pairs),neither=len(ticks)-len(gpu),
                       skew_p95_ms=pct([t[3] for t in pairs],.95),
                       raw_pts_p95_ms=pct([t[4] for t in pairs],.95),
                       target_median_ms=pct([t[2] for t in ticks],.5),
                       gpu_p95_ms=pct(gpu,.95))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ndi',type=Path)
    parser.add_argument('omt',type=Path)
    args=parser.parse_args()
    writer=None
    for name,file in [('NDI',args.ndi),('OMT',args.omt)]:
        for record in minute_rows(json.loads(file.read_text()),name):
            if writer is None:
                writer=csv.DictWriter(sys.stdout,fieldnames=record.keys(),delimiter='\t',lineterminator='\n')
                writer.writeheader()
            writer.writerow(record)
