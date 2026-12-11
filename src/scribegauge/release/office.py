"""Issue, export and install the exact calibration accepted by a scan station."""
from pathlib import Path
from tempfile import NamedTemporaryFile
import os
from scribegauge.archive import Archive
from scribegauge.journal import Journal,Refusal,code,read,wire
from scribegauge.signal import report
from .passport import brief,counts,desk_sheet,produce,verify


class Release:
    def __init__(self,room):
        self.journal = Journal(room)
        self.room = room

    def issue(self,name,span):
        config,data = Archive(self.room).recover(name)
        card = produce(config,report(config,data),span)
        return self.install(card)

    def install(self,raw):
        card = verify(raw)
        name = card['catalog']['id']
        with self.journal.edit(write=True) as log:
            log.put('catalog',name,card['catalog'])
            fresh = log.put('passports',name,card)
        return {**brief(card),'installed':fresh}

    def card(self,name):
        with self.journal.edit() as log:
            return log.get('passports',code(name))

    def info(self,name):
        card = self.card(name)
        return {**brief(card),'setup':counts(card)}

    def export(self,name,target):
        card = self.card(name)
        file = Path(target)
        file.parent.mkdir(parents=True,exist_ok=True)
        with NamedTemporaryFile(mode='w',encoding='utf-8',dir=file.parent) as temporary:
            temporary.write(wire(card)+'\n')
            temporary.flush()
            os.fsync(temporary.fileno())
            try:
                os.link(temporary.name,file)
            except FileExistsError:
                if read(file)!=card:
                    raise Refusal('the dispatch file names a different passport')
        return brief(card)

    def compare(self,name,target):
        here,there = self.card(name),verify(read(target))
        return {'shift':name,'same':here==there,'difference':[k for k in sorted(here) if here[k]!=there[k]],
                'local':here['passport'],'external':there['passport']}

    def settings(self,name):
        src = self.card(name)
        return {**brief(src),'jobs':desk_sheet(src)}

    def current(self,name):
        card = self.card(name)
        data = Archive(self.room).evidence(name)
        return {**brief(card),'current':data['evidence'],'still_same':data['evidence']==card['evidence']}

    def issued(self):
        with self.journal.edit() as log:
            return [brief(card) for _,_,card in log.rows('passports')]

    def pending(self):
        with self.journal.edit() as log:
            existing = {name for _,name,_ in log.rows('passports')}
            return [{'shift':name,'available_spans':doc['spans']} for _,name,doc in log.rows('catalog') if name not in existing]

    def qualified_jobs(self,name):
        card = self.card(name)
        grouped = {'viable':[],'out-of-time':[],'unqualified':[]}
        for task in desk_sheet(card):
            label = 'unqualified' if not task['cleared'] else 'viable' if task['fits'] else 'out-of-time'
            grouped[label].append(task['id'])
        return {**brief(card),'by_status':grouped}

    def candidate(self,name,span):
        config,data = Archive(self.room).recover(name)
        diagnosis = report(config,data)
        prospective = produce(config,diagnosis,span)
        estimate = counts(prospective)
        return {**brief(prospective),'setup':estimate,'issued':False}

    def receipt_throughput(self,name):
        active = self.card(name)
        by_reel = {}
        for task in desk_sheet(active):
            status = by_reel.setdefault(task['reel'],{'eligible':0,'time_slots':0,'needs_review':0})
            if task['cleared'] and task['fits']:
                status['eligible'] += 1
                status['time_slots'] += active['span']
            elif task['cleared']:
                status['needs_review'] += 1
        return {**brief(active),'workload':by_reel}

    def inspect_file(self,file):
        card = verify(read(file))
        design = card['catalog']
        return {**brief(card),'setup':counts(card),'tapes':sum(len(row['tapes']) for row in design['reels']),
                'reel_count':len(design['reels']),'layout_threshold':design['threshold']}

    def compare_shifts(self,name,other):
        left,right = (self.card(shift) for shift in (name,other))
        a,b = (set(x['approved']) for x in (left,right))
        return {'shifts':[name,other],'common':sorted(a&b),'only_here':sorted(a-b),'only_there':sorted(b-a),
                'same_span':left['span']==right['span'],
                'same_evidence':left['evidence']==right['evidence'],
                'totals':[counts(x) for x in (left,right)]}

    def affected_by_band(self,name,span):
        old = self.card(name)
        new = self.candidate(name,span)
        before,after = set(old['approved']),set(new['approved'])
        added,lost = after-before,before-after
        design = old['catalog']
        return {'shift':name,'spans':[old['span'],span],
                'unlocked':[job['id'] for job in design['jobs'] if job['reel'] in added],
                'deferred':[job['id'] for job in design['jobs'] if job['reel'] in lost],
                'same_evidence':new['evidence']==old['evidence']}
