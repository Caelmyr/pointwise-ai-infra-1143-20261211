"""Reproducible acceptance for the 1143 short-time calibration chain.

Three legal field scenarios are enacted through the same public services as the
CLI and HTTP:

* ``duty``  - the one-shift-one-span strategy choice on the exact task schedule
               (rush sealed at cell 1, refurb sealed at cell 4) with the exact
               calibration arrays, plus the same-schedule counterfactual for the
               other registered span;
* ``flash`` - a correctly approved passport, two bare head records carrying
               different flashes leave a readable hold; completing one flash and
               sealing under a new request number signs the product, while the
               old request number replays the historical hold;
* ``gap``   - both sealing cells moved to 4, one span-2 passport, rush signed
               first, a one-cell carriage gap shifts the unsealed refurb window,
               a pre-arrival request is held after restart, and cell-3 readings
               continue the already captured cell into the new window.

Every expected exact value is asserted; the returned document is the station
receipt bundle used by ``./run --room work/acceptance acceptance``.
"""
from pathlib import Path

from scribegauge.archive import Archive
from scribegauge.catalog import Catalog
from scribegauge.dispatch import CounterDesk
from scribegauge.journal import Refusal, read
from scribegauge.optical import Bench, active_frames, extract
from scribegauge.release import DutyDesk, Release

DUTY_SHIFT = 'duty-1143'
FLASH_SHIFT = 'flash-1143'
GAP_SHIFT = 'gap-1143'

RUSH_CAL = [0, 0, 0, 0, 2, 2, 2, 2]
REFURB_CAL = [0, 2, 0, 2, 0, 2, 0, 2]

# Head readings fixed by the acceptance brief.
CELL_1_EDGE, CELL_1_DATUM = 10, 3
CELL_2_EDGE, CELL_2_DATUM = 18, 5
CELL_3_EDGE, CELL_3_DATUM = 22, 5


def task_layout(name, rush_due=1, refurb_due=4, spans=(1, 2), minimum=2, threshold=1):
    return {
        'id': name, 'spans': list(spans), 'minimum': minimum, 'threshold': threshold,
        'reels': [
            {'id': 'reel-rush', 'tapes': [
                {'id': 'strip', 'source': 'source-rush', 'first': 0, 'last': 7}]},
            {'id': 'reel-refurb', 'tapes': [
                {'id': 'strip', 'source': 'source-refurb', 'first': 0, 'last': 7}]},
        ],
        'jobs': [
            {'id': 'rush', 'reel': 'reel-rush', 'first': 1, 'due': rush_due},
            {'id': 'refurb', 'reel': 'reel-refurb', 'first': 1, 'due': refurb_due},
        ],
    }


def calibration_page(reel, levels, page, version=1):
    source = f'source-{reel}'
    return {'page': page, 'reel': f'reel-{reel}', 'tape': 'strip', 'source': source,
            'marks': [{'tick': i, 'version': version, 'visible': True, 'reading': value}
                      for i, value in enumerate(levels)]}


def head_record(job, head, tick, reading, flash, version=1):
    return {'job': job, 'head': head, 'source': f'{head}-head', 'tick': tick,
            'flash': flash, 'version': version, 'reading': reading}


def seal_payload(shift, ref, job):
    return {'shift': shift, 'ref': ref, 'job': job}


def gap_payload(shift, ref, count=1):
    return {'shift': shift, 'ref': ref, 'count': count}


def band_of(plan, reel, span):
    row = next(row for row in plan['spans'] if row['span'] == span)
    return next(job for job in row['jobs'] if job['reel'] == reel)


