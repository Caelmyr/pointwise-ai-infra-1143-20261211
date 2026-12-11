"""Reproducible flat bands, optical flashes, and regular production tasks."""
SHIFT = 'greenroom'


def layout(spans=(1,2),minimum=2,threshold=1,name=SHIFT,count=2):
    names = ('rush','refurb') if count==2 else tuple(f'order-{n}' for n in range(count))
    return {'id':name,'spans':list(spans),'minimum':minimum,'threshold':threshold,
            'reels':[{'id':f'reel-{reel}','tapes':[{'id':'strip','source':f'source-{reel}','first':0,'last':7}]} for reel in names],
            'jobs':[{'id':reel,'reel':f'reel-{reel}','first':1,'due':4} for reel in names]}


def page(reel,name,levels,first=0,version=1):
    return {'page':name,'reel':f'reel-{reel}','tape':'strip','source':f'source-{reel}',
            'marks':[{'tick':i,'version':version,'visible':value is not None,'reading':value}
                     for i,value in enumerate(levels,first)]}


def scans(job='rush',last=3,start=1):
    for tick in range(start,last+1):
        for head in ('edge','datum'):
            raw = 8+tick if head=='edge' else 2*tick
            yield f'{job}-{head}-{tick}',{'job':job,'head':head,'source':head+'-head','tick':tick,
                                        'flash':f'scan-{tick}','version':1,'reading':raw}


def work(job,ref,name=SHIFT):
    return {'job':job,'ref':ref,'shift':name}


def carriage(ref,count=1,name=SHIFT):
    return {'shift':name,'ref':ref,'count':count}
