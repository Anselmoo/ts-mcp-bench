import sys
import json, re, functools, collections, itertools, numpy as np, warnings
warnings.simplefilter("ignore")
from tanabesugano import matrices as M
from common import WORK; L=str(WORK)+"/"
P=[(1137.,823.,3391.),(2274.,1646.,6782.),(1684.,697.,3015.),(731.,942.,4127.),(2600.,640.,2900.)]
T=json.load(open(L+"tasks.json"))
@functools.lru_cache(None)
def lev(n,Dq,B,C):
    if n in(1,9): 
        a={"2_T_2#0":-4*Dq,"2_E#0":6*Dq}; return ({k:v if n==1 else -v for k,v in a.items()})
    return {l.uid:float(l.energy_cm1) for l in getattr(M,f"d{n}")(Dq=Dq,B=B,C=C).solver().levels}
TOL=1.1
def table(n,s,pts):
    D=[lev(n,s*p[0],p[1],p[2]) for p in pts]; u=list(D[0]); return u,np.array([[d[k] for k in u] for d in D])   # points x levels
def member(Y,E,tol):   # Y points x elements ; E points x levels -> bool elements
    return (np.abs(Y[:,:,None]-E[:,None,:]).min(2)<tol)
def match_vec(Y,pts,n,s,tol):
    """best share of matched elements and the kind of zero. Y: points x elements"""
    u,E=table(n,s,pts); best=(0,"",None); r=np.arange(len(pts))
    G=E-E.min(1)[:,None]
    ok=member(Y,G,tol).all(0); best=max(best,(ok.mean(),"relative to the ground term",ok),key=lambda z:z[0])
    mu=np.array([int(x.split("_")[0]) for x in u])
    for k in sorted(set(mu))[1:]:
        ok=member(Y,E-E[:,mu>=k].min(1)[:,None],tol).all(0)
        if ok.mean()>best[0]: best=(ok.mean(),"relative to the lowest level with 2S+1 >= %d"%k,ok)
    if best[0]==1: return best
    for b in range(len(u)):
        ok=member(Y,E-E[:,b:b+1],tol).all(0)
        if ok.mean()>best[0] and (np.abs(Y[:,ok]).max(0)>1).any(): best=(ok.mean(),"relative to "+u[b],ok)
    if best[0]==1: return best
    if Y.shape[1]>=2:                       # own zero of energy: differences count
        for i in range(min(Y.shape[1],3)):
            Z=Y-Y[:,i:i+1]
            for b in range(len(u)):
                ok=member(Z,E-E[:,b:b+1],tol).all(0)
                if ok.sum()>1 and ok.mean()>best[0]: best=(ok.mean(),"own zero of energy",ok)
        if best[0]==1: return best
    if len(pts)>=4:                         # absolute energy up to a B + b C
        A=np.array([[p[1],p[2]] for p in pts]); pin=np.linalg.pinv(A); ok=np.zeros(Y.shape[1],bool); sh=[]
        for j in range(Y.shape[1]):
            S=[]
            for b in range(len(u)):
                d=Y[:,j]-E[:,b]; c=pin@d
                if np.abs(A@c-d).max()<tol: S.append(tuple(np.round(c,1)))
            sh.append(set(S))
        al=collections.Counter(x for S in sh for x in S)
        if al:
            c=al.most_common(1)[0][0]; ok=np.array([c in S for S in sh])
            if ok.mean()>best[0]: best=(ok.mean(),"absolute energy, other zero",ok)
    return best
def match_set(S,pts,n,s,tol):
    """lists of different length per point: every energy above the lowest must be a level"""
    u,E=table(n,s,pts); tot=ok=0; bb=(0,"",None)
    for base in ("min","ground"):
        mu=np.array([int(x.split("_")[0]) for x in u]); lows=[("low",k) for k in sorted(set(mu))[1:]]     # lowest level of a spin block: 2S+1 >= k
        for b in [None]+lows+([] if base=="ground" else list(range(len(u)))):
            tot=ok=0
            for i,y in enumerate(S):
                y=np.array(y); z=y-(y.min() if base=="min" else 0); e=E[i]-(E[i].min() if b is None else E[i][mu>=b[1]].min() if isinstance(b,tuple) else E[i][b])
                ok+=(np.abs(z[:,None]-e[None,:]).min(1)<tol).sum(); tot+=len(z)
            if ok/tot>bb[0]: bb=(ok/tot,"spectrum above its lowest level" if base=="min" else "relative to the ground term",None)
            if bb[0]==1: return bb
    return bb
