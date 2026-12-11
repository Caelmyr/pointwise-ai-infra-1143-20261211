from concurrent.futures import ThreadPoolExecutor
import sqlite3
from scribegauge.dispatch.counter import CounterDesk
from scribegauge.journal import Refusal
from support import Case,SHIFT,carriage,work


class TestDispatch(Case):
    def setUp(self):
        super().setUp()
        self.shop.install(2)
        self.desk = self.shop.counter

    def test_cold_success_is_immutable_even_after_high_reading(self):
        self.shop.feed('rush',2)
        event = work('rush','first')
        original = self.desk.act('seal',event)
        spoiled = {**original['outcome']['marks'][0]['edge'],'job':'rush','head':'edge','tick':1,'version':4,'reading':99}
        self.shop.bench.ingest(SHIFT,'revised',spoiled)
        restored = CounterDesk(self.shop.floor)
        self.assertEqual(restored.act('seal',event),original)
        self.assertEqual(restored.receipt(SHIFT,'first'),original)
        self.assertTrue(restored.verify_slip(SHIFT,'first')['agrees'])
        self.assertEqual(restored.totals(SHIFT)['marks'],2)

    def test_preinstall_gap_requires_one_completed_job(self):
        with self.assertRaisesRegex(Refusal,'first sealed job'):
            self.desk.act('gap',carriage('premature'))
        self.assertEqual(self.desk.state(SHIFT)['offset'],0)
        self.assertEqual(self.desk.ledger(SHIFT,0,30)['entries'],[])
        self.shop.feed('rush',2)
        self.desk.act('seal',work('rush','first'))
        change = self.desk.act('gap',carriage('premature'))
        self.assertEqual(change['outcome']['offset'],1)
        self.assertEqual(self.desk.state(SHIFT)['sealed'],{'rush':'first'})

    def test_gap_replay_and_sealed_coordinates_survive_restart(self):
        self.shop.feed('rush',2)
        sealed = self.desk.act('seal',work('rush','first'))
        gap = self.desk.act('gap',carriage('pad',2))
        reopened = CounterDesk(self.shop.floor)
        self.assertEqual(reopened.state(SHIFT)['offset'],2)
        self.assertEqual(reopened.window(SHIFT,'rush')['first'],1)
        self.assertEqual(reopened.receipt(SHIFT,'first'),sealed)
        self.assertEqual(reopened.act('gap',carriage('pad',2)),gap)
        with self.assertRaisesRegex(Refusal,'already been recorded'):
            reopened.act('gap',carriage('another'))

    def test_unavailable_capture_is_recoverable_with_new_reference(self):
        self.shop.feed('rush',1)
        invalid = work('rush','before-arrival')
        wait = self.desk.act('seal',invalid)
        self.assertEqual(wait['outcome']['state'],'missing-capture')
        self.assertEqual(self.desk.consumed(SHIFT)['total_ticks'],0)
        self.shop.feed('rush',2,2)
        self.assertEqual(self.desk.act('seal',invalid),wait)
        then = self.desk.act('seal',work('rush','after-arrival'))
        self.assertEqual(then['outcome']['offset'],'13/2')
        self.assertEqual(self.desk.hold_history(SHIFT,'rush')['holds'][0]['ref'],'before-arrival')

    def test_concurrent_sealing_counts_one_completed_job(self):
        self.shop.feed('rush',2)
        def seal(ref):
            return CounterDesk(self.shop.floor).act('seal',work('rush',ref))
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(seal,('one','two')))
        self.assertCountEqual([doc['outcome']['state'] for doc in results],['sealed','already-sealed'])
        self.assertEqual(self.desk.totals(SHIFT)['marks'],2)
        self.assertEqual(len(self.desk.consumed(SHIFT)['sealed']),1)
        prior = self.desk.state(SHIFT)['sealed']['rush']
        self.assertIn(prior,('one','two'))

    def test_commit_error_leaves_no_seal_and_same_reference_can_retry(self):
        self.shop.feed('rush',2)
        with self.desk.journal.edit(write=True) as log:
            log.db.execute("CREATE TRIGGER jam BEFORE INSERT ON actions WHEN new.stream LIKE 'dispatch:%' BEGIN SELECT RAISE(ABORT,'jammed'); END")
        event = work('rush','first')
        with self.assertRaisesRegex(sqlite3.IntegrityError,'jammed'):
            self.desk.act('seal',event)
        self.assertEqual(self.desk.state(SHIFT)['sealed'],{})
        self.assertEqual(self.desk.totals(SHIFT)['marks'],0)
        with self.desk.journal.edit(write=True) as log:
            log.db.execute('DROP TRIGGER jam')
        self.assertEqual(self.desk.act('seal',event)['outcome']['state'],'sealed')

    def test_cursor_reads_the_actual_action_order(self):
        self.shop.feed('rush',2)
        first = self.desk.act('seal',work('rush','zebra'))
        applied = self.desk.act('gap',carriage('alpha'))
        page = self.desk.ledger(SHIFT,0,1)
        self.assertEqual(page['entries'][0]['ref'],'zebra')
        later = self.desk.ledger(SHIFT,page['next'],1)
        self.assertEqual(later['entries'][0]['ref'],'alpha')
        self.assertEqual(page['entries'][0]['outcome'],first['outcome'])
        self.assertEqual(later['entries'][0]['outcome'],applied['outcome'])
        self.assertEqual(self.desk.ledger(SHIFT,later['next'],1)['entries'],[])
