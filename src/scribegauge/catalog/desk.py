"""Layout queries used by the planner, calibrator and press operator."""
from fractions import Fraction
from scribegauge.journal import Journal,Refusal,code,tag
from .layout import extent,intersections,named,shift


class Catalog:
    def __init__(self,room):
        self.journal = Journal(room)

    def register(self,raw):
        body = shift(raw)
        with self.journal.edit(write=True) as log:
            changed = log.put('catalog',body['id'],body)
        return {'shift':body['id'],'layout':tag(body),'stored':changed}

    def layout(self,name):
        with self.journal.edit() as log:
            return log.get('catalog',code(name))

    def job(self,name,job):
        return named(self.layout(name)['jobs'],job)

    def reel(self,name,reel):
        return named(self.layout(name)['reels'],reel)

    def witness(self,name,reel,tape):
        return named(self.reel(name,reel)['tapes'],tape)

    def survey(self,name):
        settings = self.layout(name)
        return {'shift':name,'spans':settings['spans'],'reels':[
            {'id':reel['id'],'tapes':len(reel['tapes']),
             'slots':sum(tape['last']-tape['first']+1 for tape in reel['tapes']),
             'jobs':sum(job['reel']==reel['id'] for job in settings['jobs'])} for reel in settings['reels']]}

    def calendar(self,name):
        config = self.layout(name)
        return {'shift':name,'by_job':[
            {'id':task['id'],'reel':task['reel'],'options':[
                {'span':span,**extent(task,span)} for span in config['spans']]} for task in config['jobs']]}

    def conflicts(self,name):
        config = self.layout(name)
        return {'shift':name,'overlaps':list(intersections(config))}

    def compare(self,one,two):
        left,right = (self.layout(name) for name in (one,two))
        left_jobs,right_jobs = ({row['id']:row for row in config['jobs']} for config in (left,right))
        return {'shifts':[one,two],'displaced':sorted(x for x in left_jobs.keys()&right_jobs.keys()
                           if left_jobs[x]!=right_jobs[x]),'only_left':sorted(left_jobs.keys()-right_jobs.keys()),
                'only_right':sorted(right_jobs.keys()-left_jobs.keys()),
                'threshold_delta':str(Fraction(right['threshold'])-Fraction(left['threshold']))}

    def witnesses(self,name,reel):
        data = self.reel(name,reel)
        return {'shift':name,'reel':reel,'available':[
            {'tape':row['id'],'ticks':row['last']-row['first']+1,'source':row['source'],
             'bounds':[row['first'],row['last']]} for row in data['tapes']]}

    def shifts(self):
        with self.journal.edit() as log:
            return [{'shift':name,'reels':len(body['reels']),'jobs':len(body['jobs']),
                     'identity':tag(body)} for _,name,body in log.rows('catalog')]

    def remaining(self,name,job,after):
        task = self.job(name,job)
        if after<task['first']-1:
            raise Refusal('reading time precedes job')
        return {'job':job,'last':after,'ticks_left':max(0,task['due']-after),
                'reel':task['reel'],'deadline':task['due']}

    def tape_budget(self,name,reel,span):
        config = self.layout(name)
        if span not in config['spans']:
            raise Refusal('unregistered scanning span')
        paper = named(config['reels'],reel)
        rows = []
        for tape in paper['tapes']:
            capacity = tape['last']-tape['first']+1
            rows.append({'tape':tape['id'],'positions':capacity,'possible_windows':max(0,capacity-3*span+1)})
        return {'reel':reel,'span':span,'tapes':rows,'minimum':config['minimum'],
                'can_support':sum(row['possible_windows'] for row in rows)>=config['minimum']}

    def schedule_fit(self,name,span):
        cfg = self.layout(name)
        if span not in cfg['spans']:
            raise Refusal('unregistered scanning span')
        fits,late = [],[]
        for task in cfg['jobs']:
            timing = extent(task,span)
            if timing['fits']:
                fits.append({'job':task['id'], 'slack':task['due']-timing['last']})
            else:
                late.append({'job':task['id'], 'extra':timing['last']-task['due']})
        return {'span':span,'fits':fits,'late':late}

    def uncovered_reels(self,name):
        cfg = self.layout(name)
        used = {job['reel'] for job in cfg['jobs']}
        rows = [reel['id'] for reel in cfg['reels'] if reel['id'] not in used]
        return {'shift':name,'without_jobs':rows,'scheduled_reels':sorted(used)}
