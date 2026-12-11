"""Boundary tests for the 1143 short-time triplet-window calibration.

The old band estimate pooled every mark around the global mean, so the task's
two reels (identical mean and variance) were indistinguishable and the span did
not affect the verdict.  These tests lock the repaired rule: three adjacent
equal-length non-overlapping segments per valid window, outer means define the
baseline, the middle mean is scored at its own centre, and windows are equally
weighted.
"""
from fractions import Fraction as F

from scribegauge.journal import Refusal
from scribegauge.signal.auditor import Auditor
from scribegauge.signal.noise import eligibility, triplet_windows, window_statistics
from support import Case, SHIFT, layout, page

RUSH = [0, 0, 0, 0, 2, 2, 2, 2]
REFURB = [0, 2, 0, 2, 0, 2, 0, 2]


class TestTaskTripletMetric(Case):
    """Exact values from the acceptance brief (threshold 1, minimum 2 windows)."""

    def setUp(self):
        super().setUp()
        self.shop.catalog.register(layout())
        self.audit = Auditor(self.shop.proof)
        self.shop.intake.take(SHIFT, page('rush', 'rush-task-cal', RUSH))
        self.shop.intake.take(SHIFT, page('refurb', 'refurb-task-cal', REFURB))

    def band(self, reel, span):
        return self.audit.band(SHIFT, f'reel-{reel}', span)

    def test_exact_jitter_window_counts_and_verdicts(self):
        rush_one = self.band('rush', 1)
        self.assertEqual(rush_one['jitter'], '1/3')
        self.assertEqual(rush_one['support'], 6)
        self.assertEqual(rush_one['windows'], 6)
        self.assertTrue(rush_one['qualified'])
        self.assertEqual(rush_one['reason'], 'ready')

        refurb_one = self.band('refurb', 1)
        self.assertEqual(refurb_one['jitter'], '4')
        self.assertEqual(refurb_one['support'], 6)
        self.assertFalse(refurb_one['qualified'])
        self.assertEqual(refurb_one['reason'], 'too-unstable')

        rush_two = self.band('rush', 2)
        self.assertEqual(rush_two['jitter'], '2/3')
        self.assertEqual(rush_two['support'], 3)
        self.assertTrue(rush_two['qualified'])

        refurb_two = self.band('refurb', 2)
        self.assertEqual(refurb_two['jitter'], '0')
        self.assertEqual(refurb_two['support'], 3)
        self.assertTrue(refurb_two['qualified'])

        # The narrow production band is exactly where the reels are not
        # interchangeable; the wide band smooths the cell-alternating strip.
        self.assertEqual(self.audit.eligible(SHIFT, 1)['approved'], ['reel-rush'])
        self.assertEqual(self.audit.eligible(SHIFT, 2)['approved'],
                         ['reel-refurb', 'reel-rush'])

    def test_window_geometry_coordinates_and_exact_distances(self):
        proof = self.shop.intake.evidence(SHIFT)
        rush_tape = next(b for b in proof['reels'] if b['reel'] == 'reel-rush')['tapes'][0]
        refurb_tape = next(b for b in proof['reels'] if b['reel'] == 'reel-refurb')['tapes'][0]

        narrow = triplet_windows(rush_tape, 1)
        self.assertEqual([w['start'] for w in narrow], [0, 1, 2, 3, 4, 5])
        self.assertEqual([w['distance'] for w in narrow], ['0', '0', '-1', '1', '0', '0'])
        self.assertEqual([w['squared'] for w in narrow], ['0', '0', '1', '1', '0', '0'])
        for w in narrow:
            self.assertEqual(w['middle'], [w['start'] + 1, w['start'] + 1])
            self.assertEqual(w['left'], [w['start'], w['start']])
            self.assertEqual(w['right'], [w['start'] + 2, w['start'] + 2])

        wide = triplet_windows(rush_tape, 2)
        self.assertEqual([w['start'] for w in wide], [0, 1, 2])
        self.assertEqual([w['distance'] for w in wide], ['-1', '0', '1'])
        for w in wide:
            self.assertEqual(w['middle'][0] - w['left'][0], 2)
            self.assertEqual(w['right'][0] - w['middle'][0], 2)
            self.assertEqual(w['left'][1] - w['left'][0] + 1, 2)
            self.assertEqual(w['middle'][1] - w['middle'][0] + 1, 2)
            self.assertEqual(w['right'][1] - w['right'][0] + 1, 2)

        alternating = triplet_windows(refurb_tape, 1)
        self.assertEqual(len(alternating), 6)
        self.assertEqual({w['squared'] for w in alternating}, {'4'})
        self.assertEqual(window_statistics(next(
            b for b in proof['reels'] if b['reel'] == 'reel-refurb'), 1)['jitter'], '4')

        report = self.audit.triplets(SHIFT, 'reel-rush', 2)
        self.assertEqual(report['metric'], 'triplet-mean-squared-distance')
        self.assertEqual(report['windows'], 3)
        self.assertEqual(report['jitter'], '2/3')
        self.assertTrue(report['qualified'])
        self.assertEqual([w['start'] for w in report['tapes'][0]['windows']], [0, 1, 2])

    def test_reorder_recut_and_refeed_preserve_metric_verdict_support(self):
        before_evidence = self.audit.audit(SHIFT)['evidence']
        before = {reel: {span: (self.band(reel, span)['jitter'],
                                self.band(reel, span)['support'],
                                self.band(reel, span)['qualified'],
                                self.band(reel, span)['reason'])
                         for span in (1, 2)} for reel in ('rush', 'refurb')}

        # Re-cut the same physical tape across two page identities.
        self.shop.intake.take(SHIFT, page('rush', 'rush-cut-head', RUSH[:4]))
        self.shop.intake.take(SHIFT, page('rush', 'rush-cut-tail', RUSH[4:], first=4))
        # Deliver the alternating page with its mark rows in reverse order.
        shuffled = page('refurb', 'refurb-shuffled-order', REFURB)
        shuffled['marks'].reverse()
        self.assertTrue(self.shop.intake.take(SHIFT, shuffled)['stored'])
        # Re-feed the original page identity with identical evidence.
        self.assertFalse(self.shop.intake.take(SHIFT, page('rush', 'rush-task-cal', RUSH))['stored'])

        after_audit = self.audit.audit(SHIFT)
        self.assertEqual(after_audit['evidence'], before_evidence)
        for reel in ('rush', 'refurb'):
            for span in (1, 2):
                row = self.band(reel, span)
                self.assertEqual((row['jitter'], row['support'], row['qualified'], row['reason']),
                                 before[reel][span], f'{reel} span {span} changed')

    def test_linear_drift_through_one_tape_is_invariant(self):
        before = {reel: {span: (self.band(reel, span)['jitter'],
                                self.band(reel, span)['support'],
                                self.band(reel, span)['qualified'])
                         for span in (1, 2)} for reel in ('rush', 'refurb')}
        evidence_before = self.audit.audit(SHIFT)['evidence']

        # Add a global linear slow drift (slope 1/2 per cell plus offset 1) to
        # every cell of the single rush tape as a new effective revision.
        drifted = [str(F(value) + F(at, 2) + 1) for at, value in enumerate(RUSH)]
        self.shop.intake.take(SHIFT, page('rush', 'rush-linear-drift', drifted, version=2))

        evidence_after = self.audit.audit(SHIFT)['evidence']
        self.assertNotEqual(evidence_after, evidence_before, 'the revision stream really changed')
        for reel in ('rush', 'refurb'):
            for span in (1, 2):
                row = self.band(reel, span)
                self.assertEqual((row['jitter'], row['support'], row['qualified']),
                                 before[reel][span], f'drift changed {reel} span {span}')

        # The drifted windows carry the same signed distances as the raw step.
        proof = self.shop.intake.evidence(SHIFT)
        rush_tape = next(b for b in proof['reels'] if b['reel'] == 'reel-rush')['tapes'][0]
        self.assertEqual([w['distance'] for w in triplet_windows(rush_tape, 1)],
                         ['0', '0', '-1', '1', '0', '0'])


