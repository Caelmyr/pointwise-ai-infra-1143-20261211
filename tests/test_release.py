from scribegauge.journal import Refusal,read
from scribegauge.release.office import Release
from support import Case,SHIFT,layout,page


class TestRelease(Case):
    def test_local_candidate_never_issues_a_second_pass(self):
        self.shop.stock()
        desk = self.shop.license
        candidate = desk.candidate(SHIFT,2)
        self.assertFalse(candidate['issued'])
        self.assertEqual(desk.pending(),[{'shift':SHIFT,'available_spans':[1,2]}])
        self.assertTrue(desk.issue(SHIFT,1)['installed'])
        with self.assertRaisesRegex(Refusal,'different evidence'):
            desk.issue(SHIFT,2)
        self.assertEqual(desk.info(SHIFT)['span'],1)
        self.assertEqual(desk.pending(),[])

    def test_export_install_and_replay_are_portable(self):
        issued = self.shop.install(2)
        floor = Release(self.shop.floor)
        reopened = floor.install(read(self.shop.ticket))
        self.assertFalse(reopened['installed'])
        self.assertEqual(reopened['passport'],issued['passport'])
        self.assertEqual(floor.info(SHIFT)['setup']['opening_viable'],2)
        self.assertTrue(floor.compare(SHIFT,self.shop.ticket)['same'])
        self.assertNotEqual(self.shop.license.journal.path,floor.journal.path)

    def test_changed_approvals_cannot_be_installed(self):
        self.shop.stock()
        self.shop.license.issue(SHIFT,2)
        ticket = self.shop.license.card(SHIFT)
        corrupt = {**ticket,'approved':['reel-rush']}
        with self.assertRaisesRegex(Refusal,'fingerprint'):
            self.shop.receiver.install(corrupt)
        self.assertEqual(self.shop.receiver.issued(),[])
        self.assertEqual(self.shop.receiver.install(ticket)['approved'],['reel-refurb','reel-rush'])
        self.assertEqual(self.shop.receiver.card(SHIFT),ticket)

    def test_conflicting_external_export_is_untouched(self):
        self.shop.stock()
        self.shop.license.issue(SHIFT,2)
        old = {'template':{'destination':'upstream'}}
        destination = self.json_file('protected.json',old)
        with self.assertRaisesRegex(Refusal,'different passport'):
            self.shop.license.export(SHIFT,destination)
        self.assertEqual(read(destination),old)
        good = self.shop.license.export(SHIFT,self.shop.ticket)
        self.assertEqual(self.shop.license.export(SHIFT,self.shop.ticket),good)
        self.assertTrue(self.shop.license.compare(SHIFT,self.shop.ticket)['same'])

    def test_evidence_refinement_keeps_an_installed_passport(self):
        self.shop.install(2)
        before = self.shop.license.card(SHIFT)
        updated = page('rush','correction',[2],first=3,version=2)
        self.shop.intake.take(SHIFT,updated)
        after = self.shop.license.current(SHIFT)
        self.assertFalse(after['still_same'])
        self.assertEqual(after['passport'],before['passport'])
        self.assertEqual(self.shop.receiver.card(SHIFT),before)
        self.assertEqual(read(self.shop.ticket),before)

    def test_receiving_catalog_dimension_is_immutable(self):
        self.shop.stock()
        self.shop.license.issue(SHIFT,2)
        local = layout()
        local['jobs'][0]['due'] = 3
        from scribegauge.catalog.desk import Catalog
        pre = Catalog(self.shop.floor)
        pre.register(local)
        with self.assertRaisesRegex(Refusal,'different evidence'):
            self.shop.receiver.install(self.shop.license.card(SHIFT))
        self.assertEqual(pre.job(SHIFT,'rush')['due'],3)
        self.assertEqual(self.shop.receiver.issued(),[])

    def test_qualification_cannot_create_time_before_deadline(self):
        design = layout()
        design['jobs'][0]['due'] = 1
        self.shop.install(2,design)
        passport = self.shop.receiver.info(SHIFT)
        self.assertEqual(passport['setup']['cleared'],2)
        self.assertEqual(passport['setup']['opening_viable'],1)
        scope = self.shop.receiver.qualified_jobs(SHIFT)['by_status']
        self.assertEqual(scope,{'viable':['refurb'],'out-of-time':['rush'],'unqualified':[]})
        self.assertEqual(self.shop.receiver.receipt_throughput(SHIFT)['workload']['reel-rush']['needs_review'],1)
