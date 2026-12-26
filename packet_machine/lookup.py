"""A verified multi-query task. Fact and query packet IDs are local addresses."""

from .core import Machine, Trace, canonical, replay, require


def _nat(n):
    return type(n) is int and n >= 0


def _fact(row):
    return type(row) is list and len(row) == 3 and all(map(_nat, row))


def _path(path):
    return type(path) is list and bool(path) and all(map(_nat, path))


def follow(values):
    require(len(values) == 2, "A read requires a cursor and a fact")
    cursor, fact = values
    require(type(cursor) is dict and set(cursor) == {"node", "path"}, "Invalid cursor")
    require(_nat(cursor["node"]) and _path(cursor["path"]) and _fact(fact), "Invalid read")
    source, relation, target = fact
    require((source, relation) == (cursor["node"], cursor["path"][0]), "Wrong edge")
    return {"node": target, "path": cursor["path"][1:]}


OPERATORS = {"follow": follow}


def _inputs(case):
    required = {"facts", "start", "paths"}
    require(type(case) is dict and required <= case.keys() <= required | {"index", "targets"},
            "Expected facts, start and paths")
    facts, start, paths = case["facts"], case["start"], case["paths"]
    require(_nat(start) and _nat(case.get("index", 0)), "Invalid start or index")
    require(type(facts) is list and facts and all(map(_fact, facts)), "Invalid facts")
    require(type(paths) is list and paths and all(map(_path, paths)), "Invalid paths")
    require(len({(s, r) for s, r, _ in facts}) == len(facts), "Ambiguous fact")
    roots = {f"f{i}": fact for i, fact in enumerate(facts)}
    roots.update({f"q{i}": {"node": start, "path": path} for i, path in enumerate(paths)})
    return roots


def lookup(case: dict, *, serial: bool = False) -> Trace:
    """Execute one read per active query per step, or one full query at a time."""
    machine = Machine(_inputs(case), operators=OPERATORS)
    addresses = {(s, r): f"f{i}" for i, (s, r, _) in enumerate(case["facts"])}
    paths = case["paths"]
    cursors = [f"q{i}" for i in range(len(paths))]

    def advance(active, depth):
        rows = {}
        for i in active:
            current = cursors[i]
            node = machine.packet(current).content["node"]
            edge = addresses.get((node, paths[i][depth]))
            require(edge is not None, "Missing fact")
            cursors[i] = f"q{i}.{depth + 1}"
            rows[cursors[i]] = (current, edge)
        machine.apply("follow", rows)

    if serial:
        for i, path in enumerate(paths):
            for depth in range(len(path)):
                advance([i], depth)
    else:
        for depth in range(max(map(len, paths))):
            advance([i for i, path in enumerate(paths) if depth < len(path)], depth)
    return machine.trace(cursors)


def verify_lookup(case: dict, text: str) -> tuple[int, ...]:
    """Bind to independent inputs and check complete derivations for every answer."""
    roots = _inputs(case)
    trace = replay(text, operators=OPERATORS)
    require(canonical(trace.record()["inputs"]) == canonical(roots), "Input mismatch")
    require(all(s.op == "follow" for s in trace.steps), "Unexpected operation")
    require(len(trace.results) == len(case["paths"]), "Wrong answer count")
    packets = trace.packets()
    used = set()
    answers = []
    for i, name in enumerate(trace.results):
        cursor = packets[name]
        final = cursor.content
        require(type(final) is dict and final.get("path") == [], "Incomplete route")
        while cursor.parents:
            used.add(cursor.id)
            cursor = packets[cursor.parents[0]]
        require(cursor.id == f"q{i}", "Wrong query provenance")
        answers.append(final["node"])
    require(used == packets.keys() - roots.keys(), "Unrelated transformation")
    if "targets" in case:
        require(canonical(answers) == canonical(case["targets"]), "Incorrect target")
    return tuple(answers)
