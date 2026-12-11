"""End-to-end boundary tests for the 1143 duty / flash / gap chain.

These drive the same public services (Catalog, Archive, Release, Bench,
CounterDesk) that the CLI and HTTP server use, with the exact readings and
request numbers from the acceptance brief.
"""
import json
from contextlib import redirect_stdout
from io import StringIO
from threading import Thread
from urllib.request import Request, urlopen

from scribegauge.__main__ import main
from scribegauge.http import server
from scribegauge.workshop.acceptance import (
    DUTY_SHIFT, FLASH_SHIFT, GAP_SHIFT, RUSH_CAL, REFURB_CAL, Acceptance,
    calibration_page, task_layout,
)
from support import Case


class TestDutyStrategyChain(Case):
    def test_chosen_narrow_span_delivers_urgent_rush_and_compares_wide(self):
        report = Acceptance(self.root).duty()
        self.assertEqual(report['chosen_span'], 1)
        self.assertEqual(report['policy'], 'urgent-first')

        cal = report['calibration']
        self.assertEqual(cal['reel-rush'][1],
                         {'jitter': '1/3', 'windows': 6, 'state': 'deliverable'})
        self.assertEqual(cal['reel-refurb'][1],
                         {'jitter': '4', 'windows': 6, 'state': 'unqualified-reel'})
        self.assertEqual(cal['reel-rush'][2]['state'], 'deadline-passed')
        self.assertEqual(cal['reel-refurb'][2]['state'], 'deliverable')

        license_doc = report['license']
        self.assertEqual(license_doc['span'], 1)
        self.assertEqual(license_doc['approved'], ['reel-rush'])

        delivery = report['chosen_delivery']
        self.assertEqual(delivery['job'], 'rush')
        self.assertEqual(delivery['ref'], 'duty-rush-seal')
        self.assertEqual(delivery['window'], {'first': 1, 'last': 1, 'due': 1, 'fits': True})
        self.assertEqual(delivery['offset'], '7')
        self.assertEqual(delivery['receipt']['outcome']['state'], 'sealed')

        self.assertEqual(report['chosen_blocked']['outcome']['state'], 'unqualified-reel')

        other = report['other_span_comparison']
        self.assertEqual(other['span'], 2)
        self.assertEqual(other['refurb_projected_offset'], '10')
        self.assertEqual(other['rush_optical'], 'missing-capture')
        blocked_rush = next(b for b in other['schedule']['blocked'] if b['job'] == 'rush')
        self.assertEqual(blocked_rush['state'], 'deadline-passed')
        self.assertEqual(other['explicit_candidate']['approved'], ['reel-refurb', 'reel-rush'])
        self.assertEqual(other['explicit_candidate']['setup']['opening_viable'], 1)

        # The urgent slip verifies against the stored per-cell readings.
        desk = Acceptance(self.root).counter
        check = desk.verify_slip(DUTY_SHIFT, 'duty-rush-seal')
        self.assertTrue(check['sealed'] and check['agrees'])
        self.assertTrue(check['continuous'])


