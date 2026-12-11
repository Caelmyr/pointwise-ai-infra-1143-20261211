"""Each test runs in an isolated calibration room and dispatch station."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from scribegauge.workshop.drills import Workshop
from scribegauge.workshop.examples import SHIFT,carriage,layout,page,scans,work


class Case(TestCase):
    def setUp(self):
        fast = '/dev/shm' if os.access('/dev/shm',os.W_OK) else None
        temp = self.enterContext(TemporaryDirectory(prefix='scribe-test-',dir=fast))
        self.root = Path(temp)
        self.shop = Workshop(self.root)

    def json_file(self,name,value):
        target = self.root/name
        target.write_text(json.dumps(value),encoding='utf-8')
        return str(target)

    def set_marks(self,reel,readings):
        self.shop.intake.take(SHIFT,page(reel,reel+'-all',readings))
