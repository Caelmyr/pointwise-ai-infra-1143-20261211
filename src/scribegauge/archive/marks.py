"""Normalize delivered strips into independent calibration observations."""
from collections import defaultdict
from scribegauge.catalog import named
from scribegauge.journal import Refusal,code,fields,many,quantity,tag,tick


def strip(config,raw):
    fields(raw,'page','reel','tape','source','marks')
    reel = named(config['reels'],raw['reel'])
    tape = named(reel['tapes'],raw['tape'])
    if raw['source']!=tape['source']:
        raise Refusal('strip source is outside the registered witness tape')
    unique = set()
    masked = 0
    for row in many(raw['marks']):
        fields(row,'tick','version','visible','reading')
        at = tick(row['tick'],tape['first'],tape['last'])
        ver = tick(row['version'],1)
        if type(row['visible']) is not bool:
            raise Refusal('visibility must be boolean')
        if row['visible']:
            unique.add((at,ver,str(quantity(row['reading']))))
        else:
            masked += 1
    return {'page':code(raw['page']),'reel':reel['id'],'tape':tape['id'],
            'source':tape['source'],'marks':sorted(map(list,unique)),'masked':masked}


def current(tape,pages):
    revisions = defaultdict(dict)
    for page in pages:
        for at,ver,level in page['marks']:
            revisions[at].setdefault(ver,set()).add(level)
    readings,open_slots = [],[]
    for at in range(tape['first'],tape['last']+1):
        if at not in revisions:
            open_slots.append([at,'missing'])
            continue
        ver = max(revisions[at])
        values = revisions[at][ver]
        if len(values)!=1:
            open_slots.append([at,'conflicting'])
        else:
            readings.append([at,ver,next(iter(values))])
    return {'tape':tape['id'],'source':tape['source'],'marks':readings,'excluded':open_slots}


def bundle(config,pages):
    indexed = defaultdict(list)
    for leaf in pages:
        indexed[leaf['reel'],leaf['tape']].append(leaf)
    body = {'shift':config['id'],'reels':[
        {'reel':reel['id'],'tapes':[current(tape,indexed[reel['id'],tape['id']]) for tape in reel['tapes']]}
        for reel in config['reels']]}
    return {**body,'evidence':tag(body)}


def trace(pages,reel,tape,at):
    return sorted(({'page':row['page'],'source':row['source'],'version':ver,'reading':reading}
                   for row in pages if row['reel']==reel and row['tape']==tape
                   for pos,ver,reading in row['marks'] if pos==at),
                  key=lambda x:(-x['version'],x['page'],x['reading']))
