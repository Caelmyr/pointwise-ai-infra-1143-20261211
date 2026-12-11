"""Baseline diagnostics around visible calibration positions."""
from fractions import Fraction as F
from scribegauge.journal import Refusal


def tape_summary(tape):
    values = [F(row[2]) for row in tape['marks']]
    if not values:
        return {'tape':tape['tape'],'n':0,'mean':None,'spread':None}
    centre = sum(values)/len(values)
    return {'tape':tape['tape'],'n':len(values),'mean':str(centre),
            'spread':str(sum((v-centre)**2 for v in values)/len(values)),
            'extrema':[str(min(values)),str(max(values))]}


def runs(tape):
    segment = []
    for at,_,depth in tape['marks']:
        if segment and at!=segment[-1][0]+1:
            yield segment
            segment = []
        segment.append((at,F(depth)))
    if segment:
        yield segment


def eligibility(branch,span,limit,least):
    points = [F(row[2]) for tape in branch['tapes'] for row in tape['marks']]
    count = len(points)
    if not count or count<least:
        return {'span':span,'support':count,'jitter':None,'qualified':False,'reason':'missing-support'}
    mean = sum(points)/count
    jitter = sum((value-mean)**2 for value in points)/count
    return {'span':span,'support':count,'jitter':str(jitter),'qualified':jitter<=limit,
            'reason':'ready' if jitter<=limit else 'too-unstable'}


def report(config,archive):
    bound = F(config['threshold'])
    return {'shift':config['id'],'evidence':archive['evidence'],'limit':str(bound),'reels':[
        {'reel':branch['reel'],'readings':[tape_summary(tape) for tape in branch['tapes']],
         'bands':[eligibility(branch,span,bound,config['minimum']) for span in config['spans']]}
        for branch in archive['reels']]}


def supported(schedule,reel,span):
    for branch in schedule['reels']:
        if branch['reel']==reel:
            for band in branch['bands']:
                if band['span']==span:
                    return band
    raise Refusal('unknown calibration reel or span')


def segment_coverage(reel):
    return [{'tape':tape['tape'],'segments':[{'first':r[0][0],'last':r[-1][0],'ticks':len(r)} for r in runs(tape)]}
            for tape in reel['tapes']]
