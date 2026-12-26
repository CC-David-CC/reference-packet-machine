import unittest

from examples.semantic_credit import expected, graph, marginal, trial


class SemanticTests(unittest.TestCase):
    def test_expected_derivative_against_finite_differences(self):
        trace = graph()
        self.assertEqual(trace.consumers("values"), ("a", "b"))
        sets = trace.packets()["a"].content
        self.assertEqual(sets, [[0, 1], [2, 3]])
        z = [.3, -.1, .2, .5]

        def loss(x):
            return .2 * marginal(x, sets[0])[0] + .8 * marginal(x, sets[1])[0]

        for i, gradient in enumerate(expected(z, sets, .8)):
            up, down = z.copy(), z.copy()
            up[i] += 1e-5
            down[i] -= 1e-5
            self.assertAlmostEqual((loss(up) - loss(down)) / 2e-5, gradient, places=8)

    def test_shift_and_settlement(self):
        good, bad = trial(.875, 384), trial(.125, 384)
        a, b = good["mean_joint_nll"], bad["mean_joint_nll"]
        self.assertLess(a["semantic"], a["ready_only"])
        self.assertLess(a["semantic"], a["wrong_request"])
        self.assertGreater(b["semantic"], b["ready_only"])
        for data in (good, bad):
            self.assertLess(data["max_credit_error"], 1e-12)

    def test_gate_uses_only_previous_completed_blocks(self):
        self.assertEqual(trial(.875, 64)["used"], 0)
        shifted = trial((.875, .125))
        losses = shifted["mean_joint_nll"]
        self.assertGreater(shifted["used"], 0)
        self.assertLess(shifted["used"], 2048)
        self.assertLess(losses["guarded"], min(losses["ready_only"], losses["semantic"]))
