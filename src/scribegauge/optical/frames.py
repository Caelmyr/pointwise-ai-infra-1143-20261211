"""Admit independent optical heads and recover the latest reading per tick."""
from collections import defaultdict
from fractions import Fraction as F
from scribegauge.journal import Refusal,code,fields,quantity,tick


HEADS = {'edge':'edge-head','datum':'datum-head'}


def capture(task,raw):
    fields(raw,'job','head','source','tick','flash','version','reading')
    head = code(raw['head'])
    if head not in HEADS or raw['source']!=HEADS[head]:
        raise Refusal('capture has no independent instrument source')
    return {**raw,'job':task['id'],'head':head,'tick':tick(raw['tick'],task['first'],task['due']),
            'flash':code(raw['flash']),'version':tick(raw['version'],1), 'reading':str(quantity(raw['reading']))}


def frames(raw):
    versions = defaultdict(lambda:defaultdict(set))
    for row in raw:
        key = row['tick'],row['head']
        versions[key][row['version']].add((row['flash'],row['reading']))
    present = {}
    for (at,head),versions_by_key in versions.items():
        newest = max(versions_by_key)
        values = versions_by_key[newest]
        if len(values)==1:
            flash,reading = next(iter(values))
            present.setdefault(at,{})[head] = {'flash':flash,'reading':reading,'version':newest,'source':HEADS[head]}
    return present


def extract(active,first,last):
    ticks = list(range(first,last+1))
    incomplete = [at for at in ticks if set(active.get(at,{}))!=set(HEADS)]
    if incomplete:
        return {'state':'missing-capture','missing':incomplete}
    asynchronous = []
    pairs = []
    for at in ticks:
        mark = active[at]
        edge,datum = mark['edge'],mark['datum']
        pairs.append({'tick':at,'edge_flash':edge['flash'],'datum_flash':datum['flash'],
                      'edge_reading':edge['reading'],'datum_reading':datum['reading'],
                      'same_flash':edge['flash']==datum['flash']})
        if edge['flash']!=datum['flash']:
            asynchronous.append(at)
    if asynchronous:
        return {'state':'flash-mismatch','ticks':asynchronous,'pairs':pairs}
    selected = [{'tick':at,**active[at]} for at in ticks]
    offsets = [F(row['edge']['reading'])-F(row['datum']['reading']) for row in selected]
    return {'state':'measured','offset':str(sum(offsets)/len(offsets)),'marks':selected,'pairs':pairs}


def paired_status(active,at):
    match = active.get(at,{})
    heads = sorted(match)
    complete = set(heads)==set(HEADS)
    return {'tick':at,'heads':heads,'complete':complete,'simultaneous':complete and match['edge']['flash']==match['datum']['flash']}


def measure_extent(active):
    return [{'tick':at,'by_head':{head:raw['version'] for head,raw in marks.items()}}
            for at,marks in sorted(active.items())]
