"""Mutation testing: inject one semantic defect at a time into the reference and
require the grader to fail on the named check."""
import shutil, subprocess, sys, tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
REF = (BASE / 'reference/pathway.py').read_text()

MUTS = [
    ('M01', 'drop_enroll_index', 'c01_prepare_indexes',
     "    db.execute('CREATE INDEX IF NOT EXISTS idx_outbox_topic ON outbox(topic, delivered, id)')\n", ""),
    ('M02', 'enroll_skips_progress', 'c02_enroll_basic',
     "        for (lid,) in rows:\n            db.execute('INSERT INTO progress",
     "        for (lid,) in []:\n            db.execute('INSERT INTO progress"),
    ('M03', 'duplicate_enroll_allowed', 'c03_enroll_invalid',
     "        if c is None or db.execute('SELECT 1 FROM enrollments WHERE enrollment_id=?', (eid,)).fetchone():",
     "        if c is None:"),
    ('M04', 'start_downgrades_completed', 'c04_start_lesson',
     "        if cur[0] != 'completed':\n            db.execute(\"UPDATE progress SET state='in_progress', credits_awarded=0, updated_ts=? \"",
     "        if True:\n            db.execute(\"UPDATE progress SET state='in_progress', credits_awarded=0, updated_ts=? \""),
    ('M05', 'complete_wrong_credits', 'c05_complete_credits_idempotent',
     "        db.execute('UPDATE progress SET state=?, credits_awarded=?, updated_ts=? '\n                   'WHERE enrollment_id=? AND lesson_id=?', ('completed', l[0], ts, enrollment_id, lesson_id))",
     "        db.execute('UPDATE progress SET state=?, credits_awarded=?, updated_ts=? '\n                   'WHERE enrollment_id=? AND lesson_id=?', ('completed', l[0] + 1, ts, enrollment_id, lesson_id))"),
    ('M06', 'graduate_without_credits', 'c06_graduation_and_certificate',
     "        eligible = (req_pending == 0 and earned >= required_credits)",
     "        eligible = (req_pending == 0)"),
    ('M07', 'ignore_required_lessons', 'c07_not_graduated_without_requirements',
     "        req_pending = db.execute(\n            \"SELECT COUNT(*) FROM lessons l LEFT JOIN progress p ON p.enrollment_id=? AND p.lesson_id=l.lesson_id \"\n            \"WHERE l.course_id=? AND l.version=? AND l.required=1 AND COALESCE(p.state,'')<>'completed'\",\n            (enrollment_id, cid, ver)).fetchone()[0]",
     "        req_pending = 0"),
    ('M08', 'revise_allows_any_version', 'c08_revise_validation',
     "    if fv < 1 or tv != fv + 1 or ts < 0 or rc < 0 or rc > 200:",
     "    if fv < 1 or ts < 0 or rc < 0 or rc > 200:"),
    ('M09', 'revise_drops_added_count', 'c09_revise_mapping_merge_drop_add',
     "            out['added'] += added_enr",
     "            out['added'] += 0"),
    ('M10', 'merge_ignores_completed', 'c10_revise_merge_rules',
     "                    done = [x for x in cands if x[0] == 'completed']\n                    if done:\n                        st = 'completed'\n                        ca = min(cr, max(x[1] for x in done))",
     "                    done = []\n                    if done:\n                        st = 'completed'\n                        ca = min(cr, max(x[1] for x in done))"),
    ('M11', 'dropped_credits_counted', 'c11_revise_dropped_credits_excluded',
     "            eligible = (req_pending == 0 and earned >= rc)",
     "            eligible = (req_pending == 0 and earned + 100 >= rc)"),
    ('M12', 'certificate_always_reissued', 'c12_revise_certificate_uniqueness',
     "            if existing is None:\n                cert_id = CERT_PREFIX + enrollment_id + '-v' + str(ver)",
     "            if True:\n                cert_id = CERT_PREFIX + enrollment_id + '-v' + str(ver) + '-x' + str(len(db.execute('SELECT cert_id FROM certificates WHERE enrollment_id=?', (enrollment_id,)).fetchall()))"),
    ('M13', 'revise_migrates_completed', 'c13_revise_multiple_enrollments',
     "        enrs = db.execute(\"SELECT enrollment_id FROM enrollments WHERE course_id=? AND status='active' \"\n                          \"AND version=? ORDER BY enrollment_id\", (cid, fv)).fetchall()",
     "        enrs = db.execute(\"SELECT enrollment_id FROM enrollments WHERE course_id=? \"\n                          \"AND version=? ORDER BY enrollment_id\", (cid, fv)).fetchall()"),
    ('M14', 'revise_event_missing_fields', 'c14_revise_event_payloads',
     "                        _j({'added': added_enr, 'completed': comp, 'course_id': cid, 'dropped': dropped_enr,\n                            'eligible': eligible, 'enrollment_id': eid, 'from_version': fv,\n                            'in_progress': inprog, 'pending': pend, 'to_version': tv}), ts))",
     "                        _j({'enrollment_id': eid}), ts))"),
    ('M15', 'audit_wrong_required_pending', 'c15_audit_and_read_budget',
     "    req_pending = lrow[1]",
     "    req_pending = lrow[0] - completed"),
    ('M16', 'drain_returns_delivered_too', 'c16_drain_outbox',
     "        rows = db.execute('SELECT id, topic, course_id, enrollment_id, payload, created_ts FROM outbox '\n                          'WHERE delivered=0 ORDER BY id LIMIT ?', (limit,)).fetchall()",
     "        rows = db.execute('SELECT id, topic, course_id, enrollment_id, payload, created_ts FROM outbox '\n                          'ORDER BY id LIMIT ?', (limit,)).fetchall()"),
    ('M17', 'snapshot_counts_all_outbox', 'c17_snapshot_and_read_budget',
     "'(SELECT COUNT(*) FROM outbox WHERE course_id=? AND delivered=0)',",
     "'(SELECT COUNT(*) FROM outbox WHERE course_id=?)',"),
    ('M18', 'bool_accepted_as_int', 'c18_invalid_calls_leave_no_state',
     "def _is_int(v):\n    return isinstance(v, int) and not isinstance(v, bool)",
     "def _is_int(v):\n    return isinstance(v, int)"),
]


def main():
    caught = 0
    for mid, name, check, old, new in MUTS:
        if old not in REF:
            print(mid, name, 'BAD-MUTATION (pattern missing)')
            continue
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / 'pathway.py').write_text(REF.replace(old, new, 1))
            shutil.copy(BASE / 'reference/runbook.md', p / 'runbook.md')
            r = subprocess.run(['bash', str(BASE / 'verifier/run_verifier.sh'), str(p)],
                               text=True, capture_output=True)
            ok = r.returncode != 0 and ('FAIL ' + check) in r.stdout
            caught += ok
            print(mid, f'{name:30}', check.split('_', 1)[0], 'CAUGHT' if ok else 'MISSED')
            if not ok:
                print(r.stdout[-1200:], r.stderr[-400:])
    print(f'mutation: {caught}/{len(MUTS)} caught')
    raise SystemExit(int(caught != len(MUTS)))


if __name__ == '__main__':
    main()