class TestFlashPairingChain(Case):
    def test_different_flashes_hold_then_same_flash_new_ref_seals(self):
        acc = Acceptance(self.root)
        report = acc.flash()

        self.assertEqual(report['hold']['outcome']['state'], 'flash-mismatch')
        self.assertEqual(report['hold']['outcome']['ticks'], [1])
        self.assertTrue(report['hold_replay_identical'])
        self.assertEqual(report['sealed_ref'], 'flash-sealed')
        self.assertEqual(report['sealed']['outcome']['offset'], '7')
        self.assertEqual(report['totals']['outcomes'],
                         {'flash-mismatch': 1, 'sealed': 1})
        self.assertEqual(report['totals']['marks'], 1)

        hold = acc.counter.receipt(FLASH_SHIFT, 'flash-hold')
        self.assertEqual(hold['outcome']['state'], 'flash-mismatch')
        self.assertEqual([p['tick'] for p in hold['outcome']['pairs']], [1])
        self.assertFalse(hold['outcome']['pairs'][0]['same_flash'])
        # Resending through the service returns the historical hold object.
        replay = acc.counter.act('seal', {'shift': FLASH_SHIFT, 'ref': 'flash-hold', 'job': 'rush'})
        self.assertEqual(replay, hold)
        # The completed slip carries one common flash on both heads.
        sealed = acc.counter.receipt(FLASH_SHIFT, 'flash-sealed')
        pair = sealed['outcome']['marks'][0]
        self.assertEqual(pair['edge']['flash'], pair['datum']['flash'], 'shot-edge-a')
        self.assertEqual(acc.counter.verify_slip(FLASH_SHIFT, 'flash-sealed')['agrees'], True)

    def test_http_post_seal_surfaces_historical_flash_hold(self):
        acc = Acceptance(self.root)
        acc.flash()
        with server(str(acc.floor), port=0) as httpd:
            thread = Thread(target=httpd.serve_forever, kwargs={'poll_interval': .005})
            thread.start()
            try:
                payload = json.dumps({'shift': FLASH_SHIFT, 'ref': 'flash-hold', 'job': 'rush'}).encode()
                request = Request(f'http://127.0.0.1:{httpd.server_port}/seal', data=payload,
                                  headers={'Content-Type': 'application/json'})
                with urlopen(request, timeout=3) as response:
                    posted = json.load(response)
                self.assertEqual(posted['outcome']['state'], 'flash-mismatch')
                with urlopen(f'http://127.0.0.1:{httpd.server_port}/receipt/{FLASH_SHIFT}/flash-sealed',
                             timeout=3) as response:
                    receipt = json.load(response)
                self.assertEqual(receipt['outcome']['offset'], '7')
                with urlopen(f'http://127.0.0.1:{httpd.server_port}/station/{FLASH_SHIFT}',
                             timeout=3) as response:
                    station = json.load(response)
                self.assertEqual(station['sealed'], {'rush': 'flash-sealed'})
            finally:
                httpd.shutdown()
                thread.join(timeout=2)


