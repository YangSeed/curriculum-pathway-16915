"""Isolated JSON-lines candidate adapter. No grading answers live here."""
import ast, concurrent.futures as futures, contextlib, importlib, json, pathlib
import sqlite3, sys, threading, time, types

ALLOWED = set('collections math itertools functools operator bisect heapq statistics sqlite3 typing dataclasses decimal re json'.split())
BANNED = set('open input exec eval compile globals locals vars getattr setattr delattr hasattr dir breakpoint help exit quit memoryview __import__'.split())
active = threading.local()


def guard(event, args):
    if getattr(active, 'on', False) and (event in ('open', 'os.system', 'os.listdir', 'os.scandir',
            'subprocess.Popen', 'sqlite3.connect', 'sqlite3.enable_load_extension',
            'sqlite3.load_extension', 'sys.settrace', 'sys.setprofile')
            or event.startswith(('socket.', 'ctypes.', 'os.exec', 'os.spawn', 'os.remove',
                                 'os.rename', 'os.fork'))):
        raise PermissionError('sandbox: ' + event)


def load():
    tree = ast.parse(pathlib.Path('pathway.py').read_text(), filename='pathway.py')
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = [n.name for n in node.names] if isinstance(node, ast.Import) else [node.module]
            if any(m not in ALLOWED for m in modules) or getattr(node, 'level', 0) or any(
                    n.name.startswith('_') or n.name == '*' for n in node.names):
                raise ValueError('import policy')
        if isinstance(node, ast.Name) and (node.id in BANNED or node.id.startswith('__')):
            raise ValueError('name policy: ' + node.id)
        if isinstance(node, ast.Attribute) and (node.attr.startswith('_') or node.attr in
                ('connection', 'executescript', 'set_authorizer', 'set_trace_callback',
                 'set_progress_handler', 'load_extension')):
            raise ValueError('attribute policy: ' + node.attr)
    for mod in ALLOWED:
        importlib.import_module(mod)
    code = compile(tree, 'pathway.py', 'exec')
    api = types.ModuleType('sentinel')
    sys.modules['pathway'] = api
    sys.addaudithook(guard)
    active.on = True
    try:
        exec(code, api.__dict__)
    finally:
        active.on = False
    return api


def policy(op, a, b, schema, source):
    if op in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA,
              sqlite3.SQLITE_DROP_TABLE, sqlite3.SQLITE_ALTER_TABLE, sqlite3.SQLITE_CREATE_TRIGGER,
              sqlite3.SQLITE_DROP_TRIGGER, sqlite3.SQLITE_DROP_INDEX, sqlite3.SQLITE_CREATE_VTABLE,
              sqlite3.SQLITE_DROP_VTABLE):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


class DB:
    def __init__(self, c):
        self._c = c

    def execute(self, sql, parameters=()):
        return self._c.execute(sql, parameters)

    def executemany(self, sql, iterable):
        return self._c.executemany(sql, iterable)


def call(job):
    c = sqlite3.connect('test.db', timeout=10, isolation_level=None)
    try:
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('PRAGMA synchronous=FULL')
        c.set_authorizer(policy)
        trace = []
        ticks = 0

        def progress():
            nonlocal ticks
            ticks += 1
            return int(ticks > 200000)
        c.set_progress_handler(progress, 100)
        c.set_trace_callback(trace.append)
        db = DB(c)
        f = getattr(api, job[0])
        before = json.dumps(job)
        active.on = True
        t = time.perf_counter_ns()
        try:
            value = f(db, *job[1:])
        finally:
            active.on = False
        elapsed = time.perf_counter_ns() - t
        if c.in_transaction:
            raise ValueError('transaction left open')
        if before != json.dumps(job):
            raise ValueError('input modified')
        statements = [s.lstrip().upper() for s in trace]
        return dict(value=value, ns=elapsed,
                    reads=sum(s.startswith(('SELECT', 'WITH', 'VALUES')) for s in statements),
                    commits=sum(s.startswith(('COMMIT', 'END')) for s in statements),
                    ops100=ticks, sql=len(trace))
    except BaseException as err:
        return dict(error=type(err).__name__, detail=str(err)[:220], leaked=c.in_transaction)
    finally:
        c.close()


if __name__ == '__main__':
    with contextlib.redirect_stdout(sys.stderr):
        api = load()
    print('{"ready":true}', flush=True)
    for line in sys.stdin:
        with contextlib.redirect_stdout(sys.stderr):
            request = json.loads(line)
            if request[0] == 'parallel':
                barrier = threading.Barrier(len(request) - 1)

                def one(j):
                    barrier.wait(15)
                    return call(j)
                with futures.ThreadPoolExecutor(len(request) - 1) as pool:
                    reply = list(pool.map(one, request[1:]))
            else:
                reply = call(request)
        print(json.dumps(reply, allow_nan=False), flush=True)
