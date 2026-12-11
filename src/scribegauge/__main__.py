"""Command-line interface for calibration, optical capture, and dispatch."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from scribegauge.archive import Archive
from scribegauge.catalog import Catalog
from scribegauge.dispatch import CounterDesk
from scribegauge.http import serve
from scribegauge.journal import Refusal,read,wire
from scribegauge.optical import Bench
from scribegauge.release import DutyDesk,Release
from scribegauge.signal import Auditor
from scribegauge.workshop import Workshop
from scribegauge.workshop.acceptance import Acceptance


COMMANDS = {
    'register':(Catalog,'register','@card'), 'layout':(Catalog,'layout','shift'),
    'survey':(Catalog,'survey','shift'),'calendar':(Catalog,'calendar','shift'),
    'schedule-overlaps':(Catalog,'conflicts','shift'),'compare-layout':(Catalog,'compare','first second'),
    'witnesses':(Catalog,'witnesses','shift reel'),'shifts':(Catalog,'shifts',''),
    'ticks-left':(Catalog,'remaining','shift job #after'),
    'take':(Archive,'take','shift @strip'),'evidence':(Archive,'evidence','shift'),
    'pages':(Archive,'pages','shift'),'lineage':(Archive,'lineage','shift reel tape #at'),
    'gaps':(Archive,'missing','shift'),'preview-page':(Archive,'preview','shift @strip'),
    'support':(Archive,'support','shift reel'),'overlap-pages':(Archive,'shared_delivery','shift first second'),
    'audit':(Auditor,'audit','shift'),'band':(Auditor,'band','shift reel #span'),
    'segments':(Auditor,'gaps','shift reel'),'jitter-delta':(Auditor,'changes','shift first second #span'),
    'eligible':(Auditor,'eligible','shift #span'),'compare-bands':(Auditor,'comparison','first second reel #span'),
    'summaries':(Auditor,'summaries','shift'),'blocked':(Auditor,'blocked','shift #span'),
    'readiness':(Auditor,'readiness','shift'), 'issue':(Release,'issue','shift #span'),
    'passport':(Release,'info','shift'), 'export':(Release,'export','shift path'),
    'install':(Release,'install','@path'), 'compare-passport':(Release,'compare','shift path'),
    'settings':(Release,'settings','shift'),'current-proof':(Release,'current','shift'),
    'issued':(Release,'issued',''),'pending':(Release,'pending',''),
    'capture':(Bench,'ingest','shift ref @reading'),'conditions':(Bench,'conditions','shift job'),
    'flash':(Bench,'flash','shift job #at'),'ancestry':(Bench,'ancestry','shift job #at'),
    'actual':(Bench,'actual','shift job #first #last'),'exposure':(Bench,'exposure','shift job'),
    'motion':(Bench,'changes','shift job #first #last'), 'receipt':(CounterDesk,'receipt','shift ref'),
    'station':(CounterDesk,'state','shift'),'window':(CounterDesk,'window','shift job'),
    'ledger':(CounterDesk,'ledger','shift #after #count'),'totals':(CounterDesk,'totals','shift'),
    'open-jobs':(CounterDesk,'opened','shift'),'compare-receipts':(CounterDesk,'compare','shift first second'),
    'demo':(Workshop,'demo',''),'fault-replay':(Workshop,'refusal',''),
    'gap-demo':(Workshop,'carriage_demo',''),'review-demo':(Workshop,'review',''),
    'tape-budget':(Catalog,'tape_budget','shift reel #span'),'schedule-fit':(Catalog,'schedule_fit','shift #span'),
    'unused-reels':(Catalog,'uncovered_reels','shift'),'leave-out':(Archive,'leave_out','shift page'),
    'revisions':(Archive,'revisions','shift reel tape #at'),'arrivals':(Archive,'arrival_counts','shift'),
    'diagnostic-support':(Auditor,'runs_by_source','shift reel #span'),'per-tape':(Auditor,'per_tape','shift reel #span'),
    'threshold-check':(Auditor,'threshold_check','shift reel #span'),'coverage-delta':(Auditor,'coverage_changes','shift first second #span'),
    'usable-cutoffs':(Auditor,'usable_cutoffs','shift reel'),'clearance-curve':(Auditor,'clearance_curve','shift reel'),
    'qualified-jobs':(Release,'qualified_jobs','shift'),'candidate':(Release,'candidate','shift #span'),
    'workload':(Release,'receipt_throughput','shift'),'inspect-passport':(Release,'inspect_file','file'),
    'compare-editions':(Release,'compare_shifts','first second'),'band-impact':(Release,'affected_by_band','shift #span'),
    'physical-coverage':(Bench,'coverage','shift job #first #last'),'optical-heads':(Bench,'by_head','shift job'),
    'conflicting-frames':(Bench,'conflicts','shift job'),'physical-range':(Bench,'physical_range','shift job'),
    'repeated-flashes':(Bench,'repeated_flashes','shift job'),'consumed':(CounterDesk,'consumed','shift'),
    'hold-history':(CounterDesk,'hold_history','shift job'),'station-margin':(CounterDesk,'margin_at_station','shift'),
    'verify-slip':(CounterDesk,'verify_slip','shift ref'),'transport-demo':(Workshop,'transport_demo',''),
    'head-repair-demo':(Workshop,'head_repair_demo',''),'schedule-demo':(Workshop,'schedule_demo',''),
    'duty-plan':(DutyDesk,'plan','shift'),'duty-issue':(DutyDesk,'issue_duty','shift'),
    'duty-acceptance':(Acceptance,'duty',''),'flash-acceptance':(Acceptance,'flash',''),
    'gap-acceptance':(Acceptance,'gap',''),'acceptance':(Acceptance,'all',''),
    'triplets':(Auditor,'triplets','shift reel #span'),
    'bench':(Workshop,'metrics','#count'),
}


def main(argv=None):
    parser = ArgumentParser(description='ScribeGauge optical workbench')
    parser.add_argument('--room',type=Path,default=Path('work'))
    sub = parser.add_subparsers(dest='action',required=True)
    for name,(_,_,pattern) in COMMANDS.items():
        child = sub.add_parser(name)
        for field in pattern.split():
            child.add_argument(field.lstrip('@#'),type=int if field.startswith('#') else str)
    for name in ('gap','seal'):
        sub.add_parser(name).add_argument('payload')
    listener = sub.add_parser('serve')
    listener.add_argument('--listen',default='127.0.0.1')
    listener.add_argument('--port',type=int,default=23342)
    args = parser.parse_args(argv)
    action = args.action
    try:
        if action=='serve':
            return serve(args.room,args.listen,args.port)
        if action in ('seal','gap'):
            answer = CounterDesk(args.room).act(action,read(args.payload))
        else:
            impl,method,pattern = COMMANDS[action]
            values = [getattr(args,word.lstrip('@#')) for word in pattern.split()]
            prepared = [read(value) if word.startswith('@') else value for word,value in zip(pattern.split(),values)]
            answer = getattr(impl(args.room),method)(*prepared)
        print(wire(answer))
        return 0
    except (Refusal,ValueError,OSError) as fault:
        print(wire({'error':str(fault)}),file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())
