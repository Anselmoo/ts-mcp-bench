"""Takes a function of the model and the top-level statements it rests on out of the syntax tree."""
import ast, builtins, hashlib, json, collections, re
from replay import states, inline_local, L
OKMOD={"numpy","scipy","sympy","math","itertools","functools","collections","fractions"}
BADNAME={"open","os","sys","subprocess","socket","shutil","eval","exec","__import__","pickle","input","compile","globals","getattr","setattr","delattr","vars","breakpoint","importlib","ctypes","builtins","signal"}
BADATTR={"load","save","savez","savez_compressed","loadtxt","savetxt","genfromtxt","fromfile","tofile","memmap","DataSource","ctypeslib","open_memmap","f2py","io","show_config","test","system","popen","read_text","write_text","preview","parse_expr","sympify"}
def binds(st):
    """names that a top-level statement binds or changes"""
    out=set()
    if isinstance(st,(ast.FunctionDef,ast.ClassDef,ast.AsyncFunctionDef)): return {st.name}
    if isinstance(st,(ast.Import,ast.ImportFrom)):
        return {(a.asname or a.name.split(".")[0]) for a in st.names}
    def go(x):
        if isinstance(x,(ast.FunctionDef,ast.ClassDef)): out.add(x.name); return
        if isinstance(x,ast.Lambda): return
        if isinstance(x,(ast.ListComp,ast.SetComp,ast.DictComp,ast.GeneratorExp)): return
        if isinstance(x,ast.Name) and isinstance(x.ctx,(ast.Store,ast.Del)): out.add(x.id)
        if isinstance(x,(ast.Subscript,ast.Attribute)) and isinstance(x.ctx,ast.Store):
            b=x
            while isinstance(b,(ast.Subscript,ast.Attribute)): b=b.value
            if isinstance(b,ast.Name): out.add(b.id)
        if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr in{"append","extend","add","update","setdefault","insert","sort","pop","remove","fill","itemset"}:
            b=x.func.value
            while isinstance(b,(ast.Subscript,ast.Attribute,ast.Call)): b=b.value if not isinstance(b,ast.Call) else b.func
            if isinstance(b,ast.Name): out.add(b.id)
        for c in ast.iter_child_nodes(x): go(c)
    go(st); return out
def loads(st): return {n.id for n in ast.walk(st) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)}|({n.id for n in ast.walk(st) if isinstance(n,ast.Name)} if isinstance(st,ast.AugAssign) else set())
def is_main(st): return isinstance(st,ast.If) and "__name__" in ast.unparse(st.test)
def flat(tree):
    """top level statements; the body of `if __name__...` left out; functions inside try/if lifted as they stand"""
    return [s for s in tree.body if not is_main(s)]
def noprint(st):
    class P(ast.NodeTransformer):
        def visit_Expr(self,n):
            if isinstance(n.value,ast.Call) and getattr(n.value.func,"id","")=="print": return ast.Pass()
            if isinstance(n.value,ast.Constant): return ast.Pass()
            return n
    return ast.fix_missing_locations(P().visit(st))
def defs(tree):
    out=[]
    for i,s in enumerate(flat(tree)):
        if isinstance(s,ast.FunctionDef): out.append((s.name,i,s))
        elif isinstance(s,ast.Assign) and len(s.targets)==1 and isinstance(s.targets[0],ast.Name) and isinstance(s.value,ast.Lambda): out.append((s.targets[0].id,i,s.value))
    return out
