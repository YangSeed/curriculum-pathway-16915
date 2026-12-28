"""Reference implementation: online-education curriculum revision and learning-path migration."""
import json

MAX_LESSONS = 200
MAX_OUTBOX = 500
CERT_PREFIX = 'CERT-'


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _ok_str(v, limit=64):
    return isinstance(v, str) and 0 < len(v) <= limit


def _j(payload):
    return json.dumps(payload, sort_keys=True, separators=(',', ':'))


def prepare(db):
    db.execute('CREATE INDEX IF NOT EXISTS idx_progress_enr ON progress(enrollment_id, state, lesson_id)')
    db.execute('CREATE INDEX IF NOT EXISTS idx_enroll_course ON enrollments(course_id, status, enrollment_id)')
    db.execute('CREATE INDEX IF NOT EXISTS idx_outbox_topic ON outbox(topic, delivered, id)')
    return True


def enroll(db, req):
    if not isinstance(req, dict):
        return {'error': 'INVALID'}
    eid = req.get('enrollment_id')
    cid = req.get('course_id')
    sid = req.get('student_id')
    ts = req.get('ts')
    if not (_ok_str(eid) and _ok_str(cid) and _ok_str(sid) and _is_int(ts) and ts >= 0):
        return {'error': 'INVALID'}
    db.execute('BEGIN IMMEDIATE')
    try:
        c = db.execute('SELECT current_version FROM courses WHERE course_id=?', (cid,)).fetchone()
        if c is None or db.execute('SELECT 1 FROM enrollments WHERE enrollment_id=?', (eid,)).fetchone():
            db.execute('ROLLBACK')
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
                   ('enrollment.created', cid, eid, _j(payload), ts))
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
    return {'enrollment_id': eid, 'version': ver, 'lessons': len(rows), 'events': 1}


def start_lesson(db, enrollment_id, lesson_id, ts):
    if not (_ok_str(enrollment_id) and _ok_str(lesson_id) and _is_int(ts) and ts >= 0):
        return {'error': 'INVALID'}
    db.execute('BEGIN IMMEDIATE')
    try:
        e = db.execute('SELECT course_id, version, status FROM enrollments WHERE enrollment_id=?',
                       (enrollment_id,)).fetchone()
        if e is None or e[2] != 'active':
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        cid, ver, _ = e
        l = db.execute('SELECT 1 FROM lessons WHERE course_id=? AND version=? AND lesson_id=?',
                       (cid, ver, lesson_id)).fetchone()
        if l is None:
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        cur = db.execute('SELECT state FROM progress WHERE enrollment_id=? AND lesson_id=?',
                         (enrollment_id, lesson_id)).fetchone()
        if cur is None:
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        if cur[0] != 'completed':
            db.execute("UPDATE progress SET state='in_progress', credits_awarded=0, updated_ts=? "
                       'WHERE enrollment_id=? AND lesson_id=?', (ts, enrollment_id, lesson_id))
            state = 'in_progress'
        else:
            state = 'completed'
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
    return {'enrollment_id': enrollment_id, 'lesson_id': lesson_id, 'state': state}


