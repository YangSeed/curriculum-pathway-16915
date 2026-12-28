from pathlib import Path
import sys, sqlite3, tomllib
base = Path(__file__).resolve().parents[1]
assert sys.version_info >= (3, 11) and sqlite3.sqlite_version_info >= (3, 40, 0)
assert tomllib.loads((base / 'task.toml').read_text())['environment']['network_mode'] == 'no-network'
pairs = [('TASK.md', 'instruction.md'), ('starter/schema.sql', 'tests/schema.sql')]
pairs += [('starter/' + p.name, 'environment/starter/' + p.name) for p in (base / 'starter').iterdir()
          if p.is_file()]
pairs += [('reference/' + n, 'solution/' + n) for n in ('pathway.py', 'runbook.md')]
for x, y in pairs:
    assert (base / x).read_bytes() == (base / y).read_bytes(), (x, y)
print('contracts, workspace, schema and oracle copies: OK')
