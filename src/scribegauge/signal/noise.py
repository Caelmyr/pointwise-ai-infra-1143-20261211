"""Calibration math: short-time triplet-window steady-state jitter.

A calibration strip is a physical tape whose every cell has an integer coordinate.
For an allowed scanning span ``w`` a valid window is three adjacent, equal-length,
non-overlapping segments of ``w`` consecutive cells inside one contiguous run of
the tape's current effective marks (missing or conflicting cells break the run and
can never be stitched across).  The means of the two outer segments are treated as
two points on one baseline line at their segment centres; the middle segment mean
is compared with that line at the middle segment centre.  The band estimate is the
equal-weight mean of the squared distances over *all* valid windows of every tape
of a reel.  Windows whose start cells are adjacent overlap and are counted once
each.

A linear drift running through a whole tape is exactly absorbed by the outer
baseline line, so the estimate, verdict and window count are invariant to it.
"""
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


def _segment_mean(cells):
    """Mean reading and mean physical coordinate (segment centre) of cells."""
    return sum(value for _,value in cells)/len(cells), F(sum(at for at,_ in cells),len(cells))


def triplet_values(tape, span):
    """Yield exact ``(window, distance_squared)`` tuples for one physical tape.

    Each window is a dict with the physical coordinates and exact rational means;
    only complete triplets inside a single contiguous effective run are yielded.
    """
    width = tick_span(span)
    need = 3*width
    for segment in runs(tape):
        if len(segment) < need:
            continue
        for offset in range(0,len(segment)-need+1):
            left = segment[offset:offset+width]
            middle = segment[offset+width:offset+2*width]
            right = segment[offset+2*width:offset+3*width]
            left_mean,left_centre = _segment_mean(left)
            middle_mean,middle_centre = _segment_mean(middle)
            right_mean,right_centre = _segment_mean(right)
            # Baseline through the two outer mean-points.  The three centres are
            # equally spaced, so the line value at the middle centre is the
            # midpoint of the outer means; interpolate exactly anyway.
            if right_centre == left_centre:
                baseline = left_mean
            else:
                baseline = left_mean + (right_mean-left_mean)*(
                    middle_centre-left_centre)/(right_centre-left_centre)
            distance = middle_mean-baseline
            window = {
                'start':left[0][0], 'end':right[-1][0],
                'left':[left[0][0],left[-1][0]], 'middle':[middle[0][0],middle[-1][0]],
                'right':[right[0][0],right[-1][0]],
                'left_mean':str(left_mean), 'middle_mean':str(middle_mean),
                'right_mean':str(right_mean), 'centre':str(middle_centre),
                'baseline':str(baseline), 'distance':str(distance),
            }
            yield window, distance*distance


def tick_span(span):
    width = span if type(span) is int else None
    if width is None or not 1 <= width <= 128:
        raise Refusal('span must be an integer between 1 and 128')
    return width


def triplet_windows(tape, span):
    """All valid windows of one tape with their exact squared distances."""
    return [dict(window, squared=str(squared)) for window,squared in triplet_values(tape,span)]


def window_statistics(branch, span):
    """Pool equal-weight windows across every physical tape of one reel."""
    total = 0
    squares = F(0)
    by_tape = []
    for tape in branch['tapes']:
        windows = triplet_windows(tape,span)
        by_tape.append({'tape':tape['tape'],'source':tape['source'],'windows':len(windows)})
        total += len(windows)
        squares += sum((F(item['squared']) for item in windows),F(0))
    if total == 0:
        return {'span':span,'support':0,'windows':0,'jitter':None,
                'mean_squared_distance':None,'tapes':by_tape}
    jitter = squares/total
    return {'span':span,'support':total,'windows':total,'jitter':str(jitter),
            'mean_squared_distance':str(jitter),'tapes':by_tape}


def triplet_report(config, proof, reel, span):
    """Exact per-window report for one reel and allowed span."""
    if span not in config['spans']:
        raise Refusal('unregistered scanning span')
    branch = next((item for item in proof['reels'] if item['reel']==reel),None)
    if branch is None:
        raise Refusal('no such calibration reel')
    limit = F(config['threshold'])
    least = config['minimum']
    tapes = []
    all_windows = 0
    squares = F(0)
    for tape in branch['tapes']:
        windows = triplet_windows(tape,span)
        tapes.append({'tape':tape['tape'],'source':tape['source'],'windows':windows})
        all_windows += len(windows)
        squares += sum((F(item['squared']) for item in windows),F(0))
    stats = window_statistics(branch,span)
    if all_windows == 0:
        qualified,reason = False,'missing-support'
    elif all_windows < least:
        qualified,reason = False,'insufficient-support'
    else:
        jitter = squares/all_windows
        qualified = jitter <= limit
        reason = 'ready' if qualified else 'too-unstable'
    return {'shift':config['id'],'reel':reel,'span':span,'limit':str(limit),
            'minimum':least,'evidence':proof['evidence'],'metric':'triplet-mean-squared-distance',
            'windows':all_windows,'jitter':stats['jitter'],'qualified':qualified,'reason':reason,
            'tapes':tapes}


def eligibility(branch,span,limit,least):
    stats = window_statistics(branch,span)
    count = stats['windows']
    if count == 0:
        return {'span':span,'support':0,'windows':0,'jitter':None,'qualified':False,
                'reason':'missing-support','metric':'triplet-mean-squared-distance'}
    jitter = F(stats['jitter'])
    if count < least:
        return {'span':span,'support':count,'windows':count,'jitter':str(jitter),
                'qualified':False,'reason':'insufficient-support',
                'metric':'triplet-mean-squared-distance'}
    qualified = jitter <= limit
    return {'span':span,'support':count,'windows':count,'jitter':str(jitter),
            'qualified':qualified,'reason':'ready' if qualified else 'too-unstable',
            'metric':'triplet-mean-squared-distance'}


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