def complete_lesson(db, enrollment_id, lesson_id, ts):
    if not (_ok_str(enrollment_id) and _ok_str(lesson_id) and _is_int(ts) and ts >= 0):
        return {'error': 'INVALID'}
    db.execute('BEGIN IMMEDIATE')
    try:
        e = db.execute('SELECT course_id, version, status FROM enrollments WHERE enrollment_id=?',
                       (enrollment_id,)).fetchone()
        if e is None or e[2] != 'active':
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        cid, ver, _ = e
        l = db.execute('SELECT credits FROM lessons WHERE course_id=? AND version=? AND lesson_id=?',
                       (cid, ver, lesson_id)).fetchone()
        if l is None:
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        db.execute('UPDATE progress SET state=?, credits_awarded=?, updated_ts=? '
                   'WHERE enrollment_id=? AND lesson_id=?', ('completed', l[0], ts, enrollment_id, lesson_id))
        req_pending = db.execute(
            "SELECT COUNT(*) FROM lessons l LEFT JOIN progress p ON p.enrollment_id=? AND p.lesson_id=l.lesson_id "
            "WHERE l.course_id=? AND l.version=? AND l.required=1 AND COALESCE(p.state,'')<>'completed'",
            (enrollment_id, cid, ver)).fetchone()[0]
        earned = db.execute('SELECT COALESCE(SUM(credits_awarded),0) FROM progress WHERE enrollment_id=?',
                            (enrollment_id,)).fetchone()[0]
        required_credits = db.execute('SELECT required_credits FROM courses WHERE course_id=?',
                                      (cid,)).fetchone()[0]
        eligible = (req_pending == 0 and earned >= required_credits)
        graduated = False
        certs = 0
        if eligible:
            existing = db.execute('SELECT cert_id FROM certificates WHERE enrollment_id=? '
                                  'ORDER BY version DESC, cert_id DESC LIMIT 1', (enrollment_id,)).fetchone()
            if existing is None:
                cert_id = CERT_PREFIX + enrollment_id + '-v' + str(ver)
                db.execute('INSERT INTO certificates(cert_id, enrollment_id, course_id, version, issued_ts) '
                           'VALUES(?,?,?,?,?)', (cert_id, enrollment_id, cid, ver, ts))
                payload = {'cert_id': cert_id, 'course_id': cid, 'enrollment_id': enrollment_id, 'version': ver}
                db.execute('INSERT INTO outbox(topic, course_id, enrollment_id, payload, created_ts) '
                           'VALUES(?,?,?,?,?)', ('certificate.issued', cid, enrollment_id, _j(payload), ts))
                certs = 1
            db.execute("UPDATE enrollments SET status='completed' WHERE enrollment_id=?", (enrollment_id,))
            graduated = True
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
    return {'enrollment_id': enrollment_id, 'graduated': graduated, 'eligible': eligible,
            'credits': earned, 'certificates': certs}


