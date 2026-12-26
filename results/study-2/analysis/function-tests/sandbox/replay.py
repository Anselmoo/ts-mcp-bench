"""File states of a run: heredocs, `sed -i`, `cat >>`, cp/mv and the string edits of the Python pieces, replayed on text. Nothing is executed."""
import re, ast, shlex, json, collections, warnings, pathlib
warnings.simplefilter("ignore")
from common import WORK as L
HEREDOC=re.compile(r"^(?P<head>[^\n]*?)<<-?\s*(['\"]?)(?P<tag>\w+)\2(?P<rest>[^\n]*)\n(?P<body>.*?)^\s*(?P=tag)[ \t]*$",re.S|re.M)
STAT=collections.Counter()
def base(f): return f.strip("'\"").rsplit("/",1)[-1]
def bre(p,ere):
    out="";i=0
    while i<len(p):
        c=p[i]
        if c=="\\" and i+1<len(p):
            n=p[i+1]
            if not ere and n in "(){}|+?": out+=n
            elif n=="n": out+="\n"
            else: out+="\\"+n
            i+=2; continue
        if c=="[":
            j=i+1
            if j<len(p) and p[j]=="^": j+=1
            if j<len(p) and p[j]=="]": j+=1
            while j<len(p) and p[j]!="]": j+=1
            out+=p[i:j+1].replace("\\","\\\\"); i=j+1; continue
        if not ere and c in "(){}|+?": out+="\\"+c
        elif not ere and c=="*" and out in("","^"): out+="\\*"
        elif c=="^" and i>0 and not ere and p[i-2:i]!="\\(": out+="\\^"
        elif c=="$" and i<len(p)-1 and not ere: out+="\\$"
        else: out+=c
        i+=1
    return out
def repl(r,m):
    out="";i=0
    while i<len(r):
        c=r[i]
        if c=="\\" and i+1<len(r):
            n=r[i+1]; out+= "\n" if n=="n" else (m.group(int(n)) or "") if n.isdigit() else n; i+=2; continue
        out+=m.group(0) if c=="&" else c; i+=1
    return out
def field(s,i,d):
    out=""
    while i<len(s) and s[i]!=d:
        if s[i]=="\\" and i+1<len(s):
            out+=(s[i+1] if s[i+1]==d and d not in "|" else s[i:i+2]); i+=2
        else: out+=s[i]; i+=1
    return out,i+1
def sed(script,text,ere=False):
    lines=text.split("\n"); tail=lines and lines[-1]==""
    if tail: lines=lines[:-1]
    i=0; cmds=[]
    while i<len(script):
        while i<len(script) and script[i] in " ;\n\t}": i+=1
        if i>=len(script): break
        ad=[]
        while True:
            if script[i]=="/": p,i=field(script,i+1,"/"); ad.append(("re",p))
            elif script[i].isdigit():
                m=re.match(r"\d+",script[i:]); ad.append(("n",int(m.group()))); i+=m.end()
            elif script[i]=="$": ad.append(("$",0)); i+=1
            if i<len(script) and script[i]==",": i+=1; continue
            break
        while script[i]==" ": i+=1
        c=script[i]; i+=1
        if c=="s":
            d=script[i]; a,i=field(script,i+1,d); b,i=field(script,i,d); m=re.match(r"[gI0-9p]*",script[i:]); i+=m.end(); cmds.append((ad,"s",a,b,m.group()))
        elif c=="d": cmds.append((ad,"d"))
        elif c in "iac":
            j=script.find("\n",i); t=script[i:] ; i=len(script); cmds.append((ad,c,re.sub(r"^\\?\s*\n?","",t).replace("\\n","\n")))
        else: raise ValueError("sed "+c)
    out=[]; state={}
    for n,l in enumerate(lines,1):
        dead=False; pre=[];post=[]
        for k,cm in enumerate(cmds):
            ad=cm[0]
            def hit(a): return a[0]=="n" and a[1]==n or a[0]=="$" and n==len(lines) or a[0]=="re" and re.search(bre(a[1],ere),l) is not None
            if not ad: on=True
            elif len(ad)==1: on=hit(ad[0])
            else:
                if state.get(k): on=True; state[k]=not(hit(ad[1]) or ad[1][0]=="n" and n>=ad[1][1])
                else: on=hit(ad[0]); state[k]=on and not(ad[1][0]=="n" and n>=ad[1][1])
            if not on: continue
            if cm[1]=="s":
                fl=cm[4]; rx=re.compile(bre(cm[2],ere),re.I if "I" in fl else 0)
                l=rx.sub(lambda m:repl(cm[3],m),l,count=0 if "g" in fl else 1)
            elif cm[1]=="d": dead=True; break
            elif cm[1]=="i": pre.append(cm[2])
            elif cm[1]=="a": post.append(cm[2])
            elif cm[1]=="c": l=cm[2]
        out+=pre+([] if dead else [l])+post
    return "\n".join(out)+("\n" if tail else "")
