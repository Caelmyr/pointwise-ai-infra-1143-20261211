from contextlib import redirect_stdout
from io import StringIO
import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from scribegauge.__main__ import main
from scribegauge.http import server
from support import Case,SHIFT,layout,page,scans,work


class TestWorkshop(Case):
    def test_ordinary_demo_discards_no_printed_optics(self):
        output = self.shop.demo()
        self.assertEqual(output['card']['span'],2)
        self.assertTrue(output['checked']['same'])
        self.assertEqual(output['totals']['outcomes'],{'sealed':2})
        self.assertEqual(output['totals']['marks'],4)
        for doc in output['slips']:
            self.assertEqual(doc['outcome']['offset'],'13/2')
            self.assertEqual(doc['passport'],output['card']['passport'])

    def test_refusal_leaves_a_readable_history_across_reopen(self):
        result = self.shop.refusal()
        self.assertEqual(result['held']['outcome']['state'],'missing-capture')
        self.assertEqual(result['sealed']['outcome']['state'],'sealed')
        self.assertTrue(result['original'])
        self.assertEqual(result['totals']['marks'],2)
        self.assertEqual(result['totals']['outcomes'],{'sealed':1,'missing-capture':1})
        compare = self.shop.counter.compare(SHIFT,'early','ready')
        self.assertTrue(compare['same_coordinates'])
        self.assertTrue(compare['same_passport'])

    def test_carriage_demo_records_state_change_after_real_seal(self):
        report = self.shop.carriage_demo()
        self.assertEqual(report['sealed']['outcome']['state'],'sealed')
        self.assertEqual(report['gap']['outcome']['previous_offset'],0)
        self.assertEqual(report['gap']['outcome']['offset'],1)
        self.assertEqual(report['read_back']['offset'],1)
        self.assertEqual(report['read_back']['gap_ref'],'pad')
        self.assertEqual(report['read_back']['sealed'],{'rush':'first'})
        self.assertTrue(report['original'])

    def test_head_repair_demo_releases_new_evidence(self):
        report = self.shop.head_repair_demo()
        self.assertEqual(report['held']['outcome']['state'],'missing-capture')
        self.assertEqual(report['released']['outcome']['offset'],'7')
        self.assertEqual(report['released']['outcome']['marks'][0]['edge']['version'],2)
        self.assertTrue(report['flash']['simultaneous'])
        self.assertEqual(len(report['proof']['inputs']),4)
        self.assertEqual(self.shop.counter.totals(SHIFT)['marks'],1)

    def test_schedule_demo_uses_real_physical_deadline(self):
        result = self.shop.schedule_demo()
        self.assertEqual(result['card']['approved'],['reel-refurb','reel-rush'])
        self.assertEqual(result['late']['outcome']['state'],'deadline-passed')
        self.assertEqual(result['released']['outcome']['state'],'sealed')
        self.assertEqual(result['consumed']['total_ticks'],2)
        self.assertEqual(result['consumed']['sealed'][0]['ticks'],[1,2])
        self.assertEqual(result['consumed']['sealed'][0]['job'],'refurb')

    def test_bench_measures_only_actual_sealed_jobs(self):
        observed = self.shop.metrics(8)
        self.assertEqual(observed['jobs'],8)
        self.assertEqual(observed['sealed']['outcomes']['sealed'],8)
        self.assertEqual(observed['sealed']['marks'],16)
        self.assertGreater(observed['peak_bytes'],0)
        self.assertGreater(observed['jobs_per_second'],0)
        self.assertGreater(observed['p95_ms'],0)
        self.assertEqual(self.shop.receiver.info(SHIFT)['setup']['opening_viable'],8)

    def test_transport_does_not_need_archive_copy(self):
        transferred = self.shop.transport_demo()
        self.assertTrue(transferred['external']['same'])
        self.assertTrue(transferred['separate_workrooms'])
        self.assertEqual(transferred['slip']['outcome']['offset'],'7')
        self.assertEqual(transferred['optics']['paired_flashes'],1)
        issued = transferred['passport']['passport']
        self.assertEqual(transferred['slip']['passport'],issued)
        self.assertEqual(self.shop.receiver.issued()[0]['passport'],issued)
        self.assertEqual(self.shop.license.inspect_file(self.shop.ticket)['tapes'],2)

    def test_cli_passport_to_http_optical_station(self):
        proof, floor = map(str,(self.shop.proof,self.shop.floor))
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(['--room',proof,'register',self.json_file('card.json',layout())]),0)
            for reel in ('rush','refurb'):
                file = self.json_file(reel+'.json',page(reel,reel,[2]*8))
                self.assertEqual(main(['--room',proof,'take',SHIFT,file]),0)
            self.assertEqual(main(['--room',proof,'issue',SHIFT,'1']),0)
            self.assertEqual(main(['--room',proof,'export',SHIFT,str(self.shop.ticket)]),0)
            self.assertEqual(main(['--room',floor,'install',str(self.shop.ticket)]),0)
        chain = list(map(json.loads,output.getvalue().splitlines()))
        self.assertEqual(chain[-1],chain[-3])
        with server(floor,port=0) as http:
            thread = Thread(target=http.serve_forever,kwargs={'poll_interval':.005})
            thread.start()
            def request(route,data=None):
                payload = json.dumps(data).encode() if data else None
                address = f'http://127.0.0.1:{http.server_port}{route}'
                with urlopen(Request(address,data=payload),timeout=3) as response:
                    return json.load(response)
            try:
                self.assertEqual(request('/healthz'),{'status':'ready'})
                for ref,item in scans('rush',1):
                    self.assertTrue(request('/capture',dict(shift=SHIFT,ref=ref,reading=item))['stored'])
                sealed = request('/seal',work('rush','online'))
                self.assertEqual(sealed['outcome']['offset'],'7')
                self.assertEqual(request('/receipt/greenroom/online'),sealed)
                self.assertEqual(request('/station/greenroom')['sealed'],{'rush':'online'})
                with self.assertRaises(HTTPError) as missing:
                    request('/window/greenroom/missing')
                self.assertEqual(missing.exception.code,422)
            finally:
                http.shutdown()
                thread.join(timeout=2)