class TestTripletSupportBoundaries(Case):
    def setUp(self):
        super().setUp()
        self.audit = Auditor(self.shop.proof)

    def _load_task(self, **layout_kw):
        self.shop.catalog.register(layout(**layout_kw))
        self.shop.intake.take(SHIFT, page('rush', 'rush-cal', RUSH))
        self.shop.intake.take(SHIFT, page('refurb', 'refurb-cal', REFURB))

    def test_fewer_than_minimum_windows_is_insufficient_support(self):
        self._load_task(minimum=7)
        row = self.audit.band(SHIFT, 'reel-rush', 1)
        self.assertEqual(row['support'], 6)
        self.assertEqual(row['jitter'], '1/3')
        self.assertFalse(row['qualified'])
        self.assertEqual(row['reason'], 'insufficient-support')
        self.assertEqual(self.audit.band(SHIFT, 'reel-rush', 2)['reason'], 'insufficient-support')

    def test_threshold_boundary_is_inclusive_for_exact_fraction(self):
        name = 'threshold-shift'
        self.shop.catalog.register(layout(name=name, threshold='1/3'))
        self.shop.intake.take(name, page('rush', 'rush-cal', RUSH))
        audit = Auditor(self.shop.proof)
        at_boundary = audit.band(name, 'reel-rush', 1)
        self.assertEqual(at_boundary['jitter'], '1/3')
        self.assertTrue(at_boundary['qualified'])
        self.assertEqual(at_boundary['reason'], 'ready')
        # A stricter cap rejects the same exact statistic.
        self.shop.catalog.register(layout(name='strict-shift', threshold='1/4'))
        self.shop.intake.take('strict-shift', page('rush', 'rush-cal', RUSH))
        stricter = Auditor(self.shop.proof).band('strict-shift', 'reel-rush', 1)
        self.assertFalse(stricter['qualified'])
        self.assertEqual(stricter['reason'], 'too-unstable')

    def test_minimum_at_window_count_boundary_accepts(self):
        self._load_task(minimum=3)
        self.assertTrue(self.audit.band(SHIFT, 'reel-rush', 2)['qualified'])
        self.assertEqual(self.audit.band(SHIFT, 'reel-refurb', 2)['reason'], 'ready')

    def test_empty_evidence_still_reports_missing_support(self):
        self.shop.catalog.register(layout())
        row = self.audit.band(SHIFT, 'reel-rush', 1)
        self.assertIsNone(row['jitter'])
        self.assertEqual(row['support'], 0)
        self.assertFalse(row['qualified'])
        self.assertEqual(row['reason'], 'missing-support')

    def test_masked_cell_splits_runs_and_never_stitches(self):
        self.shop.catalog.register(layout())
        self.shop.intake.take(SHIFT, page('rush', 'rush-masked', [0, 0, 0, 0, None, 2, 2, 2]))
        coverage = self.audit.gaps(SHIFT, 'reel-rush')['coverage'][0]['segments']
        self.assertEqual([r['first'] for r in coverage], [0, 5])
        self.assertEqual([r['last'] for r in coverage], [3, 7])

        row_one = self.audit.band(SHIFT, 'reel-rush', 1)
        self.assertEqual(row_one['support'], 3)  # two flat windows in 0..3 + one in 5..7
        self.assertEqual(row_one['jitter'], '0')
        self.assertTrue(row_one['qualified'])

        row_two = self.audit.band(SHIFT, 'reel-rush', 2)
        self.assertEqual(row_two['support'], 0)
        self.assertIsNone(row_two['jitter'])
        self.assertEqual(row_two['reason'], 'missing-support')
        missing = self.shop.intake.missing(SHIFT)['missing']
        self.assertIn({'reel': 'reel-rush', 'tape': 'strip', 'tick': 4, 'cause': 'missing'}, missing)

    def test_same_revision_conflict_excludes_cell_like_a_gap(self):
        self.shop.catalog.register(layout())
        self.shop.intake.take(SHIFT, page('rush', 'rush-base', RUSH))
        conflicting = page('rush', 'rush-clash', [0, 0, 0, 0, 9, 2, 2, 2])
        self.shop.intake.take(SHIFT, conflicting)
        excluded = self.shop.intake.support(SHIFT, 'reel-rush')['tapes'][0]['excluded']
        self.assertIn([4, 'conflicting'], excluded)

        row_one = self.audit.band(SHIFT, 'reel-rush', 1)
        self.assertEqual(row_one['support'], 3)
        # Resolving the highest revision restores the full six windows.
        self.shop.intake.take(SHIFT, page('rush', 'rush-resolved', [2], first=4, version=3))
        resolved = self.audit.band(SHIFT, 'reel-rush', 1)
        self.assertEqual(resolved['support'], 6)
        self.assertEqual(resolved['jitter'], '1/3')
        self.assertTrue(resolved['qualified'])

    def test_windows_pool_equal_weight_across_physical_tapes(self):
        config = layout()
        config['reels'][0]['tapes'].append(
            {'id': 'strip-second', 'source': 'source-rush-second', 'first': 0, 'last': 7})
        self.shop.catalog.register(config)
        self.shop.intake.take(SHIFT, page('rush', 'rush-tape-a', RUSH))
        second = page('rush', 'rush-tape-b', [2] * 8)
        second['tape'] = 'strip-second'
        second['source'] = 'source-rush-second'
        self.shop.intake.take(SHIFT, second)

        report = self.audit.triplets(SHIFT, 'reel-rush', 1)
        self.assertEqual([tape['tape'] for tape in report['tapes']], ['strip', 'strip-second'])
        self.assertEqual([tape['source'] for tape in report['tapes']],
                         ['source-rush', 'source-rush-second'])
        self.assertEqual([tape['windows'].__len__() for tape in report['tapes']], [6, 6])
        # Rush tape MSD 1/3 and flat second tape 0, equal window weight: (2 + 0)/12 = 1/6.
        self.assertEqual(report['windows'], 12)
        self.assertEqual(report['jitter'], '1/6')
        self.assertTrue(report['qualified'])

    def test_unknown_span_is_rejected_by_triplet_report(self):
        self.shop.catalog.register(layout())
        with self.assertRaisesRegex(Refusal, 'unregistered'):
            self.audit.triplets(SHIFT, 'reel-rush', 3)

    def test_eligibility_helper_marks_exact_threshold_equality(self):
        branch = {'reel': 'x', 'tapes': [{'tape': 't', 'source': 's', 'marks': [
            [0, 1, '0'], [1, 1, '0'], [2, 1, '0'],
            [3, 1, '2'], [4, 1, '2'], [5, 1, '2']]}]}
        boundary = eligibility(branch, 1, F('1/2'), 2)
        self.assertEqual(boundary['jitter'], '1/2')
        self.assertTrue(boundary['qualified'])
        below = eligibility(branch, 1, F('1/4'), 2)
        self.assertFalse(below['qualified'])
        self.assertEqual(below['reason'], 'too-unstable')
        short = eligibility(branch, 2, F(1), 2)  # six cells = exactly one triplet window
        self.assertEqual(short['support'], 1)
        self.assertEqual(short['reason'], 'insufficient-support')
