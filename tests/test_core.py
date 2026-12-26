from dataclasses import FrozenInstanceError
import json
import unittest

from packet_machine import Machine, Packet, replay
from packet_machine.core import loads


class MachineTests(unittest.TestCase):
    def test_three_overlapping_outputs(self):
        m = Machine({"a": ["a", 1], "b": "b", "c": "c", "d": "d"})
        m.apply("bundle", {"x": ["a", "b"], "y": ["b", "c"], "z": ["a", "c", "d"]})
        trace = m.trace(["x", "y", "z"])
        self.assertEqual(trace.consumers("a"), ("x", "z"))
        self.assertEqual(trace.consumers("b"), ("x", "y"))
        self.assertEqual(m.packet("z").content, [["a", 1], "c", "d"])
        other = replay(trace.dumps())
        self.assertEqual(other.dumps(), trace.dumps())
        self.assertEqual(other.digest, trace.digest)

    def test_content_copy_and_snapshot(self):
        value = {"nested": [1]}
        m = Machine({"p": value})
        before = m.trace(["p"])
        value["nested"].clear()
        m.packet("p").content["nested"].append(2)
        with self.assertRaises(FrozenInstanceError):
            m.packet("p").id = "z"
        m.apply("bundle", {"next": ["p"]})
        self.assertEqual(before.steps, ())
        self.assertEqual(before.roots[0].content, {"nested": [1]})

    def test_failed_step_cannot_commit_a_partial_result(self):
        m = Machine({"p": 1, "q": 0}, operators={"inverse": lambda v: 1 / v[0]})
        with self.assertRaises(ZeroDivisionError):
            m.apply("inverse", {"first": ["p"], "second": ["q"]})
        m.apply("bundle", {"first": ["p"]})
        self.assertEqual(len(m.trace(["first"]).steps), 1)

    def test_graph_is_acyclic_and_ids_are_unique(self):
        m = Machine({"x": 1})
        for assignment in ({}, {"x": ["x"]}, {"y": ["y"]}, {"y": []},
                           {"y": ["x", "x"]}, {"a": ["x"], "b": ["a"]}):
            with self.subTest(assignment=assignment), self.assertRaises(ValueError):
                m.apply("bundle", assignment)
        with self.assertRaises(ValueError):
            m.apply("unknown", {"a": ["x"]})

    def test_parent_order_and_renaming(self):
        def combine(a, b, order):
            m = Machine({a: "left", b: "right"})
            return m.apply("bundle", {"out": order})[0].content
        self.assertEqual(combine("a", "b", ["a", "b"]), combine("2", "1", ["2", "1"]))
        self.assertNotEqual(combine("a", "b", ["a", "b"]), combine("a", "b", ["b", "a"]))

    def test_replay_rejects_forgery(self):
        m = Machine({"x": 1})
        m.apply("bundle", {"y": ["x"]})
        trace = m.trace(["y"])
        for edit in ({"content": [True]}, {"parents": ["missing"]}, {"extra": 1}):
            raw = trace.record()
            raw["steps"][0]["outputs"][0].update(edit)
            with self.assertRaises(ValueError):
                replay(json.dumps(raw))
        raw = trace.record()
        raw["steps"][0]["outputs"] *= 2
        with self.assertRaises(ValueError):
            replay(json.dumps(raw))

    def test_ambiguous_json(self):
        for bad in ('{"a":1,"a":2}', 'NaN', 'Infinity', '1e999'):
            with self.assertRaises(ValueError):
                loads(bad)
        with self.assertRaises(ValueError):
            Packet("p", {1: "a"})
