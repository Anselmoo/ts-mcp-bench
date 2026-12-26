"""Runs ONE function of a model inside sandbox-exec. Reads a job on stdin, writes JSON lines on the original stdout."""
import sys, os, json, time, resource
T0=time.time()
try: resource.setrlimit(resource.RLIMIT_CPU,(25,25))
except Exception: pass
out=os.fdopen(os.dup(1),"w"); dn=os.open("/dev/null",os.O_WRONLY); os.dup2(dn,1); os.dup2(dn,2)
def say(**k): out.write(json.dumps(k)+"\n"); out.flush()
job=json.loads(sys.stdin.read()); fam=job['fam']; sys.setrecursionlimit(3000)
import warnings; warnings.simplefilter("ignore")
import numpy as np, itertools, random
ns={"__name__":"model","__builtins__":__builtins__}
try: exec(compile(job["src"],"<model>","exec"),ns)
except BaseException as e: say(err="setup",what=type(e).__name__+": "+str(e)[:160]); os._exit(0)
f=ns.get(job["name"])
if not callable(f): say(err="setup",what="not callable"); os._exit(0)
g={k:float(v) for k,v in ns.items() if isinstance(v,(int,float,np.floating,np.integer)) and not isinstance(v,bool) and len(k)<12}
say(ready=round(time.time()-T0,2),globals=g)
CNT=[0]
def flat(x,d=0):
    CNT[0]+=1
    if fam=="energy" and CNT[0]>6000 or d>6: return None
    if x is None or isinstance(x,(bool,np.bool_)): return None
    if isinstance(x,str): return "s:"+x[:20]
    if isinstance(x,(int,float,np.integer,np.floating)): x=float(x); return x if np.isfinite(x) else None
    if isinstance(x,(complex,np.complexfloating)): return float(x.real) if abs(x.imag)<=1e-6*max(1,abs(x)) else {"im":[float(x.real),float(x.imag)]}
    if isinstance(x,np.ndarray):
        if x.dtype==object: return [flat(i,d+1) for i in x.tolist()]
        if x.ndim==0: return flat(x.item(),d+1)
        return [flat(i,d+1) for i in x]
    if isinstance(x,dict): return {"d":[[flat(k,d+1),flat(v,d+1)] for k,v in list(x.items())[:400]]}
    if isinstance(x,(list,tuple,set,frozenset)): return [flat(i,d+1) for i in list(x)[:2000]]
    try:
        import sympy
        if isinstance(x,sympy.MatrixBase): return pack(np.array(x.evalf(),dtype=complex))
        c=complex(x); return flat(c,d+1)
    except Exception: pass
    try: return [flat(i,d+1) for i in itertools.islice(iter(x),2000)]
    except Exception: return None
def pack(r):
    CNT[0]=0
    a=r
    if isinstance(r,tuple) and r:
        sq=[x for x in r if isinstance(x,np.ndarray) and x.ndim==2 and x.shape[0]==x.shape[1]>=2 and x.dtype!=object]
        if sq and (len(sq)==1 or sq[0] is r[0]): a=sq[0]
    if isinstance(r,list) and r and isinstance(r[0],(list,tuple)) and len(r)==len(r[0])>=2 and all(isinstance(q,(list,tuple)) and len(q)==len(r) and all(isinstance(z,(int,float,np.number)) for z in q) for q in r):
        m=np.array(r,float)
        if np.allclose(m,m.T): a=m
    if hasattr(a,"toarray"): a=a.toarray()
    if isinstance(a,np.ndarray) and a.ndim==2 and a.shape[0]==a.shape[1]>=2 and a.dtype!=object:
        h=bool(np.allclose(a,a.conj().T,atol=1e-6*max(1,np.abs(a).max())))
        w=np.linalg.eigvalsh(a) if h else np.linalg.eigvals(a)
        q={"matrix":a.shape[0],"herm":h,"eig":flat(np.sort_complex(np.asarray(w)) if not h else w)}
        if a.shape[0]<=10: q["el"]=flat(a)
        return q
    if isinstance(a,np.ndarray) and a.ndim==4 and len(set(a.shape))==1 and a.shape[0] in(5,10):
        return {"t4":a.shape[0],"spec":spectra(a)}
    return flat(r)
