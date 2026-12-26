"""Reference accounting for a fixed execution. All vectors live in packet space."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import fsum, isfinite

from .core import Trace, _ids, _name, require

Vector = tuple[float, ...]


@dataclass(frozen=True, slots=True)
class Boundary:
    execution: str
    version: str
    packet: str

    def __post_init__(self):
        for key in (self.execution, self.version, self.packet):
            _name(key)


def _vector(values, width):
    require(type(values) in (list, tuple) and len(values) == width, "Wrong vector width")
    require(all(type(x) in (float, int) and isfinite(x) for x in values), "Invalid credit")
    return tuple(map(float, values))


class Credit:
    """One contribution per declared reader. The manifest can precede execution."""

    def __init__(self, boundary: Boundary, readers, *, width: int,
                 observed: Mapping, predicted: Mapping):
        require(isinstance(boundary, Boundary), "Missing boundary")
        require(type(width) is int and width > 0, "Invalid width")
        self._key = boundary
        self._width = width
        self._readers = _ids(readers)
        require(not observed.keys() & predicted.keys(), "Reader counted twice")
        require(observed.keys() | predicted.keys() == set(self._readers),
                "Missing or unexpected reader")
        self._predictions = {r: _vector(v, width) for r, v in predicted.items()}
        self._observed = {r: _vector(v, width) for r, v in observed.items()}
        self._initial = self.total

    @property
    def pending(self) -> tuple[str, ...]:
        return tuple(r for r in self._readers if r not in self._observed)

    @property
    def initial(self) -> Vector:
        return self._initial

    @property
    def total(self) -> Vector:
        contributions = self._predictions | self._observed
        return tuple(fsum(contributions[r][i] for r in self._readers)
                     for i in range(self._width))

    def settle(self, boundary: Boundary, reader: str, exact) -> Vector:
        """Replace one prediction. Return only the correction to that contribution."""
        require(boundary == self._key, "Wrong execution, version or packet")
        require(reader in self.pending, "Unknown or already settled reader")
        value = _vector(exact, self._width)
        delta = _vector([x - y for x, y in zip(value, self._predictions[reader], strict=True)],
                        self._width)
        self._observed[reader] = value
        return delta

    def final(self, trace: Trace) -> Vector:
        """Audit the planned fan-out against the completed forward trace."""
        require(not self.pending, "Outstanding reader")
        require(set(trace.consumers(self._key.packet)) == set(self._readers),
                "Executed readers differ from the manifest")
        return self.total
