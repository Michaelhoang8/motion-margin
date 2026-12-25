"""The drive page: the readings come straight from the recording, and the page's sums are checked by different code."""

import base64
import gzip
import json
import re
import subprocess
import unittest

import numpy as np

from drive.build import HERE, page
from drive.signals import NAMES, recording, signals

ASK = """
import { drive, RULES } from "./decide.js";
let text = ""; for await (const part of process.stdin) text += part;
const { data, cases } = JSON.parse(text);
console.log(JSON.stringify(cases.map(([broken, from]) => RULES.map(([id]) => { const r = drive(data, id, broken, from); return [r.wrong, r.worst]; }))));
"""


def by_hand(data, broken, start):
    """The same rules again, whole columns at a time."""
    rows = []
    for name in NAMES:
        v = np.array(data[name], float) / 10
        v[v < 0] = np.nan
        after = np.arange(len(v)) >= start
        fault = broken.get(name)
        if fault == "zero":
            v[after] = 0
        elif fault == "high":
            v[after] *= 1.25
        elif fault == "stuck":
            known = np.flatnonzero(~np.isnan(v[: start + 1]))
            v[after] = v[known[-1]]
        rows.append(v)
    six, truth = np.array(rows), np.array(data["dash"]) / 10
    shown = [six[0], np.nanmean(six, 0), np.nanmedian(six, 0), np.nanmedian([np.nanmedian(six[:3], 0), *six[3:]], 0)]
    return [[float((np.abs(s - truth) > 5).sum() / 10), float(np.abs(s - truth).max())] for s in shown]


class Drive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = signals()

    def test_readings_match_the_recording(self):
        raw = recording()
        for name in NAMES[:5]:
            self.assertLessEqual(np.abs(np.array(self.data[name]) / 10 - raw[name][::2]).max(), 0.0501, name)

    def test_the_engine_agrees_when_it_can_tell(self):
        engine, dash = np.array(self.data["engine"]) / 10, np.array(self.data["dash"]) / 10
        known = engine >= 0
        self.assertGreater(known.mean(), 0.55)
        self.assertLess(np.median(np.abs(engine[known] - dash[known])), 0.5)

    def test_the_page_and_different_code_agree_on_every_rule(self):
        cases = [[{}, 0], [{"gps": "zero"}, 600], [{"dash": "stuck"}, 3700], [{"engine": "high", "motion": "zero"}, 100], [{"dash": "zero", "front": "zero", "back": "zero"}, 3820], [{"engine": "stuck"}, 1500]]
        got = json.loads(subprocess.run(["node", "--input-type=module", "-e", ASK], cwd=HERE, input=json.dumps({"data": self.data, "cases": cases}), capture_output=True, text=True, check=True).stdout)
        for (broken, start), rules in zip(cases, got):
            for mine, theirs in zip(by_hand(self.data, broken, start), rules):
                self.assertAlmostEqual(mine[0], theirs[0], delta=0.2, msg=str(broken))
                self.assertAlmostEqual(mine[1], theirs[1], places=6, msg=str(broken))

    def test_the_committed_page_is_current(self):
        def opened(text):
            before, packed, after = re.split(r'const PACKED="([^"]+)"', text)
            return before, gzip.decompress(base64.b64decode(packed)), after

        self.assertEqual(opened((HERE / "index.html").read_text(encoding="utf-8")), opened(page()))


if __name__ == "__main__":
    unittest.main()