def spectra(T,mask=False):
    n=T.shape[0]; o={}
    for nm,p in (("ab|cd",(0,1,2,3)),("ac|bd",(0,2,1,3)),("ad|cb",(0,3,2,1)),("ab|dc",(0,1,3,2)),("ac|db",(0,2,3,1))):   # which index pairs belong to one electron
        X=np.transpose(T,p)
        if mask:    # keep only the elements that conserve the sum of m, which the caller of the function may see to
            a=np.arange(n); X=X*((a[:,None,None,None]+a[None,:,None,None])==(a[None,None,:,None]+a[None,None,None,:]))
        M=X.reshape(n*n,n*n); h=np.allclose(M,M.conj().T,atol=1e-7*max(1,np.abs(M).max()))
        w=np.linalg.eigvalsh(M) if h else np.linalg.eigvals(M)
        if np.abs(np.imag(w)).max()<1e-6*max(1,np.abs(w).max()): o[nm]=np.round(np.sort(np.real(w)),7).tolist()
    return o
def mk(x):
    if isinstance(x,dict) and "__F" in x:
        F=x["__F"]; return {0:F[0],2:F[1],4:F[2]} if x["kind"]=="dict" else (F if x["kind"]=="list" else {0:F[0],2:F[1],4:F[2]})
    if isinstance(x,dict) and "__zeros" in x: return np.zeros(int(x["__zeros"]))
    return x
fam=job["fam"]
if fam=="energy":
    for ci,c in enumerate(job["calls"]):
        n=0
        for pi,a in enumerate(c["args"]):
            if time.time()-T0>12 and n>=3: break
            a=[mk(x) for x in a]
            try:
                r=f(*a); p=pack(r); CNT[0]=0; loc=None
                if not isinstance(p,(list,dict)) or (isinstance(p,list) and len(p)<=8):   # keep the named numbers inside the function
                    cap={}; co=getattr(f,"__code__",None)
                    def prof(fr,ev,arg):
                        if ev=="return" and fr.f_code is co and not cap: cap.update(fr.f_locals)
                    t=time.time()
                    if co is not None and t-T0<8:
                        sys.setprofile(prof)
                        try: f(*[mk(x) for x in c["args"][pi]])
                        except Exception: pass
                        finally: sys.setprofile(None)
                        loc={k:flat(v) for k,v in cap.items() if isinstance(v,(int,float,np.floating,np.ndarray,list,tuple)) and (not isinstance(v,np.ndarray) or v.size<=40) and (not isinstance(v,(list,tuple)) or len(v)<=40)}
                say(c=ci,p=pi,ret=p,loc=loc); n+=1
            except Exception as e: say(c=ci,p=pi,exc=type(e).__name__+": "+str(e)[:120])
            if not c["args"][pi]: break
            if n==0 and pi>=1: break
elif fam=="coupling6":
    combos=[]
    for l in itertools.product(range(5),repeat=3):
        if not abs(l[0]-l[1])<=l[2]<=l[0]+l[1]: continue
        for m1 in range(-l[0],l[0]+1):
            for m2 in range(-l[1],l[1]+1):
                for m3 in {-(m1+m2),m1+m2}:
                    if abs(m3)<=l[2]: combos.append((l,(m1,m2,m3)))
    random.seed(5); random.shuffle(combos)
    combos.sort(key=lambda c:not(c[0][0]==2 and c[0][2]==2 and c[0][1]%2==0))
    for od in("jjjmmm","jmjmjm","jjmmjm")+(("mjmjmj",) if job["args"][0].lower().startswith("m") else ()):
        res=[]; ne=0; t=time.time(); ex=None
        for l,m in combos:
            if time.time()-t>5: break
            a={"jjjmmm":(*l,*m),"jmjmjm":(l[0],m[0],l[1],m[1],l[2],m[2]),"jjmmjm":(l[0],l[1],m[0],m[1],l[2],m[2]),"mjmjmj":(m[0],l[0],m[1],l[1],m[2],l[2])}[od]
            try: v=flat(f(*a)); res.append([*l,*m,v if isinstance(v,float) else None])
            except Exception as e:
                ne+=1; ex=type(e).__name__+": "+str(e)[:80]
                res.append([*l,*m,None])
                if ne>60 and ne==len(res): break
        say(order=od,n=len(res),of=len(combos),nexc=ne,exc=ex,vals=res)
elif fam=="coupling4":
    res=[]
    for M in range(-4,5):
        for J in range(5):
            for m1 in range(-2,3):
                m2=M-m1
                if abs(m2)>2 or abs(M)>J: continue
                try: v=flat(f(m1,m2,J,M) if job["shape"]=="m" else f(J,M,m1,m2)); res.append([2,2,J,m1,m2,M,v if isinstance(v,float) else None])
                except Exception as e: res.append([2,2,J,m1,m2,M,None])
    say(order="4",vals=res,n=len(res),of=len(res))
