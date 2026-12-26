"""Replay SSS development panels. The separately checked out SSS is optional."""

import argparse
from collections import Counter
import json

from packet_machine import lookup, verify_lookup


# Published SSS v3 panels from c4ae706. Pin both membership and serialization.
STUDY = "dnpa.v3"
EXPECTED = {
    "practice": "ec94475f6257a6a1159c30ca14b310c2b1551ef69da23400d69586a3aba244aa",
    "validation": "e45aedcf9d1ff17844cb1901c781f83498088bfc70461f01c6abe6a090f43d2e",
    "heldout": "43716990469ad7873251220fee95ac759a9dbb8aa80bf8e35f7c93c46a470660",
    "long": "961c3fc3100c8ebbe1b5c5c64d114578ce6b2317f786702000a3318aeaf1bcc1",
}


def check(table, *, serial):
    case = dict(facts=[list(row) for row in table.facts], start=table.start,
                paths=[list(p) for p in table.paths])
    trace = lookup(case, serial=serial)
    actual = verify_lookup(case, trace.dumps())
    # No target enters the execution. SSS also checks a text parser against its own traversal.
    expected = tuple(table.answer(p) for p in table.paths)
    if actual != expected:
        raise ValueError("Different answer from SSS")
    packets = trace.packets()
    for name, path in zip(trace.results, table.paths, strict=True):
        chain = []
        while packets[name].parents:
            name, fact = packets[name].parents
            chain.append(fact)
        if chain[::-1] != [f"f{i}" for i in table.trace(path)]:
            raise ValueError("Different fact provenance from SSS")
    return actual


def check_branch(catalog, report):
    """Bind the replay to one study without counting it as a model evaluation."""
    matches = [b for b in catalog["branches"] if b["id"] == STUDY]
    if len(matches) != 1 or matches[0]["level"] != 1 or catalog["baseline"]["id"] == STUDY:
        raise ValueError("Missing or ambiguous SSS routing branch")
    if any(report[k]["tables"] != matches[0]["size"] for k in ("heldout", "long")):
        raise ValueError("Routing panel size differs from the SSS catalog")
    return matches[0]["level"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-catalog", action="store_true",
                        help="Verify the routing branch in a levels-aware SSS checkout")
    args = parser.parse_args()
    from sss.suites.ascii_school.dnpa_pairs import contrasts
    from sss.suites.ascii_school.dnpa_routes import routing_panels
    from sss.suites.ascii_school.dnpa_generalization import panel_ids

    panels = routing_panels()
    if panel_ids(panels) != EXPECTED:
        raise ValueError("SSS v3 panel identity changed")
    report = {}
    for split, tables in panels.items():
        totals = Counter()
        for i, table in enumerate(tables):
            primary = check(table, serial=False)
            if primary != check(table, serial=True):
                raise ValueError("Schedules disagree")
            totals["tables"] += 1
            totals["original_queries"] += len(primary)
            if split not in ("heldout", "long"):
                continue
            for edit, (changed, inverse) in contrasts(table, i).items():
                if edit == "relation":
                    # This is already the second original query.
                    if changed.paths[0] != table.paths[1] or primary[0] == primary[1]:
                        raise ValueError("Invalid relation pair")
                    continue
                value, = check(changed, serial=False)
                answer = inverse[value] if inverse else value
                if (answer != primary[0]) != (edit in ("key", "needed")):
                    raise ValueError("Unexpected response to edit")
                totals["additional_edits"] += 1
        report[split] = dict(totals)
    result = dict(study=STUDY, scope="oracle_replay", panels=EXPECTED, verified=report)
    if args.check_catalog:
        from sss.suites.ascii_school.levels import catalog
        result["level"] = check_branch(catalog(), report)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