class Skip(Exception): pass
def sval(n,env,files):
    """value of a string expression built from constants and file contents"""
    if isinstance(n,ast.Constant) and isinstance(n.value,str): return n.value
    if isinstance(n,ast.Name) and n.id in env: return env[n.id]
    if isinstance(n,ast.BinOp) and isinstance(n.op,ast.Add): return sval(n.left,env,files)+sval(n.right,env,files)
    if isinstance(n,ast.Subscript) and isinstance(n.value,ast.Call) and getattr(n.value.func,"attr","")=="split" and isinstance(n.slice,ast.Constant) and isinstance(n.slice.value,int):
        c=n.value; return sval(c.func.value,env,files).split(*[sval(a,env,files) for a in c.args[:1]])[n.slice.value]
    if isinstance(n,ast.Subscript) and isinstance(n.slice,ast.Slice):
        s=sval(n.value,env,files); b=[]
        for q in(n.slice.lower,n.slice.upper):
            if q is None: b.append(None)
            elif isinstance(q,ast.Call) and getattr(q.func,"attr","") in("index","find"): b.append(getattr(sval(q.func.value,env,files),q.func.attr)(sval(q.args[0],env,files)))
            else: raise Skip
        return s[b[0]:b[1]]
    if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute):
        f=n.func
        if f.attr=="read" and isinstance(f.value,ast.Call) and getattr(f.value.func,"id","")=="open": return files[base(sval(f.value.args[0],env,files))]
        if f.attr=="read_text" and isinstance(f.value,ast.Call): return files[base(sval(f.value.args[0],env,files))]
        if f.attr=="replace":
            a=[sval(x,env,files) for x in n.args[:2]]; s=sval(f.value,env,files)
            return s.replace(*a) if len(n.args)==2 else s.replace(*a,n.args[2].value)
    raise Skip
def pyedit(src,files):
    """returns the source with exec(open(..).read()...) replaced by the text, and applies open(f,'w').write(s) to files"""
    try: tree=ast.parse(src)
    except Exception: return src,[]
    env={}; new=[]; changed=[]
    for st in tree.body:
        try:
            if isinstance(st,ast.Assign) and len(st.targets)==1 and isinstance(st.targets[0],ast.Name): env[st.targets[0].id]=sval(st.value,env,files)
        except Exception: env.pop(getattr(st.targets[0],"id",""),None)
        call=st.value if isinstance(st,ast.Expr) and isinstance(st.value,ast.Call) else None
        if call is not None:
            f=call.func
            if getattr(f,"id","")=="exec" and call.args:
                try: new+=ast.parse(sval(call.args[0],env,files)).body; STAT["exec inlined"]+=1; continue
                except Exception: STAT["exec not resolved"]+=1
            if getattr(f,"attr","") in("write","write_text") and call.args and isinstance(f.value,ast.Call):
                try:
                    t=sval(call.args[0],env,files); g=base(sval(f.value.args[0],env,files))
                    mode=f.value.args[1].value if len(f.value.args)>1 else "w"
                    files[g]=files.get(g,"")+t if "a" in mode else t; changed.append(g); STAT["python edit replayed"]+=1
                except Exception: STAT["python edit not resolved"]+=1
        new.append(st)
    return ast.unparse(ast.Module(new,[])),changed
def inline_local(src,files,depth=0):
    """from d7 import * / names  ->  the text of d7.py at that time"""
    try: tree=ast.parse(src)
    except Exception: return src
    if depth>3: return src
    new=[]
    for st in tree.body:
        if isinstance(st,ast.ImportFrom) and st.module and st.module+".py" in files:
            try: sub=ast.parse(inline_local(files[st.module+".py"],files,depth+1)).body
            except Exception: new.append(st); continue
            new+=[x for x in sub if not(isinstance(x,ast.If) and "__name__" in ast.unparse(x.test))]
            new+=[ast.parse(f"{a.asname}={a.name}").body[0] for a in st.names if a.asname and a.asname!=a.name]
        else: new.append(st)
    return ast.unparse(ast.Module(new,[]))
