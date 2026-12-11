"""Resolve the immutable letter and the physical position of a scan request."""
from scribegauge.catalog import extent,named
from scribegauge.journal import Refusal,code,fields,tick
from scribegauge.optical import active_frames,extract,observations


def command(action,raw):
    if action=='seal':
        fields(raw,'shift','ref','job')
        return {**raw,'shift':code(raw['shift']),'ref':code(raw['ref']),'job':code(raw['job'])}
    if action=='gap':
        fields(raw,'shift','ref','count')
        return {**raw,'shift':code(raw['shift']),'ref':code(raw['ref']),'count':tick(raw['count'],1,128)}
    raise Refusal('unknown workshop action')


def fold(log,name):
    state = {'offset':0,'gap_ref':None,'sealed':{}}
    for _,_,action in log.rows(f'dispatch:{name}'):
        ref = action['command']['ref']
        outcome = action['outcome']
        if outcome['state']=='sealed':
            state['sealed'][action['command']['job']] = ref
        if outcome['state']=='gap-set':
            state['offset'] = outcome['offset']
            state['gap_ref'] = ref
    return state


def turn(task,width,offset):
    # The carriage gap moves the *unsealed* job's window forward by `offset`
    # physical cells; the registered deadline is unchanged.  Sealed jobs keep the
    # window recorded in their original receipt and never reach this call.
    return extent(task,width,offset)


def seal(log,name,card,state,event):
    task = named(card['catalog']['jobs'],event['job'])
    if task['id'] in state['sealed']:
        return {'state':'already-sealed','original':state['sealed'][task['id']]}
    if task['reel'] not in card['approved']:
        return {'state':'unqualified-reel','reel':task['reel']}
    range_now = turn(task,card['span'],state['offset'])
    if not range_now['fits']:
        return {'state':'deadline-passed','window':range_now}
    active = active_frames(observations(log,name,task['id']))
    sampled = extract(active,range_now['first'],range_now['last'])
    if sampled['state']!='measured':
        return {**sampled,'window':range_now}
    return {**sampled,'state':'sealed','window':range_now,'reel':task['reel']}


def insert_gap(state,event):
    if not state['sealed']:
        raise Refusal('carriage can only change after the first sealed job')
    if state['gap_ref'] is not None:
        raise Refusal('a carriage gap has already been recorded')
    return {'state':'gap-set','previous_offset':state['offset'],'offset':event['count']}