def revise(db, req):
    if not isinstance(req, dict):
        return {'error': 'INVALID'}
    cid = req.get('course_id')
    fv = req.get('from_version')
    tv = req.get('to_version')
    ts = req.get('ts')
    rc = req.get('required_credits')
    ls = req.get('lessons')
    mp = req.get('mapping', {})
    if not (_ok_str(cid) and _is_int(fv) and _is_int(tv) and _is_int(ts) and _is_int(rc)):
        return {'error': 'INVALID'}
    if fv < 1 or tv != fv + 1 or ts < 0 or rc < 0 or rc > 200:
        return {'error': 'INVALID'}
    if not isinstance(ls, list) or not (1 <= len(ls) <= MAX_LESSONS) or not isinstance(mp, dict):
        return {'error': 'INVALID'}
    clean = []
    ids = set()
    seqs = set()
    for it in ls:
        if not isinstance(it, dict):
            return {'error': 'INVALID'}
        lid = it.get('lesson_id')
        seq = it.get('seq')
        cr = it.get('credits')
        rq = it.get('required')
        if not (_ok_str(lid) and _is_int(seq) and _is_int(cr) and isinstance(rq, bool)):
            return {'error': 'INVALID'}
        if seq < 1 or cr < 0 or cr > 10 or lid in ids or seq in seqs:
            return {'error': 'INVALID'}
        ids.add(lid)
        seqs.add(seq)
        clean.append((lid, seq, cr, 1 if rq else 0))
    for k, v in mp.items():
        if not _ok_str(k):
            return {'error': 'INVALID'}
        if v is not None and not _ok_str(v):
            return {'error': 'INVALID'}
    clean.sort(key=lambda x: x[1])
    db.execute('BEGIN IMMEDIATE')
    try:
        c = db.execute('SELECT current_version FROM courses WHERE course_id=?', (cid,)).fetchone()
        if c is None or c[0] != fv:
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        if db.execute('SELECT 1 FROM lessons WHERE course_id=? AND version=? LIMIT 1', (cid, tv)).fetchone():
            db.execute('ROLLBACK')
            return {'error': 'INVALID'}
        old_ids = {r[0] for r in db.execute('SELECT lesson_id FROM lessons WHERE course_id=? AND version=?',
                                            (cid, fv)).fetchall()}
        for k, v in mp.items():
            if k not in old_ids or (v is not None and v not in ids):
                db.execute('ROLLBACK')
                return {'error': 'INVALID'}
        for lid, seq, cr, rq in clean:
            db.execute('INSERT INTO lessons(course_id, version, lesson_id, seq, credits, required) '
                       'VALUES(?,?,?,?,?,?)', (cid, tv, lid, seq, cr, rq))
        db.execute('UPDATE courses SET current_version=?, required_credits=? WHERE course_id=?', (tv, rc, cid))
        enrs = db.execute("SELECT enrollment_id FROM enrollments WHERE course_id=? AND status='active' "
                          "AND version=? ORDER BY enrollment_id", (cid, fv)).fetchall()
        out = {'course_id': cid, 'to_version': tv, 'migrated': len(enrs), 'dropped': 0,
               'added': 0, 'eligible': 0, 'certificates': 0, 'events': 0}
        db.execute('INSERT INTO outbox(topic, course_id, enrollment_id, payload, created_ts) VALUES(?,?,?,?,?)',
                   ('course.revised', cid, None,
                    _j({'course_id': cid, 'from_version': fv, 'to_version': tv,
                        'lessons': len(clean), 'migrated': len(enrs)}), ts))
        out['events'] += 1
        for (eid,) in enrs:
            rows = db.execute('SELECT lesson_id, state, credits_awarded FROM progress WHERE enrollment_id=?',
                              (eid,)).fetchall()
            src = {}
            dropped_enr = 0
            for lid, state, ca in rows:
                target = mp.get(lid, lid)
                if target is None or target not in ids:
                    dropped_enr += 1
                    continue
                src.setdefault(target, []).append((state, ca))
            newrows = []
            added_enr = 0
            comp = 0
            inprog = 0
            pend = 0
            for lid, seq, cr, rq in clean:
                cands = src.get(lid)
                if not cands:
                    st, ca = 'pending', 0
                    added_enr += 1
                else:
                    done = [x for x in cands if x[0] == 'completed']
                    if done:
                        st = 'completed'
                        ca = min(cr, max(x[1] for x in done))
                    elif any(x[0] == 'in_progress' for x in cands):
                        st, ca = 'in_progress', 0
                    else:
                        st, ca = 'pending', 0
                if st == 'completed':
                    comp += 1
                elif st == 'in_progress':
                    inprog += 1
                else:
                    pend += 1
                newrows.append((eid, lid, st, ca, ts))
            db.execute('DELETE FROM progress WHERE enrollment_id=?', (eid,))
            for r in newrows:
                db.execute('INSERT INTO progress(enrollment_id, lesson_id, state, credits_awarded, updated_ts) '
                           'VALUES(?,?,?,?,?)', r)
            db.execute('UPDATE enrollments SET version=? WHERE enrollment_id=?', (tv, eid))
            stmap = {r[1]: r[2] for r in newrows}
            earned = sum(r[3] for r in newrows)
            req_pending = sum(1 for lid, seq, cr, rq in clean if rq and stmap[lid] != 'completed')
            eligible = (req_pending == 0 and earned >= rc)
            issued = 0
            if eligible:
                out['eligible'] += 1
                ex = db.execute('SELECT 1 FROM certificates WHERE enrollment_id=? LIMIT 1', (eid,)).fetchone()
                if ex is None:
                    cert_id = CERT_PREFIX + eid + '-v' + str(tv)
                    db.execute('INSERT INTO certificates(cert_id, enrollment_id, course_id, version, issued_ts) '
                               'VALUES(?,?,?,?,?)', (cert_id, eid, cid, tv, ts))
                    issued = 1
                    out['certificates'] += 1
                db.execute("UPDATE enrollments SET status='completed' WHERE enrollment_id=?", (eid,))
            out['dropped'] += dropped_enr
            out['added'] += added_enr
            db.execute('INSERT INTO outbox(topic, course_id, enrollment_id, payload, created_ts) VALUES(?,?,?,?,?)',
                       ('enrollment.migrated', cid, eid,
                        _j({'added': added_enr, 'completed': comp, 'course_id': cid, 'dropped': dropped_enr,
                            'eligible': eligible, 'enrollment_id': eid, 'from_version': fv,
                            'in_progress': inprog, 'pending': pend, 'to_version': tv}), ts))
            out['events'] += 1
            if issued:
                db.execute('INSERT INTO outbox(topic, course_id, enrollment_id, payload, created_ts) '
                           'VALUES(?,?,?,?,?)',
                           ('certificate.issued', cid, eid,
                            _j({'cert_id': CERT_PREFIX + eid + '-v' + str(tv), 'course_id': cid,
                                'enrollment_id': eid, 'version': tv}), ts))
                out['events'] += 1
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
    return out


