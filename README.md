# Reference Packet Machine

A small deterministic interpreter for information shared across computations.
RPM creates immutable packets, executes overlapping reads, and verifies a
proposed trace against an independent task. A separate training interface
keeps observed and predicted contributions from different readers apart.

**Start here** · [Run a shared lookup](#run-a-shared-lookup) · [Check delayed feedback](#delayed-feedback) · [Compare with SSS](#compare-with-sss)

## Run local checks

Run [`bash scripts/check_local.sh`](scripts/check_local.sh) from the checkout
with Python 3.11 or newer. It runs the [tests](tests/), the semantic credit
example and a CLI replay. Set `PYTHON` to choose an interpreter. To include
the SSS routing cross-check, set `SSS_CHECKOUT` to the absolute path of a
[compatible local checkout](#compare-with-sss). Testing runs locally only.

## Run a shared lookup

Use Python 3.11 or later. The interpreter, examples and tests use the standard
library. From the repository root run

```sh
python -BS -m packet_machine lookup examples/shared.jsonl > trace.jsonl
python -BS -m packet_machine verify trace.jsonl --case examples/shared.jsonl
python -BS -m unittest discover -s tests
```

The two requests start at 10. Both use the same fact to reach 20, then ask
for different relations. The unused fact starts at 99.

```text
query 0 ──┐                   ┌── relation 1 ──▶ 30
          ├── 10 → 20 ────────┤
query 1 ──┘                   └── relation 2 ──▶ 40
```

The verified output is `{"answers": [30, 40]}`. Try `lookup --serial` to
complete one query before the next. Both schedules must pass. Each line
holds a separate case. Inputs are integer fact triples
`[source, relation, destination]`, a start ID and ordered relation paths.
The optional `targets` field participates only in verification.
The same commands accept the [SSS practice export](https://github.com/CC-David-CC/sss/blob/c4ae706f458d5f93468fff5bc11678058815ea59/docs/residual/DNPA-EVIDENCE.md#recreate-the-synthetic-data-and-check-the-published-claims).

To install the `packet-machine` command in a virtual environment run
`python -m pip install .`. The module entry point also works directly from a checkout.

## Define a transformation

```python
from packet_machine import Machine, replay

m = Machine({"a": ["red", "blue"], "b": "shared", "c": 3, "d": 4})
m.apply("bundle", {"x": ["a", "b"], "y": ["b", "c"], "z": ["a", "c", "d"]})
trace = m.trace(["x", "y", "z"])
assert trace.consumers("b") == ("x", "y")
assert replay(trace.dumps()).digest == trace.digest
```

Each output has an ID, JSON content and ordered parent IDs. The union of
the parent lists forms the inputs to this N-to-M transformation. All outputs
see the same earlier snapshot. A failed row leaves the packet store unchanged.
An operator receives fresh copies of its row's content. Use distinct packet IDs
when identical data must represent two separate dependencies.

[The interpreter](packet_machine/core.py) accepts caller-supplied pure functions
through `operators={"name": function}` on both `Machine` and `replay`. The CLI
uses only the built-in bundle and lookup functions. Operators are trusted code
and must avoid side effects. The interpreter does not import functions named by
trace input.

The `reference-packet-machine/1` record contains inputs, ordered steps, every
output and the ordered result IDs. Replay rejects extra fields, ambiguous
JSON keys, unknown operations, duplicate production, undeclared graph references
and altered outputs. A digest identifies one serialization and execution order.
It conveys no authority over the source data. **Use an independently supplied
case to verify a task.** [Lookup verification](packet_machine/lookup.py) also
checks query lineage, each edge, path exhaustion, distractors and optional
answers. Keep resource limits around untrusted streams.

## Delayed feedback

A consumer is identified by its output packet ID. Declare readers at the
boundary. Each observed derivative already includes its weight in the objective.
Predict only the missing contributions. On their arrival replace each estimate
once and return the difference to the caller.

```python
from packet_machine import Boundary, Credit

key = Boundary("example-1", "producer-v1", "b")
credit = Credit(key, ["x", "y"], width=2,
                observed={"x": [2, 1]}, predicted={"y": [0, -1]})
assert credit.initial == (2, 0)
assert credit.settle(key, "y", [1, -2]) == (1, -1)
assert credit.final(trace) == (3, -1)
```

The caller binds each boundary to a unique execution and parameter version.
[Accounting](packet_machine/credit.py) rejects duplicate, stale and missing
observations. The final check compares the reader set with the executed graph.
The settled sum is exact in the original coordinates given exact observations.
Two optimizer steps can follow a different trajectory from one exact update.
RPM itself makes no optimizer updates or speed claims.

### Can a prediction describe the reader's needs?

Run `python -BS -m examples.semantic_credit`. Two readers ask for different
bits of a shared state with four possibilities. Each request accepts two
states. A frequency model fitted on 2,048 practice requests estimates which
set the pending reader will accept. The producer differentiates the negative
log probability mass of each acceptable set locally and mixes the derivatives
using those probabilities. The pending answer arrives after the provisional
direction has been chosen.

The [example](examples/semantic_credit.py) compares one unit step on identical
starting logits over 2,048 draws per condition. Lower joint loss in nats is
better. Practice cues are correct with probability 0.875. The same random
numbers pair the test conditions. The wrong-request control uses the other
reader's cue. The exact column waits for both readers.

| Test cue reliability | Ready only | Predict set | Wrong request | Guarded | Exact |
|---|---:|---:|---:|---:|---:|
| 0.875 | 1.171 | 1.046 | 1.194 | 1.050 | 0.948 |
| 0.500 | 1.172 | 1.189 | 1.190 | 1.172 | 0.948 |
| 0.125 | 1.174 | 1.334 | 1.190 | 1.174 | 0.950 |
| 0.875 then 0.125 halfway | 1.176 | 1.195 | 1.193 | 1.125 | 0.953 |

The guarded variant starts with the ready reader. Every 64 settled examples
it enables predictions for the next block only if the prior block's mean
paired gain exceeds two estimated standard errors. This exploratory rule
pays for both alternatives on each example and reacts one block late.
Use the wrong-request control and a shift in cue quality before trusting a
forecast. This small constructed example checks a mechanism. It provides no
estimate of neural training gains, generalization or deployment cost.

## Compare with SSS

The [SSS routing study](https://github.com/CC-David-CC/sss/tree/c4ae706f458d5f93468fff5bc11678058815ea59/docs/residual/dnpa-v3)
owns the synthetic curriculum and neural measurements. With a separate SSS
checkout at `c4ae706f458d5f93468fff5bc11678058815ea59`, run

```sh
PYTHONPATH=/path/to/sss python -BS -m examples.check_sss
```

The [cross-check](examples/check_sss.py) pins all four panel digests. On
2,112 tables it verified the answers and exact fact paths for 4,224 original
queries under both batched and serial schedules, plus 2,304 additional edits
in the batched schedule. The second query already supplies the relation edit
and is counted once. These are deterministic oracle checks. They establish
agreement with the SSS task definition. They do not score any trained model.

The report identifies the study as `dnpa.v3` and the scope as `oracle_replay`.
To also check the study and its two separate 192-graph evaluation panels
against the [SSS level catalog](https://github.com/CC-David-CC/sss/blob/c5abf5eb4c4ea7e7f7e7e1db0ff67b9098b88621/docs/ASCII-LEVELS.md),
use the SSS checkout at `c5abf5eb4c4ea7e7f7e7e1db0ff67b9098b88621`.

```sh
PYTHONPATH=/path/to/sss python -BS -m examples.check_sss --check-catalog
```

SSS owns the frozen 675-question Level 0 validation score. The routing
study belongs to Level 1. RPM checks the answers and paths in that study
without reading the private Level 0 bank or adding to its denominator.
