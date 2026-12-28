"""Independent second implementation: SQL-heavy variant of the pathway contract.

Written from instruction.md with a different structure from the reference:
set-based reads, executemany writes, a single graduation predicate helper, and
tuple-encoded events.
"""
import json


def _int(x):
    return type(x) is int


def _txt(x):
    return type(x) is str and 0 < len(x) <= 64


def _dump(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'))


def _emit(db, topic, cid, eid, body, ts):
    db.execute('INSERT INTO outbox(topic, course_id, enrollment_id, payload, created_ts) VALUES(?,?,?,?,?)',
               (topic, cid, eid, _dump(body), ts))


def prepare(db):
    db.execute('CREATE INDEX IF NOT EXISTS ix_prog ON progress(enrollment_id, state, lesson_id)')
    db.execute('CREATE INDEX IF NOT EXISTS ix_enr ON enrollments(course_id, status, enrollment_id)')
    db.execute('CREATE INDEX IF NOT EXISTS ix_out ON outbox(topic, delivered, id)')
    return True


def enroll(db, req):
    if type(req) is not dict:
        return {'error': 'INVALID'}
    eid, cid, sid, ts = (req.get(k) for k in ('enrollment_id', 'course_id', 'student_id', 'ts'))
    if not (_txt(eid) and _txt(cid) and _txt(sid) and _int(ts) and ts >= 0):
        return {'error': 'INVALID'}
    db.execute('BEGIN IMMEDIATE')
    try:
        found = db.execute('SELECT current_version FROM courses WHERE course_id=?', (cid,)).fetchone()
        taken = db.execute('SELECT 1 FROM enrollments WHERE enrollment_id=?', (eid,)).fetchone()
        if found is None or taken is not None:
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        ver = found[0]
        lids = [r[0] for r in db.execute('SELECT lesson_id FROM lessons WHERE course_id=? AND version=? '
                                        'ORDER BY seq', (cid, ver)).fetchall()]
        db.execute('INSERT INTO enrollments(enrollment_id, course_id, student_id, version, status, enrolled_ts) '
                   'VALUES(?,?,?,?,?,?)', (eid, cid, sid, ver, 'active', ts))
        db.executemany('INSERT INTO progress(enrollment_id, lesson_id, state, credits_awarded, updated_ts) '
                       'VALUES(?,?,?,?,?)', [(eid, l, 'pending', 0, ts) for l in lids])
        _emit(db, 'enrollment.created', cid, eid,
              {'enrollment_id': eid, 'course_id': cid, 'student_id': sid, 'version': ver}, ts)
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
    return {'enrollment_id': eid, 'version': ver, 'lessons': len(lids), 'events': 1}


def _active_enrollment(db, eid):
    return db.execute('SELECT course_id, version FROM enrollments WHERE enrollment_id=? AND status=?',
                      (eid, 'active')).fetchone()


def _in_version(db, cid, ver, lid):
    return db.execute('SELECT 1 FROM lessons WHERE course_id=? AND version=? AND lesson_id=?',
                      (cid, ver, lid)).fetchone() is not None


def start_lesson(db, enrollment_id, lesson_id, ts):
    if not (_txt(enrollment_id) and _txt(lesson_id) and _int(ts) and ts >= 0):
        return {'error': 'INVALID'}
    db.execute('BEGIN IMMEDIATE')
    try:
        row = _active_enrollment(db, enrollment_id)
        if row is None or not _in_version(db, row[0], row[1], lesson_id):
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        cur = db.execute('SELECT state FROM progress WHERE enrollment_id=? AND lesson_id=?',
                         (enrollment_id, lesson_id)).fetchone()
        if cur is None:
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        if cur[0] == 'completed':
            state = 'completed'
        else:
            state = 'in_progress'
            db.execute("UPDATE progress SET state='in_progress', credits_awarded=0, updated_ts=? "
                       'WHERE enrollment_id=? AND lesson_id=?', (ts, enrollment_id, lesson_id))
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
    return {'enrollment_id': enrollment_id, 'lesson_id': lesson_id, 'state': state}


def _graduate(db, eid, cid, ver, ts):
    """Return (eligible, issued) after progress for the enrollment is final."""
    missing = db.execute(
        "SELECT COUNT(*) FROM lessons l WHERE l.course_id=? AND l.version=? AND l.required=1 "
        "AND NOT EXISTS (SELECT 1 FROM progress p WHERE p.enrollment_id=? AND p.lesson_id=l.lesson_id "
        "AND p.state='completed')", (cid, ver, eid)).fetchone()[0]
    earned = db.execute('SELECT COALESCE(SUM(credits_awarded),0) FROM progress WHERE enrollment_id=?',
                        (eid,)).fetchone()[0]
    need = db.execute('SELECT required_credits FROM courses WHERE course_id=?', (cid,)).fetchone()[0]
    eligible = (missing == 0 and earned >= need)
    issued = 0
    if eligible:
        has = db.execute('SELECT 1 FROM certificates WHERE enrollment_id=? LIMIT 1', (eid,)).fetchone()
        if has is None:
            cert = 'CERT-%s-v%d' % (eid, ver)
            db.execute('INSERT INTO certificates(cert_id, enrollment_id, course_id, version, issued_ts) '
                       'VALUES(?,?,?,?,?)', (cert, eid, cid, ver, ts))
            _emit(db, 'certificate.issued', cid, eid,
                  {'cert_id': cert, 'course_id': cid, 'enrollment_id': eid, 'version': ver}, ts)
            issued = 1
        db.execute("UPDATE enrollments SET status='completed' WHERE enrollment_id=?", (eid,))
    return eligible, issued


def complete_lesson(db, enrollment_id, lesson_id, ts):
    if not (_txt(enrollment_id) and _txt(lesson_id) and _int(ts) and ts >= 0):
        return {'error': 'INVALID'}
    db.execute('BEGIN IMMEDIATE')
    try:
        row = _active_enrollment(db, enrollment_id)
        if row is None or not _in_version(db, row[0], row[1], lesson_id):
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        cid, ver = row
        cr = db.execute('SELECT credits FROM lessons WHERE course_id=? AND version=? AND lesson_id=?',
                        (cid, ver, lesson_id)).fetchone()[0]
        db.execute("UPDATE progress SET state='completed', credits_awarded=?, updated_ts=? "
                   'WHERE enrollment_id=? AND lesson_id=?', (cr, ts, enrollment_id, lesson_id))
        eligible, issued = _graduate(db, enrollment_id, cid, ver, ts)
        credits = db.execute('SELECT COALESCE(SUM(credits_awarded),0) FROM progress WHERE enrollment_id=?',
                             (enrollment_id,)).fetchone()[0]
        st = db.execute('SELECT status FROM enrollments WHERE enrollment_id=?',
                        (enrollment_id,)).fetchone()[0]
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
    return {'enrollment_id': enrollment_id, 'graduated': st == 'completed', 'eligible': eligible,
            'credits': credits, 'certificates': issued}


def revise(db, req):
    if type(req) is not dict:
        return {'error': 'INVALID'}
    cid = req.get('course_id')
    fv = req.get('from_version')
    tv = req.get('to_version')
    ts = req.get('ts')
    rc = req.get('required_credits')
    ls = req.get('lessons')
    mp = req.get('mapping', {})
    if not (_txt(cid) and _int(fv) and _int(tv) and _int(ts) and _int(rc)):
        return {'error': 'INVALID'}
    if fv < 1 or tv != fv + 1 or ts < 0 or not (0 <= rc <= 200):
        return {'error': 'INVALID'}
    if type(ls) is not list or not (1 <= len(ls) <= 200) or type(mp) is not dict:
        return {'error': 'INVALID'}
    clean = {}
    seqs = set()
    for it in ls:
        if type(it) is not dict:
            return {'error': 'INVALID'}
        lid, seq, cr, rq = it.get('lesson_id'), it.get('seq'), it.get('credits'), it.get('required')
        if not (_txt(lid) and _int(seq) and _int(cr) and type(rq) is bool):
            return {'error': 'INVALID'}
        if seq < 1 or not (0 <= cr <= 10) or lid in clean or seq in seqs:
            return {'error': 'INVALID'}
        seqs.add(seq)
        clean[lid] = (seq, cr, 1 if rq else 0)
    for k, v in mp.items():
        if not _txt(k) or (v is not None and not _txt(v)):
            return {'error': 'INVALID'}
    ordered = sorted(clean.items(), key=lambda kv: kv[1][0])
    db.execute('BEGIN IMMEDIATE')
    try:
        cur = db.execute('SELECT current_version FROM courses WHERE course_id=?', (cid,)).fetchone()
        if cur is None or cur[0] != fv:
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        if db.execute('SELECT 1 FROM lessons WHERE course_id=? AND version=? LIMIT 1', (cid, tv)).fetchone():
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        old = {r[0] for r in db.execute('SELECT lesson_id FROM lessons WHERE course_id=? AND version=?',
                                        (cid, fv)).fetchall()}
        for k, v in mp.items():
            if k not in old or (v is not None and v not in clean):
                db.execute('ROLLBACK')
                return {'error': 'INVALID'}
        db.executemany('INSERT INTO lessons(course_id, version, lesson_id, seq, credits, required) '
                       'VALUES(?,?,?,?,?,?)',
                       [(cid, tv, lid, v[0], v[1], v[2]) for lid, v in ordered])
        db.execute('UPDATE courses SET current_version=?, required_credits=? WHERE course_id=?', (tv, rc, cid))
        enrs = [r[0] for r in db.execute("SELECT enrollment_id FROM enrollments WHERE course_id=? "
                                        "AND status='active' AND version=? ORDER BY enrollment_id",
                                        (cid, fv)).fetchall()]
        _emit(db, 'course.revised', cid, None,
              {'course_id': cid, 'from_version': fv, 'to_version': tv, 'lessons': len(clean),
               'migrated': len(enrs)}, ts)
        total_drop = 0
        total_add = 0
        total_elig = 0
        total_cert = 0
        events = 1
        for eid in enrs:
            incoming = {}
            dropped = 0
            for lid, st, ca in db.execute('SELECT lesson_id, state, credits_awarded FROM progress '
                                          'WHERE enrollment_id=?', (eid,)).fetchall():
                tgt = mp.get(lid, lid)
                if tgt is None or tgt not in clean:
                    dropped += 1
                    continue
                incoming.setdefault(tgt, []).append((st, ca))
            added = 0
            done_cnt = 0
            prog_cnt = 0
            pend_cnt = 0
            for lid, (seq, cr, rq) in ordered:
                got = incoming.get(lid)
                if not got:
                    st, ca = 'pending', 0
                    added += 1
                else:
                    if any(s == 'completed' for s, _ in got):
                        st = 'completed'
                        ca = min(cr, max(c for s, c in got if s == 'completed'))
                    elif any(s == 'in_progress' for s, _ in got):
                        st, ca = 'in_progress', 0
                    else:
                        st, ca = 'pending', 0
                if st == 'completed':
                    done_cnt += 1
                elif st == 'in_progress':
                    prog_cnt += 1
                else:
                    pend_cnt += 1
                incoming[lid] = (st, ca)
            db.execute('DELETE FROM progress WHERE enrollment_id=?', (eid,))
            db.executemany('INSERT INTO progress(enrollment_id, lesson_id, state, credits_awarded, updated_ts) '
                           'VALUES(?,?,?,?,?)',
                           [(eid, lid, incoming[lid][0], incoming[lid][1], ts) for lid, _ in ordered])
            db.execute('UPDATE enrollments SET version=? WHERE enrollment_id=?', (tv, eid))
            eligible, issued = _graduate(db, eid, cid, tv, ts)
            total_drop += dropped
            total_add += added
            total_elig += 1 if eligible else 0
            total_cert += issued
            _emit(db, 'enrollment.migrated', cid, eid,
                  {'enrollment_id': eid, 'course_id': cid, 'from_version': fv, 'to_version': tv,
                   'added': added, 'dropped': dropped, 'completed': done_cnt, 'pending': pend_cnt,
                   'in_progress': prog_cnt, 'eligible': eligible}, ts)
            events += 1 + issued
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
    return {'course_id': cid, 'to_version': tv, 'migrated': len(enrs), 'dropped': total_drop,
            'added': total_add, 'eligible': total_elig, 'certificates': total_cert, 'events': events}


def audit(db, enrollment_id):
    if not _txt(enrollment_id):
        return {'error': 'INVALID'}
    row = db.execute('SELECT e.course_id, e.version, e.status, c.required_credits FROM enrollments e '
                     'JOIN courses c ON c.course_id=e.course_id WHERE e.enrollment_id=?',
                     (enrollment_id,)).fetchone()
    if row is None:
        return {'error': 'INVALID'}
    cid, ver, status, rc = row
    agg = db.execute('SELECT COALESCE(SUM(state=?),0), COALESCE(SUM(state=?),0), '
                     'COALESCE(SUM(state=?),0), COALESCE(SUM(credits_awarded),0) FROM progress '
                     'WHERE enrollment_id=?', ('completed', 'in_progress', 'pending', enrollment_id)).fetchone()
    lesson_row = db.execute('SELECT COUNT(*), COALESCE(SUM(CASE WHEN l.required=1 AND NOT EXISTS '
                            "(SELECT 1 FROM progress p WHERE p.enrollment_id=? AND p.lesson_id=l.lesson_id "
                            "AND p.state='completed') THEN 1 ELSE 0 END),0) FROM lessons l "
                            'WHERE l.course_id=? AND l.version=?',
                            (enrollment_id, cid, ver)).fetchone()
    cert = db.execute('SELECT cert_id FROM certificates WHERE enrollment_id=? '
                      'ORDER BY version DESC, cert_id DESC LIMIT 1', (enrollment_id,)).fetchone()
    earned = agg[3]
    rp = lesson_row[1]
    return {'enrollment_id': enrollment_id, 'course_id': cid, 'version': ver, 'status': status,
            'lessons': lesson_row[0], 'completed': agg[0], 'in_progress': agg[1], 'pending': agg[2],
            'required_pending': rp, 'credits_earned': earned, 'credits_required': rc,
            'eligible': (rp == 0 and earned >= rc), 'certificate': cert[0] if cert else None}


def drain_outbox(db, limit):
    if not _int(limit) or not (0 <= limit <= 500):
        return {'error': 'INVALID'}
    db.execute('BEGIN IMMEDIATE')
    try:
        rows = db.execute('SELECT id, topic, course_id, enrollment_id, payload, created_ts FROM outbox '
                          'WHERE delivered=0 ORDER BY id LIMIT ?', (limit,)).fetchall()
        events = [{'id': r[0], 'topic': r[1], 'course_id': r[2], 'enrollment_id': r[3],
                   'payload': json.loads(r[4]), 'created_ts': r[5]} for r in rows]
        if rows:
            db.executemany('UPDATE outbox SET delivered=1 WHERE id=?', [(r[0],) for r in rows])
        left = db.execute('SELECT COUNT(*) FROM outbox WHERE delivered=0').fetchone()[0]
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
    return {'events': events, 'remaining': left}


def snapshot(db, course_id):
    if not _txt(course_id):
        return {'error': 'INVALID'}
    row = db.execute('SELECT current_version FROM courses WHERE course_id=?', (course_id,)).fetchone()
    if row is None:
        return {'error': 'INVALID'}
    ver = row[0]
    lessons = db.execute('SELECT COUNT(*) FROM lessons WHERE course_id=? AND version=?',
                         (course_id, ver)).fetchone()[0]
    agg = db.execute("SELECT COUNT(*), COALESCE(SUM(status='active'),0), COALESCE(SUM(status='completed'),0) "
                     'FROM enrollments WHERE course_id=?', (course_id,)).fetchone()
    extra = db.execute('SELECT (SELECT COUNT(*) FROM certificates WHERE course_id=?), '
                       '(SELECT COUNT(*) FROM outbox WHERE course_id=? AND delivered=0)',
                       (course_id, course_id)).fetchone()
    return {'course_id': course_id, 'version': ver, 'lessons': lessons, 'enrollments': agg[0],
            'active': agg[1], 'completed': agg[2], 'certificates': extra[0], 'outbox_pending': extra[1]}
