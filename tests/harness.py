import hashlib, json, pathlib, shutil, sqlite3, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent
SCHEMA = (ROOT / 'schema.sql').read_bytes()
SCHEMA_SHA = hashlib.sha256(SCHEMA).hexdigest()


class Runner:
    def __init__(self, folder):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        src = Path(folder) / 'pathway.py'
        if src.is_symlink() or not src.is_file() or src.stat().st_size > 524288:
            raise ValueError('missing or invalid pathway.py')
        self.origin = src.read_bytes()
        (self.base / 'pathway.py').write_bytes(self.origin)
        shutil.copyfile(ROOT / 'worker.py', self.base / 'worker.py')
        self.proc = subprocess.Popen([sys.executable, '-IB', 'worker.py'], cwd=self.base,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, env={'LANG': 'C.UTF-8'})
        if not self.proc.stdout.readline():
            raise ValueError('candidate rejected: ' + self.proc.stderr.read()[-240:])
        self.c = None
        self.last = None

    def reset(self):
        if self.c:
            self.c.close()
        for p in self.base.glob('test.db*'):
            p.unlink()
        self.c = c = sqlite3.connect(self.base / 'test.db', isolation_level=None)
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('PRAGMA synchronous=FULL')
        c.executescript(SCHEMA.decode())
        return c

    def raw(self, *job):
        self.proc.stdin.write(json.dumps(job) + '\n')
        self.proc.stdin.flush()
        answer = self.proc.stdout.readline()
        if not answer:
            raise RuntimeError('worker stopped')
        return json.loads(answer)

    def run(self, *job):
        self.last = out = self.raw(*job)
        if 'error' in out:
            raise AssertionError(str(out))
        return out['value']

    def rows(self, sql, args=()):
        return self.c.execute(sql, args).fetchall()

    def close(self):
        if self.c:
            self.c.close()
        self.proc.stdin.close()
        self.proc.wait(timeout=5)
        if (self.base / 'pathway.py').read_bytes() != self.origin or \
                (self.base / 'worker.py').read_bytes() != (ROOT / 'worker.py').read_bytes():
            raise ValueError('workspace integrity')
        self.tmp.cleanup()


def seed_course(r, cid='c1', version=1, required_credits=6, lessons=None):
    """Insert a course row and its lesson rows directly (fixture setup, not candidate code)."""
    lessons = lessons or [('l1', 1, 3, 1), ('l2', 2, 3, 1), ('l3', 3, 2, 0)]
    r.c.execute('INSERT INTO courses(course_id, current_version, required_credits) VALUES(?,?,?)',
                (cid, version, required_credits))
    for lid, seq, cr, rq in lessons:
        r.c.execute('INSERT INTO lessons(course_id, version, lesson_id, seq, credits, required) '
                    'VALUES(?,?,?,?,?,?)', (cid, version, lid, seq, cr, rq))


def payload_of(row):
    return json.loads(row[0])
