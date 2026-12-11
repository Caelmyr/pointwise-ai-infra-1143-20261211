"""Store page identity separately from the physically usable mark identities."""
from scribegauge.catalog import named
from scribegauge.journal import Journal,Refusal,code,tick
from .marks import bundle,strip,trace


class Archive:
    def __init__(self,room):
        self.journal = Journal(room)

    def take(self,shift,raw):
        name = code(shift)
        with self.journal.edit(write=True) as log:
            leaf = strip(log.get('catalog',name),raw)
            fresh = log.put(f'cal:{name}',leaf['page'],leaf)
        return {'shift':name,'page':leaf['page'],'stored':fresh,'active':len(leaf['marks']),
                'masked':leaf['masked']}

    def recover(self,shift):
        with self.journal.edit() as log:
            config = log.get('catalog',code(shift))
            rows = [body for _,_,body in log.rows(f'cal:{shift}')]
            return config,bundle(config,rows)

    def evidence(self,shift):
        return self.recover(shift)[1]

    def pages(self,shift):
        with self.journal.edit() as log:
            log.get('catalog',code(shift))
            pages = [body for _,_,body in log.rows(f'cal:{shift}')]
        return {'shift':shift,'pages':[{'page':row['page'],'reel':row['reel'],'tape':row['tape'],
                                      'marks':len(row['marks']),'masked':row['masked']} for row in pages]}

    def lineage(self,shift,reel,tape,at):
        with self.journal.edit() as log:
            config = log.get('catalog',code(shift))
            tape_spec = named(named(config['reels'],reel)['tapes'],tape)
            tick(at,tape_spec['first'],tape_spec['last'])
            pages = [body for _,_,body in log.rows(f'cal:{shift}')]
        return {'tape':tape,'tick':at,'sources':trace(pages,reel,tape,at)}

    def missing(self,shift):
        proof = self.evidence(shift)
        return {'shift':shift,'missing':[{'reel':branch['reel'],'tape':tape['tape'],
                                           'tick':at,'cause':why} for branch in proof['reels']
                                          for tape in branch['tapes'] for at,why in tape['excluded']]}

    def preview(self,shift,raw):
        with self.journal.edit() as log:
            config = log.get('catalog',code(shift))
            original = [body for _,_,body in log.rows(f'cal:{shift}')]
            leaf = strip(config,raw)
            earlier = log.find(f'cal:{shift}',leaf['page'])
            if earlier is not None and earlier!=leaf:
                raise Refusal('page identity is occupied')
        a,b = (bundle(config,data) for data in (original,[*original,leaf]))
        return {'shift':shift,'before':a['evidence'],'after':b['evidence'],'same':a==b}

    def support(self,shift,reel):
        data = self.evidence(shift)
        for branch in data['reels']:
            if branch['reel']==reel:
                return {'reel':reel,'tapes':[{key:value for key,value in tape.items() if key!='marks'}
                                          | {'usable':len(tape['marks'])} for tape in branch['tapes']]}
        raise Refusal('no such reel')

    def shared_delivery(self,shift,first,second):
        with self.journal.edit() as log:
            log.get('catalog',code(shift))
            a,b = (log.get(f'cal:{shift}',code(page)) for page in (first,second))
        comparable = (a['reel'],a['tape'])==(b['reel'],b['tape'])
        shared = set(map(tuple,a['marks']))&set(map(tuple,b['marks'])) if comparable else set()
        return {'pages':[first,second],'comparable':comparable,'overlap':len(shared),'positions':sorted({x[0] for x in shared})}

    def leave_out(self,shift,page):
        with self.journal.edit() as log:
            config = log.get('catalog',code(shift))
            raw = [row for _,_,row in log.rows(f'cal:{shift}')]
            selected = log.get(f'cal:{shift}',code(page))
        original = bundle(config,raw)
        without = bundle(config,[row for row in raw if row['page']!=page])
        match = lambda doc: named([{'id':row['reel'],**row} for row in doc['reels']],selected['reel'])
        before,after = (next(t for t in match(doc)['tapes'] if t['tape']==selected['tape'])
                        for doc in (original,without))
        a = {pos:reading for pos,*reading in before['marks']}
        b = {pos:reading for pos,*reading in after['marks']}
        return {'page':page,'same':original==without,'changed_ticks':sorted(at for at in a.keys()|b.keys() if a.get(at)!=b.get(at)),
                'before':original['evidence'],'after':without['evidence']}

    def revisions(self,shift,reel,tape,at):
        evidence = self.lineage(shift,reel,tape,at)
        counts = {}
        for record in evidence['sources']:
            levels = counts.setdefault(record['version'],set())
            levels.add(record['reading'])
        return {'tick':at,'tape':tape,'highest':max(counts,default=None),
                'versions':[{'revision':ver,'values':sorted(values),'conflict':len(values)>1}
                            for ver,values in sorted(counts.items(),reverse=True)]}

    def arrival_counts(self,shift):
        leaves = self.pages(shift)['pages']
        return {'shift':shift,'pages':len(leaves),'received':sum(row['marks'] for row in leaves),
                'masked':sum(row['masked'] for row in leaves)}
