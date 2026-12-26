import json, math, itertools, collections, functools, numpy as np
from ref import w3, ck as ckref
from common import WORK; L=str(WORK)+"/"
w3=functools.lru_cache(None)(w3)
def cg(a,b,c,x,y,z): return (-1)**(a-b+z)*math.sqrt(2*c+1)*w3(a,b,c,x,y,-z)
def ga(a,b,c,x,y,z): return math.sqrt((2*a+1)*(2*b+1)*(2*c+1)/4/math.pi)*w3(a,b,c,0,0,0)*w3(a,b,c,x,y,z)
REF={"3j":w3,"CG":cg,"Gaunt":ga,
 "Gaunt, first conj.":lambda a,b,c,x,y,z:(-1)**x*ga(a,b,c,-x,y,z),"Gaunt, third conj.":lambda a,b,c,x,y,z:(-1)**z*ga(a,b,c,x,y,-z),
 "c^k":lambda a,b,c,x,y,z:0 if False else (-1)**x*math.sqrt((2*a+1)*(2*c+1))*w3(a,b,c,0,0,0)*w3(a,b,c,-x,y,z),
 "3j, m3 reversed":lambda a,b,c,x,y,z:w3(a,b,c,x,y,-z),"3j, m1 reversed":lambda a,b,c,x,y,z:w3(a,b,c,-x,y,z)}
def sgn_rule(rows):   # signs (-1)^(linear form)
    V=[r[0] for r in rows]; s=[r[1] for r in rows]; n=len(V[0])
    for c in itertools.product((0,1),repeat=n+1):
        if all((-1)**(sum(a*b for a,b in zip(c,v))+c[-1])==t for v,t in zip(V,s)): return c
    return None
def compare(rows,ref,nl):
    """rows: (quantum numbers..., value); returns verdict, detail"""
    n=len(rows); none=sum(r[-1] is None for r in rows); good=[r for r in rows if r[-1] is not None]
    if not good: return "fail",0,""
    R=[ref(*r[:-1]) for r in good]; v=[r[-1] for r in good]
    nz=[(r[:-1],a,b) for r,a,b in zip(good,v,R) if abs(b)>1e-9]
    if len(nz)<5: return "none",0,""
    sel=[r for r,a,b in zip(good,v,R) if abs(b)<1e-9 and abs(a)>1e-7]     # value where the coefficient is zero
    ok=sum(abs(a-b)<1e-5 for a,b in zip(v,R))
    ratio=[a/b for _,a,b in nz]
    if ok==len(good): return ("right" if not none else "right, but fails for some"),1.,""
    fs={}
    for q,a,b in nz: fs.setdefault(tuple(q[:nl]),[]).append(abs(a/b))
    if all(max(x)-min(x)<1e-4*max(1,max(x)) and min(x)>1e-9 for x in fs.values()):
        f={k:round(float(np.mean(x)),6) for k,x in fs.items()}; one=all(abs(x-1)<1e-4 for x in f.values())
        g0={}
        for q,a,b in nz: g0.setdefault(tuple(q[:nl]),int(np.sign(a/b)))
        sg=sgn_rule([(q[nl:],int(np.sign(a/b))*g0[tuple(q[:nl])]) for q,a,b in nz]) if nl==1 else None
        s=sgn_rule([(q,int(np.sign(a/b))) for q,a,b in nz])
        if s is None and sg is not None: s=sg; one=one and len(set(g0.values()))==1
        if s is not None and not sel: return ("sign convention" if one else "factor convention"),ok/len(good),"" if one else str(sorted(set(f.values()))[:4])
        if s is not None: return "values where the coefficient is zero",ok/len(good),str(len(sel))
        return "wrong signs",ok/len(good),"" 
    return "no",ok/len(good),""
RANK={"right":0,"right, but fails for some":1,"sign convention":2,"factor convention":3,"values where the coefficient is zero":4,"wrong signs":5,"no":6,"none":7,"fail":8}
def judge(d):
    best=(9,-1,"","fail",""); exc=None
    for r in d["rec"]:
        if "vals" not in r: continue
        exc=r.get("exc") or exc
        if d["fam"] in("coupling6","coupling4"):
            for nm,f in REF.items():
                rows=[x for x in r["vals"]]
                v,s,det=compare(rows,f,3); c=(RANK[v],-s,nm+" ["+r["order"]+"]",v,det)
                if c[:2]<best[:2]: best=c
        else:
            ro=None
            J=JOB[d["run"],d["id"],d["which"]]["roles"]; ki=J.index("k"); mi=[i for i,x in enumerate(J) if x=="m"]; qi=J.index("q") if "q" in J else None
            rows=[]; im=False
            for x in r["vals"]:
                v=x[-1]
                if isinstance(v,dict): im=True; v=None
                rows.append((x,v))
            Q=[("q = m - m'",lambda k,m,mp,q:ckref(k,m,mp) if q==m-mp else 0),("q = m' - m",lambda k,m,mp,q:ckref(k,m,mp) if q==mp-m else 0),
               ("no conj., q = -(m + m')",lambda k,m,mp,q:ckref(k,-m,mp) if q==-(m+mp) else 0),("both conj., q = m + m'",lambda k,m,mp,q:ckref(k,m,-mp) if q==m+mp else 0)] if qi is not None else [("",lambda k,m,mp,q=None:ckref(k,m,mp))]
            for nm,fn in Q:
                rr=[[x[ki],x[mi[0]],x[mi[1]]]+([x[qi]] if qi is not None else [])+[v] for x,v in rows if abs(x[mi[0]]-x[mi[1]])<=x[ki] or qi is not None]
                v,s,det=compare(rr,fn,1); c=(RANK[v],-s,"c^k(2m,2m') "+nm+" ["+r["grid"]+"]",v,det)
                if c[:2]<best[:2]: best=c
            vals=[v for x,v in rows if v is not None]
            if vals and max(abs(z) for z in vals)<1e-12 and best[0]>3: best=(6,0,"","only zeros","")
            if im and best[0]>5: best=(7,0,"","complex values, other basis","")
    return dict(verdict=best[3],score=round(-best[1],3),target=best[2],detail=best[4],exc=exc)
JOB={(j["run"],j["id"],j["which"]):j for j in json.load(open(L+"jobs.json"))}
if __name__=="__main__":
    D=[json.loads(l) for l in open(L+"out_c.jsonl")]; c=collections.defaultdict(collections.Counter); out=[]
    for d in D:
        if d["fam"]=="cubic2": continue
        j=judge(d) if d["status"] not in("refused","setup error") and any("vals" in r for r in d.get("rec",[])) else dict(verdict=d["status"],why=(d.get("why") or [r.get("what") for r in d.get("rec",[]) if r.get("what")]))
        d2={k:v for k,v in d.items() if k!="rec"}; d2.update(j); out.append(d2); c[d["fam"],d["model"]][j["verdict"]]+=1
    json.dump(out,open(L+"judged_c.json","w"))
    for k in sorted(c): print(k,dict(c[k]))
