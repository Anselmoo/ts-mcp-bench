import json,pathlib,collections
from tsbench_explore.data import load
from tsbench_explore.scripts import python_pieces
from tsbench_explore import theme
from common import WORK as L
S=load(pathlib.Path("runs/study2/confirmatory")); T=S.tasks(); out=[]
for r in S.rows:
    if r["condition"]!="B": continue
    tr=S.transcript(r); ps=python_pieces(tr)
    out.append(dict(run=r["run_id"],model=theme.MODELS[r["model"]]["label"],task=r["task_id"],k=r["k_index"],cls=r["class"],correct=r["correct"]=="True",row=dict(r),
      pieces=[p.source for p in ps],ok=[p.tree is not None for p in ps],bash=[u["input"].get("command","") for u in tr.tool_uses if u["name"].lower()=="bash"]))
json.dump(out,open(L/"runs.json","w"))
json.dump(T,open(L/"tasks.json","w"))
c=collections.Counter((o["model"]) for o in out if any(o["ok"])); print(c)
print(collections.Counter(o["cls"] for o in out)); print(out[0]["row"])
for t in list(T.values())[:3]+[x for x in T.values()][-2:]: print(json.dumps(t)[:2500]); print()
