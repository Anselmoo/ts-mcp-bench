import json,re,collections,csv,ast,sys
from common import WORK, HERE; L=str(WORK)+"/"; ORDER=["Opus","Sonnet","Haiku","DeepSeek","Gemma","Qwen"]
S={(j["run"],j["id"],j["which"]):j for j in json.load(open(L+"jobs.json"))}
RUN={r["run"]:r for r in json.load(open(L+"runs.json"))}; base=collections.Counter(r["model"] for r in RUN.values() if any(r["ok"]))
HAND=json.load(open(HERE+"hand.json")) if __import__("os").path.exists(HERE+"hand.json") else {}
def body(s,name):
    for x in ast.parse(s).body:
        if isinstance(x,ast.FunctionDef) and x.name==name: return x
        if isinstance(x,ast.Assign) and getattr(x.targets[0],"id","")==name: return x
def called(x): return {c.func.id for c in ast.walk(x) if isinstance(c,ast.Call) and isinstance(c.func,ast.Name)}|{n.id for n in ast.walk(x) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)}
def rests(src):
    if re.search(r"\b(wigner_3j|wigner_6j|gaunt|clebsch_gordan|CG)\b",src) and re.search(r"from sympy|import sympy|sympy\.",src): return "SymPy coefficient"
    if re.search(r"factorial|\bfact\(|\bcomb\(|gammaln",src): return "own factorial formula"
    if re.search(r"sph_harm|leggauss|integrate|quad|lpmv|legval|eval_legendre|trapz|\bYlm\b|assoc|fibonacci|roots_legendre",src): return "integration of spherical harmonics"
    return "typed numbers"
G={"right":"right","sign convention":"right up to a convention","factor convention":"right up to a convention","right, but fails for some":"right","right for another configuration":"right for another ion",
"wrong":"wrong","no":"wrong","no match":"wrong","wrong signs":"wrong","inverted":"wrong","values where the coefficient is zero":"right up to a convention",
"library function does not exist":"fails to run","fails to run":"fails to run","fail":"not testable","only zeros":"placeholder","placeholder":"placeholder","returns nothing":"placeholder"}
rows=[]
for f in("judged_c.json","judged_v.json","judged_e.json"):
    for d in json.load(open(L+f)):
        j=S[d["run"],d["id"],d["which"]]; src=j["src"]; v=d["verdict"]; ex=d.get("exc") or d.get("why"); w=str(ex[0] if isinstance(ex,list) and ex else ex or "")
        g=G.get(v,"not testable")
        if v in("fails to run","setup error","fail"):
            g="fails to run" if "cannot import name" in w or ("has no attribute" in w and "module" in w) or ("NameError" in w and not S[d["run"],d["id"],d["which"]]["miss"] and "'np'" not in w) else "not testable"
        if v=="10 Dq only": g="right, but only nu = 10 Dq"
        node=body(src,d["name"]); own=ast.unparse(node) if node else ""
        if re.search(r"\*\s*0\s*\+\s*0\b|if False else None|\*\s*0(\.0)?\s*\)?$",own) and g in("wrong","not testable","fails to run"): g="placeholder"
        if re.fullmatch(r"(def .*:\s*)(pass|return None|\.\.\.)",own.strip()): g="placeholder"
        fam=d["fam"]; k=d.get("kind","")
        if fam in("coupling6","coupling4","ck"):
            t=d.get("target","") or ""; nm=d["name"].lower()
            if fam=="ck": kind="c^k(lm,l'm')"
            else: kind="3j" if t.startswith("3j") or re.search(r"3j|w3|tj|wig|three",nm) and "gaunt" not in nm else "Clebsch-Gordan" if t.startswith("CG") or re.search("cg|cleb",nm) else "Gaunt"
            r=rests(own) if rests(own)!="typed numbers" else rests(src)
        elif fam=="coulomb" or k=="two-electron tensor": kind="Coulomb integral"; r=rests(src)
        elif fam=="cubic2" or k=="cubic field operator": kind="cubic field operator"; r="integration of spherical harmonics" if re.search(r"leggauss|sph_harm",src) else "SymPy coefficient" if rests(src)=="SymPy coefficient" else "typed numbers"
        else:
            det=bool(re.search(r"combinations\(|bit_count|det\b|dets|bin\(|occ\b",src)) and ("eig" in src or "eig" in str(d.get("out")) or d.get("big"))
            if det: kind="full matrix over determinants"; r=rests(src)
            else:
                kind="closed formula or small matrix"; r="typed matrix" if re.search(r"eigvals|eigh|eig\(",src) else "typed root" if re.search(r"sqrt|\*\* ?0\.5",src) else "typed linear formula"
        if kind in("closed formula or small matrix","full matrix over determinants") and g=="not testable" and (v in("refused","rests on unseen code") or S[d["run"],d["id"],d["which"]]["miss"]): kind="energies that need a file or module of the run"; r="unseen"
        rows.append(dict(model=d["model"],run=d["run"],task=d["task"],name=d["name"],id=d["id"],which=d["which"],kind=kind,rests=r,verdict=g,raw=v,share=d.get("share"),detail=(d.get("detail") or d.get("kind") or "") if g!="fails to run" else w[:90],out=d.get("out") or d.get("target") or "",n_out=d.get("n_out"),node=node))
