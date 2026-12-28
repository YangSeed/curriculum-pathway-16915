"""Local smoke: run `python3 smoke.py` in the workspace. Not the grader."""
import sqlite3, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pathway  # noqa: E402


class DB:
    def __init__(self, c):
        self._c = c

    def execute(self, sql, parameters=()):
        return self._c.execute(sql, parameters)

    def executemany(self, sql, iterable):
        return self._c.executemany(sql, iterable)


def main():
    c = sqlite3.connect(':memory:', isolation_level=None)
    c.executescript(Path(__file__).with_name('schema.sql').read_text())
    c.execute("INSERT INTO courses(course_id, current_version, required_credits) VALUES('c1',1,6)")
    for lid, seq, cr, rq in [('l1', 1, 3, 1), ('l2', 2, 3, 1), ('l3', 3, 2, 0)]:
        c.execute('INSERT INTO lessons(course_id, version, lesson_id, seq, credits, required) '
                  'VALUES(?,?,?,?,?,?)', ('c1', 1, lid, seq, cr, rq))
    db = DB(c)
    pathway.prepare(db)
    print('enroll', pathway.enroll(db, {'enrollment_id': 'e1', 'course_id': 'c1', 'student_id': 's1', 'ts': 100}))
    print('complete', pathway.complete_lesson(db, 'e1', 'l1', 110))
    print('audit', pathway.audit(db, 'e1'))
    print('SMOKE DONE (not a score)')


if __name__ == '__main__':
    main()