class TestGapFieldChangeChain(Case):
    def test_gap_restart_pending_then_cell_three_continuation(self):
        acc = Acceptance(self.root)
        report = acc.gap()

        self.assertEqual(report['license']['span'], 2)
        self.assertEqual(report['license']['approved'], ['reel-refurb', 'reel-rush'])
        self.assertEqual(report['rush']['offset'], '10')
        self.assertEqual(report['gap']['receipt']['outcome']['offset'], 1)
        self.assertEqual(report['pending']['receipt']['outcome']['state'], 'missing-capture')
        self.assertEqual(report['continued']['ref'], 'gap-refurb-continue')
        self.assertEqual(report['continued']['offset'], '15')
        self.assertEqual(report['continued']['window'],
                         {'first': 2, 'last': 3, 'due': 4, 'fits': True})
        ticks_by_job = {row['job']: row['ticks'] for row in report['consumed']['sealed']}
        self.assertEqual(ticks_by_job, {'rush': [1, 2], 'refurb': [2, 3]})
        self.assertEqual(report['totals']['outcomes'],
                         {'sealed': 2, 'gap-set': 1, 'missing-capture': 1})
        self.assertEqual(report['totals']['marks'], 4)

        # The pending request was recorded before cell 3 existed: its stored
        # outcome names exactly cell 3 as missing and the shifted window [2,3].
        pending = acc.counter.receipt(GAP_SHIFT, 'gap-refurb-pending')
        self.assertEqual(pending['outcome']['window'],
                         {'first': 2, 'last': 3, 'due': 4, 'fits': True})
        self.assertEqual(pending['outcome']['missing'], [3])
        self.assertEqual(pending['carriage'], 1)
        # Re-sending the pending request number still returns the history.
        replay = acc.counter.act('seal', {'shift': GAP_SHIFT,
                                          'ref': 'gap-refurb-pending', 'job': 'refurb'})
        self.assertEqual(replay, pending)

        continued = acc.counter.receipt(GAP_SHIFT, 'gap-refurb-continue')
        self.assertEqual(continued['outcome']['offset'], '15')
        self.assertEqual([m['tick'] for m in continued['outcome']['marks']], [2, 3])
        self.assertEqual([m['edge']['reading'] for m in continued['outcome']['marks']],
                         ['18', '22'])
        self.assertEqual([m['datum']['reading'] for m in continued['outcome']['marks']],
                         ['5', '5'])
        # Cell 3 pair shares one flash; the reused cell 2 keeps its own flash.
        self.assertEqual(continued['outcome']['marks'][1]['edge']['flash'],
                         continued['outcome']['marks'][1]['datum']['flash'])
        self.assertNotEqual(continued['outcome']['marks'][0]['edge']['flash'],
                            continued['outcome']['marks'][1]['edge']['flash'])
        slip = acc.counter.verify_slip(GAP_SHIFT, 'gap-refurb-continue')
        self.assertTrue(slip['sealed'] and slip['agrees'] and slip['continuous'])

        # Original license, first signed job and earlier requests read back.
        passport = acc.receiver.info(GAP_SHIFT)
        self.assertEqual(passport['passport'], acc.license.card(GAP_SHIFT)['passport'])
        self.assertEqual(passport['span'], 2)
        rush = acc.counter.receipt(GAP_SHIFT, 'gap-rush-seal')
        self.assertEqual(rush['outcome']['offset'], '10')
        self.assertEqual(rush['outcome']['window']['first'], 1)
        self.assertEqual(rush['carriage'], 0)
        gap = acc.counter.receipt(GAP_SHIFT, 'gap-carriage')
        self.assertEqual(gap['outcome']['offset'], 1)
        state = acc.counter.state(GAP_SHIFT)
        self.assertEqual(state['offset'], 1)
        self.assertEqual(state['sealed'],
                         {'rush': 'gap-rush-seal', 'refurb': 'gap-refurb-continue'})
        holds = acc.counter.hold_history(GAP_SHIFT, 'refurb')['holds']
        self.assertEqual([h['ref'] for h in holds], ['gap-refurb-pending'])

    def test_http_gap_and_pending_request_via_station(self):
        # Re-enact the gap chain through HTTP for the request/readback surface.
        acc = Acceptance(self.root)
        config = task_layout(GAP_SHIFT, rush_due=4, refurb_due=4)
        acc.catalog.register(config)
        acc.intake.take(GAP_SHIFT, calibration_page('rush', RUSH_CAL, 'http-rush-cal'))
        acc.intake.take(GAP_SHIFT, calibration_page('refurb', REFURB_CAL, 'http-refurb-cal'))
        acc._issue_to_station(GAP_SHIFT, 2)
        acc._capture_pair(GAP_SHIFT, 'rush', 1, 10, 3, 'h-rush-f1', 'h-rush')
        acc._capture_pair(GAP_SHIFT, 'rush', 2, 18, 5, 'h-rush-f2', 'h-rush')
        with server(str(acc.floor), port=0) as httpd:
            thread = Thread(target=httpd.serve_forever, kwargs={'poll_interval': .005})
            thread.start()
            base = f'http://127.0.0.1:{httpd.server_port}'

            def post(route, body):
                request = Request(base + route, data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
                with urlopen(request, timeout=3) as response:
                    return json.load(response)

            def get(route):
                with urlopen(base + route, timeout=3) as response:
                    return json.load(response)

            try:
                rush = post('/seal', {'shift': GAP_SHIFT, 'ref': 'http-rush-seal', 'job': 'rush'})
                self.assertEqual(rush['outcome']['offset'], '10')
                acc._capture_pair(GAP_SHIFT, 'refurb', 1, 10, 3, 'h-ref-f1', 'h-ref')
                acc._capture_pair(GAP_SHIFT, 'refurb', 2, 18, 5, 'h-ref-f2', 'h-ref')
                gap = post('/gap', {'shift': GAP_SHIFT, 'ref': 'http-gap', 'count': 1})
                self.assertEqual(gap['outcome']['offset'], 1)
                pending = post('/seal', {'shift': GAP_SHIFT, 'ref': 'http-ref-pending', 'job': 'refurb'})
                self.assertEqual(pending['outcome']['state'], 'missing-capture')
                self.assertEqual(pending['outcome']['window']['first'], 2)
                # The same request number over HTTP replays the hold.
                again = post('/seal', {'shift': GAP_SHIFT, 'ref': 'http-ref-pending', 'job': 'refurb'})
                self.assertEqual(again, pending)
                acc.bench.ingest(GAP_SHIFT, 'h-ref-edge-3', {
                    'job': 'refurb', 'head': 'edge', 'source': 'edge-head', 'tick': 3,
                    'flash': 'h-ref-f3', 'version': 1, 'reading': 22})
                acc.bench.ingest(GAP_SHIFT, 'h-ref-datum-3', {
                    'job': 'refurb', 'head': 'datum', 'source': 'datum-head', 'tick': 3,
                    'flash': 'h-ref-f3', 'version': 1, 'reading': 5})
                done = post('/seal', {'shift': GAP_SHIFT, 'ref': 'http-ref-done', 'job': 'refurb'})
                self.assertEqual(done['outcome']['state'], 'sealed')
                self.assertEqual(done['outcome']['offset'], '15')
                window = get(f'/window/{GAP_SHIFT}/refurb')
                self.assertEqual((window['first'], window['last']), (2, 3))
                receipt = get(f'/receipt/{GAP_SHIFT}/http-ref-pending')
                self.assertEqual(receipt['outcome']['state'], 'missing-capture')
                station = get(f'/station/{GAP_SHIFT}')
                self.assertEqual(station['sealed']['refurb'], 'http-ref-done')
            finally:
                httpd.shutdown()
                thread.join(timeout=2)


class TestAcceptanceCliGate(Case):
    def test_cli_acceptance_command_returns_ok_report(self):
        output = StringIO()
        with redirect_stdout(output):
            code = main(['--room', str(self.root), 'acceptance'])
        self.assertEqual(code, 0, output.getvalue())
        report = json.loads(output.getvalue().splitlines()[-1])
        self.assertTrue(report['ok'])
        self.assertEqual(report['duty']['chosen_span'], 1)
        self.assertEqual(report['flash']['hold'], 'flash-mismatch')
        self.assertEqual(report['gap']['continued_offset'], '15')

    def test_cli_duty_plan_and_triplets_commands(self):
        acc = Acceptance(self.root)
        acc.duty()
        output = StringIO()
        with redirect_stdout(output):
            code = main(['--room', str(acc.proof), 'duty-plan', DUTY_SHIFT])
        self.assertEqual(code, 0, output.getvalue())
        plan = json.loads(output.getvalue().strip())
        self.assertEqual(plan['chosen_span'], 1)
        output2 = StringIO()
        with redirect_stdout(output2):
            code2 = main(['--room', str(acc.proof), 'triplets', DUTY_SHIFT, 'reel-refurb', '1'])
        self.assertEqual(code2, 0, output2.getvalue())
        triplets = json.loads(output2.getvalue().strip())
        self.assertEqual(triplets['windows'], 6)
        self.assertEqual(triplets['jitter'], '4')
        self.assertFalse(triplets['qualified'])

        # The same strategy plan is readable over HTTP from the archive room.
        with server(str(acc.proof), port=0) as httpd:
            thread = Thread(target=httpd.serve_forever, kwargs={'poll_interval': .005})
            thread.start()
            try:
                with urlopen(f'http://127.0.0.1:{httpd.server_port}/duty/{DUTY_SHIFT}',
                             timeout=3) as response:
                    over_http = json.load(response)
                self.assertEqual(over_http['chosen_span'], 1)
                self.assertEqual(over_http['comparison'][0]['deliverable'], ['rush'])
                with urlopen(f'http://127.0.0.1:{httpd.server_port}/audit/{DUTY_SHIFT}',
                             timeout=3) as response:
                    audit = json.load(response)
                bands = {(r['reel'], b['span']): b for r in audit['reels'] for b in r['bands']}
                self.assertEqual(bands[('reel-refurb', 1)]['jitter'], '4')
            finally:
                httpd.shutdown()
                thread.join(timeout=2)
