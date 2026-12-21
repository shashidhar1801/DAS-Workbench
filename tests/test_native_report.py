"""A full native report must reject the opposite Qt platform, incomplete counts and unfrozen runs."""
import json,sys,subprocess
from pathlib import Path
import pytest

@pytest.mark.skipif(sys.platform not in {"darwin","win32"}, reason="native report host")
@pytest.mark.parametrize("fault", ["platform","missing","offscreen","unfrozen","partial_checks"])
def test_native_gate_rejects_fault(tmp_path, fault):
    wanted={"darwin":"cocoa","win32":"windows"}[sys.platform]
    q=[dict(platform=wanted,status="PASS",frozen=True) for _ in range(14)]
    if fault=="platform":q[0]["platform"]="windows" if wanted=="cocoa" else "cocoa"
    if fault=="offscreen":q[4]["platform"]="offscreen"
    if fault=="unfrozen":q[9]["frozen"]=False
    if fault=="missing":q.pop()
    (tmp_path/"cases").mkdir()
    (tmp_path/"cases/workflows.json").write_text(json.dumps(q),encoding="utf8")
    (tmp_path/"comparison_summary.json").write_text(json.dumps(dict(completed=44,checks=695 if fault=="partial_checks" else 696,reopened=12,failures=[])),encoding="utf8")
    script=Path(__file__).resolve().parents[1]/"validation/summarise_arrays.py"
    run=subprocess.run([sys.executable,str(script),str(tmp_path)],capture_output=True,timeout=60)
    expected="Expected 14 native "+wanted+" workflows" if fault in {"offscreen","platform","missing"} else "Incomplete or failed checks"
    assert run.returncode!=0 and expected.encode() in run.stderr
    assert not (tmp_path/"case_table.csv").exists()
