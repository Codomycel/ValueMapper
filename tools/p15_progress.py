#!/usr/bin/env python3
"""Progress of the source generator epic (#166), by acceptance criteria.

A ticket closed as completed counts all its criteria; an open ticket counts the ticked ones,
so tick a box only with merged evidence. Phase epics (SG-x00), deferred research (SG-901)
and tickets closed as not planned are left out. Performance checkpoints are due when the
implementation figure reaches 50%, 75% and 100%.

Needs an authenticated `gh`. Usage: python tools/p15_progress.py [--repo owner/name]
"""
import argparse
import json
import re
import subprocess


def group(number):
    """The group a ticket belongs to, by its SG number."""
    if number // 100 == 1:
        return "research"
    if number // 100 == 8:
        return "documentation and release"
    return "implementation"


def criteria(body):
    """(ticked, total) checkboxes under the acceptance criteria heading."""
    parts = (body or "").split("## Acceptance criteria", 1)
    if len(parts) < 2:
        return 0, 0
    boxes = re.findall(r"^\s*- \[([ xX])\] ", parts[1].split("\n## ", 1)[0], re.M)
    return sum(box != " " for box in boxes), len(boxes)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--repo", default="Codomycel/ValueMapper")
    repo = parser.parse_args().repo
    issues = json.loads(subprocess.check_output(
        ["gh", "issue", "list", "--repo", repo, "--state", "all", "--limit", "1000",
         "--json", "number,title,state,stateReason,body"], encoding="utf-8"))

    totals = {}
    for issue in issues:
        match = re.match(r"\[SG-(\d{3})\]", issue["title"])
        if not match:
            continue
        number = int(match.group(1))
        if number % 100 == 0 or number == 901 or issue["stateReason"] == "NOT_PLANNED":
            continue
        ticked, total = criteria(issue["body"])
        closed = issue["state"] == "CLOSED"
        row = totals.setdefault(group(number), [0, 0, 0, 0])
        row[0] += total if closed else ticked
        row[1] += total
        row[2] += closed
        row[3] += 1

    for name, (done, total, closed, tickets) in sorted(totals.items()):
        share = done / total if total else 0
        print(f"{name}: {done}/{total} criteria ({share:.0%}), {closed}/{tickets} tickets closed")


if __name__ == "__main__":
    main()
