from scribegauge.archive.intake import Archive
from scribegauge.journal import Refusal
from support import Case,SHIFT,layout,page


class TestArchive(Case):
    def setUp(self):
        super().setUp()
        self.shop.catalog.register(layout())
        self.inbox = self.shop.intake

    def test_masked_slot_does_not_count_as_zero(self):
        leaf = page('rush','minimal',[0,None,'1/2'])
        summary = self.inbox.take(SHIFT,leaf)
        self.assertEqual(summary['active'],2)
        self.assertEqual(summary['masked'],1)
        branch = self.inbox.support(SHIFT,'reel-rush')['tapes'][0]
        self.assertEqual(branch['usable'],2)
        self.assertIn([1,'missing'],branch['excluded'])
        direct = self.inbox.lineage(SHIFT,'reel-rush','strip',0)
        self.assertEqual(direct['sources'][0]['reading'],'0')

    def test_duplicate_page_and_split_support(self):
        leaf = page('rush','all',list(range(8)))
        first = self.inbox.take(SHIFT,leaf)
        canonical = self.inbox.evidence(SHIFT)
        self.assertTrue(first['stored'])
        self.assertFalse(self.inbox.take(SHIFT,{**leaf,'marks':list(reversed(leaf['marks']))})['stored'])
        self.inbox.take(SHIFT,page('rush','split',[2,3],first=2))
        self.assertEqual(Archive(self.shop.proof).evidence(SHIFT),canonical)
        self.assertEqual(self.inbox.shared_delivery(SHIFT,'all','split')['positions'],[2,3])
        self.assertEqual(self.inbox.arrival_counts(SHIFT)['received'],10)

    def test_same_revision_conflict_cannot_be_repaired_by_old_mark(self):
        self.inbox.take(SHIFT,page('rush','one',[1],version=2))
        self.inbox.take(SHIFT,page('rush','other',[2],version=2))
        bad = self.inbox.evidence(SHIFT)
        self.inbox.take(SHIFT,page('rush','old',[1],version=1))
        self.assertEqual(self.inbox.evidence(SHIFT),bad)
        self.assertIn([0,'conflicting'],self.inbox.support(SHIFT,'reel-rush')['tapes'][0]['excluded'])
        self.assertTrue(self.inbox.revisions(SHIFT,'reel-rush','strip',0)['versions'][0]['conflict'])
        self.inbox.take(SHIFT,page('rush','resolved',[1],version=3))
        self.assertEqual(self.inbox.support(SHIFT,'reel-rush')['tapes'][0]['usable'],1)
        self.assertFalse(self.inbox.revisions(SHIFT,'reel-rush','strip',0)['versions'][0]['conflict'])

    def test_foreign_sources_never_modify_registered_witnesses(self):
        before = self.inbox.evidence(SHIFT)
        false_source = {**page('rush','faked',[2]),'source':'source-refurb'}
        with self.assertRaisesRegex(Refusal,'source'):
            self.inbox.take(SHIFT,false_source)
        self.assertEqual(self.inbox.pages(SHIFT)['pages'],[])
        self.assertEqual(self.inbox.evidence(SHIFT),before)
        self.assertTrue(self.inbox.take(SHIFT,page('rush','faked',[2]))['stored'])
        self.assertEqual(self.inbox.lineage(SHIFT,'reel-rush','strip',0)['sources'][0]['source'],'source-rush')

    def test_preview_does_not_write_late_correction(self):
        self.inbox.take(SHIFT,page('rush','one',[0,1,2]))
        stable = self.inbox.evidence(SHIFT)
        newer = page('rush','newer',[3],first=1,version=2)
        proposal = self.inbox.preview(SHIFT,newer)
        self.assertEqual(proposal['before'],stable['evidence'])
        self.assertFalse(proposal['same'])
        self.assertEqual(self.inbox.evidence(SHIFT),stable)
        self.inbox.take(SHIFT,newer)
        self.assertEqual(self.inbox.evidence(SHIFT)['evidence'],proposal['after'])

    def test_omission_distinguishes_source_pages_from_actual_marks(self):
        self.inbox.take(SHIFT,page('refurb','east',[0,1,2]))
        self.inbox.take(SHIFT,page('refurb','west',[1,2,3],first=1))
        self.inbox.take(SHIFT,page('refurb','duplicate',[1,2],first=1))
        both = self.inbox.leave_out(SHIFT,'duplicate')
        self.assertTrue(both['same'])
        self.assertEqual(both['changed_ticks'],[])
        unavailable = self.inbox.leave_out(SHIFT,'east')
        self.assertFalse(unavailable['same'])
        self.assertEqual(unavailable['changed_ticks'],[0])

    def test_out_of_bounds_page_is_atomic(self):
        invalid = page('rush','overflow',[0,1,2],first=6)
        before = self.inbox.evidence(SHIFT)
        with self.assertRaisesRegex(Refusal,'tick or count'):
            self.inbox.take(SHIFT,invalid)
        self.assertEqual(self.inbox.evidence(SHIFT),before)
        self.assertEqual(self.inbox.pages(SHIFT)['pages'],[])
        valid = page('rush','overflow',[0,1],first=6)
        self.assertTrue(self.inbox.take(SHIFT,valid)['stored'])
        self.assertEqual(self.inbox.support(SHIFT,'reel-rush')['tapes'][0]['usable'],2)