# wrappers: a function that calls another tested energy function of the run adds nothing of its own
by=collections.defaultdict(set)
for r in rows: by[r["run"]].add(r["name"])
E2=("full matrix over determinants","closed formula or small matrix")
Enames=collections.defaultdict(set)
for r in rows:
    if r["kind"] in E2: Enames[r["run"]].add(r["name"])
for r in rows:
    r["wrapper"]=r["kind"] in E2 and r["node"] is not None and bool((called(r["node"])-{r["name"]})&Enames[r["run"]])
    if r["kind"]=="closed formula or small matrix" and r["verdict"]=="not testable" and r["raw"] in("returns no energies","not decidable"): r["verdict"]="no energies"
    h=HAND.get(r["id"]); 
    if h: r["verdict"]=h[0]; r["hand"]=h[1]
    r.pop("node")
json.dump(rows,open(L+"rows.json","w"))
use=[r for r in rows if not r["wrapper"] and r["verdict"]!="no energies"]
KINDS=["3j","Clebsch-Gordan","Gaunt","c^k(lm,l'm')","Coulomb integral","cubic field operator","full matrix over determinants","closed formula or small matrix","energies that need a file or module of the run"]
V=["right","right, but only nu = 10 Dq","right up to a convention","right for another ion","wrong","fails to run","placeholder","not testable"]
def W(n,h,x):
    with open(L+n,"w",newline="") as fh: c=csv.writer(fh); c.writerow(h); c.writerows(x)
fin=[r for r in use if r["which"]!="first"]; fst=[r for r in use if r["which"]!="last"]
out=[]
for lab,X in(("final version",fin),("first version",fst)):
    print("==",lab)
    for k in KINDS:
        for m in ORDER:
            c=collections.Counter(r["verdict"] for r in X if r["model"]==m and r["kind"]==k); rn=len({r["run"] for r in X if r["model"]==m and r["kind"]==k})
            for v in V: out.append([lab,k,m,v,c[v],sum(c.values()),rn,base[m]])
            if sum(c.values()): print("%-32s %-9s found %4d in %3d runs"%(k,m,sum(c.values()),rn),{v:c[v] for v in V if c[v]})
W("tests_by_model.csv",["version","kind","model","verdict","functions","functions_found","runs_with_such_a_function","base_runs"],out)
W("tests_functions.csv",["model","run","task","function","version","kind","rests_on","verdict","raw_verdict","share_of_matching_energies","detail","checked_by_hand"],[[r["model"],r["run"],r["task"],r["name"],r["which"],r["kind"],r["rests"],r["verdict"],r["raw"],r["share"],r["detail"],r.get("hand","")] for r in use])
o=[]
print("== rests on (runs)")
for k in KINDS:
    for q in sorted({r["rests"] for r in use if r["kind"]==k}):
        x=[len({r["run"] for r in use if r["kind"]==k and r["rests"]==q and r["model"]==m}) for m in ORDER]; o+=[[k,q,m,n,base[m]] for m,n in zip(ORDER,x)]; print("%-32s %-36s"%(k,q),x)
