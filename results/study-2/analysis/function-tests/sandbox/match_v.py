import json, numpy as np, collections, itertools
import ref
from common import WORK; L=str(WORK)+"/"
def sp5(V): return np.linalg.eigvalsh(V.reshape(25,25))
def spin(V,anti):
    n=5; T=np.zeros((10,)*4)
    for a,b,c,d in itertools.product(range(10),repeat=4):
        v=0
        if a%2==c%2 and b%2==d%2: v+=V[a//2,b//2,c//2,d//2]
        if anti and a%2==d%2 and b%2==c%2: v-=V[a//2,b//2,d//2,c//2]
        T[a,b,c,d]=v
    return np.linalg.eigvalsh(T.reshape(100,100))
U={0:ref.tensor(1,0,0),2:ref.tensor(0,1,0),4:ref.tensor(0,0,1)}
R={(k,m):f(V) for k,V in U.items() for m,f in(("5",sp5),("10",lambda V:spin(V,False)),("10a",lambda V:spin(V,True)))}
C1=ref.tensor(0,7,12.6); RC={m:f(C1) for m,f in(("5",sp5),("10",lambda V:spin(V,False)),("10a",lambda V:spin(V,True)))}
def prop(w,r,shift=False):
    w=np.sort(np.array(w,float)); r=np.sort(r)
    if len(w)!=len(r): return None
    if shift: w=w-w.mean(); r=r-r.mean()
    if np.abs(w).max()<1e-9: return None
    for q in(r,-r[::-1]):
        f=float(w@q/(q@q))
        if np.abs(w-f*q).max()<2e-3*np.abs(w).max(): return f if q is r else -f
    return None
def judge(d,job):
    if not job["tail"] and set(x.lower() for x in d["args"])&{"k","q","l","m"} and not {"i","j"}<=set(x.lower() for x in d["args"]): return dict(verdict="other quantity")
    rec=[r for r in d["rec"] if "lab" in r]; ex=next((r["exc"] for r in rec if r.get("exc")),None); BC="B" in job["tail"]
    if any(r.get("cut") for r in rec) and not any(r.get("spec") for r in rec): return dict(verdict="limit",exc="time")
    best=None; anynz=False
    for lab,sk in(("m","spec"),("index","spec"),("m","specm"),("index","specm"),("tuple","spec"),("spinorb","spec")):
        for kind in("","dict","list"):
            S={r["k"]:r for r in rec if r["lab"]==lab and r["kind"]==kind and r.get(sk)}
            if not S: continue
            if any(r["nz"] for r in S.values()): anynz=True
            for m in(("5",) if lab not in("spinorb","tuple") else("10","10a")):
                for pr in("ab|cd","ac|bd","ad|cb","ab|dc","ac|db"):
                    if None in S:
                        w=S[None][sk].get(pr)
                        if not w or len(w)!=25: continue
                        w=np.array(w); u,c=np.unique(np.round(w,5),return_counts=True); dd=dict(zip(c.tolist(),u.tolist()))
                        if set(dd)=={1,5,9,7,3}:
                            t=[(1,1,.285714,.285714),(5,1,-.061224,.081633),(9,1,.081633,.002268),(7,1,-.163265,-.020408),(3,1,.142857,-.190476)]
                            A=np.array([[1,x[2],x[3]] for x in t]); y=np.array([dd[x[0]] for x in t]); s=np.linalg.lstsq(A,y,rcond=None)[0]
                            if np.abs(A@s-y).max()<1e-3*max(1,np.abs(y).max()): best=(0,dict(verdict="right",detail="F0 F2 F4 = %s"%np.round(s,3).tolist(),lab=lab))
                        continue
                    f={}
                    for k in(2,4):
                        if k in S and S[k][sk].get(pr):
                            f[k]=prop(S[k][sk][pr],(R[2,m] if k==2 else RC[m] if BC else R[4,m]),shift=BC and k==4)
                    if set(f)>={2,4} and None not in f.values():
                        a,b=f[2]/(49 if BC else 1),f[4]; one=abs(a-1)<2e-3 and abs(b-1)<2e-3
                        v="right" if one else "factor convention"; c=((0 if one else 1)+(.5 if sk=="specm" else 0),dict(verdict=v,only_m_conserving=sk=="specm",detail="" if one else "factors of F2, F4: %.5g, %.5g"%(a,b),lab=lab,pair=pr))
                        if best is None or c[0]<best[0]: best=c
                    elif {2,4}<=set(f) and any(v is not None for v in f.values()) and (best is None or best[0]>2):
                        best=(2,dict(verdict="wrong",detail="right for k = %s only"%[k for k,v in f.items() if v is not None],lab=lab,pair=pr))
    if best: return dict(best[1],exc=ex)
    if any(r.get("cut") for r in rec): return dict(verdict="limit",exc="time")
    if not anynz: return dict(verdict="fails to run" if ex else "only zeros",exc=ex)
    return dict(verdict="no match",exc=ex,detail=" ".join(f"{r['lab']}/{r['k']}:{r.get('nz')}" for r in rec)[:120])
if __name__=="__main__":
    J={(j["run"],j["id"],j["which"]):j for j in json.load(open(L+"jobs.json"))}; out=[]; c=collections.defaultdict(collections.Counter)
    D={}
    for f in("out_v.jsonl",):
        for l in open(L+f): d=json.loads(l); D[d["run"],d["id"],d["which"]]=d
    for d in D.values():
        if d["status"] in("refused","setup error") or not d.get("rec"): j=dict(verdict={"refused":"refused"}.get(d["status"],"fails to run"),exc=d.get("why") or [r["what"] for r in d.get("rec",[]) if r.get("what")])
        else: j=judge(d,J[d["run"],d["id"],d["which"]])
        x={k:v for k,v in d.items() if k!="rec"}; x.update(j); out.append(x); c[d["model"]][j["verdict"]]+=1
    json.dump(out,open(L+"judged_v.json","w"))
    for m in c: print(m,dict(c[m]))
