"""Optical head intake and evidence available for a physical scan."""
from scribegauge.catalog import named
from scribegauge.journal import Journal,code,tick
from .frames import capture,extract,frames,measure_extent,paired_status


def observations(log,shift,job):
    return [doc for _,_,doc in log.rows(f'optics:{shift}:{job}')]


class Bench:
    def __init__(self,room):
        self.journal = Journal(room)

    def ingest(self,shift,ref,raw):
        with self.journal.edit(write=True) as log:
            card = log.get('passports',code(shift))
            task = named(card['catalog']['jobs'],raw.get('job') if isinstance(raw,dict) else None)
            accepted = capture(task,raw)
            stored = log.put(f'optics:{shift}:{task["id"]}',code(ref),accepted)
        return {'shift':shift,'ref':ref,'stored':stored,'capture':accepted}

    def raw(self,shift,job):
        with self.journal.edit() as log:
            card = log.get('passports',code(shift))
            task = named(card['catalog']['jobs'],job)
            data = observations(log,shift,task['id'])
        return task,data

    def conditions(self,shift,job):
        task,rows = self.raw(shift,job)
        active = frames(rows)
        return {'job':job,'seen':measure_extent(active),
                'missing':[at for at in range(task['first'],task['due']+1) if not paired_status(active,at)['complete']]}

    def flash(self,shift,job,at):
        task,rows = self.raw(shift,job)
        return {'job':job,**paired_status(frames(rows),tick(at,task['first'],task['due']))}

    def ancestry(self,shift,job,at):
        task,rows = self.raw(shift,job)
        tick(at,task['first'],task['due'])
        return {'job':job,'tick':at,'inputs':sorted((row for row in rows if row['tick']==at),
                                                    key=lambda row:(row['head'],-row['version'],row['flash']))}

    def actual(self,shift,job,first,last):
        task,rows = self.raw(shift,job)
        tick(first,task['first'],task['due'])
        tick(last,first,task['due'])
        return {'job':job,'first':first,'last':last,**extract(frames(rows),first,last)}

    def exposure(self,shift,job):
        task,rows = self.raw(shift,job)
        group = frames(rows)
        repeats = sum(1 for at in group if paired_status(group,at)['simultaneous'])
        return {'job':job,'nominal_ticks':task['due']-task['first']+1,'paired_flashes':repeats,
                'seen_ticks':len(group),'source_frames':len(rows)}

    def changes(self,shift,job,first,last):
        task,rows = self.raw(shift,job)
        tick(first,task['first'],task['due'])
        tick(last,first+1,task['due'])
        active = frames(rows)
        a,b = [paired_status(active,at) for at in (first,last)]
        return {'job':job,'from':a,'to':b,'added_heads':sorted(set(b['heads'])-set(a['heads'])),
                'continuous':all(paired_status(active,at)['simultaneous'] for at in range(first,last+1))}

    def coverage(self,shift,job,first,last):
        task,rows = self.raw(shift,job)
        low = tick(first,task['first'],task['due'])
        high = tick(last,low,task['due'])
        active = frames(rows)
        waiting,asynchronous,matched = [],[],[]
        for at in range(low,high+1):
            state = paired_status(active,at)
            if state['simultaneous']:
                matched.append(at)
            elif state['complete']:
                asynchronous.append(at)
            else:
                waiting.append(at)
        return {'job':job,'range':[low,high],'missing':waiting,'asynchronous':asynchronous,'matched':matched}

    def by_head(self,shift,job):
        _,rows = self.raw(shift,job)
        result = {}
        for at,record in frames(rows).items():
            for head,reading in record.items():
                result.setdefault(head,[]).append({'tick':at,'flash':reading['flash'],'version':reading['version']})
        return {'job':job,'heads':{head:sorted(samples,key=lambda row:row['tick']) for head,samples in result.items()}}

    def conflicts(self,shift,job):
        _,rows = self.raw(shift,job)
        present = frames(rows)
        candidates = {(row['tick'],row['head']) for row in rows}
        lost = sorted((at,head) for at,head in candidates if head not in present.get(at,{}))
        result = []
        for at,head in lost:
            submitted = [row for row in rows if (row['tick'],row['head'])==(at,head)]
            latest = max(row['version'] for row in submitted)
            readings = {(row['flash'],row['reading']) for row in submitted if row['version']==latest}
            result.append({'tick':at,'head':head,'version':latest,'readings':[list(x) for x in sorted(readings)]})
        return {'job':job,'conflicts':result}

    def physical_range(self,shift,job):
        task,rows = self.raw(shift,job)
        by_tick = frames(rows)
        jointly = sorted(at for at in by_tick if paired_status(by_tick,at)['simultaneous'])
        first = jointly[0] if jointly else None
        last = jointly[-1] if jointly else None
        return {'job':job,'planned':[task['first'],task['due']],'observed':[first,last],
                'complete_interval':bool(jointly) and len(jointly)==last-first+1}

    def repeated_flashes(self,shift,job):
        _,rows = self.raw(shift,job)
        offsets = {}
        for at,marks in frames(rows).items():
            for row in marks.values():
                offsets.setdefault(row['flash'],set()).add(at)
        return {'job':job,'across_ticks':[{'flash':flash,'ticks':sorted(marks)}
                                        for flash,marks in sorted(offsets.items()) if len(marks)>1]}