def audit(db, enrollment_id):
    if not _ok_str(enrollment_id):
        return {'error': 'INVALID'}
    row = db.execute('SELECT e.course_id, e.version, e.status, c.required_credits FROM enrollments e '
                     'JOIN courses c ON c.course_id=e.course_id WHERE e.enrollment_id=?',
                     (enrollment_id,)).fetchone()
    if row is None:
        return {'error': 'INVALID'}
    cid, ver, status, rc = row
    pc = {}
    for st, cnt, sm in db.execute('SELECT state, COUNT(*), COALESCE(SUM(credits_awarded),0) FROM progress '
                                  'WHERE enrollment_id=? GROUP BY state', (enrollment_id,)).fetchall():
        pc[st] = (cnt, sm)
    lrow = db.execute(
        "SELECT COUNT(*), COALESCE(SUM(CASE WHEN l.required=1 AND COALESCE(p.state,'')<>'completed' "
        "THEN 1 ELSE 0 END),0) FROM lessons l LEFT JOIN progress p ON p.enrollment_id=? AND p.lesson_id=l.lesson_id "
        "WHERE l.course_id=? AND l.version=?", (enrollment_id, cid, ver)).fetchone()
    cert = db.execute('SELECT cert_id FROM certificates WHERE enrollment_id=? '
                      'ORDER BY version DESC, cert_id DESC LIMIT 1', (enrollment_id,)).fetchone()
    completed = pc.get('completed', (0, 0))[0]
    inprog = pc.get('in_progress', (0, 0))[0]
    pending = pc.get('pending', (0, 0))[0]
    earned = sum(v[1] for v in pc.values())
    req_pending = lrow[1]
    return {'enrollment_id': enrollment_id, 'course_id': cid, 'version': ver, 'status': status,
            'lessons': lrow[0], 'completed': completed, 'in_progress': inprog, 'pending': pending,
            'required_pending': req_pending, 'credits_earned': earned, 'credits_required': rc,
            'eligible': (req_pending == 0 and earned >= rc),
            'certificate': cert[0] if cert else None}


def drain_outbox(db, limit):
    if not _is_int(limit) or limit < 0 or limit > MAX_OUTBOX:
        return {'error': 'INVALID'}
    db.execute('BEGIN IMMEDIATE')
    try:
        rows = db.execute('SELECT id, topic, course_id, enrollment_id, payload, created_ts FROM outbox '
                          'WHERE delivered=0 ORDER BY id LIMIT ?', (limit,)).fetchall()
        events = [{'id': r[0], 'topic': r[1], 'course_id': r[2], 'enrollment_id': r[3],
                   'payload': json.loads(r[4]), 'created_ts': r[5]} for r in rows]
        if rows:
            marks = ','.join('?' * len(rows))
            db.execute('UPDATE outbox SET delivered=1 WHERE id IN (' + marks + ')',
                       tuple(r[0] for r in rows))
        remaining = db.execute('SELECT COUNT(*) FROM outbox WHERE delivered=0').fetchone()[0]
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
    return {'events': events, 'remaining': remaining}


def snapshot(db, course_id):
    if not _ok_str(course_id):
        return {'error': 'INVALID'}
    c = db.execute('SELECT current_version FROM courses WHERE course_id=?', (course_id,)).fetchone()
    if c is None:
        return {'error': 'INVALID'}
    ver = c[0]
    lessons = db.execute('SELECT COUNT(*) FROM lessons WHERE course_id=? AND version=?',
                         (course_id, ver)).fetchone()[0]
    st = dict(db.execute('SELECT status, COUNT(*) FROM enrollments WHERE course_id=? GROUP BY status',
                         (course_id,)).fetchall())
    extra = db.execute('SELECT (SELECT COUNT(*) FROM certificates WHERE course_id=?), '
                       '(SELECT COUNT(*) FROM outbox WHERE course_id=? AND delivered=0)',
                       (course_id, course_id)).fetchone()
    return {'course_id': course_id, 'version': ver, 'lessons': lessons,
            'enrollments': sum(st.values()), 'active': st.get('active', 0),
            'completed': st.get('completed', 0), 'certificates': extra[0],
            'outbox_pending': extra[1]}
