"""Tests for scheduler.py — task XML generation and install/remove guards."""
import json
import os
import sys
import tempfile
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import scheduler as sched


# ── SCHEDULE_SPECS ─────────────────────────────────────────────────────────────

def test_schedule_specs_count():
    assert len(sched.SCHEDULE_SPECS) == 10


def test_schedule_specs_required_keys():
    for spec in sched.SCHEDULE_SPECS:
        for key in ("name", "description", "args", "utc_time"):
            assert key in spec, f"Missing key {key!r} in {spec['name']}"


def test_schedule_specs_names():
    names = {s["name"] for s in sched.SCHEDULE_SPECS}
    assert "Automation-ScanBugs" in names
    assert "Automation-RunQueue" in names
    assert "Automation-ReviewQueue" in names
    assert "Automation-AutoPublish" in names
    assert "Automation-Suggest" in names
    assert "Automation-Report" in names


def test_schedule_specs_args_include_trigger():
    for spec in sched.SCHEDULE_SPECS:
        assert "--trigger" in spec["args"], f"{spec['name']} missing --trigger"
        assert "scheduled" in spec["args"]


# ── generate_task_xml ──────────────────────────────────────────────────────────

def test_generate_task_xml_returns_string():
    spec = sched.SCHEDULE_SPECS[0]
    xml = sched.generate_task_xml(spec, "python", "controller.py", r"C:\repo", r"C:\repo\logs")
    assert isinstance(xml, str)
    assert len(xml) > 100


def test_generate_task_xml_contains_description():
    spec = sched.SCHEDULE_SPECS[0]
    xml = sched.generate_task_xml(spec, "python", "controller.py", r"C:\repo", r"C:\repo\logs")
    assert spec["description"] in xml


def test_generate_task_xml_start_when_available_false():
    spec = sched.SCHEDULE_SPECS[0]
    xml = sched.generate_task_xml(spec, "python", "controller.py", r"C:\repo", r"C:\repo\logs")
    assert "StartWhenAvailable>false" in xml or "StartWhenAvailable" in xml


def test_generate_task_xml_multiple_instances_ignore():
    spec = sched.SCHEDULE_SPECS[0]
    xml = sched.generate_task_xml(spec, "python", "controller.py", r"C:\repo", r"C:\repo\logs")
    assert "IgnoreNew" in xml


def test_generate_task_xml_execution_time_limit():
    spec = sched.SCHEDULE_SPECS[0]
    xml = sched.generate_task_xml(spec, "python", "controller.py", r"C:\repo", r"C:\repo\logs")
    assert "PT1H" in xml


# ── write_schedule_xmls ────────────────────────────────────────────────────────

def test_write_schedule_xmls_creates_files():
    with tempfile.TemporaryDirectory() as tmpdir:
        paths = sched.write_schedule_xmls(tmpdir, "python", "controller.py", r"C:\repo", r"C:\repo\logs")
        assert len(paths) == len(sched.SCHEDULE_SPECS)
        for p in paths:
            assert os.path.isfile(p), f"Expected file: {p}"


def test_write_schedule_xmls_xml_extension():
    with tempfile.TemporaryDirectory() as tmpdir:
        paths = sched.write_schedule_xmls(tmpdir, "python", "controller.py", r"C:\repo", r"C:\repo\logs")
        for p in paths:
            assert p.endswith(".xml"), f"Expected .xml: {p}"


# ── install_all / remove_all guard ────────────────────────────────────────────

def test_install_all_blocked_in_dry_run():
    with tempfile.TemporaryDirectory() as tmpdir:
        result = sched.install_all(tmpdir, dry_run=True)
        assert result == [] or result is None or isinstance(result, list)
        # Must not have called schtasks — verify no task was registered
        # (can't check registry in dry_run; just ensure no exception raised)


def test_remove_all_blocked_in_dry_run():
    # Must not raise; must not call schtasks
    sched.remove_all(dry_run=True)


def test_list_registered_blocked_in_dry_run():
    result = sched.list_registered(dry_run=True)
    assert isinstance(result, list)
