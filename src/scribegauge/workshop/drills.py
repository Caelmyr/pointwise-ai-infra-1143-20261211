"""Exercise a shift through archives, installation, and physical sealing."""
from pathlib import Path
from statistics import median,quantiles
from time import perf_counter
import tracemalloc
from scribegauge.archive import Archive
from scribegauge.catalog import Catalog
from scribegauge.dispatch import CounterDesk
from scribegauge.journal import Refusal,read
from scribegauge.optical import Bench
from scribegauge.release import Release
from scribegauge.signal import Auditor
from .examples import SHIFT,carriage,layout,page,scans,work


class Workshop:
    def __init__(self,room):
        base = Path(room)
        self.proof = base/'archive'
        self.floor = base/'machine'
        self.ticket = base/'release.json'
        self.catalog = Catalog(self.proof)
        self.intake = Archive(self.proof)
        self.license = Release(self.proof)
        self.receiver = Release(self.floor)
        self.counter = CounterDesk(self.floor)
        self.bench = Bench(self.floor)

    def stock(self,config=None,reverse=False):
        settings = layout() if config is None else config
        self.catalog.register(settings)
        order = reversed(settings['jobs']) if reverse else settings['jobs']
        for task in order:
            key = task['id']
            self.intake.take(settings['id'],page(key,key+'-b',[2,2,2,2],first=4))
            self.intake.take(settings['id'],page(key,key+'-a',[2,2,2,2]))
        return settings

    def install(self,span,config=None):
        settings = self.stock(config)
        name = settings['id']
        first = self.license.issue(name,span)
        self.license.export(name,self.ticket)
        second = self.receiver.install(read(self.ticket))
        if first['passport']!=second['passport']:
            raise Refusal('station and archive were issued different passes')
        return second

    def feed(self,job,upto=3,first=1):
        return [self.bench.ingest(SHIFT,ref,item) for ref,item in scans(job,upto,first)]

    def demo(self):
        card = self.install(2)
        self.feed('rush')
        self.feed('refurb')
        slips = [self.counter.act('seal',work(job,'seal-'+job)) for job in ('rush','refurb')]
        return {'card':card,'slips':slips,'totals':self.counter.totals(SHIFT),
                'checked':self.receiver.compare(SHIFT,self.ticket)}

    def refusal(self):
        self.install(2)
        self.feed('rush',1)
        bad = self.counter.act('seal',work('rush','early'))
        self.feed('rush',2,2)
        cold = CounterDesk(self.floor)
        good = cold.act('seal',work('rush','ready'))
        return {'held':bad,'sealed':good,'original':cold.act('seal',work('rush','early'))==bad,
                'totals':cold.totals(SHIFT)}

    def carriage_demo(self):
        self.install(1)
        self.feed('rush')
        closed = self.counter.act('seal',work('rush','first'))
        movement = self.counter.act('gap',carriage('pad'))
        reopened = CounterDesk(self.floor)
        return {'sealed':closed,'gap':movement,'read_back':reopened.state(SHIFT),'original':reopened.receipt(SHIFT,'first')==closed}

    def review(self):
        self.stock(reverse=True)
        return {'schedule':self.catalog.calendar(SHIFT),'evidence':self.intake.evidence(SHIFT),
                'eligible':Auditor(self.proof).readiness(SHIFT)}

    def metrics(self,count):
        if not 5<=count<=64:
            raise Refusal('survey count must be 5 to 64')
        config = layout(spans=(2,),count=count)
        tracemalloc.start()
        started = perf_counter()
        delivery = []
        try:
            self.install(2,config)
            for task in config['jobs']:
                before = perf_counter()
                self.feed(task['id'],2)
                result = self.counter.act('seal',work(task['id'],'seal-'+task['id']))
                if result['outcome']['state']!='sealed':
                    raise Refusal('ordinary shop benchmark failed to seal')
                delivery.append(perf_counter()-before)
            elapsed = perf_counter()-started
            _,peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        return {'jobs':count,'sealed':self.counter.totals(SHIFT),'seconds':elapsed,'jobs_per_second':count/elapsed,
                'p50_ms':median(delivery)*1000,'p95_ms':quantiles(delivery,n=20,method='inclusive')[18]*1000,
                'peak_bytes':peak}

    def transport_demo(self):
        issued = self.install(1)
        external = self.receiver.compare(SHIFT,self.ticket)
        self.feed('rush',1)
        done = self.counter.act('seal',work('rush','first'))
        independent = self.license.journal.path!=self.receiver.journal.path
        return {'passport':issued,'external':external,'slip':done,'separate_workrooms':independent,
                'optics':self.bench.exposure(SHIFT,'rush')}

    def head_repair_demo(self):
        self.install(1)
        expected = dict(scans('rush',1))
        edge = expected['rush-edge-1']
        self.bench.ingest(SHIFT,'both-edge',edge)
        self.bench.ingest(SHIFT,'edge-conflict',{**edge,'reading':'101'})
        self.bench.ingest(SHIFT,'same-datum',expected['rush-datum-1'])
        waiting = self.counter.act('seal',work('rush','head-conflict'))
        self.bench.ingest(SHIFT,'corrected-edge',{**edge,'version':2})
        repaired = self.counter.act('seal',work('rush','head-superseded'))
        return {'held':waiting,'released':repaired,'flash':self.bench.flash(SHIFT,'rush',1),
                'proof':self.bench.ancestry(SHIFT,'rush',1)}

    def schedule_demo(self):
        config = layout()
        config['jobs'][0]['due'] = 1
        card = self.install(2,config)
        self.feed('rush',1)
        self.feed('refurb',2)
        denied = self.counter.act('seal',work('rush','first'))
        available = self.counter.act('seal',work('refurb','other'))
        return {'card':card,'late':denied,'released':available,'consumed':self.counter.consumed(SHIFT)}