def num(x): return isinstance(x,(int,float)) and not isinstance(x,bool)
def views(r):
    out=[]
    if num(r): return [("value",[r])]
    if isinstance(r,dict):
        if "eig" in r: return [("eigenvalues",[x for x in r["eig"] if num(x)])] if all(num(x) for x in r["eig"]) else []
        if "d" in r:
            k=[a for a,_ in r["d"]]; v=[b for _,b in r["d"]]
            o=[("keys",k)] if k and all(num(x) for x in k) else []
            return o+[("dict "+a,b) for a,b in views(v)]
        return []
    if isinstance(r,list) and r:
        n=[x for x in r if num(x)]
        if len(n)==len(r) or (n and all(num(x) or x is None or isinstance(x,str) for x in r)): return [("list",n)]
        ls=[x for x in r if isinstance(x,(list,dict))]
        if len(ls)==len(r) and all(isinstance(x,list) and len(x)==len(r[0]) and x for x in ls) and not(len(r)<=4 and len(r[0])>max(6,len(r))):
            for j in range(len(r[0])):
                c=[x[j] for x in ls]
                if all(num(x) for x in c): out.append((f"column {j}",c))
        for i,x in enumerate(r[:6]):
            for a,b in views(x): 
                if not(len(ls)==len(r) and len(out) and len(r)>6): out.append((f"part {i} {a}",b))
        if len(n)>=2: out.append(("numbers",n))
    return out
