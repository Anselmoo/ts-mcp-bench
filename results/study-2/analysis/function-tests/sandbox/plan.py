"""Which test fits a function: from its argument names. Writes jobs.json"""
import json, re, ast, collections, itertools, sys
from common import WORK as L
import slicer
P=[(1137.,823.,3391.),(2274.,1646.,6782.),(1684.,697.,3015.),(731.,942.,4127.),(2600.,640.,2900.)]   # second = 2 x first
T=json.load(open(L/"tasks.json"))
def role(a):
    s=a.lower().strip("_"); s=re.sub(r"(_val|_value|val|_cm|_cm1|_racah|_param|_try|_fit|_guess)$","",s)
    if s in("dq","dqq","dqv","tdq","dqo"): return "DQ"
    if a in("D","Delta","delta","Dlt","Do","DO","dlt","d_o","Delta_o","delta_o","Δ","Dt","d","tenDq","Dq10","DQ","ten_dq","TenDq"): return "D" if a not in("tenDq","Dq10","ten_dq","TenDq") else "D10"
    if s in("b","bb","br","racahb","rb","b_r","b1"): return "B"
    if s in("c","cc","cr","cp","cpar","crac","racahc","rc","c_r","c1","ccc","cval","c0"): return "C"
    if s in("f0","f2","f4","a"): return s.upper()
    if a in("F","Fk","Fs","FF","Fd","Fdict","slater"): return "F"
    if s in("n","nel","ne","nelec","n_el","n_elec","nd","d_n","nelectrons","n_electrons","num_electrons","dn"): return "N"
    if s in("p","params","par","x","vars","v","theta","q","pars","xx","prm","z","t","x0","args","pp","par_","param","variables","vals"): return "VEC"
    if s in("cb","r","ratio","g","gamma","c_b","c_over_b","cob"): return "RATIO"
    if re.fullmatch(r"(nu|v|e|n|obs|o|w|y)_?\d(_?(obs|exp|target|val))?|(obs|target|nu)\w?",a.lower()): return "OBS"
    if a.lower() in("bands","obs_bands","target_bands","observed","targets","data","nus","exp_bands","observed_bands","bands_obs","peaks"): return "OBSV"
    return None
ORB="a b c d e f g h i j k l m n o p q r s t u v w aa bb cc dd d_ c_ a_ b_ l_ m1 m2 m3 m4 ma mb mc md mi mj mk ml i1 i2 i3 i4 p1 p2 p3 p4 a1 a2 a3 a4 o1 o2 o3 o4 m1p m2p mp1 mp2 mm nn pp ii jj kk ll s1 s2 mu nu lam sig".split()
def orbish(a): return a in ORB or re.fullmatch(r"m\w{0,2}",a) is not None
def vecorder(v):
    node=v["node"]; src=v["src"]; a=v["args"][0]
    m=re.search(r"([\w]+(?:\s*,\s*[\w]+)+)\s*\)?\s*=\s*"+re.escape(a)+r"\b(?!\[)",node)
    if m: return [x.strip() for x in m[1].split(",")]
    m=re.search(r"([\w]+(?:\s*,\s*[\w]+)+)\s*\)?\s*=\s*\(?"+re.escape(a)+r"\[0\]",node)
    if m: return [x.strip() for x in m[1].split(",")]
    m=re.search(r"(\w+)\(\*"+re.escape(a)+r"\s*(?:\[[^\]]*\])?[,)]",node)
    if m:
        for n,i,nd in slicer.defs(ast.parse(src)):
            if n==m[1]: return [x.arg for x in nd.args.args]
    # B=p[0] ; Dq=p[1]
    d={int(i):n for n,i in re.findall(r"(\w+)\s*=\s*"+re.escape(a)+r"\[(\d)\]",node)}
    if d: return [d.get(i,"?") for i in range(max(d)+1)]
    m=re.search(r"(\w+)\(([^()]*"+re.escape(a)+r"\[0\][^()]*)\)",node)
    if m:
        for n,i,nd in slicer.defs(ast.parse(src)):
            if n==m[1]:
                al=[x.arg for x in nd.args.args]; vs=[x.strip() for x in m[2].split(",")]; o={}
                for x,y in zip(al,vs):
                    q=re.fullmatch(re.escape(a)+r"\[(\d)\]",y)
                    if q: o[int(q[1])]=x
                if o: return [o.get(i,"?") for i in range(max(o)+1)]
    return None
