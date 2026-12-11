"""Validate a frozen set of working reels, witness tapes, and job coordinates."""
from fractions import Fraction
from scribegauge.journal import Refusal,code,fields,many,quantity,tick


def unique(records,label):
    names = [row['id'] for row in records]
    if len(set(names))!=len(names) or not names:
        raise Refusal(f'{label} must have distinct nonempty identities')
    return sorted(records,key=lambda row:row['id'])


def tape(raw):
    fields(raw,'id','first','last','source')
    first = tick(raw['first'])
    last = tick(raw['last'],first,min(1000000,first+16000))
    return {'id':code(raw['id']),'source':code(raw['source']),'first':first,'last':last}


def reel(raw):
    fields(raw,'id','tapes')
    tapes = unique([tape(row) for row in many(raw['tapes'],64)],'calibration tapes')
    if len({row['source'] for row in tapes})!=len(tapes):
        raise Refusal('a calibration strip cannot provide two independent tapes')
    return {'id':code(raw['id']),'tapes':tapes}


def job(raw,reels):
    fields(raw,'id','reel','first','due')
    on_reel = code(raw['reel'])
    if on_reel not in reels:
        raise Refusal('job refers to an unknown reel')
    first = tick(raw['first'])
    return {'id':code(raw['id']),'reel':on_reel,'first':first,'due':tick(raw['due'],first)}


def shift(raw):
    fields(raw,'id','threshold','minimum','spans','reels','jobs')
    threshold = quantity(raw['threshold'])
    if threshold<0:
        raise Refusal('the allowed jitter cannot be negative')
    spans = sorted({tick(no,1,128) for no in many(raw['spans'],128)})
    if not spans:
        raise Refusal('at least one scanning band is needed')
    reels = unique([reel(row) for row in many(raw['reels'],64)],'working reels')
    names = {row['id'] for row in reels}
    jobs = unique([job(raw_j,names) for raw_j in many(raw['jobs'],300)],'production jobs')
    return {'id':code(raw['id']),'spans':spans,'threshold':str(threshold),
            'minimum':tick(raw['minimum'],1,100000),'reels':reels,'jobs':jobs}


def named(rows,who):
    ident = code(who)
    for row in rows:
        if row['id']==ident:
            return row
    raise Refusal(f'unknown workshop record {ident}')


def extent(job,span,offset=0):
    first = job['first']+offset
    return {'first':first,'last':first+span-1,'due':job['due'],
            'fits':first+span-1<=job['due']}


def intersections(catalog):
    by_reel = {}
    for task in catalog['jobs']:
        for other in by_reel.setdefault(task['reel'],[]):
            if task['first']<=other['due'] and other['first']<=task['due']:
                yield {'reel':task['reel'],'jobs':[other['id'],task['id']],
                       'common':[max(task['first'],other['first']),min(task['due'],other['due'])]}
        by_reel[task['reel']].append(task)
