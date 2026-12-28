from pathlib import Path
import subprocess, tempfile, sys
base = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as empty:
    for name, folder, ok, marker in [
            ('empty', Path(empty), False, 'missing or invalid pathway.py'),
            ('starter', base / 'starter', False, 'FAIL c01_prepare_indexes'),
            ('reference', base / 'reference', True, 'SCORE 20/20'),
            ('alt-solution', base / 'alt-solution', True, 'SCORE 20/20'),
            ('a1', base / 'anti-solutions/a1', False, 'FAIL c10_revise_merge_rules'),
            ('a2', base / 'anti-solutions/a2', False, 'FAIL c16_drain_outbox')]:
        r = subprocess.run(['bash', str(base / 'verifier/run_verifier.sh'), str(folder)],
                           text=True, capture_output=True)
        if r.returncode != int(not ok) or marker not in r.stdout + r.stderr:
            print(r.stdout, r.stderr)
            sys.exit('unexpected verdict: ' + name)
        score = next((x for x in r.stdout.splitlines() if x.startswith('SCORE ')), 'loader rejected')
        print(f'{name:15}', 'PASS' if ok else 'FAIL', score, flush=True)
print('matrix: 6/6 expected')
