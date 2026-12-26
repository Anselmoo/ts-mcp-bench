"""Recalculate the server-shell differences (H2) and the counts of Tables 5 and 6 from the recorded scores.

    mkdir check && cd check
    python3 ../results/study-2/verify.py ..          # after results/study-2/unpack.py

The first argument is the repository, the optional second one the folder of the confirmatory runs. The tables are written
to the current folder. The script also compares the 853 values of `analysis/claims.toml` with their tables. It needs
Python 3.11 or newer and only the standard library, imports no code of the benchmark and calls no model. It uses the
recorded verdicts and does not score the answers again. The exact sign-flip probabilities are an additional check; the
preregistered Monte Carlo values remain the reported ones.
"""
import csv, hashlib, json, sys, tomllib
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from fractions import Fraction

root=Path(sys.argv[1]).resolve()
data=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else root/'runs/study2/confirmatory'
out=Path.cwd()
analysis=root/'results/study-2/analysis'
hashes={}
def read(path):
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    key=str(path.relative_to(data)) if path.is_relative_to(data) else str(path.relative_to(root))
    hashes[key]=digest
    with path.open(encoding='utf-8',newline='') as f:
        return list(csv.DictReader(f))

def save(name,rows):
    with (out/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def require(condition,msg):
    if not condition: raise ValueError(msg)

def outcome(r):
    if r['correct']=='True': return 'correct'
    if r['unparseable']=='True' or not isinstance(json.loads(r['answer_json'] or 'null'),dict):
        return 'no_answer'
    marks={r['verdict_'+k] for k in ('dq','b','c')}
    if 'mixed' in marks:
        for member in json.loads(r['verdicts_json']).values():
            marks.update(member.values())
    if marks & {'out_of_tolerance','misses_reference','too_wide','zero_width'}:
        return 'calculation'
    require(marks & {'missing','missing_abstention','out_of_scope_answer','false_abstention','value_for_undetermined','not_judged'},r['run_id'])
    return 'judgment'

def exact(diffs):
    dist=Counter({0:1})
    for d in diffs:
        nxt=Counter()
        for value,n in dist.items():
            nxt[value+d]+=n
            nxt[value-d]+=n
        dist=nxt
    return Fraction(sum(n for val,n in dist.items() if abs(val)>=abs(sum(diffs))),2**len(diffs))

totals=defaultdict(Counter)
model_counts=[]
h2=[]
for family in ('claude','open'):
    rr=read(data/family/'scores.csv')
    require(len(rr)==1431 and len({r['run_id'] for r in rr})==1431,family)
    rows=[r for r in rr if not r['class'].startswith('K5')]
    tasks=sorted({r['task_id'] for r in rows})
    require(len(tasks)==44 and len(rows)==1188,'unexpected test set')
    count=Counter()
    for r in rows:
        key=(r['task_id'],r['condition'])
        if r['condition'] in ('B','C'): require(r['evaluable']=='True',r['run_id'])
        totals[r['condition']][outcome(r)]+=1
        count[key]+=int(r['correct']=='True')
    for m in sorted({r['model'] for r in rows}):
        vals={'model':m}
        for c in 'BC':
            subset=[r for r in rows if r['model']==m and r['condition']==c]
            require(len(subset)==132,m)
            vals[c]=sum(r['correct']=='True' for r in subset)
        model_counts.append(vals)
    ds=[count[t,'C']-count[t,'B'] for t in tasks]
    registered=next(r for r in read(data/('families-'+family)/'families.csv') if r['analysis']=='primary' and r['id']=='H2')
    mean=sum(ds)/(9*len(ds))
    require(abs(mean-float(registered['mean_diff']))<1e-10,'H2 mean')
    h2.append(dict(group=family,tasks=len(ds),percentage_points=round(mean*100,6),exact_p=float(exact(ds)),registered_MC_p=float(registered['p'])))
tbl=[dict(condition=c,**{k:totals[c][k] for k in ('correct','calculation','judgment','no_answer')}) for c in 'ABC']
require([list(d.values())[1:] for d in tbl]==[[282,379,111,20],[452,262,35,43],[689,23,64,16]],'Table 6')
require([(r['B'],r['C']) for r in model_counts]==[(114,107),(125,130),(69,106),(111,130),(11,111),(22,105)],'Table 5')
save('table6.csv',tbl)
save('table5-accuracy.csv',model_counts)
save('h2.csv',h2)
print(tbl,h2,sep='\n')
file=analysis/'claims.toml'
hashes[str(file.relative_to(root))]=hashlib.sha256(file.read_bytes()).hexdigest()
claims=tomllib.loads(file.read_text(encoding='utf-8'))['claim']
cache={}
report=[]
for c in claims:
    p=analysis/'results'/c['analysis']/c['table']
    if p not in cache: cache[p]=read(p)
    subset=[r for r in cache[p] if all(r[k]==str(v) for k,v in c['where'].items())]
    require(len(subset)==1,c['id'])
    val=Decimal(subset[0][c['column']])
    kind,_,precision=c['rule'].partition(':')
    require(kind in ('integer','dp','percent'),kind)
    if kind=='integer': require(val==int(val),c['id'])
    if kind=='percent': val*=100
    value=format(val.quantize(Decimal(10)**-int(precision or 0),rounding=ROUND_HALF_UP),'f')
    report.append(dict(id=c['id'],file=str(p.relative_to(root)),selector=json.dumps(c['where'],sort_keys=True),column=c['column'],rule=c['rule'],expected=c['printed'],observed=value,match=value==c['printed']))
save('claim-checks.csv',report)
(out/'inputs.sha256').write_text(''.join(f'{v}  {k}\n' for k,v in sorted(hashes.items())),encoding='utf-8')
print(sum(r['match'] for r in report),'of',len(report),'table checks matched')
require(len(report)==853 and all(r['match'] for r in report),'claims')