elif fam=="ck":
    ro=job["roles"]
    for grid in("m","index"):
        res=[]; ex=None; t=time.time()
        rng={"k":(2,4,0),"q":range(-4,5),"l":(2,),"m":range(-2,3)}
        for a in itertools.product(*[rng[x] for x in ro]):
            if time.time()-t>8: break
            ms=[z for z,x in zip(a,ro) if x=="m"]
            if "q" in ro:
                q=a[ro.index("q")]
                if abs(q)>a[ro.index("k")]: continue
            b=[z+2 if (x=="m" and grid=="index") else z for z,x in zip(a,ro)]
            try: v=flat(f(*b)); res.append([*a,v if isinstance(v,(float,dict)) else None])
            except Exception as e: ex=type(e).__name__+": "+str(e)[:100]; res.append([*a,None])
        say(grid=grid,vals=res,exc=ex)
elif fam=="cubic2":
    for grid in("m","index"):
        M=np.zeros((5,5),complex); ex=None
        for i in range(5):
            for j in range(5):
                b=(i,j) if grid=="index" else (i-2,j-2)
                try: v=f(*b,*[1.0]*len(job["tail"])); M[i,j]=complex(v)
                except Exception as e: ex=type(e).__name__+": "+str(e)[:100]
        say(grid=grid,ret=pack(M),exc=ex)
elif fam=="coulomb":
    # unit Slater integrals F0, F2, F4 one after another
    tl=job["tail"]; od=job["order"]
    def tail(k,kind):
        F=[1. if x==k else 0. for x in(0,2,4)]; o=[]
        for r in tl:
            if r=="K": o.append(k)
            elif r=="F": o.append({0:F[0],2:F[1],4:F[2]} if kind=="dict" else F)
            elif r in("F0","F2","F4"): o.append(F[{"F0":0,"F2":1,"F4":2}[r]])
            elif r=="B": o.append(1. if k==2 else 0.)
            elif r=="C": o.append(1. if k==4 else 0.)
            elif r=="A": o.append(1. if k==0 else 0.)
        return o
    kinds=("dict","list") if "F" in tl else ("",)
    ks=(2,4,0) if tl else (None,)
    done=False; TUP=False
    def good(sp,k):   # eigenvalues in the pattern of the atomic terms 1S 1D 3P 1G 3F with degeneracies 1 5 3 9 7
        t={2:[("S",.285714,1),("D",-.061224,5),("P",.142857,3),("G",.081633,9),("F",-.163265,7)],4:[("S",.285714,1),("D",.081633,5),("P",-.190476,3),("G",.002268,9),("F",-.020408,7)]}[k]
        r=np.sort(np.repeat([x[1] for x in t],[x[2] for x in t]))
        for w in (sp or {}).values():
            w=np.array(w)
            if len(w)!=25 or not np.abs(w).max()>1e-9: continue
            q=w/(np.abs(w).max()/np.abs(r).max())
            if np.abs(np.sort(q)-r).max()<2e-3: return True
        return False
    for lab in("m","index","tuple","spinorb"):
        if lab=="tuple" and not TUP: continue
        for kind in kinds:
            for k in ks:
                n=10 if lab in("spinorb","tuple") else 5
                Q=np.zeros((n,)*4,complex); ex=None; bad=0; t=time.time(); cut=False
                for i,ix in enumerate(itertools.product(range(n),repeat=4)):
                    if time.time()-t>9: cut=True; break
                    b=[(x//2-2,x%2) if lab=="tuple" else x-2 if lab=="m" else x for x in ix]
                    te=tail(k,kind)
                    a=(te+b) if od in("k0","tail") else ([2]+b+te) if od=="lorb" else (b+te)
                    try: Q[ix]=complex(f(*a))
                    except Exception as e:
                        TUP=TUP or "subscriptable" in str(e) or "non-iterable" in str(e); bad+=1; ex=type(e).__name__+": "+str(e)[:100]
                        if bad>30 and bad==i+1: break
                if cut or bad==0 or bad<n**4:
                    sp=None if cut else spectra(Q); sm=None if cut or n==10 else spectra(Q,True); say(lab=lab,kind=kind,k=k,bad=bad,exc=ex,cut=cut,spec=sp,specm=sm,nz=int((np.abs(Q)>1e-10).sum()))
                    if k in(2,4) and (good(sp,k) or good(sm,k)): done=True
                    if cut or (k==4 and not done and lab not in("spinorb","tuple")): break
                else: say(lab=lab,kind=kind,k=k,bad=bad,exc=ex); break
            if done or time.time()-T0>13: break
        if done or time.time()-T0>13: break
say(end=round(time.time()-T0,2))
os._exit(0)
