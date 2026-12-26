import unittest

from packet_machine import Boundary, Credit, Machine


class CreditTests(unittest.TestCase):
    def setUp(self):
        m = Machine({"shared": "value"})
        self.readers = ("first", "second", "third")
        m.apply("bundle", {r: ["shared"] for r in self.readers})
        self.trace = m.trace(self.readers)
        self.key = Boundary("run1", "v1", "shared")

    def account(self):
        return Credit(self.key, self.readers, width=2, observed={"first": [2, 1]},
                      predicted={"second": [1, 2], "third": [0, -2]})

    def test_mixed_credit_reverse_delivery_and_cancellation(self):
        for order in (self.readers[1:], self.readers[1:][::-1]):
            c = self.account()
            self.assertEqual(c.initial, (3, 1))
            self.assertEqual(c.pending, ("second", "third"))
            truth = {"second": [-1, 3], "third": [-1, -4]}
            applied = list(c.initial)
            for name in order:
                delta = c.settle(self.key, name, truth[name])
                applied = [a + b for a, b in zip(applied, delta, strict=True)]
                self.assertEqual(tuple(applied), c.total)
            self.assertEqual(c.final(self.trace), (0, 0))
            self.assertEqual(c.initial, (3, 1))
            with self.assertRaises(ValueError):
                c.settle(self.key, "second", [0, 0])

    def test_stale_invalid_or_unexpected_observation(self):
        c = self.account()
        for key in (Boundary("run2", "v1", "shared"), Boundary("run1", "v2", "shared"),
                    Boundary("run1", "v1", "other")):
            with self.assertRaises(ValueError):
                c.settle(key, "second", [0, 0])
        for r, x in (("first", [1, 1]), ("fourth", [2, 3]), ("third", [0]),
                     ("second", [0, float("nan")])):
            with self.assertRaises(ValueError):
                c.settle(self.key, r, x)
        self.assertEqual(c.total, c.initial)
        with self.assertRaises(ValueError):
            c.final(self.trace)

    def test_manifest(self):
        for seen, estimates in (({}, {}), ({"first": [0]}, {"first": [0]}),
                                ({r: [0] for r in self.readers}, {"extra": [0]})):
            with self.assertRaises(ValueError):
                Credit(self.key, self.readers, width=1, observed=seen, predicted=estimates)
        wrong = Credit(self.key, ["first"], width=1, observed={"first": [0]}, predicted={})
        with self.assertRaises(ValueError):
            wrong.final(self.trace)
