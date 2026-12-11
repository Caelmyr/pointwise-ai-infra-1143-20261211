from scribegauge.journal import Refusal
from scribegauge.signal.auditor import Auditor
from scribegauge.signal.noise import runs,tape_summary
from support import Case,SHIFT,layout,page


class TestSignal(Case):
    def setUp(self):
        super().setUp()
        self.shop.catalog.register(layout())
        self.audit = Auditor(self.shop.proof)

    def test_flat_ordinary_reels_clear_both_widths(self):
        for reel in ('rush','refurb'):
            self.set_marks(reel,[2]*8)
        report = self.audit.audit(SHIFT)
        self.assertEqual(report['limit'],'1')
        self.assertEqual(self.audit.eligible(SHIFT,1)['approved'],['reel-refurb','reel-rush'])
        self.assertEqual(self.audit.eligible(SHIFT,2)['approved'],['reel-refurb','reel-rush'])
        margin = self.audit.threshold_check(SHIFT,'reel-rush',1)
        self.assertEqual(margin['margin'],'1')
        self.assertEqual(margin['evidence'],report['evidence'])

    def test_report_distinguishes_empty_evidence_from_zero_jitter(self):
        row = self.audit.band(SHIFT,'reel-rush',1)
        self.assertIsNone(row['jitter'])
        self.assertFalse(row['qualified'])
        self.assertEqual(row['support'],0)
        self.assertEqual(row['reason'],'missing-support')
        self.set_marks('rush',[0]*8)
        actual = self.audit.band(SHIFT,'reel-rush',1)
        self.assertEqual(actual['jitter'],'0')
        self.assertTrue(actual['qualified'])

    def test_fractional_legacy_summary_is_separate_from_band_estimate(self):
        data = {'tape':'tape','marks':[[1,1,'1/3'],[2,1,'2/3'],[3,1,'1']]}
        row = tape_summary(data)
        self.assertEqual(row['mean'],'2/3')
        self.assertEqual(row['spread'],'2/27')
        self.assertEqual(row['extrema'],['1/3','1'])
        self.assertEqual(row['n'],3)
        self.assertIsNone(tape_summary({'tape':'empty','marks':[]})['spread'])

    def test_contiguous_segments_never_compact_masked_positions(self):
        self.set_marks('rush',[0,0,None,0,0,None,0,0])
        covers = self.audit.gaps(SHIFT,'reel-rush')['coverage']
        self.assertEqual([r['first'] for r in covers[0]['segments']],[0,3,6])
        self.assertEqual([r['last'] for r in covers[0]['segments']],[1,4,7])
        opportunities = self.audit.runs_by_source(SHIFT,'reel-rush',1)
        self.assertEqual(opportunities['possible_windows'],0)
        self.shop.intake.take(SHIFT,page('rush','restored',[0],first=2,version=2))
        self.assertEqual(self.audit.runs_by_source(SHIFT,'reel-rush',1)['possible_windows'],3)

    def test_scan_coordinate_ranges_preserve_real_fractional_readings(self):
        tape = {'marks':[[0,1,'1/2'],[1,1,'0'],[4,3,'-1/3']]}
        segments = list(runs(tape))
        self.assertEqual(len(segments),2)
        self.assertEqual([at for at,_ in segments[0]],[0,1])
        self.assertEqual([str(v) for _,v in segments[0]],['1/2','0'])
        self.assertEqual(str(segments[1][0][1]),'-1/3')
        self.assertEqual(list(runs({'marks':[]})),[])

    def test_repartition_does_not_change_legacy_diagnostic(self):
        self.set_marks('rush',[1]*8)
        original = self.audit.audit(SHIFT)
        self.shop.intake.take(SHIFT,page('rush','replayed',[1,1,1],first=4))
        self.assertEqual(self.audit.audit(SHIFT),original)
        grouped = self.audit.readiness(SHIFT)
        self.assertEqual(grouped['evidence'],original['evidence'])
        self.assertTrue(all(row['reels']==['reel-rush'] for row in grouped['options']))
        self.assertEqual(self.audit.usable_cutoffs(SHIFT,'reel-rush')['qualified'],[1,2])

    def test_unknown_span_does_not_get_implicitly_calibrated(self):
        self.set_marks('rush',[0]*8)
        with self.assertRaisesRegex(Refusal,'unknown'):
            self.audit.band(SHIFT,'reel-rush',3)
        with self.assertRaisesRegex(Refusal,'unregistered'):
            self.audit.runs_by_source(SHIFT,'reel-rush',3)
        recorded = self.audit.clearance_curve(SHIFT,'reel-rush')
        self.assertEqual([r['span'] for r in recorded['readings']],[1,2])
        self.assertTrue(all(row['qualified'] for row in recorded['readings']))
