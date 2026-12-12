import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "reconcile_check.py"


def saved(tmp, name, rows):
    p = tmp / f"{name.replace(' ', '-')}.json"
    p.write_text(json.dumps({"kind": "hf14-check", "reviewer": name, "signoffs": [
        {"item_id": i, "answer": a, "note": n, "values": {"HR": "0.9"}, "fingerprint": f, "signed_at": "2026-12-12T10:00:00Z"} for i, a, n, f in rows]}), encoding="utf-8")
    return str(p)


def run(tmp, *files):
    return subprocess.run([sys.executable, str(SCRIPT), *files, "--out", str(tmp / "out")], capture_output=True, text=True)


def test_agreement_disagreement_and_waiting(tmp_path):
    a = saved(tmp_path, "Ann A", [("T|x", "signed off", "", "1"), ("T|y", "signed off", "", "1"), ("T|z", "signed off", "", "1")])
    b = saved(tmp_path, "Ben B", [("T|x", "signed off", "", "1"), ("T|y", "query", "=says 8", "1")])
    r = run(tmp_path, a, b)
    assert r.returncode == 0 and r.stdout.startswith("1 agreed by two people, 1 to settle, 1 waiting"), r
    assert "WRONG: =says 8" in (tmp_path / "out" / "disagreements.csv").read_text(encoding="utf-8-sig")


def test_stops_on_different_page_versions(tmp_path):
    a = saved(tmp_path, "Ann A", [("T|x", "signed off", "", "1")])
    b = saved(tmp_path, "Ben B", [("T|x", "signed off", "", "2")])
    r = run(tmp_path, a, b)
    assert r.returncode != 0 and "different versions" in r.stderr


def test_one_person_twice_is_not_two_people(tmp_path):
    a = saved(tmp_path, "Ann A", [("T|x", "signed off", "", "1")])
    r = run(tmp_path, a, a)
    assert r.returncode == 0 and r.stdout.startswith("0 agreed"), r


def test_stops_on_a_file_that_is_not_ours(tmp_path):
    p = tmp_path / "n.json"
    p.write_text("{}", encoding="utf-8")
    assert run(tmp_path, str(p)).returncode != 0
