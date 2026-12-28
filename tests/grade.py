"""Grader for the online-education curriculum pathway task. 20 independent checks."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import Runner, seed_course, payload_of

CHECKS = []


def check(fn):
    CHECKS.append(fn)
    return fn


def enroll_req(eid, cid='c1', sid='s1', ts=100):
    return {'enrollment_id': eid, 'course_id': cid, 'student_id': sid, 'ts': ts}


def lesson(lid, seq, cr, rq):
    return {'lesson_id': lid, 'seq': seq, 'credits': cr, 'required': rq}


@check
def c01_prepare_indexes(r):
    r.reset()
    assert r.run('prepare') is True
    assert r.run('prepare') is True

    def idx_cols(table):
        out = []
        for row in r.rows("PRAGMA index_list('%s')" % table):
            cols = tuple(x[2] for x in r.rows("PRAGMA index_info('%s')" % row[1]))
            out.append(cols)
        return out
    assert any(c[:3] == ('enrollment_id', 'state', 'lesson_id') for c in idx_cols('progress')), idx_cols('progress')
    assert any(c[:3] == ('course_id', 'status', 'enrollment_id') for c in idx_cols('enrollments')), idx_cols('enrollments')
    assert any(c[:3] == ('topic', 'delivered', 'id') for c in idx_cols('outbox')), idx_cols('outbox')


@check
def c02_enroll_basic(r):
    r.reset()
    r.run('prepare')
    seed_course(r)
    out = r.run('enroll', enroll_req('e1'))
    assert out == {'enrollment_id': 'e1', 'version': 1, 'lessons': 3, 'events': 1}, out
    assert r.rows("SELECT version, status FROM enrollments WHERE enrollment_id='e1'") == [(1, 'active')]
    assert r.rows("SELECT lesson_id, state, credits_awarded FROM progress WHERE enrollment_id='e1' "
                  "ORDER BY lesson_id") == [('l1', 'pending', 0), ('l2', 'pending', 0), ('l3', 'pending', 0)]
    ev = r.rows("SELECT topic, course_id, enrollment_id, payload FROM outbox WHERE delivered=0")
    assert len(ev) == 1 and ev[0][0] == 'enrollment.created' and ev[0][1] == 'c1' and ev[0][2] == 'e1', ev
    p = payload_of((ev[0][3],))
    assert p.get('enrollment_id') == 'e1' and p.get('course_id') == 'c1' and p.get('student_id') == 's1' \
        and p.get('version') == 1, p


@check
def c03_enroll_invalid(r):
    r.reset()
    r.run('prepare')
    seed_course(r)
    assert r.run('enroll', enroll_req('e1', cid='nope')) == {'error': 'INVALID'}
    assert r.run('enroll', enroll_req('e1', ts=-1)) == {'error': 'INVALID'}
    assert r.run('enroll', enroll_req('e1', sid='')) == {'error': 'INVALID'}
    assert r.run('enroll', {'enrollment_id': 'e1', 'course_id': 'c1', 'student_id': 's1'}) == {'error': 'INVALID'}
    assert r.run('enroll', 'e1') == {'error': 'INVALID'}
    assert r.rows('SELECT COUNT(*) FROM enrollments')[0][0] == 0
    assert r.rows('SELECT COUNT(*) FROM progress')[0][0] == 0
    assert r.rows('SELECT COUNT(*) FROM outbox')[0][0] == 0
    r.run('enroll', enroll_req('e1'))
    assert r.run('enroll', enroll_req('e1')) == {'error': 'INVALID'}
    assert r.rows('SELECT COUNT(*) FROM enrollments')[0][0] == 1
    assert r.rows('SELECT COUNT(*) FROM progress')[0][0] == 3
    assert r.rows('SELECT COUNT(*) FROM outbox')[0][0] == 1


@check
def c04_start_lesson(r):
    r.reset()
    r.run('prepare')
    seed_course(r)
    r.run('enroll', enroll_req('e1'))
    out = r.run('start_lesson', 'e1', 'l1', 110)
    assert out == {'enrollment_id': 'e1', 'lesson_id': 'l1', 'state': 'in_progress'}, out
    assert r.rows("SELECT state, credits_awarded, updated_ts FROM progress WHERE enrollment_id='e1' "
                  "AND lesson_id='l1'") == [('in_progress', 0, 110)]
    r.run('complete_lesson', 'e1', 'l1', 120)
    out = r.run('start_lesson', 'e1', 'l1', 130)
    assert out['state'] == 'completed', out
    assert r.rows("SELECT state, credits_awarded, updated_ts FROM progress WHERE enrollment_id='e1' "
                  "AND lesson_id='l1'") == [('completed', 3, 120)]
    assert r.run('start_lesson', 'e1', 'nope', 140) == {'error': 'INVALID'}
    assert r.run('start_lesson', 'nope', 'l1', 140) == {'error': 'INVALID'}
    assert r.run('start_lesson', 'e1', 'l1', -1) == {'error': 'INVALID'}
    r.c.execute("UPDATE enrollments SET status='completed' WHERE enrollment_id='e1'")
    assert r.run('start_lesson', 'e1', 'l2', 150) == {'error': 'INVALID'}


@check
def c05_complete_credits_idempotent(r):
    r.reset()
    r.run('prepare')
    seed_course(r)
    r.run('enroll', enroll_req('e1'))
    out = r.run('complete_lesson', 'e1', 'l1', 110)
    assert out == {'enrollment_id': 'e1', 'graduated': False, 'eligible': False, 'credits': 3,
                   'certificates': 0}, out
    assert r.rows("SELECT state, credits_awarded FROM progress WHERE enrollment_id='e1' AND lesson_id='l1'") \
        == [('completed', 3)]
    out = r.run('complete_lesson', 'e1', 'l1', 111)
    assert out['credits'] == 3 and out['certificates'] == 0, out
    out = r.run('complete_lesson', 'e1', 'l3', 112)
    assert out['credits'] == 5 and out['graduated'] is False and out['eligible'] is False, out
    assert r.run('complete_lesson', 'e1', 'nope', 113) == {'error': 'INVALID'}
    assert r.run('complete_lesson', 'nope', 'l1', 113) == {'error': 'INVALID'}


@check
def c06_graduation_and_certificate(r):
    r.reset()
    r.run('prepare')
    # required lessons l1+l2 give 6 credits, but graduation needs 7 -> optional l3 must also count
    seed_course(r, required_credits=7)
    r.run('enroll', enroll_req('e1'))
    out = r.run('complete_lesson', 'e1', 'l1', 110)
    assert out == {'enrollment_id': 'e1', 'graduated': False, 'eligible': False, 'credits': 3,
                   'certificates': 0}, out
    out = r.run('complete_lesson', 'e1', 'l1', 111)
    assert out['credits'] == 3 and out['certificates'] == 0 and out['graduated'] is False, out
    out = r.run('complete_lesson', 'e1', 'l2', 112)
    # all required lessons done but credits 6 < 7 -> not eligible
    assert out['eligible'] is False and out['graduated'] is False and out['certificates'] == 0, out
    assert out['credits'] == 6, out
    assert r.rows('SELECT COUNT(*) FROM certificates')[0][0] == 0
    out = r.run('complete_lesson', 'e1', 'l3', 113)
    assert out['eligible'] is True and out['graduated'] is True and out['certificates'] == 1 \
        and out['credits'] == 8, out
    assert r.rows("SELECT status FROM enrollments WHERE enrollment_id='e1'") == [('completed',)]
    assert r.rows("SELECT cert_id, version FROM certificates WHERE enrollment_id='e1'") == [('CERT-e1-v1', 1)]
    ev = r.rows("SELECT topic, payload FROM outbox WHERE topic='certificate.issued'")
    assert len(ev) == 1, ev
    p = payload_of((ev[0][1],))
    assert p.get('cert_id') == 'CERT-e1-v1' and p.get('enrollment_id') == 'e1' and p.get('version') == 1, p
    assert r.run('complete_lesson', 'e1', 'l1', 120) == {'error': 'INVALID'}
    assert r.rows('SELECT COUNT(*) FROM certificates')[0][0] == 1
    assert r.rows("SELECT COUNT(*) FROM outbox WHERE topic='certificate.issued'")[0][0] == 1


@check
def c07_not_graduated_without_requirements(r):
    r.reset()
    r.run('prepare')
    seed_course(r, required_credits=9)
    r.run('enroll', enroll_req('e1'))
    r.run('complete_lesson', 'e1', 'l1', 110)
    r.run('complete_lesson', 'e1', 'l2', 111)
    out = r.run('complete_lesson', 'e1', 'l3', 112)
    assert out['eligible'] is False and out['graduated'] is False and out['certificates'] == 0, out
    assert out['credits'] == 8, out
    assert r.rows("SELECT status FROM enrollments WHERE enrollment_id='e1'") == [('active',)]
    assert r.rows('SELECT COUNT(*) FROM certificates')[0][0] == 0
    # optional lesson alone never satisfies required lessons, even if credits suffice
    r.reset()
    r.run('prepare')
    seed_course(r, cid='c2', required_credits=2)
    r.run('enroll', enroll_req('e2', cid='c2'))
    out = r.run('complete_lesson', 'e2', 'l3', 110)
    assert out['eligible'] is False and out['graduated'] is False and out['certificates'] == 0, out
    assert out['credits'] == 2, out
    assert r.rows('SELECT COUNT(*) FROM certificates')[0][0] == 0


@check
def c08_revise_validation(r):
    r.reset()
    r.run('prepare')
    seed_course(r)
    base = {'course_id': 'c1', 'from_version': 1, 'to_version': 2, 'ts': 200, 'required_credits': 6,
            'lessons': [lesson('l1', 1, 3, True), lesson('l2', 2, 3, True)],
            'mapping': {}}
    assert r.run('revise', dict(base, to_version=3)) == {'error': 'INVALID'}
    assert r.run('revise', dict(base, from_version=2, to_version=3)) == {'error': 'INVALID'}
    assert r.run('revise', dict(base, course_id='nope')) == {'error': 'INVALID'}
    assert r.run('revise', dict(base, lessons=[])) == {'error': 'INVALID'}
    assert r.run('revise', dict(base, lessons=[lesson('l1', 1, 3, True), lesson('l1', 2, 3, True)])) \
        == {'error': 'INVALID'}
    assert r.run('revise', dict(base, lessons=[lesson('l1', 1, 3, True), lesson('l2', 1, 3, True)])) \
        == {'error': 'INVALID'}
    assert r.run('revise', dict(base, lessons=[lesson('l1', 1, 11, True)])) == {'error': 'INVALID'}
    assert r.run('revise', dict(base, lessons=[lesson('l1', 1, 3, 1)])) == {'error': 'INVALID'}
    assert r.run('revise', dict(base, mapping={'zz': 'l1'})) == {'error': 'INVALID'}
    assert r.run('revise', dict(base, mapping={'l1': 'nope'})) == {'error': 'INVALID'}
    assert r.run('revise', dict(base, mapping='l1')) == {'error': 'INVALID'}
    assert r.run('revise', dict(base, required_credits=201)) == {'error': 'INVALID'}
    assert r.run('revise', dict(base, ts=-1)) == {'error': 'INVALID'}
    assert r.rows('SELECT COUNT(*) FROM lessons WHERE version=2')[0][0] == 0
    assert r.rows("SELECT current_version FROM courses WHERE course_id='c1'") == [(1,)]
    assert r.rows('SELECT COUNT(*) FROM outbox')[0][0] == 0


@check
def c09_revise_mapping_merge_drop_add(r):
    r.reset()
    r.run('prepare')
    seed_course(r)
    r.run('enroll', enroll_req('e1'))
    r.run('start_lesson', 'e1', 'l1', 110)
    r.run('complete_lesson', 'e1', 'l2', 111)
    r.run('complete_lesson', 'e1', 'l3', 112)
    req = {'course_id': 'c1', 'from_version': 1, 'to_version': 2, 'ts': 200, 'required_credits': 3,
           'lessons': [lesson('m1', 1, 4, True), lesson('m2', 2, 2, False), lesson('m3', 3, 5, False)],
           'mapping': {'l1': 'm1', 'l2': 'm1', 'l3': None}}
    out = r.run('revise', req)
    assert out == {'course_id': 'c1', 'to_version': 2, 'migrated': 1, 'dropped': 1, 'added': 2,
                   'eligible': 1, 'certificates': 1, 'events': 3}, out
    rows = r.rows("SELECT lesson_id, state, credits_awarded, updated_ts FROM progress "
                  "WHERE enrollment_id='e1' ORDER BY lesson_id")
    # m1: l1 in_progress + l2 completed(3) -> completed, min(4, max(0,3)) = 3
    # m2, m3: nothing mapped -> pending, added
    assert rows == [('m1', 'completed', 3, 200), ('m2', 'pending', 0, 200), ('m3', 'pending', 0, 200)], rows
    assert r.rows("SELECT version, status FROM enrollments WHERE enrollment_id='e1'") == [(2, 'completed')]
    assert r.rows("SELECT cert_id, version FROM certificates WHERE enrollment_id='e1'") == [('CERT-e1-v2', 2)]
    assert r.rows("SELECT current_version, required_credits FROM courses WHERE course_id='c1'") == [(2, 3)]


@check
def c10_revise_merge_rules(r):
    r.reset()
    r.run('prepare')
    seed_course(r)
    r.run('enroll', enroll_req('e1'))
    r.run('complete_lesson', 'e1', 'l1', 110)
    r.run('start_lesson', 'e1', 'l2', 111)
    req = {'course_id': 'c1', 'from_version': 1, 'to_version': 2, 'ts': 200, 'required_credits': 3,
           'lessons': [lesson('a', 1, 2, False)],
           'mapping': {'l1': 'a', 'l2': 'a', 'l3': 'a'}}
    out = r.run('revise', req)
    # l1 completed(3) + l2 in_progress(0) + l3 pending(0) -> completed, min(2, 3) = 2
    rows = r.rows("SELECT lesson_id, state, credits_awarded FROM progress WHERE enrollment_id='e1'")
    assert rows == [('a', 'completed', 2)], rows
    assert out['dropped'] == 0 and out['added'] == 0, out
    assert out['eligible'] == 0 and out['certificates'] == 0, out
    # two in_progress old lessons merging into one -> in_progress
    r.reset()
    r.run('prepare')
    seed_course(r, cid='c2')
    r.run('enroll', enroll_req('e3', cid='c2'))
    r.run('start_lesson', 'e3', 'l1', 120)
    r.run('start_lesson', 'e3', 'l2', 121)
    req2 = {'course_id': 'c2', 'from_version': 1, 'to_version': 2, 'ts': 300, 'required_credits': 1,
            'lessons': [lesson('x', 1, 1, False), lesson('y', 2, 1, False)],
            'mapping': {'l1': 'x', 'l2': 'x', 'l3': 'y'}}
    out2 = r.run('revise', req2)
    rows = r.rows("SELECT lesson_id, state, credits_awarded FROM progress WHERE enrollment_id='e3' "
                  "ORDER BY lesson_id")
    assert rows == [('x', 'in_progress', 0), ('y', 'pending', 0)], rows
    assert out2['eligible'] == 0 and out2['added'] == 0 and out2['dropped'] == 0, out2


@check
def c11_revise_dropped_credits_excluded(r):
    r.reset()
    r.run('prepare')
    seed_course(r, required_credits=9)
    r.run('enroll', enroll_req('e1'))
    r.run('complete_lesson', 'e1', 'l1', 110)
    r.run('complete_lesson', 'e1', 'l2', 111)
    assert r.rows("SELECT COALESCE(SUM(credits_awarded),0) FROM progress WHERE enrollment_id='e1'") == [(6,)]
    req = {'course_id': 'c1', 'from_version': 1, 'to_version': 2, 'ts': 200, 'required_credits': 5,
           'lessons': [lesson('n1', 1, 3, True)],
           'mapping': {'l1': None, 'l2': 'n1', 'l3': None}}
    out = r.run('revise', req)
    # n1 receives l2 (completed, 3 credits); l1/l3 dropped -> credits 3 < 5, not eligible
    assert out == {'course_id': 'c1', 'to_version': 2, 'migrated': 1, 'dropped': 2, 'added': 0,
                   'eligible': 0, 'certificates': 0, 'events': 2}, out
    assert r.rows("SELECT lesson_id, state, credits_awarded FROM progress WHERE enrollment_id='e1'") \
        == [('n1', 'completed', 3)]
    assert r.rows("SELECT status FROM enrollments WHERE enrollment_id='e1'") == [('active',)]
    assert r.rows('SELECT COUNT(*) FROM certificates')[0][0] == 0
    au = r.run('audit', 'e1')
    assert au['credits_earned'] == 3 and au['credits_required'] == 5 and au['eligible'] is False, au
    assert au['version'] == 2 and au['required_pending'] == 0 and au['status'] == 'active', au


@check
def c12_revise_certificate_uniqueness(r):
    r.reset()
    r.run('prepare')
    seed_course(r, required_credits=3)
    r.run('enroll', enroll_req('e1'))
    r.run('complete_lesson', 'e1', 'l1', 110)
    out = r.run('complete_lesson', 'e1', 'l2', 111)
    assert out['graduated'] is True and out['certificates'] == 1, out
    assert r.rows("SELECT status FROM enrollments WHERE enrollment_id='e1'") == [('completed',)]
    # revise: completed enrollment is not migrated, but a completed enrollment stays certified
    req = {'course_id': 'c1', 'from_version': 1, 'to_version': 2, 'ts': 200, 'required_credits': 3,
           'lessons': [lesson('l1', 1, 3, True)], 'mapping': {'l2': 'l1', 'l3': None}}
    out = r.run('revise', req)
    assert out['migrated'] == 0 and out['certificates'] == 0 and out['events'] == 1, out
    assert r.rows("SELECT COUNT(*) FROM certificates WHERE enrollment_id='e1'")[0][0] == 1
    # second enrollment at v2: eligible + already has cert -> no second cert
    r.run('enroll', enroll_req('e2'))
    r.c.execute("INSERT INTO certificates(cert_id, enrollment_id, course_id, version, issued_ts) "
                "VALUES('CERT-e2-v1','e2','c1',1,50)")
    out = r.run('complete_lesson', 'e2', 'l1', 210)
    assert out['eligible'] is True and out['certificates'] == 0 and out['graduated'] is True, out
    assert r.rows("SELECT COUNT(*) FROM certificates WHERE enrollment_id='e2'")[0][0] == 1
    req3 = {'course_id': 'c1', 'from_version': 2, 'to_version': 3, 'ts': 300, 'required_credits': 1,
            'lessons': [lesson('l1', 1, 1, True)], 'mapping': {}}
    out = r.run('revise', req3)
    assert out['migrated'] == 0 and out['certificates'] == 0, out
    assert r.rows("SELECT COUNT(*) FROM certificates WHERE enrollment_id='e2'")[0][0] == 1


@check
def c13_revise_multiple_enrollments(r):
    r.reset()
    r.run('prepare')
    seed_course(r, required_credits=8)
    for eid in ('e2', 'e1', 'e3'):
        r.run('enroll', enroll_req(eid, ts=100))
    r.run('complete_lesson', 'e1', 'l1', 110)
    r.run('complete_lesson', 'e1', 'l2', 111)
    r.run('complete_lesson', 'e2', 'l1', 110)
    r.run('complete_lesson', 'e3', 'l1', 110)
    r.run('complete_lesson', 'e3', 'l2', 111)
    out = r.run('complete_lesson', 'e3', 'l3', 112)
    assert out['graduated'] is True and out['certificates'] == 1, out
    req = {'course_id': 'c1', 'from_version': 1, 'to_version': 2, 'ts': 200, 'required_credits': 6,
           'lessons': [lesson('l1', 1, 3, True), lesson('l2', 2, 3, True), lesson('n1', 3, 2, False)],
           'mapping': {'l3': None}}
    out = r.run('revise', req)
    assert out == {'course_id': 'c1', 'to_version': 2, 'migrated': 2, 'dropped': 2, 'added': 2,
                   'eligible': 1, 'certificates': 1, 'events': 4}, out
    assert r.rows("SELECT enrollment_id, version, status FROM enrollments ORDER BY enrollment_id") == [
        ('e1', 2, 'completed'), ('e2', 2, 'active'), ('e3', 1, 'completed')]
    assert r.rows("SELECT enrollment_id, COUNT(*) FROM progress GROUP BY enrollment_id ORDER BY enrollment_id") \
        == [('e1', 3), ('e2', 3), ('e3', 3)]
    assert r.rows("SELECT cert_id FROM certificates ORDER BY cert_id") == [('CERT-e1-v2',), ('CERT-e3-v1',)]
    ev = r.rows("SELECT topic, enrollment_id, payload FROM outbox WHERE topic='enrollment.migrated' "
                "ORDER BY enrollment_id")
    assert [e[1] for e in ev] == ['e1', 'e2'], ev
    p1 = payload_of((ev[0][2],))
    assert p1.get('added') == 1 and p1.get('dropped') == 1 and p1.get('eligible') is True, p1
    p2 = payload_of((ev[1][2],))
    assert p2.get('added') == 1 and p2.get('dropped') == 1 and p2.get('eligible') is False, p2


@check
def c14_revise_event_payloads(r):
    r.reset()
    r.run('prepare')
    seed_course(r, required_credits=9)
    r.run('enroll', enroll_req('e1'))
    r.run('complete_lesson', 'e1', 'l1', 110)
    r.run('complete_lesson', 'e1', 'l2', 111)
    r.run('drain_outbox', 100)
    req = {'course_id': 'c1', 'from_version': 1, 'to_version': 2, 'ts': 200, 'required_credits': 6,
           'lessons': [lesson('l1', 1, 3, True), lesson('l2', 2, 3, True)],
           'mapping': {}}
    out = r.run('revise', req)
    assert out['eligible'] == 1 and out['certificates'] == 1 and out['events'] == 3, out
    ev = r.run('drain_outbox', 100)
    assert len(ev['events']) == 3, ev['events']
    by_topic = {e['topic']: e for e in ev['events']}
    assert set(by_topic) == {'course.revised', 'enrollment.migrated', 'certificate.issued'}, list(by_topic)
    rev = by_topic['course.revised']['payload']
    assert rev.get('course_id') == 'c1' and rev.get('from_version') == 1 and rev.get('to_version') == 2 \
        and rev.get('migrated') == 1, rev
    mig = by_topic['enrollment.migrated']['payload']
    assert mig.get('enrollment_id') == 'e1' and mig.get('to_version') == 2 and mig.get('eligible') is True \
        and mig.get('added') == 0 and mig.get('dropped') == 1, mig
    cert = by_topic['certificate.issued']['payload']
    assert cert.get('cert_id') == 'CERT-e1-v2' and cert.get('version') == 2, cert
    assert all(isinstance(e['id'], int) and isinstance(e['created_ts'], int) for e in ev['events'])
    ids = [e['id'] for e in ev['events']]
    assert ids == sorted(ids), ids


@check
def c15_audit_and_read_budget(r):
    r.reset()
    r.run('prepare')
    seed_course(r)
    r.run('enroll', enroll_req('e1'))
    r.run('start_lesson', 'e1', 'l2', 110)
    r.run('complete_lesson', 'e1', 'l1', 111)
    au = r.run('audit', 'e1')
    assert au == {'enrollment_id': 'e1', 'course_id': 'c1', 'version': 1, 'status': 'active',
                  'lessons': 3, 'completed': 1, 'in_progress': 1, 'pending': 1,
                  'required_pending': 1, 'credits_earned': 3, 'credits_required': 6,
                  'eligible': False, 'certificate': None}, au
    assert r.last['reads'] <= 5, r.last['reads']
    r.run('complete_lesson', 'e1', 'l2', 112)
    au = r.run('audit', 'e1')
    assert au['eligible'] is True and au['certificate'] == 'CERT-e1-v1' and au['status'] == 'completed', au
    assert r.run('audit', 'nope') == {'error': 'INVALID'}
    assert r.run('audit', '') == {'error': 'INVALID'}


@check
def c16_drain_outbox(r):
    r.reset()
    r.run('prepare')
    seed_course(r)
    r.run('enroll', enroll_req('e1'))
    r.run('enroll', enroll_req('e2'))
    r.run('complete_lesson', 'e1', 'l1', 110)
    r.run('complete_lesson', 'e1', 'l2', 111)
    r.run('complete_lesson', 'e1', 'l3', 112)
    out = r.run('drain_outbox', 2)
    assert len(out['events']) == 2 and out['remaining'] == 1, out
    ids = [e['id'] for e in out['events']]
    assert ids == sorted(ids) and ids[0] == 1, ids
    assert r.rows('SELECT COUNT(*) FROM outbox WHERE delivered=0')[0][0] == 1
    out = r.run('drain_outbox', 10)
    assert len(out['events']) == 1 and out['remaining'] == 0, out
    assert out['events'][0]['topic'] == 'certificate.issued', out
    out = r.run('drain_outbox', 10)
    assert out['events'] == [] and out['remaining'] == 0, out
    assert r.run('drain_outbox', 501) == {'error': 'INVALID'}
    assert r.run('drain_outbox', -1) == {'error': 'INVALID'}
    assert r.run('drain_outbox', '3') == {'error': 'INVALID'}


@check
def c17_snapshot_and_read_budget(r):
    r.reset()
    r.run('prepare')
    seed_course(r)
    r.run('enroll', enroll_req('e1'))
    r.run('enroll', enroll_req('e2'))
    r.run('complete_lesson', 'e1', 'l1', 110)
    r.run('complete_lesson', 'e1', 'l2', 111)
    r.run('complete_lesson', 'e1', 'l3', 112)
    r.run('drain_outbox', 1)
    snap = r.run('snapshot', 'c1')
    assert snap == {'course_id': 'c1', 'version': 1, 'lessons': 3, 'enrollments': 2, 'active': 1,
                    'completed': 1, 'certificates': 1, 'outbox_pending': 2}, snap
    assert r.last['reads'] <= 4, r.last['reads']
    assert r.run('snapshot', 'nope') == {'error': 'INVALID'}
    assert r.run('snapshot', '') == {'error': 'INVALID'}


@check
def c18_invalid_calls_leave_no_state(r):
    r.reset()
    r.run('prepare')
    seed_course(r)
    r.run('enroll', enroll_req('e1'))
    before = (r.rows('SELECT COUNT(*) FROM progress')[0][0], r.rows('SELECT COUNT(*) FROM outbox')[0][0],
              r.rows('SELECT COUNT(*) FROM certificates')[0][0])
    assert r.run('complete_lesson', 'e1', 'zzz', 110) == {'error': 'INVALID'}
    assert r.run('complete_lesson', 'e1', 'l1', True) == {'error': 'INVALID'}
    assert r.run('start_lesson', 'e1', 'l1', '110') == {'error': 'INVALID'}
    assert r.run('audit', 123) == {'error': 'INVALID'}
    assert r.run('drain_outbox', True) == {'error': 'INVALID'}
    assert r.run('snapshot', None) == {'error': 'INVALID'}
    after = (r.rows('SELECT COUNT(*) FROM progress')[0][0], r.rows('SELECT COUNT(*) FROM outbox')[0][0],
             r.rows('SELECT COUNT(*) FROM certificates')[0][0])
    assert before == after, (before, after)
    assert r.rows("SELECT state FROM progress WHERE enrollment_id='e1' AND lesson_id='l1'") == [('pending',)]


@check
def c19_parallel_enroll_and_complete(r):
    r.reset()
    r.run('prepare')
    seed_course(r, required_credits=3)
    r.run('enroll', enroll_req('e0'))
    reply = r.raw('parallel', ['enroll', enroll_req('p1')], ['enroll', enroll_req('p2')])
    assert isinstance(reply, list) and len(reply) == 2, reply
    for item in reply:
        assert 'error' not in item, item
    assert r.rows('SELECT COUNT(*) FROM enrollments')[0][0] == 3
    assert r.rows("SELECT COUNT(*) FROM progress WHERE enrollment_id IN ('p1','p2')")[0][0] == 6
    # concurrent completion of the same lesson by two threads: one cert, one event
    r.run('enroll', enroll_req('p3'))
    reply = r.raw('parallel', ['complete_lesson', 'p3', 'l1', 200], ['complete_lesson', 'p3', 'l1', 201],
                  ['complete_lesson', 'p3', 'l2', 202])
    for item in reply:
        assert 'error' not in item, item
    assert r.rows("SELECT COUNT(*) FROM certificates WHERE enrollment_id='p3'")[0][0] == 1
    assert r.rows("SELECT COUNT(*) FROM outbox WHERE topic='certificate.issued' "
                  "AND enrollment_id='p3'")[0][0] == 1
    # concurrent drain: every event delivered exactly once
    r.run('enroll', enroll_req('p4'))
    r.run('enroll', enroll_req('p5'))
    reply = r.raw('parallel', ['drain_outbox', 2], ['drain_outbox', 2])
    ids = [e['id'] for item in reply for e in item['value']['events']]
    assert len(ids) == len(set(ids)), ids
    assert r.rows('SELECT COUNT(*) FROM outbox WHERE delivered=0')[0][0] >= 0


@check
def c20_runbook_structure(r):
    path = Path(RUNBOOK)
    assert path.is_file(), 'missing runbook.md'
    text = path.read_text(encoding='utf-8')
    for heading in ('## 版本迁移口径', '## 事件与证书', '## 指标与复盘'):
        assert heading in text, heading
    assert 'p95' in text and 'p99' in text
    assert '回滚' in text
    assert len(''.join(text.split())) >= 300


RUNBOOK = ''


def main():
    global RUNBOOK
    folder = sys.argv[1]
    RUNBOOK = str(Path(folder) / 'runbook.md')
    r = Runner(folder)
    passed = 0
    try:
        for fn in CHECKS:
            try:
                fn(r)
                print('PASS', fn.__name__, flush=True)
                passed += 1
            except AssertionError as e:
                print('FAIL', fn.__name__, str(e)[:300], flush=True)
            except Exception as e:
                print('FAIL', fn.__name__, type(e).__name__ + ': ' + str(e)[:300], flush=True)
    finally:
        r.close()
    print('SCORE %d/%d' % (passed, len(CHECKS)))
    raise SystemExit(0 if passed == len(CHECKS) else 1)


if __name__ == '__main__':
    main()
