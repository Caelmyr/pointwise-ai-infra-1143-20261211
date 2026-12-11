from scribegauge.journal import Refusal
from scribegauge.optical.bench import Bench
from support import Case,SHIFT,scans


class TestOptical(Case):
    def setUp(self):
        super().setUp()
        self.shop.install(2)
        self.bench = self.shop.bench
        self.frames = dict(scans('rush'))

    def test_pair_reports_exact_average_for_matched_ticks(self):
        self.shop.feed('rush',2)
        result = self.bench.actual(SHIFT,'rush',1,2)
        self.assertEqual(result['state'],'measured')
        self.assertEqual(result['offset'],'13/2')
        self.assertEqual([x['tick'] for x in result['marks']],[1,2])
        self.assertEqual(result['marks'][1]['datum']['source'],'datum-head')
        self.assertEqual(self.bench.exposure(SHIFT,'rush')['paired_flashes'],2)
        self.assertEqual(self.bench.physical_range(SHIFT,'rush')['observed'],[1,2])

    def test_source_independence_is_checked_on_admission(self):
        actual = self.frames['rush-edge-1']
        bad = {**actual,'source':'datum-head'}
        with self.assertRaisesRegex(Refusal,'instrument source'):
            self.bench.ingest(SHIFT,'edge',bad)
        self.assertEqual(self.bench.conditions(SHIFT,'rush')['seen'],[])
        self.assertTrue(self.bench.ingest(SHIFT,'edge',actual)['stored'])
        record = self.bench.flash(SHIFT,'rush',1)
        self.assertEqual(record['heads'],['edge'])
        self.assertFalse(record['complete'])

    def test_late_revision_replaces_only_same_tick_and_head(self):
        self.shop.feed('rush',2)
        original = self.bench.actual(SHIFT,'rush',1,2)
        revised = {**self.frames['rush-edge-1'],'reading':'13','version':3}
        self.bench.ingest(SHIFT,'corrected',revised)
        cold = Bench(self.shop.floor)
        after = cold.actual(SHIFT,'rush',1,2)
        self.assertEqual(after['offset'],'17/2')
        self.assertEqual(after['marks'][1],original['marks'][1])
        self.assertEqual(after['marks'][0]['datum'],original['marks'][0]['datum'])
        self.assertEqual(after['marks'][0]['edge']['version'],3)

    def test_equal_highest_revision_conflicts_and_later_resolves(self):
        self.shop.feed('rush',1)
        edge = self.frames['rush-edge-1']
        self.bench.ingest(SHIFT,'another',{**edge,'reading':88})
        self.assertFalse(self.bench.flash(SHIFT,'rush',1)['simultaneous'])
        self.assertEqual(self.bench.actual(SHIFT,'rush',1,1)['state'],'missing-capture')
        levels = self.bench.conflicts(SHIFT,'rush')['conflicts']
        self.assertEqual([(x['head'],x['version']) for x in levels],[('edge',1)])
        self.bench.ingest(SHIFT,'better',{**edge,'version':2})
        self.assertEqual(self.bench.conflicts(SHIFT,'rush')['conflicts'],[])
        self.assertEqual(self.bench.actual(SHIFT,'rush',1,1)['offset'],'7')

    def test_missing_and_asynchronous_capture_diagnostics_differ(self):
        self.shop.feed('rush',1)
        self.bench.ingest(SHIFT,'lag',{**self.frames['rush-datum-2'],'flash':'later'})
        self.bench.ingest(SHIFT,'edge',self.frames['rush-edge-2'])
        area = self.bench.coverage(SHIFT,'rush',1,4)
        self.assertEqual(area['matched'],[1])
        self.assertEqual(area['asynchronous'],[2])
        self.assertEqual(area['missing'],[3,4])
        self.assertFalse(self.bench.changes(SHIFT,'rush',1,4)['continuous'])

    def test_same_capture_ref_has_idempotent_exact_payload(self):
        head = self.frames['rush-edge-1']
        first = self.bench.ingest(SHIFT,'capture',{**head,'reading':'18/2'})
        again = self.bench.ingest(SHIFT,'capture',head)
        self.assertTrue(first['stored'])
        self.assertFalse(again['stored'])
        with self.assertRaisesRegex(Refusal,'different evidence'):
            self.bench.ingest(SHIFT,'capture',{**head,'reading':10})
        trace = self.bench.ancestry(SHIFT,'rush',1)['inputs']
        self.assertEqual([row['reading'] for row in trace],['9'])

    def test_observations_do_not_cross_job_boundary(self):
        self.shop.feed('rush',3)
        self.shop.feed('refurb',1)
        self.assertEqual(self.bench.exposure(SHIFT,'rush')['paired_flashes'],3)
        self.assertEqual(self.bench.exposure(SHIFT,'refurb')['paired_flashes'],1)
        self.assertEqual(self.bench.actual(SHIFT,'refurb',1,2)['state'],'missing-capture')
        by_head = self.bench.by_head(SHIFT,'refurb')['heads']
        self.assertEqual([x['tick'] for x in by_head['edge']],[1])
        self.assertNotIn(2,[x['tick'] for x in by_head['datum']])