F2=lambda B,C:49*B+7*C
F4=lambda B,C:12.6*C
def value(r,p,n,o):
    Dq,B,C=p
    if r=="DQ": return Dq
    if r=="D": return Dq*(10 if o.get("ten") else 1)
    if r=="D10": return 10*Dq
    if r=="B": return B
    if r=="C": return C
    if r=="RATIO": return C/B
    if r=="A": return 0.
    if r in("F0","F2","F4"): return {"F0":1.4*C,"F2":F2(B,C)/(49 if o.get("low") else 1),"F4":F4(B,C)/(441 if o.get("low") else 1)}[r]
    if r=="N": return n
    if r=="OBS": return 0.
    if r=="OBSV": return {"__zeros":o.get("nb",3)}
    if r=="F": return {"__F":[1.4*C,F2(B,C)/(49 if o.get("low") else 1),F4(B,C)/(441 if o.get("low") else 1)],"kind":o.get("F","dict")}
def plan(v):
    a=v["args"]; nreq=len(a)-v["ndef"]; n=T[v["task"]]["d_count"]; name=v["name"]; low=[x.lower() for x in a]
    if len(a)==6 and low[0]=="l" and all(re.match(r"m",x) for x in low[1:5]) and role(a[5]) in("F",) or len(a)==6 and low[0]=="l" and low[1:5]==["m1","m2","m3","m4"] and low[5]=="k": return dict(fam="coulomb",order="lorb",tail=["K" if low[5]=="k" else "F"])
    # coupling coefficients of six numbers
    if len(a)==6 and (all(re.fullmatch(r"[jlm]\w{0,2}|[abc]\w?|al|be|ga|[a-z]",x.lower()) for x in a)) and (sum(x.lower()[0] in"jlm" for x in a)>=5 or re.search(r"wig|3j|w3|tj|cg|cleb|gaunt|three|coup",name,re.I)):
        return dict(fam="coupling6",calls=[])
    if len(a)==4 and re.search(r"cg|cleb",name,re.I) and [x[0] for x in low] in(["m","m","l","m"],["m","m","k","q"],["l","m","m","m"]): return dict(fam="coupling4",shape=low[0][0])
    orb=[x for x in a if orbish(x) and x not in("F",)]
    rest=[x for x in a[4:]]
    if len(a)>=4:
        # k first or last with four orbital labels
        if len(a)==5 and a[0].lower() in("k","kk","kval") and all(orbish(x) for x in a[1:]): return dict(fam="coulomb",order="k0",tail=["K"])
        if all(orbish(x) for x in a[:4]) and not {"k","q"}<=set(low[:4]) and not(low[0] in("k","l") ) and "det" not in name:
            rr=[role(x) if x.lower()!="k" else "K" for x in rest]
            if len(a)==4 and "q" in low: pass
            elif all(r in("F","F0","F2","F4","K","B","C","A") or i>=nreq-4 for i,r in enumerate(rr)):
                rr=[r for i,r in enumerate(rr) if r]
                if re.search(r"dist|dot|cross|bohr",name)is None: return dict(fam="coulomb",order="orb",tail=rr)
        if len(a)in(5,6,7) and all(role(x) in("F","F0","F2","F4","B","C","A") for x in a[:-4]) and all(orbish(x) for x in a[-4:]): return dict(fam="coulomb",order="tail",tail=[role(x) for x in a[:-4]])
    # c^k(m, m') and one-electron harmonics integrals
    if 3<=len(a)<=6 and ("k" in low) and all(re.fullmatch(r"k|q|l\w?|m\w{0,2}|[abcdijpr]|lp",x) for x in low):
        ms=[x for x in low if x not in("k","q") and not re.fullmatch(r"l\w?|lp",x)]
        if len(ms)==2: return dict(fam="ck",roles=["k" if x=="k" else "q" if x=="q" else "l" if re.fullmatch(r"l\w?|lp",x) else "m" for x in low])
    R=[role(x) for x in a[:max(nreq,0)]] ; Rall=[role(x) for x in a]
    calls=[]
    def add(rs,opts,wrap=None):
        for o in opts:
            c=[]
            o=dict(o,nb=min(5,len(T[v["task"]].get("bands_cm1") or [1,2,3])))
            for p in P: c.append([value(r,p,n,o) for r in rs]) if not wrap else c.append([[value(r,p,n,o) for r in rs]]+[value(t,p,n,o) for t in tail])
            calls.append(dict(roles=rs,opt=o,args=c,vec=bool(wrap)))
    use=Rall if all(Rall) and "VEC" not in Rall else R
    if a and "VEC" not in use and all(use) and set(use)-{"N","OBS","OBSV"}:
        o=[{}]
        if "D" in use: o=[{},{"ten":1}] if a[use.index("D")] in("D","d","Dt","Do") else [{"ten":1},{}]
        if {"F2","F4"}&set(use): o=o+[dict(x,low=1) for x in o]
        if "F" in use: o=[dict(x,F=k) for x in o for k in("dict","list")]
        add(use,o); return dict(fam="energy",calls=calls)
    tail=R[1:] if nreq>=1 else []
    if len(a)>=1 and Rall[0]=="VEC" and nreq>=1 and all(t in("OBS","OBSV","N") for t in tail):
        vo=vecorder(v); 
        orders=[vo] if vo and all(role(x) for x in vo) and "VEC" not in [role(x) for x in vo] else [["Dq","B","C"],["Dq","B"]] if vo is None else []
        for x in orders:
            rs=[role(y) for y in x]; o=[{}]
            if "D" in rs: o=[{},{"ten":1}]
            add(rs,o,wrap=True)
        if calls: return dict(fam="energy",calls=calls,guess=vo is None)
    if len(a) in(2,3) and all(orbish(x) for x in a[:2]) and all(role(x) in("DQ","D") for x in a[2:]) and (re.search(r"cf|cub|oct|h1|one|vc|hop|lf|field|h_?m|^h$|^v$",name,re.I) or len(a)==3): return dict(fam="cubic2",tail=a[2:])
    if not a and re.search(r"cf|cub|oct|h1|coul|eri|tens|^v|^h|^g",name,re.I): return dict(fam="energy",calls=[dict(roles=[],opt={},args=[[]],vec=False)])
    return None
if __name__=="__main__":
    V=json.load(open(L/"versions.json")); by=collections.OrderedDict()
    for v in V: by.setdefault((v["run"],v["name"]),[]).append(v)
    J=[]; c=collections.Counter(); un=collections.Counter()
    for (r,n),vs in by.items():
        vs.sort(key=lambda v:v["first"]); pick=[vs[0]] if len(vs)==1 else [vs[0],max(vs,key=lambda v:v["last"])]
        if len(pick)==2 and pick[0]["id"]==pick[1]["id"]: pick=pick[:1]
        for w,v in enumerate(pick):
            pl=plan(v)
            if not pl: 
                if w==0: un[v["name"]+"("+",".join(v["args"])+")"]+=1
                continue
            which="only" if len(pick)==1 else ("first" if w==0 else "last")
            J.append(dict({k:v[k] for k in("run","model","task","name","src","args","refuse","miss","id","edited")},which=which,nver=len(vs),**pl)); c[pl["fam"],v["model"]]+=1
    json.dump(J,open(L/"jobs.json","w")); print(len(by),"names",len(J),"jobs"); 
    for k in sorted(c): print(k,c[k])
    print(un.most_common(150))
