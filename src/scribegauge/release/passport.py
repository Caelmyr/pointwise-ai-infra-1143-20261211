"""Portable authorization for one physical sensor span per shift."""
import re
from scribegauge.catalog import extent,shift
from scribegauge.journal import Refusal,code,fields,many,tag,tick
from scribegauge.signal import supported


def freeze(config,span,approved,proof):
    design = shift(config)
    width = tick(span,1,128)
    if width not in design['spans']:
        raise Refusal('scan width is not allowed in this shift')
    good = sorted({code(name) for name in many(approved)})
    if not set(good)<={row['id'] for row in design['reels']}:
        raise Refusal('approved reel does not belong to shift')
    if not isinstance(proof,str) or not re.fullmatch(r'[0-9a-f]{64}',proof):
        raise Refusal('invalid calibration evidence hash')
    body = {'version':'scribe-1','catalog':design,'span':width,'approved':good,'evidence':proof}
    return {**body,'passport':tag(body)}


def produce(config,diagnosis,span):
    good = [row['id'] for row in config['reels'] if supported(diagnosis,row['id'],span)['qualified']]
    return freeze(config,span,good,diagnosis['evidence'])


def verify(raw):
    fields(raw,'version','catalog','span','approved','evidence','passport')
    checked = freeze(raw['catalog'],raw['span'],raw['approved'],raw['evidence'])
    if raw!=checked:
        raise Refusal('passport contents disagree with fingerprint')
    return checked


def brief(raw):
    return {'shift':raw['catalog']['id'],'span':raw['span'],'approved':raw['approved'],
            'evidence':raw['evidence'],'passport':raw['passport']}


def desk_sheet(raw):
    return [{**row,**extent(row,raw['span']),'cleared':row['reel'] in raw['approved']} for row in raw['catalog']['jobs']]


def counts(raw):
    jobs = desk_sheet(raw)
    return {'jobs':len(jobs),'cleared':sum(row['cleared'] for row in jobs),
            'fits_deadline':sum(row['fits'] for row in jobs),'opening_viable':sum(row['cleared'] and row['fits'] for row in jobs)}