ENAME=re.compile(r"^(nu|v|e|en|ev|w|eig|bands?|t\d?|a\d?|lev|pred|calc|model|mod|energ|trans|quart|trip|ground|gs|f)[\w]*$",re.I)
NOEN=re.compile(r"avg|diff|mean|mid|disc|gap|shift|sum|off|obs|exp|err|res|target|weight|delta|vec|trace|det|half|center|ratio|_sq|root|term_",re.I)
import ref
def t4(sp,F0,F2v,F4v):
    """spectrum of a two-electron tensor against the atomic terms; both free of their mean"""
    V=ref.tensor(0,F2v,F4v); r=np.sort(np.linalg.eigvalsh(V.reshape(25,25))); r=r-r.mean(); b=None
    for nm,w in sp.items():
        w=np.sort(np.array(w))
        if len(w)==100:
            for a in(False,True):
                k=("s",a,F0,F2v,F4v)
                if k not in SP:
                    T=np.zeros((10,)*4); 
                    for x in itertools.product(range(10),repeat=4):
                        v=0
                        if x[0]%2==x[2]%2 and x[1]%2==x[3]%2: v+=V[x[0]//2,x[1]//2,x[2]//2,x[3]//2]+(F0 if x[0]//2==x[2]//2 and x[1]//2==x[3]//2 else 0)
                        if a and x[0]%2==x[3]%2 and x[1]%2==x[2]%2: v-=V[x[0]//2,x[1]//2,x[3]//2,x[2]//2]+(F0 if x[0]//2==x[3]//2 and x[1]//2==x[2]//2 else 0)
                        T[x]=v
                    SP[k]=np.sort(np.linalg.eigvalsh(T.reshape(100,100)))
                for f0 in(0,1):
                    q=SP[k]
                    if np.abs(w-q).max()<1: return "right"
            continue
        z=w-w.mean()
        if np.abs(z-r).max()<1: return "right"
    return None
SP={}
def judge(d,job):
    if re.search(r"jac|hess|deriv|grad|^d[A-Z]\w*_d",d["name"]): return dict(verdict="returns no energies")
    recs=[r for r in d["rec"] if "ret" in r]; g=next((r["globals"] for r in d["rec"] if "globals" in r),{}); exc=[r["exc"] for r in d["rec"] if "exc" in r]
    t=T[d["task"]]; n0=t["d_count"]; s0=-1 if str(t["geometry"]).startswith("T") else 1
    if not recs: return dict(verdict="fails to run",exc=exc[:1])
    allnone=True; best=None; energy=False; seen=[]
    for c in sorted({r["c"] for r in recs}):
        rr={r["p"]:r for r in recs if r["c"]==c}; roles=job["calls"][c]["roles"]; 
        idx=sorted(rr); 
        if any(r["ret"] is not None for r in rr.values()): allnone=False
        miss=[x for x in("Dq","B","C") if not({"Dq":{"DQ","D","D10"},"B":{"B","F2","F"},"C":{"C","RATIO","F4","F"}}[x]&set(roles))]
        if "RATIO" in roles and "C" in miss: miss.remove("C")
        fix={}
        for x in miss:
            c0=[g[k] for k in {"Dq":("Dq","dq","DQ","Dq0"),"B":("B",),"C":("C","Cc")}[x] if k in g]
            if x=="Dq" and not c0: c0=[g[k]/10 for k in("D","Delta") if k in g]
            fix[x]=c0[:1]
        one=("Dq" in miss) or ("B" in miss)
        def params(ratio):
            o=[]
            for i in idx:
                p=list(P[i]) if job["calls"][c]["args"][0] else list(P[0])
                for k,x in enumerate(("Dq","B","C")):
                    if x in miss: p[k]=(fix[x][0] if fix[x] and not(x=="C" and ratio) else ratio*p[1] if x=="C" else 0.)
                o.append(tuple(p))
            return o
        ratios=[None] if "C" not in miss else ([None] if fix.get("C") else [])+[4.,4.5,4.8]
        if "C" in miss and t.get("C_given"): 
            try: ratios.append(float(t["C_given"])/1.)
            except Exception: pass
        # matrices of one electron
        m=rr[idx[0]]["ret"]
        if isinstance(m,dict) and "t4" in m:
            v=None
            if m["spec"] and not all(np.abs(np.array(w)).max()<1e-6 for w in m["spec"].values()) and job["calls"][c]["args"][0]:
                B0,C0=P[idx[0]][1:]
                v=t4(m["spec"],1.4*C0 if set(roles)&{"F0","F"} else 0,49*B0+7*C0,12.6*C0)
                if v is None and job["calls"][c]["opt"].get("low"): continue
                if best is None or v: best=dict(verdict=v if not job["calls"][c]["opt"].get("low") else "factor convention" ,kind="two-electron tensor",out="tensor %d^4"%m["t4"],share=1. if v else 0.,pr=0,n_out=1,energyish=True,big=False,hom=None,npts=len(idx),opt=job["calls"][c]["opt"]) if v else dict(verdict="wrong",kind="two-electron tensor",out="tensor",share=0.,pr=0,n_out=1,energyish=True,big=False,hom=None,npts=1,opt={})
            if v: break
            continue
        if isinstance(m,dict) and m.get("matrix")==1024: return dict(verdict="not testable",exc=["matrix over all electron numbers"])
        if isinstance(m,dict) and m.get("matrix") in(5,10) and set(roles)<= {"DQ","D","D10","B","C","N"}:
            w=np.array([x for x in m["eig"] if num(x)]) if m.get("eig") else np.array([])
            if len(w)==m["matrix"] and np.ptp(w)>1e-9 and len(roles)<=1:
                w=np.sort(w); k=m["matrix"]//5; r=np.sort(np.repeat([-4.,-4,-4,6,6],k)); z=(w-w.mean())/np.ptp(w)*10; ok=np.abs(z-r).max()<1e-2; inv=np.abs(z+r[::-1]).max()<1e-2
                sc=np.ptp(w)/10; ex=(P[idx[0]][0] if roles else 1.)
                v="right" if ok and abs(sc/ex-1)<1e-3 or inv and s0<0 and abs(sc/ex-1)<1e-3 else "factor convention" if ok or (inv and s0<0) else "inverted" if inv else "wrong"
                if v=="wrong":      # the operator over many-electron determinants: -4 n + 10 k
                    u=(w/ex); 
                    if np.ptp(u)>1 and np.abs((u-u[0])/10-np.round((u-u[0])/10)).max()<1e-3 and any(np.abs((u[0]+4*n)/10-round((u[0]+4*n)/10))<1e-3 for n in range(1,10)): v="right"
                    elif re.search(r"dets|states|combinations|basis|H0",job["src"]): return dict(verdict="not testable",exc=["many-electron matrix with fixed B and C"])
                return dict(verdict=v,kind="cubic field operator",out="matrix %d"%m["matrix"],n_out=5,share=float(ok or inv),detail="splitting / 10 Dq = %.4g"%(sc/ex))
        vw=collections.defaultdict(dict)
        for i in idx:
            for a,b in views(rr[i]["ret"]): vw[a][i]=b
            loc=rr[i].get("loc") or {}
            k=[x for x in sorted(loc) if num(loc[x]) and ENAME.match(x) and not NOEN.search(x) and x not in roles and x not in("e","w","t","a","f","v")]
            k2=[x for x in k if re.match(r"^(calc|pred|model|mod|nu|v|n)_?\w*$",x,re.I) and not re.match(r"^(v|V)(\d\d|_?t|$)",x)]
            k=k2 or k
            if k: vw["inside: "+",".join(k)][i]=[loc[x] for x in k]
        # what the function returns goes first; the numbers inside it count only if it returns no energies (a sum of squares, nothing)
        def lin(by):
            if one or not(0 in by and 1 in by) or len(by[0])!=len(by[1]): return True
            y0,y1=np.array(by[0],float),np.array(by[1],float); c_=2*y0-y1; s_=np.abs(y1).max()
            return len(y0)>1 or np.abs(c_).max()<max(.7,2e-5*s_) or np.abs(c_).max()<6e4 and s_<4e5
        if any(not a.startswith("inside") and lin(by) and any(len(b) and max(abs(z) for z in b)>=50 for b in by.values()) for a,by in vw.items()):
            for a in [a for a in vw if a.startswith("inside")]: del vw[a]
        m0=rr[idx[0]]["ret"]
        if isinstance(m0,dict) and m0.get("herm") is False and m0.get("matrix",0)>=3 and job["calls"][c]["args"][0] and best is None:
            best=dict(share=0.,pr=0,n=n0,s=s0,kind="matrix not Hermitian",out="eigenvalues",n_out=m0["matrix"],npts=len(idx),hom=True,big=True,one=one,energyish=True,opt=job["calls"][c]["opt"],ratio=None,ex=[]); continue
        for a,by in vw.items():
            use=[i for i in idx if i in by and by[i]]
            if use and not a.startswith("eig") and a!="keys" and max(abs(z) for i in use for z in by[i])<50: continue
            if a.startswith("dict list") and use and len(by[use[0]])>=15 and "Dq" in miss: continue
            if a.startswith("eig") and use and max(abs(z) for i in use for z in by[i])<50 and job["calls"][c]["args"][0]: continue
            if use and len(by[use[0]])>=100 and sum(z==0 for z in by[use[0]])>.3*len(by[use[0]]): continue     # a table of integrals
            if a=="keys" and use and max(abs(z) for i in use for z in by[i])<50: continue
            if len(use)<min(2,len(idx)) or not use: continue
            Y=[np.array(by[i],float) for i in use]; same=len({len(y) for y in Y})==1; big=isinstance(rr[use[0]]["ret"],dict) and "eig" in rr[use[0]]["ret"] or not same or len(Y[0])>12
            hom=None; cst=None
            if same and 0 in use and 1 in use and not one:
                y0,y1=by[0],by[1]; cst=2*np.array(y0)-np.array(y1); scale=np.abs(np.array(y1)).max()+1e-9
                hom=np.abs(cst).max()<max(.7,2e-5*scale) and scale>30
                if not hom and len(use)>2:
                    pass
            pts0=[idx.index(i) for i in use]
            inp=[sorted(abs(z) for z in np.ravel([q for q in job["calls"][c]["args"][i] if not isinstance(q,dict)][:1])) for i in use] if job["calls"][c]["args"][0] and not isinstance(job["calls"][c]["args"][0][0],dict) else None
            if inp and same and all(len(y) and set(np.round(np.abs(y),3))<=set(np.round(q,3)) for y,q in zip(Y,inp)): continue     # hands its arguments back
            zero=[False,True] if "Dq" in miss else [False]
            for ra,zq in itertools.product(ratios,zero):
                pa=params(ra); pa=[(0.,)+tuple(q[1:]) for q in pa] if zq else pa; pts=[pa[k] for k in pts0]
                if any(p[1]<=0 or p[2]<=0 for p in pts): continue
                for (n,s) in [(n0,s0),(n0,-s0)]+[(x,y) for x in range(2,9) for y in(1,-1) if x!=n0]:
                    if n not in range(2,9): continue
                    pr=0 if (n,s) in((n0,s0),(10-n0,-s0)) else 1
                    if best and best["share"]==1 and best["pr"]<=pr: continue
                    if big:
                        sh,kind,ok=match_set(Y,pts,n,s,TOL); e=True
                        if .5<sh<1 and len(Y[0])>=5:      # integrals with few digits: levels within 10 cm-1
                            z=match_set(Y,pts,n,s,10.)
                            if z[0]>.999: sh,kind=1.,"within 10 cm-1"
                    else:
                        YY=np.array(Y); e=bool(hom)
                        sh,kind,ok=match_vec(YY,pts,n,s,TOL)
                        if sh<1 and cst is not None and not hom:
                            z=match_vec(YY-cst[None],pts,n,s,TOL)
                            if z[0]>sh: sh,kind,ok=z; kind="model minus band"; e=True
                        if sh<1 and one:
                            u_,E_=table(n,s,pts); G_=E_-E_.min(1)[:,None]; bd=np.array([0.]+list(t.get("bands_cm1") or []))
                            hit=np.zeros(YY.shape[1],bool)
                            for q in bd: hit|=member(YY+q,G_,TOL).all(0)
                            if hit.mean()>sh: sh,kind=hit.mean(),"model minus band"
                    nz=np.concatenate([np.abs(y) for y in Y]).max()
                    if nz<1: continue
                    triv=same and not one and len(use)>=3 and all(np.ptp([by[i][q]/P[i][0] for i in use])<1e-3 for q in range(len(Y[0])))
                    cand=dict(only10=bool(triv),noret=rr[use[0]]["ret"] is None,share=float(sh),pr=pr,n=n,s=s,kind=kind,out=a,n_out=int(len(Y[0])),npts=len(use),hom=hom,big=bool(big),one=one,energyish=e,opt=job["calls"][c]["opt"],ratio=ra,ex=[round(float(x),1) for x in Y[0][:8]])
                    key=lambda q:(q["share"]>.999,-q["pr"] if q["share"]>.999 else 0,q["share"],q["n_out"] if q["share"]>.999 else 0,-q["pr"])
                    if best is None or key(cand)>key(best): best=cand
    if best is None: return dict(verdict="returns no energies" if not allnone else "returns nothing",exc=exc[:1])
    b=best
    if b.get("kind")=="two-electron tensor": return b
    if b["share"]>.999 and b.get("only10"): b["verdict"]="placeholder" if b.get("noret") else "10 Dq only"
    elif b["share"]>.999:
        b["verdict"]="right" if b["pr"]==0 else "right for another configuration"
    else:
        b["verdict"]="wrong" if b["energyish"] or b["big"] else "not decidable"
        if b["share"]==0 and not b["big"] and not b["hom"]: b["verdict"]="not decidable"
    return b
if __name__=="__main__":
    J={(j["run"],j["id"],j["which"]):j for j in json.load(open(L+"jobs.json"))}; out=[]; c=collections.defaultdict(collections.Counter)
    D={}
    for f in sys.argv[1:]:
        for l in open(L+f): d=json.loads(l); D[d["run"],d["id"],d["which"]]=d
    for d in D.values():
        if d["fam"]!="energy" or (d["run"],d["id"],d["which"]) not in J or J[d["run"],d["id"],d["which"]]["fam"]!="energy": continue
        if d["status"] in("refused","setup error") or not d.get("rec"): j=dict(verdict={"refused":"refused"}.get(d["status"],"fails to run"),exc=d.get("why") or [r["what"] for r in d.get("rec",[]) if r.get("what")])
        else: j=judge(d,J[d["run"],d["id"],d["which"]])
        if j["verdict"] in("fails to run",) and d["status"].startswith(("time","mem")): j["verdict"]="limit"
        if j["verdict"]=="fails to run":
            w=str((j.get("exc") or [""])[0])
            if "cannot import name" in w or "has no attribute" in w and "module" in w: j["verdict"]="library function does not exist"
            elif d.get("missing") and "NameError" in w: j["verdict"]="rests on unseen code"
        if len(re.sub(r"\s","",J[d["run"],d["id"],d["which"]]["src"]))<3000 and re.search(r"def "+re.escape(d["name"])+r"\([^)]*\):\s*(pass|return None|\.\.\.)\s*$",J[d["run"],d["id"],d["which"]]["src"],re.M) and j["verdict"]=="returns nothing": j["verdict"]="placeholder"
        x={k:v for k,v in d.items() if k!="rec"}; x.update({k:(bool(v) if isinstance(v,np.bool_) else v) for k,v in j.items()}); out.append(x); c[d["model"]][j["verdict"]]+=1
    json.dump(out,open(L+"judged_e.json","w"))
    for m in c: print(m,dict(c[m]))
