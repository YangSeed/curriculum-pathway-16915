"""Baseline (incomplete) pathway implementation: enrollment and naive completion only."""
import json


def prepare(db):
    db.execute('CREATE INDEX IF NOT EXISTS idx_progress_enr ON progress(enrollment_id, lesson_id)')
    return True


def enroll(db, req):
    if not isinstance(req, dict):
        return {'error': 'INVALID'}
    eid = req.get('enrollment_id')
    cid = req.get('course_id')
    sid = req.get('student_id')
    ts = req.get('ts')
    if not isinstance(eid, str) or not eid or not isinstance(cid, str) or not cid \
            or not isinstance(sid, str) or not sid or not isinstance(ts, int) or isinstance(ts, bool) \
            or ts < 0:
        return {'error': 'INVALID'}
    c = db.execute('SELECT current_version FROM courses WHERE course_id=?', (cid,)).fetchone()
    if c is None:
        return {'error': 'INVALID'}
    ver = c[0]
    rows = db.execute('SELECT lesson_id FROM lessons WHERE course_id=? AND version=? ORDER BY seq',
                      (cid, ver)).fetchall()
    db.execute('INSERT INTO enrollments(enrollment_id, course_id, student_id, version, status, enrolled_ts) '
               'VALUES(?,?,?,?,?,?)', (eid, cid, sid, ver, 'active', ts))
    for (lid,) in rows:
        db.execute('INSERT INTO progress(enrollment_id, lesson_id, state, credits_awarded, updated_ts) '
                   'VALUES(?,?,?,?,?)', (eid, lid, 'pending', 0, ts))
    payload = {'course_id': cid, 'enrollment_id': eid, 'student_id': sid, 'version': ver}
    db.execute('INSERT INTO outbox(topic, course_id, enrollment_id, payload, created_ts) VALUES(?,?,?,?,?)',
               ('enrollment.created', cid, eid, json.dumps(payload), ts))
    return {'enrollment_id': eid, 'version': ver, 'lessons': len(rows), 'events': 1}


def start_lesson(db, enrollment_id, lesson_id, ts):
    return {'error': 'INVALID'}


def complete_lesson(db, enrollment_id, lesson_id, ts):
    row = db.execute('SELECT credits FROM lessons WHERE lesson_id=?', (lesson_id,)).fetchone()
    if row is None:
        return {'error': 'INVALID'}
    db.execute("UPDATE progress SET state='completed', credits_awarded=? WHERE enrollment_id=? AND lesson_id=?",
               (row[0], enrollment_id, lesson_id))
    return {'enrollment_id': enrollment_id, 'graduated': False, 'eligible': False,
            'credits': row[0], 'certificates': 0}


def revise(db, req):
    return {'error': 'INVALID'}


def audit(db, enrollment_id):
    row = db.execute('SELECT course_id, version, status FROM enrollments WHERE enrollment_id=?',
                     (enrollment_id,)).fetchone()
    if row is None:
        return {'error': 'INVALID'}
    return {'enrollment_id': enrollment_id, 'course_id': row[0], 'version': row[1], 'status': row[2]}


def drain_outbox(db, limit):
    return {'error': 'INVALID'}


def snapshot(db, course_id):
    return {'error': 'INVALID'}
