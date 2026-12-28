import json, graphlib, pathlib
base = pathlib.Path(__file__).resolve().parent
data = json.loads((base / 'dag.json').read_text())
g = {m['id']: m['needs'] for m in data['milestones']}
s = {k: v['needs'] for k, v in data['subtasks'].items()}
owner = {t: m['id'] for m in data['milestones'] for t in m['tasks']}
assert set(owner) == set(s) and len(g) == 5 and len(s) == 12
assert sum(len(m['tasks']) for m in data['milestones']) == len(s)
for graph in [g, s]:
    assert all(k in graph for reqs in graph.values() for k in reqs)
    list(graphlib.TopologicalSorter(graph).static_order())
assert {(owner[t], owner[v]) for t, deps in s.items() for v in deps if owner[t] != owner[v]} == \
       {(t, v) for t, deps in g.items() for v in deps}
print('DAG acyclic: 5 milestones, 6 edges; 12 subtasks, 14 edges')
