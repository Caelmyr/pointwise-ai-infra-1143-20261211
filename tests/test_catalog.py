from scribegauge.catalog.desk import Catalog
from scribegauge.journal import Refusal
from support import Case,SHIFT,layout


class TestCatalog(Case):
    def test_reordered_catalog_replays_and_canonicalizes_rationals(self):
        first = layout(spans=(2,1,2),threshold='2/4')
        second = layout(spans=(1,2),threshold='1/2')
        second['reels'].reverse()
        second['jobs'].reverse()
        seen = self.shop.catalog.register(first)
        replay = Catalog(self.shop.proof).register(second)
        self.assertTrue(seen['stored'])
        self.assertFalse(replay['stored'])
        self.assertEqual(seen['layout'],replay['layout'])
        self.assertEqual(self.shop.catalog.layout(SHIFT)['threshold'],'1/2')

    def test_invalid_tape_source_creates_no_catalog(self):
        proposed = layout()
        reel = proposed['reels'][0]
        alias = {**reel['tapes'][0],'id':'another'}
        reel['tapes'].append(alias)
        with self.assertRaisesRegex(Refusal,'independent'):
            self.shop.catalog.register(proposed)
        self.assertEqual(self.shop.catalog.shifts(),[])
        reel['tapes'][1]['source'] = 'other-source'
        self.assertTrue(self.shop.catalog.register(proposed)['stored'])
        self.assertEqual(len(self.shop.catalog.witnesses(SHIFT,'reel-rush')['available']),2)

    def test_frozen_shift_preserves_witness_coordinates(self):
        stable = layout()
        self.shop.catalog.register(stable)
        altered = layout()
        altered['reels'][0]['tapes'][0]['last'] = 8
        with self.assertRaisesRegex(Refusal,'different evidence'):
            self.shop.catalog.register(altered)
        record = self.shop.catalog.witness(SHIFT,'reel-rush','strip')
        self.assertEqual(record['first'],0)
        self.assertEqual(record['last'],7)
        self.assertEqual(record['source'],'source-rush')

    def test_schedule_deadline_is_inclusive(self):
        configured = layout()
        configured['jobs'][0]['due'] = 1
        self.shop.catalog.register(configured)
        fits = self.shop.catalog.schedule_fit(SHIFT,1)
        self.assertIn({'job':'rush','slack':0},fits['fits'])
        wide = self.shop.catalog.schedule_fit(SHIFT,2)
        self.assertEqual(wide['late'],[{'job':'rush','extra':1}])
        windows = self.shop.catalog.calendar(SHIFT)['by_job']
        short_job = next(job for job in windows if job['id']=='rush')
        self.assertEqual([row['fits'] for row in short_job['options']],[True,False])

    def test_tape_budget_uses_closed_physical_window(self):
        config = layout(minimum=3)
        config['reels'][0]['tapes'][0]['first'] = 2
        self.shop.catalog.register(config)
        budget = self.shop.catalog.tape_budget(SHIFT,'reel-rush',2)
        self.assertEqual(budget['tapes'],[{'tape':'strip','positions':6,'possible_windows':1}])
        self.assertFalse(budget['can_support'])
        short = self.shop.catalog.tape_budget(SHIFT,'reel-rush',1)
        self.assertTrue(short['can_support'])
        with self.assertRaisesRegex(Refusal,'unregistered'):
            self.shop.catalog.tape_budget(SHIFT,'reel-rush',4)

    def test_same_reel_deadline_intersections_keep_job_identity(self):
        config = layout()
        config['jobs'][1]['first'] = 4
        config['jobs'][1]['reel'] = 'reel-rush'
        self.shop.catalog.register(config)
        self.assertEqual(self.shop.catalog.conflicts(SHIFT)['overlaps'],[
            {'reel':'reel-rush','jobs':['refurb','rush'],'common':[4,4]}])
        self.assertEqual(self.shop.catalog.uncovered_reels(SHIFT)['without_jobs'],['reel-refurb'])
        self.assertEqual(self.shop.catalog.remaining(SHIFT,'refurb',4)['ticks_left'],0)

    def test_shift_comparison_retains_own_archive_scope(self):
        original = layout()
        updated = layout(name='twilight',threshold='5/4')
        updated['jobs'][0]['due'] = 3
        self.shop.catalog.register(original)
        self.shop.catalog.register(updated)
        compared = self.shop.catalog.compare(SHIFT,'twilight')
        self.assertEqual(compared['displaced'],['rush'])
        self.assertEqual(compared['threshold_delta'],'1/4')
        self.assertEqual(compared['only_right'],[])
        self.assertEqual(self.shop.catalog.job(SHIFT,'rush')['due'],4)
