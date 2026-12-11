"""Write verifiable optical slips and replay the original outcomes exactly."""
from collections import Counter
from fractions import Fraction as F
from scribegauge.catalog import named
from scribegauge.journal import Journal,Refusal,code,tick
from .physical import command,fold,insert_gap,seal,turn


class CounterDesk:
    def __init__(self,room):
        self.journal = Journal(room)

    def act(self,name,raw):
        action = command(name,raw)
        shift = action['shift']
        key = f'dispatch:{shift}'
        with self.journal.edit(write=True) as log:
            card = log.get('passports',shift)
            previous = log.find(key,action['ref'])
            if previous is not None:
                if previous['action']!=name or previous['command']!=action:
                    raise Refusal('reference belongs to a different capture action')
                return previous
            state = fold(log,shift)
            outcome = seal(log,shift,card,state,action) if name=='seal' else insert_gap(state,action)
            receipt = {'action':name,'command':action,'passport':card['passport'],
                       'carriage':state['offset'],'outcome':outcome}
            log.put(key,action['ref'],receipt)
            return receipt

    def receipt(self,shift,ref):
        with self.journal.edit() as log:
            return log.get(f'dispatch:{code(shift)}',code(ref))

    def state(self,shift):
        with self.journal.edit() as log:
            doc = log.get('passports',code(shift))
            recorded = fold(log,shift)
            return {'shift':shift,'passport':doc['passport'],'span':doc['span'],**recorded}

    def window(self,shift,job):
        with self.journal.edit() as log:
            doc = log.get('passports',code(shift))
            current = fold(log,shift)
            task = named(doc['catalog']['jobs'],job)
            sealed = current['sealed'].get(task['id'])
            spec = (log.get(f'dispatch:{shift}',sealed)['outcome']['window'] if sealed else
                    turn(task,doc['span'],current['offset']))
            return {'job':job,'cleared':task['reel'] in doc['approved'],'sealed_by':sealed,**spec}

    def ledger(self,shift,after,size):
        lo,maximum = tick(after),tick(size,1,1000)
        with self.journal.edit() as log:
            log.get('passports',code(shift))
            entries = log.rows(f'dispatch:{shift}',lo,maximum)
        return {'shift':shift,'next':entries[-1][0] if entries else lo,
                'entries':[{'seq':seq,'ref':name,**doc} for seq,name,doc in entries]}

    def totals(self,shift):
        with self.journal.edit() as log:
            log.get('passports',code(shift))
            events = [doc['outcome'] for _,_,doc in log.rows(f'dispatch:{shift}')]
        outcomes = Counter(row['state'] for row in events)
        return {'shift':shift,'outcomes':dict(outcomes),'marks':sum(len(row['marks']) for row in events if row['state']=='sealed')}

    def opened(self,shift):
        with self.journal.edit() as log:
            card = log.get('passports',code(shift))
            state = fold(log,shift)
            todo = [task for task in card['catalog']['jobs'] if task['id'] not in state['sealed']]
            return {'shift':shift,'offset':state['offset'],'jobs':[
                {'id':task['id'],'reel':task['reel'],**turn(task,card['span'],state['offset'])} for task in todo]}

    def compare(self,shift,first,second):
        a,b = [self.receipt(shift,ref) for ref in (first,second)]
        return {'refs':[first,second],'same_passport':a['passport']==b['passport'],
                'same_coordinates':a['outcome'].get('window')==b['outcome'].get('window'),
                'outcomes':[a['outcome']['state'],b['outcome']['state']],
                'carriage_change':b['carriage']-a['carriage']}

    def consumed(self,shift):
        with self.journal.edit() as log:
            state = fold(log,code(shift))
            released = [log.get(f'dispatch:{shift}',ref) for ref in state['sealed'].values()]
        closed = [{'job':item['command']['job'],'ref':item['command']['ref'],'ticks':[m['tick'] for m in item['outcome']['marks']],
                   'recorded_offset':item['carriage']} for item in released]
        return {'shift':shift,'sealed':closed,'total_ticks':sum(len(row['ticks']) for row in closed)}

    def hold_history(self,shift,job):
        with self.journal.edit() as log:
            card = log.get('passports',code(shift))
            task = named(card['catalog']['jobs'],job)
            all_outcomes = [doc for _,_,doc in log.rows(f'dispatch:{shift}') if doc['command'].get('job')==task['id']]
        return {'job':job,'holds':[{'ref':doc['command']['ref'],'reason':doc['outcome']['state'],
                                    'window':doc['outcome'].get('window')} for doc in all_outcomes
                                   if doc['outcome']['state'] not in ('sealed','already-sealed')]}

    def margin_at_station(self,shift):
        opened = self.opened(shift)
        return {'shift':shift,'offset':opened['offset'],'jobs':[
            {'job':job['id'],'slack':job['due']-job['last'],'fits':job['fits']} for job in opened['jobs']]}

    def verify_slip(self,shift,ref):
        statement = self.receipt(shift,ref)
        measured = statement['outcome']
        if measured['state']!='sealed':
            return {'ref':ref,'sealed':False,'state':measured['state']}
        extent = measured['window']
        marks = measured['marks']
        out = sum(F(row['edge']['reading'])-F(row['datum']['reading']) for row in marks)/len(marks)
        return {'ref':ref,'sealed':True,'agrees':out==F(measured['offset']),
                'continuous':[row['tick'] for row in marks]==list(range(extent['first'],extent['last']+1))}