class Acceptance:
    def __init__(self, room):
        root = Path(room)
        self.root = root
        self.proof = root / 'archive'
        self.floor = root / 'machine'
        self.catalog = Catalog(self.proof)
        self.intake = Archive(self.proof)
        self.license = Release(self.proof)
        self.duty_desk = DutyDesk(self.proof)
        self.receiver = Release(self.floor)
        self.bench = Bench(self.floor)
        self.counter = CounterDesk(self.floor)

    # -- helpers -------------------------------------------------------------
    def _stock_task(self, config):
        self.catalog.register(config)
        self.intake.take(config['id'], calibration_page('rush', RUSH_CAL, config['id'] + '-rush-cal'))
        self.intake.take(config['id'], calibration_page('refurb', REFURB_CAL, config['id'] + '-refurb-cal'))

    def _issue_to_station(self, shift, span):
        card = self.license.issue(shift, span)
        ticket = self.root / f'passport-{shift}.json'
        self.license.export(shift, ticket)
        station_card = self.receiver.install(read(ticket))
        if station_card['passport'] != card['passport']:
            raise Refusal('archive and station passports disagree')
        return card, station_card

    def _capture_pair(self, shift, job, tick, edge, datum, flash, prefix, edge_version=1, datum_version=1):
        self.bench.ingest(shift, f'{prefix}-edge-{tick}',
                          head_record(job, 'edge', tick, edge, flash, edge_version))
        self.bench.ingest(shift, f'{prefix}-datum-{tick}',
                          head_record(job, 'datum', tick, datum, flash, datum_version))

    def _dry_window(self, shift, job, first, last):
        _, rows = self.bench.raw(shift, job)
        return extract(active_frames(rows), first, last)

    def _require(self, condition, message):
        if not condition:
            raise Refusal(message)

    # -- scenario 1: duty strategy and same-schedule comparison ---------------
    def duty(self):
        config = task_layout(DUTY_SHIFT, rush_due=1, refurb_due=4)
        self._stock_task(config)
        plan = self.duty_desk.plan(DUTY_SHIFT)

        self._require(plan['chosen_span'] == 1, 'urgent-first strategy must choose span 1')
        rush_1 = band_of(plan, 'reel-rush', 1)
        refurb_1 = band_of(plan, 'reel-refurb', 1)
        rush_2 = band_of(plan, 'reel-rush', 2)
        refurb_2 = band_of(plan, 'reel-refurb', 2)
        self._require((rush_1['jitter'], rush_1['windows']) == ('1/3', 6),
                       f'rush span1 must be 1/3 over 6 windows, got {rush_1}')
        self._require((refurb_1['jitter'], refurb_1['windows'], refurb_1['state']) ==
                      ('4', 6, 'unqualified-reel'), 'refurb span1 must be blocked at jitter 4')
        self._require((rush_2['jitter'], rush_2['windows']) == ('2/3', 3),
                       'rush span2 must be 2/3 over 3 windows')
        self._require((refurb_2['jitter'], refurb_2['windows']) == ('0', 3),
                       'refurb span2 must be zero over 3 windows')
        self._require(rush_1['state'] == 'deliverable' and rush_1['fits'] is True,
                     'rush cell-1 deadline cell must be usable on span 1')
        self._require(rush_2['state'] == 'deadline-passed', 'rush span2 window must pass cell-1 sealing')
        self._require(refurb_2['state'] == 'deliverable', 'refurb must be deliverable on span 2')

        card, station = self._issue_to_station(DUTY_SHIFT, plan['chosen_span'])
        self._require(card['span'] == 1 and card['approved'] == ['reel-rush'],
                       'span-1 passport must approve only reel-rush')

        # The urgent job is signed on its own cell-1 readings (its own job stream).
        self.bench.ingest(DUTY_SHIFT, 'duty-rush-edge-1',
                          head_record('rush', 'edge', 1, CELL_1_EDGE, 'duty-rush-shot-1'))
        self.bench.ingest(DUTY_SHIFT, 'duty-rush-datum-1',
                          head_record('rush', 'datum', 1, CELL_1_DATUM, 'duty-rush-shot-1'))
        rush_slip = self.counter.act('seal', seal_payload(DUTY_SHIFT, 'duty-rush-seal', 'rush'))
        self._require(rush_slip['outcome']['state'] == 'sealed', 'rush duty seal must succeed')
        self._require(rush_slip['outcome']['offset'] == '7',
                       f"rush cell1 offset must be 7, got {rush_slip['outcome'].get('offset')}")
        self._require([m['tick'] for m in rush_slip['outcome']['marks']] == [1], 'rush window is cell 1')

        # The other reel cannot be signed under the chosen narrow passport.
        refurb_blocked = self.counter.act('seal', seal_payload(DUTY_SHIFT, 'duty-refurb-try', 'refurb'))
        self._require(refurb_blocked['outcome']['state'] == 'unqualified-reel',
                       'refurb must be refused by the span-1 approval')

        # Same schedule, other span: refurb's own cell 1/2 readings preserve one
        # delivery at average (7+13)/2 = 10; rush would miss the cell-1 deadline.
        self._capture_pair(DUTY_SHIFT, 'refurb', 1, CELL_1_EDGE, CELL_1_DATUM,
                           'duty-refurb-shot-1', 'duty-refurb')
        self._capture_pair(DUTY_SHIFT, 'refurb', 2, CELL_2_EDGE, CELL_2_DATUM,
                           'duty-refurb-shot-2', 'duty-refurb')
        alternative_refurb = self._dry_window(DUTY_SHIFT, 'refurb', 1, 2)
        self._require(alternative_refurb['state'] == 'measured'
                      and alternative_refurb['offset'] == '10',
                       f'span-2 refurb counterfactual must measure 10, got {alternative_refurb}')
        alternative_rush = self._dry_window(DUTY_SHIFT, 'rush', 1, 2)
        self._require(alternative_rush['state'] == 'missing-capture',
                       'rush only has cell 1, so a span-2 window is not optically complete')
        candidate_wide = self.license.candidate(DUTY_SHIFT, 2)
        self._require(candidate_wide['approved'] == ['reel-refurb', 'reel-rush'],
                       'explicit span-2 verification candidate must approve both reels')
        self._require(candidate_wide['setup']['opening_viable'] == 1,
                       'span-2 opening schedule can only open refurb (rush due at cell 1)')

        return {
            'scenario': 'duty-strategy', 'shift': DUTY_SHIFT, 'policy': plan['policy'],
            'chosen_span': plan['chosen_span'],
            'calibration': {f'reel-{reel}': {s: {'jitter': band_of(plan, f'reel-{reel}', s)['jitter'],
                                                  'windows': band_of(plan, f'reel-{reel}', s)['windows'],
                                                  'state': band_of(plan, f'reel-{reel}', s)['state']}
                                            for s in (1, 2)} for reel in ('rush', 'refurb')},
            'license': {'passport': card['passport'], 'span': card['span'], 'approved': card['approved']},
            'chosen_delivery': {'job': 'rush', 'ref': 'duty-rush-seal',
                                'window': rush_slip['outcome']['window'], 'offset': rush_slip['outcome']['offset'],
                                'receipt': rush_slip},
            'chosen_blocked': {'job': 'refurb', 'outcome': refurb_blocked['outcome']},
            'other_span_comparison': {
                'span': 2,
                'schedule': [row for row in plan['comparison'] if row['span'] == 2][0],
                'refurb_projected_offset': alternative_refurb['offset'],
                'rush_optical': alternative_rush['state'],
                'explicit_candidate': {'passport': candidate_wide['passport'],
                                       'approved': candidate_wide['approved'], 'setup': candidate_wide['setup']},
            },
            'totals': self.counter.totals(DUTY_SHIFT),
        }

    # -- scenario 2: same-flash pairing acceptance on a separate license --------
    def flash(self):
        config = task_layout(FLASH_SHIFT, rush_due=4, refurb_due=4)
        self._stock_task(config)
        card, station = self._issue_to_station(FLASH_SHIFT, 1)
        self._require(card['approved'] == ['reel-rush'], 'flash acceptance uses the correctly approved span-1 rush')

        # Two bare head records at the same job/cell but different flash shots.
        self.bench.ingest(FLASH_SHIFT, 'flash-edge-first',
                          head_record('rush', 'edge', 1, CELL_1_EDGE, 'shot-edge-a'))
        self.bench.ingest(FLASH_SHIFT, 'flash-datum-first',
                          head_record('rush', 'datum', 1, CELL_1_DATUM, 'shot-datum-b'))
        held = self.counter.act('seal', seal_payload(FLASH_SHIFT, 'flash-hold', 'rush'))
        self._require(held['outcome']['state'] == 'flash-mismatch',
                       f'different flashes must produce a readable hold, got {held["outcome"]}')
        self._require(held['outcome']['ticks'] == [1], 'mismatch is at cell 1')
        self._require(self.counter.receipt(FLASH_SHIFT, 'flash-hold') == held, 'hold receipt is readable')
        self._require(held['outcome'].get('marks') is None and held['outcome']['state'] != 'sealed',
                       'a hold records no finished marks')

        # Resending the same request number replays the historical hold exactly.
        replay = self.counter.act('seal', seal_payload(FLASH_SHIFT, 'flash-hold', 'rush'))
        self._require(replay == held, 'old request number must return the historical result')

        # Complete the pairing with the edge head's flash as a new effective revision.
        self.bench.ingest(FLASH_SHIFT, 'flash-datum-repaired',
                          head_record('rush', 'datum', 1, CELL_1_DATUM, 'shot-edge-a', version=2))
        sealed = self.counter.act('seal', seal_payload(FLASH_SHIFT, 'flash-sealed', 'rush'))
        self._require(sealed['outcome']['state'] == 'sealed', 'same-flash completion must sign')
        self._require(sealed['outcome']['offset'] == '7', 'cell-1 edge-minus-datum average is 7')
        self._require(sealed['outcome']['marks'][0]['edge']['flash'] == 'shot-edge-a',
                       'sealed pair uses the common flash')
        self._require(sealed['outcome']['marks'][0]['datum']['flash'] == 'shot-edge-a',
                       'both heads must share the flash on the sealed slip')

        old_after = self.counter.receipt(FLASH_SHIFT, 'flash-hold')
        self._require(old_after['outcome']['state'] == 'flash-mismatch', 'historical hold must not migrate')
        slip_check = self.counter.verify_slip(FLASH_SHIFT, 'flash-sealed')
        self._require(slip_check['sealed'] and slip_check['agrees'], 'slip must verify against readings')
        hold_check = self.counter.verify_slip(FLASH_SHIFT, 'flash-hold')
        self._require(hold_check == {'ref': 'flash-hold', 'sealed': False, 'state': 'flash-mismatch'},
                       f'hold slip verification: {hold_check}')
        totals = self.counter.totals(FLASH_SHIFT)
        self._require(totals['outcomes'] == {'flash-mismatch': 1, 'sealed': 1}, f'totals {totals}')
        self._require(totals['marks'] == 1, 'only the sealed request counts one cell')

        return {'scenario': 'flash-pairing', 'shift': FLASH_SHIFT,
                'license': {'passport': card['passport'], 'span': 1, 'approved': card['approved']},
                'hold_ref': 'flash-hold', 'hold': held, 'hold_replay_identical': replay == held,
                'sealed_ref': 'flash-sealed', 'sealed': sealed,
                'old_request_readback': old_after, 'slip_check': slip_check, 'totals': totals}

    # -- scenario 3: legal gap, restart, pending request and continuation ------
    def gap(self):
        config = task_layout(GAP_SHIFT, rush_due=4, refurb_due=4)
        self._stock_task(config)
        plan = self.duty_desk.plan(GAP_SHIFT)
        self._require(plan['chosen_span'] == 2, 'with both deadlines at 4 the strategy picks span 2')
        card, station = self._issue_to_station(GAP_SHIFT, 2)
        self._require(card['approved'] == ['reel-refurb', 'reel-rush'], 'span-2 license approves both reels')

        # Sign the urgent job first with its own matched cell 1/2 readings.
        self._capture_pair(GAP_SHIFT, 'rush', 1, CELL_1_EDGE, CELL_1_DATUM,
                           'gap-rush-f1', 'gap-rush')
        self._capture_pair(GAP_SHIFT, 'rush', 2, CELL_2_EDGE, CELL_2_DATUM,
                           'gap-rush-f2', 'gap-rush')
        rush = self.counter.act('seal', seal_payload(GAP_SHIFT, 'gap-rush-seal', 'rush'))
        self._require(rush['outcome']['state'] == 'sealed', 'rush must seal first')
        self._require(rush['outcome']['window'] == {'first': 1, 'last': 2, 'due': 4, 'fits': True},
                       f'rush window {rush["outcome"]["window"]}')
        self._require(rush['outcome']['offset'] == '10', 'rush two-cell average is (7+13)/2 = 10')
        self._require(rush['carriage'] == 0, 'rush is signed before any carriage gap')

        # Refurb already holds matched readings at cells 1 and 2 (its own records).
        self._capture_pair(GAP_SHIFT, 'refurb', 1, CELL_1_EDGE, CELL_1_DATUM,
                           'gap-refurb-f1', 'gap-refurb')
        self._capture_pair(GAP_SHIFT, 'refurb', 2, CELL_2_EDGE, CELL_2_DATUM,
                           'gap-refurb-f2', 'gap-refurb')

        gap = self.counter.act('gap', gap_payload(GAP_SHIFT, 'gap-carriage', 1))
        self._require(gap['outcome']['state'] == 'gap-set' and gap['outcome']['offset'] == 1
                      and gap['outcome']['previous_offset'] == 0, f'gap receipt {gap}')

        # Simulate stopping and reopening the station: fresh service objects,
        # same SQLite record stream.
        restarted = CounterDesk(self.floor)
        state = restarted.state(GAP_SHIFT)
        self._require(state['offset'] == 1 and state['gap_ref'] == 'gap-carriage'
                      and state['sealed'].get('rush') == 'gap-rush-seal',
                      f'restarted state {state}')
        window_before = restarted.window(GAP_SHIFT, 'refurb')
        self._require((window_before['first'], window_before['last']) == (2, 3),
                       f'unsealed refurb window must shift one cell: {window_before}')

        # One request before cell 3 arrives: the shifted window [2,3] reuses cell 2
        # but cell 3 is missing, so the request is saved as a readable hold.
        pending = restarted.act('seal', seal_payload(GAP_SHIFT, 'gap-refurb-pending', 'refurb'))
        self._require(pending['outcome']['state'] == 'missing-capture',
                       f'pre-cell-3 request must pend: {pending["outcome"]}')
        self._require(pending['outcome']['window'] == {'first': 2, 'last': 3, 'due': 4, 'fits': True},
                       f'pending window {pending["outcome"].get("window")}')
        self._require(pending['outcome']['missing'] == [3], 'only cell 3 is missing')
        pending_readback = restarted.receipt(GAP_SHIFT, 'gap-refurb-pending')
        self._require(pending_readback == pending, 'pending receipt must read back')
        pending_replay = restarted.act('seal', seal_payload(GAP_SHIFT, 'gap-refurb-pending', 'refurb'))
        self._require(pending_replay == pending, 'pending request number replays history')

        # Cell 3 arrives as one same-flash pair (edge 22 / datum 5).
        self.bench.ingest(GAP_SHIFT, 'gap-refurb-edge-3',
                          head_record('refurb', 'edge', 3, CELL_3_EDGE, 'gap-refurb-f3'))
        self.bench.ingest(GAP_SHIFT, 'gap-refurb-datum-3',
                          head_record('refurb', 'datum', 3, CELL_3_DATUM, 'gap-refurb-f3'))
        continued = CounterDesk(self.floor).act(
            'seal', seal_payload(GAP_SHIFT, 'gap-refurb-continue', 'refurb'))
        self._require(continued['outcome']['state'] == 'sealed', 'refurb continuation must seal')
        self._require(continued['outcome']['window'] == {'first': 2, 'last': 3, 'due': 4, 'fits': True},
                       f'continuation window {continued["outcome"]["window"]}')
        self._require([m['tick'] for m in continued['outcome']['marks']] == [2, 3],
                       'new window reuses captured cell 2 and adds cell 3')
        self._require(continued['outcome']['offset'] == '15',
                       f'refurb continuation average is (13+17)/2 = 15, got {continued["outcome"].get("offset")}')
        self._require(continued['carriage'] == 1, 'continuation is under the shifted carriage')
        slip = self.counter.verify_slip(GAP_SHIFT, 'gap-refurb-continue')
        self._require(slip['sealed'] and slip['agrees'] and slip['continuous'] is True,
                       f'refurb slip verification {slip}')
        rush_slip_check = self.counter.verify_slip(GAP_SHIFT, 'gap-rush-seal')
        self._require(rush_slip_check['agrees'] and rush_slip_check['continuous'], 'rush slip stays valid')

        # Cross-check the original license, the signed first job and every earlier
        # request against fresh readbacks.
        passport_readback = self.receiver.info(GAP_SHIFT)
        archive_card = self.license.card(GAP_SHIFT)
        self._require(passport_readback['passport'] == archive_card['passport']
                      and passport_readback['span'] == 2
                      and passport_readback['approved'] == ['reel-refurb', 'reel-rush'],
                       'original span-2 license must read back unchanged')
        ticket_card = read(self.root / f'passport-{GAP_SHIFT}.json')
        self._require(ticket_card['passport'] == archive_card['passport'], 'exported ticket matches license')
        rush_readback = self.counter.receipt(GAP_SHIFT, 'gap-rush-seal')
        self._require(rush_readback == rush and rush_readback['outcome']['offset'] == '10',
                       'original rush receipt is immutable')
        gap_readback = self.counter.receipt(GAP_SHIFT, 'gap-carriage')
        self._require(gap_readback['outcome'] == gap['outcome'], 'gap request reads back')
        pending_after = self.counter.receipt(GAP_SHIFT, 'gap-refurb-pending')
        self._require(pending_after['outcome']['state'] == 'missing-capture',
                       'earlier pending request keeps its historical result after completion')

        final_state = self.counter.state(GAP_SHIFT)
        self._require(final_state['sealed'] == {'rush': 'gap-rush-seal',
                                                 'refurb': 'gap-refurb-continue'},
                       f'final sealed map {final_state["sealed"]}')
        totals = self.counter.totals(GAP_SHIFT)
        self._require(totals['outcomes'] == {'sealed': 2, 'gap-set': 1, 'missing-capture': 1},
                       f'totals {totals}')
        self._require(totals['marks'] == 4, 'only the two sealed slips count four ticks; the hold and gap count none')
        consumed = self.counter.consumed(GAP_SHIFT)
        ticks_by_job = {row['job']: row['ticks'] for row in consumed['sealed']}
        self._require(ticks_by_job == {'rush': [1, 2], 'refurb': [2, 3]}, f'consumed {ticks_by_job}')
        holds = self.counter.hold_history(GAP_SHIFT, 'refurb')['holds']
        self._require([h['ref'] for h in holds] == ['gap-refurb-pending'], f'hold history {holds}')

        return {'scenario': 'gap-field-change', 'shift': GAP_SHIFT,
                'license': {'passport': card['passport'], 'span': 2, 'approved': card['approved']},
                'rush': {'ref': 'gap-rush-seal', 'offset': '10', 'window': rush['outcome']['window'],
                         'receipt': rush_slip_check},
                'gap': {'ref': 'gap-carriage', 'receipt': gap},
                'restarted_state': state,
                'pending': {'ref': 'gap-refurb-pending', 'receipt': pending},
                'continued': {'ref': 'gap-refurb-continue', 'offset': '15',
                              'window': continued['outcome']['window'], 'slip': slip,
                              'receipt': continued},
                'readback': {'passport': passport_readback, 'rush': rush_readback,
                             'gap': gap_readback, 'pending': pending_after, 'final_state': final_state},
                'totals': totals, 'consumed': consumed, 'hold_history': holds}

    # -- combined gate --------------------------------------------------------
    def all(self):
        duty = self.duty()
        flash = self.flash()
        gap = self.gap()
        return {'ok': True, 'duty': _summary(duty), 'flash': _summary(flash), 'gap': _summary(gap)}


