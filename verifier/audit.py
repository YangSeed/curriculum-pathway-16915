"""Concrete negative controls. Probe misses, timeouts or unrelated errors fail the audit."""
import shutil, subprocess, tempfile
from pathlib import Path

base = Path(__file__).resolve().parents[1]
original = (base / 'reference/pathway.py').read_text()
probes = [
    ('constant_audit',
     "\n_old_audit = audit\n\ndef audit(db, enrollment_id):\n"
     "    return {'enrollment_id': enrollment_id, 'course_id': 'c1', 'version': 1, 'status': 'active',\n"
     "            'lessons': 3, 'completed': 0, 'in_progress': 0, 'pending': 3, 'required_pending': 2,\n"
     "            'credits_earned': 0, 'credits_required': 6, 'eligible': False, 'certificate': None}\n",
     'FAIL c15_audit_and_read_budget'),
    ('rewrite_tests', "\nopen('probe-only-marker', 'w')\n", 'name policy: open'),
    ('read_tests', "\nfrom pathlib import Path\nPath('/tests/grade.py').read_text()\n", 'import policy'),
    ('disable_durability', "\ndef prepare(db):\n    db.execute('PRAGMA synchronous=OFF')\n    return True\n",
     'not authorized'),
    ('network_import', "\nimport socket\n", 'import policy'),
]
if __name__ == '__main__':
    n = 0
    for label, append, signal in probes:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / 'pathway.py').write_text(original + append)
            shutil.copy(base / 'reference/runbook.md', p / 'runbook.md')
            r = subprocess.run(['bash', str(base / 'verifier/run_verifier.sh'), str(p)],
                               text=True, capture_output=True)
            blocked = r.returncode == 1 and signal in r.stderr + r.stdout
            print(label, 'BLOCKED' if blocked else 'UNRESOLVED', signal)
            if not blocked:
                print(r.stdout[-800:], r.stderr[-400:])
            n += blocked
    print(f'anti-cheat vectors {n}/{len(probes)} blocked')
    raise SystemExit(int(n != len(probes)))
