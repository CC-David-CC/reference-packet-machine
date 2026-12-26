from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from packet_machine import lookup, verify_lookup
from packet_machine.__main__ import main


class LookupTests(unittest.TestCase):
    def setUp(self):
        self.case = dict(facts=[[10, 0, 20], [20, 1, 30], [20, 2, 40], [99, 1, 90]],
                         start=10, paths=[[0, 1], [0, 2]], targets=[30, 40])

    def test_independent_schedules_and_overlapping_membership(self):
        batch = lookup(self.case)
        serial = lookup(self.case, serial=True)
        self.assertEqual([len(t.steps) for t in (batch, serial)], [2, 4])
        self.assertNotEqual(batch.digest, serial.digest)
        for trace in (batch, serial):
            self.assertEqual(trace.consumers("f0"), ("q0.1", "q1.1"))
            self.assertEqual(trace.consumers("f3"), ())
            self.assertEqual(verify_lookup(self.case, trace.dumps()), (30, 40))

    def test_variable_depth_and_reused_edges(self):
        case = dict(facts=[[0, 0, 1], [1, 0, 0]], start=0, paths=[[0], [0] * 5])
        trace = lookup(case)
        self.assertEqual(verify_lookup(case, trace.dumps()), (1, 1))
        self.assertEqual(len(trace.consumers("f0")), 4)
        raw = trace.record()
        raw["results"].reverse()
        with self.assertRaisesRegex(ValueError, "provenance"):
            verify_lookup(case, json.dumps(raw))

    def test_labels_never_enter_the_forward_path(self):
        wrong = dict(self.case, targets=[40, 30])
        self.assertEqual(lookup(wrong), lookup(self.case))
        with self.assertRaisesRegex(ValueError, "target"):
            verify_lookup(wrong, lookup(self.case).dumps())

    def test_wrong_task_even_with_same_answers(self):
        other = dict(self.case, facts=self.case["facts"][:-1])
        with self.assertRaisesRegex(ValueError, "Input mismatch"):
            verify_lookup(self.case, lookup(other).dumps())

    def test_causal_and_irrelevant_changes(self):
        facts = self.case["facts"]
        for rows, expected in ((facts[::-1], (30, 40)), (facts[:-1], (30, 40)),
                               ([facts[0], [20, 1, 77], *facts[2:]], (77, 40))):
            case = dict(self.case, facts=rows, targets=list(expected))
            self.assertEqual(verify_lookup(case, lookup(case).dumps()), expected)

    def test_malformed_and_ambiguous(self):
        facts = self.case["facts"]
        for changes in ({"facts": facts + [[10, 0, 99]]}, {"facts": facts[1:]},
                        {"paths": [[True]]}, {"paths": [[]]}, {"start": -1}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                lookup(dict(self.case, **changes))

    def test_wrong_edge_and_truncated_result(self):
        for fault in ("edge", "result"):
            raw = lookup(self.case).record()
            if fault == "edge":
                raw["steps"][0]["outputs"][0]["parents"][1] = "f3"
            else:
                raw["results"][0] = "q0.1"
            with self.assertRaises(ValueError):
                verify_lookup(self.case, json.dumps(raw))

    def test_cli_runs_and_rejects_truncated_stream(self):
        with TemporaryDirectory() as temp:
            cases, traces = (Path(temp) / n for n in ("cases", "traces"))
            cases.write_text((json.dumps(self.case) + "\n") * 2)
            with traces.open("w") as out, redirect_stdout(out):
                main(["lookup", str(cases)])
            with redirect_stdout(StringIO()) as answers:
                main(["verify", str(traces), "--case", str(cases)])
            self.assertEqual([json.loads(x)["answers"] for x in answers.getvalue().splitlines()],
                             [[30, 40]] * 2)
            traces.write_text(traces.read_text().splitlines()[0] + "\n")
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main(["verify", str(traces), "--case", str(cases)])