def _summary(doc):
    """Trim the bulky receipt bundles for the CLI top-level report."""
    if doc['scenario'] == 'duty-strategy':
        return {'chosen_span': doc['chosen_span'], 'calibration': doc['calibration'],
                'license': doc['license'], 'chosen_delivery': {
                    'job': doc['chosen_delivery']['job'], 'ref': doc['chosen_delivery']['ref'],
                    'window': doc['chosen_delivery']['window'], 'offset': doc['chosen_delivery']['offset']},
                'chosen_blocked': doc['chosen_blocked']['outcome']['state'],
                'other_span': {'span': 2, 'refurb_offset': doc['other_span_comparison']['refurb_projected_offset'],
                               'rush_schedule': next(b for b in doc['other_span_comparison']['schedule']['blocked']
                                                     if b['job'] == 'rush')},
                'totals': doc['totals']}
    if doc['scenario'] == 'flash-pairing':
        return {'license': doc['license'], 'hold': doc['hold']['outcome']['state'],
                'hold_ticks': doc['hold']['outcome'].get('ticks'),
                'replay_identical': doc['hold_replay_identical'],
                'sealed_ref': doc['sealed_ref'], 'offset': doc['sealed']['outcome']['offset'],
                'totals': doc['totals']}
    return {'license': doc['license'], 'rush_offset': doc['rush']['offset'],
            'gap_offset': doc['gap']['receipt']['outcome']['offset'],
            'pending_state': doc['pending']['receipt']['outcome']['state'],
            'continued_ref': doc['continued']['ref'], 'continued_offset': doc['continued']['offset'],
            'continued_window': doc['continued']['window'], 'totals': doc['totals'],
            'ticks_by_job': {row['job']: row['ticks'] for row in doc['consumed']['sealed']}}
