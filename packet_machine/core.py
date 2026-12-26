"""A small, deterministic reference interpreter for packet graphs."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
from itertools import chain
import json

FORMAT = "reference-packet-machine/1"
Operator = Callable[[tuple[object, ...]], object]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def loads(text: str):
    """Reject ambiguous objects and non-finite numbers, including overflow."""
    value = json.loads(text, object_pairs_hook=_unique)
    canonical(value)
    return value


def _check_json(value):
    if type(value) is dict:
        for key, child in value.items():
            require(type(key) is str, "JSON object keys must be strings")
            _check_json(child)
    elif type(value) is list:
        for child in value:
            _check_json(child)
    else:
        require(type(value) in (type(None), bool, int, float, str), "Expected JSON content")


def canonical(value) -> str:
    _check_json(value)
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _name(value):
    require(type(value) is str and value != "", "Expected a nonempty ID")
    return value


def _ids(values):
    require(isinstance(values, (list, tuple)) and values, "Expected a nonempty ID list")
    names = tuple(_name(v) for v in values)
    require(len(set(names)) == len(names), "Duplicate ID")
    return names


@dataclass(frozen=True, slots=True, init=False)
class Packet:
    """Content has value semantics even when a caller supplies mutable JSON."""

    id: str
    _json: str
    parents: tuple[str, ...]

    def __init__(self, id: str, content, parents=()):
        object.__setattr__(self, "id", _name(id))
        object.__setattr__(self, "_json", canonical(content))
        require(isinstance(parents, (list, tuple)), "Expected parent IDs")
        object.__setattr__(self, "parents", _ids(parents) if parents else ())

    @property
    def content(self):
        return json.loads(self._json)

    def record(self):
        return {"id": self.id, "content": self.content, "parents": list(self.parents)}


@dataclass(frozen=True, slots=True)
class Step:
    op: str
    outputs: tuple[Packet, ...]


@dataclass(frozen=True, slots=True)
class Trace:
    roots: tuple[Packet, ...]
    steps: tuple[Step, ...]
    results: tuple[str, ...]

    def packets(self) -> dict[str, Packet]:
        produced = chain.from_iterable(step.outputs for step in self.steps)
        return {p.id: p for p in chain(self.roots, produced)}

    def consumers(self, packet_id: str) -> tuple[str, ...]:
        require(packet_id in self.packets(), "Unknown packet")
        return tuple(p.id for s in self.steps for p in s.outputs if packet_id in p.parents)

    def record(self):
        return {
            "format": FORMAT,
            "inputs": {p.id: p.content for p in self.roots},
            "steps": [{"op": s.op, "outputs": [p.record() for p in s.outputs]} for s in self.steps],
            "results": list(self.results),
        }

    def dumps(self) -> str:
        return canonical(self.record())

    @property
    def digest(self) -> str:
        return sha256(self.dumps().encode("ascii")).hexdigest()


def _bundle(values):
    return list(values)


class Machine:
    """Each step commits all outputs together. Operators receive only declared data."""

    def __init__(self, inputs: Mapping, *, operators: Mapping[str, Operator] | None = None):
        require(isinstance(inputs, Mapping) and inputs, "Missing input packets")
        self._store = {k: Packet(k, v) for k, v in inputs.items()}
        self._roots = tuple(self._store.values())
        self._steps = []
        self._operators = {"bundle": _bundle}
        for name, fn in (operators or {}).items():
            require(_name(name) not in self._operators and callable(fn), "Invalid operator")
            self._operators[name] = fn

    def packet(self, name: str) -> Packet:
        require(_name(name) in self._store, "Unknown parent or result")
        return self._store[name]

    def apply(self, op: str, assignments: Mapping[str, Sequence[str]]) -> tuple[Packet, ...]:
        """Map ordered parent lists to new IDs. Every row sees the same snapshot."""
        require(_name(op) in self._operators, "Unknown operator")
        require(isinstance(assignments, Mapping) and assignments, "Empty transformation")
        rows = []
        for name, refs in assignments.items():
            require(_name(name) not in self._store, "Packet ID already exists")
            parents = _ids(refs)
            rows.append((name, parents, tuple(self.packet(k).content for k in parents)))
        fn = self._operators[op]
        outputs = tuple(Packet(name, fn(values), parents) for name, parents, values in rows)
        self._store.update((p.id, p) for p in outputs)
        self._steps.append(Step(op, outputs))
        return outputs

    def trace(self, results: Sequence[str]) -> Trace:
        names = _ids(results)
        for name in names:
            self.packet(name)
        return Trace(self._roots, tuple(self._steps), names)


def replay(text: str, *, operators: Mapping[str, Operator] | None = None) -> Trace:
    """Recompute every output with trusted local functions, checking the full record."""
    raw = loads(text)
    require(type(raw) is dict and raw.get("format") == FORMAT, "Unknown trace format")
    require(type(raw.get("steps")) is list, "Missing steps")
    machine = Machine(raw.get("inputs"), operators=operators)
    for step in raw["steps"]:
        require(type(step) is dict and type(step.get("outputs")) is list, "Malformed step")
        assignments = {}
        for row in step["outputs"]:
            require(type(row) is dict, "Malformed output")
            name = _name(row.get("id"))
            require(name not in assignments, "Duplicate output ID")
            assignments[name] = row.get("parents")
        machine.apply(step.get("op"), assignments)
    trace = machine.trace(raw.get("results"))
    require(trace.dumps() == canonical(raw), "Trace differs from replay")
    return trace