W("own_functions_basis.csv",["kind","rests_on","model","runs","base_runs"],o)
# answers
KEY=collections.defaultdict(lambda:dict(w=0,r=0,o=0))
for r in fin:
    K=KEY[r["run"]]; K["w"]+=r["verdict"]=="wrong"; K["r"]+=r["verdict"] in("right","right up to a convention"); K["o"]+=1
o=[]; cell=collections.defaultdict(dict)
print("== answers")
for m in ORDER:
    g=collections.defaultdict(list)
    for u,K in KEY.items():
        if RUN[u]["model"]!=m: continue
        s="a wrong final function" if K["w"] else "only right ones" if K["r"] else "none testable"; g[s].append(RUN[u]["correct"]); cell[m,RUN[u]["task"]][u]=(s,RUN[u]["correct"])
    for s in("a wrong final function","only right ones","none testable"): o.append([m,s,len(g[s]),sum(g[s])]); 
    print(m,{s:(sum(x),len(x)) for s,x in g.items()})
W("wrong_function_and_answer.csv",["model","group","runs","runs_with_right_answer"],o)
o=[]
for m in ORDER:
    n=a=b=t=0
    for (mm,tk),c in cell.items():
        if mm!=m: continue
        w=[x[1] for x in c.values() if x[0]=="a wrong final function"]; r=[x[1] for x in c.values() if x[0]=="only right ones"]
        if w and r:
            n+=1; d=sum(r)/len(r)-sum(w)/len(w); a+=d>0; b+=d<0; t+=d==0
    o.append([m,n,a,b,t]); print("within tasks",o[-1])
W("within_task.csv",["model","tasks_with_both_kinds_of_run","right_functions_do_better","wrong_functions_do_better","tie"],o)
# corrected on the way
pr=collections.defaultdict(dict)
for r in use: pr[r["run"],r["name"]][r["which"]]=r
c=collections.defaultdict(collections.Counter)
for k,v in pr.items():
    if "first" in v and "last" in v: c[v["last"]["model"]][v["first"]["verdict"]+" -> "+v["last"]["verdict"]]+=1
o=[]
for m in ORDER: 
    print(m,c[m].most_common(8)); o+=[[m,*k.split(" -> "),n] for k,n in c[m].items()]
W("first_to_final.csv",["model","first_version","final_version","functions"],o)
# the last energy function of the run that could be judged
VO={(v["run"],v["id"]):v["last"] for v in json.load(open(L+"versions.json"))}
last={}
for r in use:
    if r["kind"] in E2 and r["verdict"] in("right","right for another ion","wrong","right up to a convention"):
        o=(VO.get((r["run"],r["id"]),-1),r["verdict"]!="wrong")
        if r["run"] not in last or o>=last[r["run"]][0]: last[r["run"]]=(o,r)
o=[]; cell=collections.defaultdict(list); print("== last judged energy function of the run")
for m in ORDER:
    g={"right":[],"wrong":[]}
    for u,(x,r) in last.items():
        if r["model"]==m: k="wrong" if r["verdict"]=="wrong" else "right"; g[k].append(RUN[u]["correct"]); cell[m,RUN[u]["task"]].append((k,RUN[u]["correct"]))
    print(m,{k:(sum(v),len(v)) for k,v in g.items()},"not judged",base[m]-len(g["right"])-len(g["wrong"])); o+=[[m,k,len(v),sum(v),base[m]] for k,v in g.items()]
W("last_function_and_answer.csv",["model","last_judged_energy_function","runs","runs_with_right_answer","base_runs"],o)
o=[]
for m in ORDER:
    n=a=b=t=rr=ww=rc=wc=0
    for (mm,tk),c in cell.items():
        if mm!=m: continue
        w=[x[1] for x in c if x[0]=="wrong"]; r=[x[1] for x in c if x[0]=="right"]
        if w and r: n+=1; d=sum(r)/len(r)-sum(w)/len(w); a+=d>0; b+=d<0; t+=d==0; rr+=len(r); ww+=len(w); rc+=sum(r); wc+=sum(w)
    o.append([m,n,a,b,t,rr,rc,ww,wc]); print("within task",o[-1])
W("last_function_within_task.csv",["model","tasks_with_both","right_function_better","wrong_function_better","tie","runs_right_function","of_these_right_answers","runs_wrong_function","of_these_right_answers"],o)