INLINE=re.compile(r"python3?\b[^\n|;&]*?\s-c\s+(?=['\"])")
def states(run):
    """ordered list of (call index, label, source) : every program text as it stood when written, edited or run inline"""
    files={}; out=[]
    def emit(k,lab,src): 
        out.append((k,lab,src,dict(files)))
    for k,cmd in enumerate(run["bash"]):
        ev=[]; docs=list(HEREDOC.finditer(cmd)); mask=list(cmd)
        for d in docs:
            ev.append((d.start(),"doc",d))
            for q in range(d.start("body"),d.end()): 
                if mask[q]!="\n": mask[q]=" "
        flat="".join(mask)
        for m in INLINE.finditer(flat): ev.append((m.start(),"inl",m))
        for m in re.finditer(r"\bsed\s+(?=-i|-E -i|-r -i|'|\"|-e|s)",flat): ev.append((m.start(),"sed",m))
        for m in re.finditer(r"\b(cp|mv)\s+(\S+\.py)\s+(\S+\.py)",flat): ev.append((m.start(),"cp",m))
        for _,t,m in sorted(ev,key=lambda e:e[0]):
            if t=="doc":
                h=m["head"]+" "+m["rest"]; g=re.search(r"(>>?)\s*([\w./~$-]+\.py)\b",h) or re.search(r"(tee(?: -a)?)\s+([\w./-]+\.py)",h)
                if g:
                    f=base(g[2]); files[f]=files.get(f,"")+m["body"] if g[1] in(">>","tee -a") else m["body"]; emit(k,f,files[f])
                elif re.search(r"python",h):
                    s,ch=pyedit(m["body"],files); emit(k,"-",s)
                    for f in ch: emit(k,f+"*",files[f])
            elif t=="inl":
                lx=shlex.shlex(cmd[m.end():],posix=True,punctuation_chars=True); lx.whitespace_split,lx.commenters=True,""
                try: s=lx.get_token() or ""
                except ValueError: s=cmd[m.end():]
                s,ch=pyedit(s,files); emit(k,"-",s)
                for f in ch: emit(k,f+"*",files[f])
            elif t=="cp": 
                if base(m[2]) in files: files[base(m[3])]=files[base(m[2])]
            else:
                seg=cmd[m.end():]
                try:
                    lx=shlex.shlex(seg,posix=True,punctuation_chars=True); lx.whitespace_split,lx.commenters=True,""
                    tok=[]
                    while True:
                        x=lx.get_token()
                        if x is None or re.fullmatch(r"[;&|<>()]+",x): break
                        nl=False; tok.append(x)
                        if len(tok)>12: break
                    inplace=any(x.startswith("-i") for x in tok); ere=any(x in("-E","-r") for x in tok); redir=re.search(r"^[^\n]*?\.py'?\s*>\s*(\S+\.py)",seg)
                    a=[]; e=[]; it=iter(tok)
                    for x in it:
                        if x=="-e": e.append(next(it))
                        elif x.startswith("-"): 
                            if x=="-n": raise Skip
                        else: a.append(x)
                    if not e: e=[a.pop(0)]
                    fs=[]
                    for x in a:
                        if base(x) in files: fs.append(base(x))
                        else: break
                    if not fs or not(inplace or redir): continue
                    for f in fs:
                        t2=files[f]
                        for s in e: t2=sed(s,t2,ere)
                        g=f if inplace else base(redir[1])
                        STAT["sed replayed" if t2!=files[f] else "sed without effect"]+=1
                        files[g]=t2; emit(k,g+"*",t2)
                except Skip: pass
                except Exception as x: STAT["sed not replayed"]+=1; STAT[repr(x)[:60]]+=1
    return out
if __name__=="__main__":
    R=[r for r in json.load(open(L/"runs.json")) if any(r["ok"])]; n=bad=0; per=collections.Counter()
    for r in R:
        st=states(r); r2=len(st)
        for k,lab,s,f in st:
            n+=1
            try: ast.parse(s)
            except Exception: bad+=1; per[r["model"],lab.endswith("*")]+=1
    print(n,"states",bad,"do not parse",per); print(STAT)