def slice_(tree,name,pos):
    body=flat(tree); B=[binds(s) for s in body]
    keep={pos}; todo=set(loads(body[pos])); done={name}
    miss=set()
    while todo:
        n=todo.pop()
        if n in done: continue
        done.add(n)
        idx=[i for i,b in enumerate(B) if n in b]
        if not idx:
            if not hasattr(builtins,n): miss.add(n)
            continue
        fs=[i for i in idx if isinstance(body[i],(ast.FunctionDef,ast.ClassDef,ast.Import,ast.ImportFrom))]
        if fs:
            early=[i for i in fs if i<=pos] or fs; use=[early[-1]]
            use+=[i for i in idx if i not in fs and isinstance(body[i],ast.Assign) and use[0]<i<pos]
        else:
            early=[i for i in idx if i<pos]
            use=early or idx[:1]
        for i in use:
            if i not in keep: keep.add(i); todo|=loads(body[i])
    # names that are only local to the function or comprehension are no gaps
    loc={a.arg for a in ast.walk(ast.Module([body[i] for i in keep],[])) if isinstance(a,ast.arg)}|{x.id for i in keep for x in ast.walk(body[i]) if isinstance(x,ast.Name) and isinstance(x.ctx,ast.Store)}|{x.name for i in keep for x in ast.walk(body[i]) if isinstance(x,(ast.FunctionDef,ast.ExceptHandler)) and x.name}|{(a.asname or a.name.split(".")[0]) for i in keep for x in ast.walk(body[i]) if isinstance(x,(ast.Import,ast.ImportFrom)) for a in x.names}
    star=[s for s in body if isinstance(s,ast.ImportFrom) and any(a.name=="*" for a in s.names)]
    st=[s for s in star if (s.module or "").split(".")[0] in OKMOD]+[body[i] for i in sorted(keep)]
    want=set().union(*[loads(body[i]) for i in keep])|{name}; new=[]
    for s in st:
        if isinstance(s,(ast.Import,ast.ImportFrom)) and not any(a.name=="*" for a in s.names):
            al=[a for a in s.names if (a.asname or a.name.split(".")[0]) in want]
            if not al: continue
            s=ast.Import(al) if isinstance(s,ast.Import) else ast.ImportFrom(s.module,al,s.level)
        new.append(s)
    for nm,line in (("np","import numpy as np"),("itertools","import itertools"),("math","import math")):
        if nm in miss: new.insert(0,ast.parse(line).body[0]); miss.discard(nm)
    st=new
    mod=ast.Module([noprint(ast.parse(ast.unparse(s)).body[0]) for s in st],[])
    if star: miss=set() if all((s.module or "").split(".")[0] in OKMOD for s in star) else miss-loc
    return ast.unparse(mod),miss-loc
def refuse(src):
    t=ast.parse(src); why=set(); own={a.arg for a in ast.walk(t) if isinstance(a,ast.arg)}|{x.id for x in ast.walk(t) if isinstance(x,ast.Name) and isinstance(x.ctx,ast.Store)}
    for x in ast.walk(t):
        if isinstance(x,ast.Import): why|={"import "+a.name.split(".")[0] for a in x.names if a.name.split(".")[0] not in OKMOD}
        elif isinstance(x,ast.ImportFrom):
            if x.level or (x.module or "").split(".")[0] not in OKMOD: why.add("import "+str(x.module))
            why|={a.name for a in x.names if a.name in BADNAME|BADATTR}
        elif isinstance(x,ast.Name) and x.id in BADNAME and not(x.id in own and x.id in{'vars','input','test'}): why.add(x.id)
        elif isinstance(x,ast.Attribute) and (x.attr in BADATTR|BADNAME or x.attr.startswith("__")): why.add("."+x.attr)
    return sorted(why)
def versions(run):
    """every distinct (name, slice) of a run, with first and last place"""
    seen=collections.OrderedDict()
    for order,(k,lab,src,files) in enumerate(states(run)):
        try: t=ast.parse(inline_local(src,files)); own=ast.parse(src)
        except Exception: continue
        ownnames={n for n,_,_ in defs(own)}
        for n,i,node in defs(t):
            if n not in ownnames: continue
            try: s,miss=slice_(t,n,i)
            except RecursionError: continue
            h=hashlib.sha1((n+s).encode()).hexdigest()[:12]
            if h not in seen: seen[h]=dict(run=run["run"],model=run["model"],task=run["task"],name=n,src=s,miss=sorted(miss),first=order,edited=lab.endswith("*"),node=ast.unparse(node),args=[a.arg for a in node.args.args],vararg=bool(node.args.vararg),ndef=len(node.args.defaults))
            seen[h]["last"]=order; seen[h]["n"]=seen[h].get("n",0)+1
    return [dict(v,id=h) for h,v in seen.items()]
if __name__=="__main__":
    R=[r for r in json.load(open(L/"runs.json")) if any(r["ok"])]; V=[]
    for r in R: V+=versions(r)
    for v in V: v["refuse"]=refuse(v["src"])
    json.dump(V,open(L/"versions.json","w"))
    print(len(V),"versions",len({v["src"]+v["name"] for v in V}),"distinct sources")
    c=collections.defaultdict(collections.Counter)
    for v in V: c[v["model"]]["all"]+=1; c[v["model"]]["miss"]+=bool(v["miss"]); c[v["model"]]["refused"]+=bool(v["refuse"])
    for m in c: print(m,dict(c[m]))
    print(collections.Counter(w for v in V for w in v["refuse"]).most_common(20)); print(collections.Counter(w for v in V for w in v["miss"]).most_common(20))
    print(collections.Counter(a for v in V for a in [",".join(v["args"])]).most_common(130))
