"""Expose calibration, usable time coordinates, and comparable legacy summaries."""
from fractions import Fraction as F
from scribegauge.archive import Archive
from scribegauge.journal import Refusal
from .noise import report,segment_coverage,supported,triplet_report


class Auditor:
    def __init__(self,room):
        self.archive = Archive(room)

    def audit(self,shift):
        return report(*self.archive.recover(shift))

    def triplets(self,shift,reel,span):
        config,proof = self.archive.recover(shift)
        return triplet_report(config,proof,reel,span)

    def band(self,shift,reel,span):
        data = self.audit(shift)
        return {'shift':shift,'reel':reel,'evidence':data['evidence'],**supported(data,reel,span)}

    def gaps(self,shift,reel):
        for branch in self.archive.evidence(shift)['reels']:
            if branch['reel']==reel:
                return {'reel':reel,'coverage':segment_coverage(branch)}
        raise Refusal('no such calibration reel')

    def changes(self,shift,left,right,span):
        data = self.audit(shift)
        a,b = (supported(data,key,span) for key in (left,right))
        delta = None if a['jitter'] is None or b['jitter'] is None else str(F(b['jitter'])-F(a['jitter']))
        return {'reels':[left,right],'span':span,'larger_by':delta,
                'support_delta':b['support']-a['support'],'evidence':data['evidence']}

    def eligible(self,shift,span):
        data = self.audit(shift)
        return {'shift':shift,'span':span,'evidence':data['evidence'],'approved':[
            row['reel'] for row in data['reels'] if supported(data,row['reel'],span)['qualified']]}

    def comparison(self,first,second,reel,span):
        a,b = (self.band(name,reel,span) for name in (first,second))
        return {'shifts':[first,second],'reel':reel,'span':span,'same_evidence':a['evidence']==b['evidence'],
                'same_eligibility':a['qualified']==b['qualified'],'readings':[a['jitter'],b['jitter']]}

    def summaries(self,shift):
        raw = self.audit(shift)
        return {'shift':shift,'reels':[{'id':x['reel'],'tapes':x['readings']} for x in raw['reels']]}

    def blocked(self,shift,span):
        data = self.audit(shift)
        reasons = []
        for reel in data['reels']:
            stats = supported(data,reel['reel'],span)
            if not stats['qualified']:
                reasons.append({'reel':reel['reel'],'reason':stats['reason'],'support':stats['support']})
        return {'shift':shift,'span':span,'evidence':data['evidence'],'blocked':reasons}

    def readiness(self,shift):
        raw = self.audit(shift)
        band_rows = {}
        for reel in raw['reels']:
            for row in reel['bands']:
                info = band_rows.setdefault(row['span'],{'support':0,'reels':[]})
                info['support'] += row['support']
                if row['qualified']:
                    info['reels'].append(reel['reel'])
        return {'shift':shift,'evidence':raw['evidence'],'options':[{'span':span,**body} for span,body in sorted(band_rows.items())]}

    def runs_by_source(self,shift,reel,span):
        cfg,proof = self.archive.recover(shift)
        if span not in cfg['spans']:
            raise Refusal('unregistered span')
        selected = next((item for item in proof['reels'] if item['reel']==reel),None)
        if selected is None:
            raise Refusal('no such calibration reel')
        summary = segment_coverage(selected)
        for row in summary:
            row['possible_windows'] = sum(max(0,run['ticks']-3*span+1) for run in row['segments'])
        return {'reel':reel,'span':span,'evidence':proof['evidence'],'by_tape':summary,
                'possible_windows':sum(row['possible_windows'] for row in summary)}

    def per_tape(self,shift,reel,span):
        cfg,proof = self.archive.recover(shift)
        if span not in cfg['spans']:
            raise Refusal('unregistered span')
        selected = next((item for item in proof['reels'] if item['reel']==reel),None)
        if selected is None:
            raise Refusal('no such calibration reel')
        isolated = {**proof,'reels':[{**selected,'tapes':[tape],'reel':tape['tape']} for tape in selected['tapes']]}
        scoped = report({**cfg,'spans':[span]},isolated)
        return {'reel':reel,'span':span,'tapes':[{'tape':x['reel'],**x['bands'][0]} for x in scoped['reels']]}

    def threshold_check(self,shift,reel,span):
        doc = self.audit(shift)
        stats = supported(doc,reel,span)
        gap = None if stats['jitter'] is None else str(F(doc['limit'])-F(stats['jitter']))
        return {'shift':shift,'reel':reel,'span':span,'evidence':doc['evidence'],'margin':gap,'state':stats['reason']}

    def coverage_changes(self,shift,first,second,span):
        a,b = (self.runs_by_source(shift,reel,span) for reel in (first,second))
        return {'reels':[first,second],'span':span,'evidence':a['evidence'],
                'windows':[a['possible_windows'],b['possible_windows']],
                'difference':b['possible_windows']-a['possible_windows']}

    def usable_cutoffs(self,shift,reel):
        data = self.audit(shift)
        chosen = next((item for item in data['reels'] if item['reel']==reel),None)
        if chosen is None:
            raise Refusal('no such calibration reel')
        return {'reel':reel,'supported':[row['span'] for row in chosen['bands'] if row['jitter'] is not None],
                'qualified':[row['span'] for row in chosen['bands'] if row['qualified']]}

    def clearance_curve(self,shift,reel):
        data = self.audit(shift)
        row = next((one for one in data['reels'] if one['reel']==reel),None)
        if row is None:
            raise Refusal('no such calibration reel')
        return {'reel':reel,'bounds':data['limit'],'evidence':data['evidence'],'readings':row['bands']}
