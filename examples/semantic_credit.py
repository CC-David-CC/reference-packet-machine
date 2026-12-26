"""Predict sets of acceptable values for a delayed reader. No tensor library needed."""

from collections import Counter
from math import exp, fsum, log
from random import Random
from statistics import mean, stdev
import json

from packet_machine import Boundary, Credit, Machine


def partition(inputs):
    """A reader asks for one bit. Two distinct joint states satisfy each bit."""
    codes, bit = inputs
    return [[i for i, code in enumerate(codes) if code[bit] == str(b)] for b in (0, 1)]


def graph():
    machine = Machine({"values": ["00", "01", "10", "11"], "left": 0, "right": 1},
                      operators={"partition": partition})
    machine.apply("partition", {"a": ["values", "left"], "b": ["values", "right"]})
    return machine.trace(["a", "b"])


def marginal(logits, accepted):
    """Negative log mass of an accepted set, and its local logit derivative."""
    weights = [exp(x - max(logits)) for x in logits]
    total = fsum(weights)
    mass = fsum(weights[i] for i in accepted)
    return log(total / mass), tuple(x / total - (x / mass if i in accepted else 0.)
                                    for i, x in enumerate(weights))


def expected(logits, sets, probability):
    g0, g1 = [marginal(logits, allowed)[1] for allowed in sets]
    return tuple(a + probability * (b - a) for a, b in zip(g0, g1, strict=True))


def sample(rng, reliability):
    cues = (rng.randrange(2), rng.randrange(2))
    role = rng.randrange(2)
    outcome = cues[role] ^ int(rng.random() >= reliability)
    return cues, role, outcome


def fit():
    # Learn frequencies of accepted sets from prior practice requests.
    rng = Random(610)
    counts = Counter()
    for _ in range(2048):
        cues, role, outcome = sample(rng, .875)
        counts[cues, role, outcome] += 1

    def forecast(cues, role):
        ones = counts[cues, role, 1]
        return (ones + 1) / (ones + counts[cues, role, 0] + 2)
    return forecast


def use_prediction(gains):
    """Only prior settled pairs count. The two-SE margin is a heuristic."""
    return len(gains) == 64 and mean(gains) > 2 * stdev(gains) / 8


def trial(reliability, size=2048):
    """Pair treatments on identical held-out draws and identical starting logits."""
    forecast = fit()
    trace = graph()
    groups = {k: trace.packets()[k].content for k in trace.results}
    rng = Random(611)
    scores = {k: [] for k in ("ready_only", "semantic", "wrong_request", "guarded", "full_exact")}
    worst = 0.
    recent, used = [], 0
    for i in range(size):
        if i % 64 == 0:
            trust = use_prediction(recent)
            recent = []
        used += trust
        rate = reliability if not isinstance(reliability, tuple) else reliability[int(i >= size // 2)]
        cues, role, hidden = sample(rng, rate)
        pending = trace.results[role]
        ready = trace.results[1 - role]
        known = groups[ready][rng.randrange(2)]
        z = tuple(rng.uniform(-.4, .4) for _ in range(4))
        present = marginal(z, known)[1]
        sets = groups[pending]
        key = Boundary(str(i), "initial", "values")
        estimates = {
            "ready_only": (0.,) * 4,
            "semantic": expected(z, sets, forecast(cues, role)),
            "wrong_request": expected(z, sets, forecast(cues, 1 - role)),
        }
        estimates["guarded"] = estimates["semantic" if trust else "ready_only"]
        accounts = {name: Credit(key, trace.results, width=4,
                                 observed={ready: present}, predicted={pending: value})
                    for name, value in estimates.items()}
        # Unit step in activation space. No late label is used above this line.
        steps = {k: c.initial for k, c in accounts.items()}
        late = marginal(z, sets[hidden])[1]
        exact = tuple(a + b for a, b in zip(present, late, strict=True))
        steps["full_exact"] = exact
        for name, direction in steps.items():
            after = [v - d for v, d in zip(z, direction, strict=True)]
            scores[name].append(marginal(after, known)[0] + marginal(after, sets[hidden])[0])
        recent.append(scores["ready_only"][-1] - scores["semantic"][-1])
        for account in accounts.values():
            delta = account.settle(key, pending, late)
            if account.final(trace) != exact:
                raise ValueError("Inconsistent final credit")
            worst = max(worst, *(abs(a + d - b) for a, d, b in
                                 zip(account.initial, delta, exact, strict=True)))
    return {"examples": size, "used": used, "mean_joint_nll": {k: round(fsum(v) / size, 6)
                                               for k, v in scores.items()},
            "max_credit_error": worst}


if __name__ == "__main__":
    print(json.dumps({str(p): trial(p) for p in (.875, .5, .125, (.875, .125))}, indent=2))
