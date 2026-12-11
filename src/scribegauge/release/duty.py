"""Daily duty strategy: choose the one scanning span used by a whole shift.

A shift may carry exactly one passport and therefore one span.  The choice is
made from the repaired short-time triplet calibration together with the frozen
schedule: a job can be delivered on a span only when its reel is approved at that
span *and* the span window starting at the job's opening cell stays inside the
registered sealing deadline (the deadline cell itself is usable, the cell after
it is not).

The default ``urgent-first`` policy mirrors the shop floor rule: save the job with
the earliest sealing cell first, then maximise the number of deliverable jobs,
and finally prefer the narrower band (tighter windows, matching the actual narrow
production gear).  The full per-span comparison is returned so the chosen duty
can be contrasted with what the other registered span could have preserved.
"""
from scribegauge.catalog import extent
from scribegauge.journal import Refusal
from scribegauge.signal import report, supported
from .office import Release
from scribegauge.archive import Archive


URGENT_FIRST = 'urgent-first'
POLICIES = (URGENT_FIRST, 'max-deliveries')


def evaluate(config, diagnosis):
    """Classify every job on every registered span against calibration+deadline."""
    evaluations = []
    for span in config['spans']:
        bands = {row['reel']: supported(diagnosis, row['reel'], span) for row in diagnosis['reels']}
        jobs = []
        for task in config['jobs']:
            timing = extent(task, span)
            band = bands[task['reel']]
            calibrated = bool(band['qualified'])
            fits = bool(timing['fits'])
            if not calibrated:
                state = 'unqualified-reel'
                reason = band['reason']
            elif not fits:
                state = 'deadline-passed'
                reason = f"window last cell {timing['last']} after sealing cell {task['due']}"
            else:
                state = 'deliverable'
                reason = 'calibrated and inside the sealing deadline'
            jobs.append({'job': task['id'], 'reel': task['reel'], 'first': timing['first'],
                         'last': timing['last'], 'due': task['due'], 'fits': fits,
                         'calibrated': calibrated, 'state': state, 'reason': reason,
                         'jitter': band['jitter'], 'windows': band['support'],
                         'band_reason': band['reason']})
        deliverable = [row['job'] for row in jobs if row['state'] == 'deliverable']
        approved = sorted(row['reel'] for row in diagnosis['reels'] if bands[row['reel']]['qualified'])
        evaluations.append({'span': span, 'approved': approved, 'deliverable': deliverable,
                            'jobs': jobs})
    return evaluations


def _rank(evaluation, urgent_due, policy):
    jobs = evaluation['jobs']
    deliverable_rows = [row for row in jobs if row['state'] == 'deliverable']
    urgent_rows = [row for row in jobs if row['due'] == urgent_due]
    urgent_covered = sum(1 for row in urgent_rows if row['state'] == 'deliverable')
    if policy == 'max-deliveries':
        return (len(deliverable_rows), urgent_covered, -evaluation['span'])
    if policy == URGENT_FIRST:
        return (urgent_covered, len(deliverable_rows), -evaluation['span'])
    raise Refusal(f'unknown duty policy {policy}')


def choose_span(evaluations, jobs, policy=URGENT_FIRST):
    urgent_due = min(task['due'] for task in jobs)
    return max(evaluations, key=lambda item: _rank(item, urgent_due, policy))['span']


def comparison(plan):
    """Compact same-schedule contrast between the chosen and every other span."""
    chosen = plan['chosen_span']
    rows = []
    for evaluation in plan['spans']:
        rows.append({'span': evaluation['span'], 'chosen': evaluation['span'] == chosen,
                     'approved': evaluation['approved'], 'deliverable': evaluation['deliverable'],
                     'blocked': [{'job': row['job'], 'state': row['state'], 'reason': row['reason']}
                                 for row in evaluation['jobs'] if row['state'] != 'deliverable']})
    return rows


class DutyDesk:
    """Plan the daily span and issue it through the ordinary release chain."""

    def __init__(self, room):
        self.room = room
        self.archive = Archive(room)
        self.release = Release(room)

    def plan(self, shift, policy=URGENT_FIRST):
        if policy not in POLICIES:
            raise Refusal(f'unknown duty policy {policy}')
        config, data = self.archive.recover(shift)
        diagnosis = report(config, data)
        evaluations = evaluate(config, diagnosis)
        chosen = choose_span(evaluations, config['jobs'], policy)
        plan = {'shift': config['id'], 'policy': policy, 'chosen_span': chosen,
                'limit': str(config['threshold']), 'minimum': config['minimum'],
                'evidence': diagnosis['evidence'], 'spans': evaluations}
        plan['comparison'] = comparison(plan)
        return plan

    def issue_duty(self, shift, policy=URGENT_FIRST):
        plan = self.plan(shift, policy)
        license_card = self.release.issue(shift, plan['chosen_span'])
        return {'shift': shift, 'policy': policy, 'chosen_span': plan['chosen_span'],
                'evidence': plan['evidence'], 'comparison': plan['comparison'],
                'license': license_card}
