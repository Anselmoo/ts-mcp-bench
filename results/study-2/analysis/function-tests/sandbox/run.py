"""Two sandboxed processes at a time; 20 s and 1.5 GB each. usage: run.py out.jsonl [family,...]"""
import subprocess, json, sys, os, time, threading, queue, pathlib, signal, shutil
from common import WORK as L
from sandbox import SCRATCH, command
CMD=command("worker.py")
out=L/sys.argv[1]; fam=set(sys.argv[2].split(",")) if len(sys.argv)>2 else None; lim=int(sys.argv[3]) if len(sys.argv)>3 else 10**9
J=json.load(open(L/"jobs.json")); done=set()
if out.exists(): done={(d["run"],d["id"],d["which"]) for d in map(json.loads,open(out))}
Q=queue.Queue(); n=0
redo={tuple(x) for x in json.load(open(L/sys.argv[4]))} if len(sys.argv)>4 else None
for j in J:
    if (fam is None or j["fam"] in fam) and (j["run"],j["id"],j["which"]) not in done and n<lim and (redo is None or (j['run'],j['id'],j['which']) in redo): Q.put(j); n+=1
lock=threading.Lock(); fh=open(out,"a"); print(n,"jobs",flush=True)
def rss(pid):
    try: return int(subprocess.run(["ps","-o","rss=","-p",str(pid)],capture_output=True,text=True).stdout or 0)/1024
    except Exception: return 0
def one(j,w):
    base={k:j[k] for k in("run","model","task","name","id","which","nver","fam","args","edited")}
    if j["refuse"]: return dict(base,status="refused",why=j["refuse"])
    tmp=SCRATCH/f"w{w}"; shutil.rmtree(tmp,ignore_errors=True); tmp.mkdir(parents=True)
    env=dict(HOME=str(tmp),TMPDIR=str(tmp),OPENBLAS_NUM_THREADS="1",VECLIB_MAXIMUM_THREADS="1",PYTHONDONTWRITEBYTECODE="1",PATH="/usr/bin")
    p=subprocess.Popen(CMD,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,cwd=str(tmp),start_new_session=True)
    st={"why":None}; t0=time.time()
    def watch():
        while p.poll() is None:
            if time.time()-t0>20: st["why"]="time limit 20 s"
            elif rss(p.pid)>1500: st["why"]="memory limit 1.5 GB"
            if st["why"]:
                try: os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError: pass
                return
            time.sleep(.3)
    th=threading.Thread(target=watch); th.start()
    o,e=p.communicate(json.dumps({k:j.get(k) for k in("src","name","fam","calls","roles","shape","order","tail","args")}).encode()); th.join()
    rec=[]
    for l in o.decode(errors="replace").splitlines():
        try: rec.append(json.loads(l))
        except Exception: pass
    return dict(base,status=st["why"] or ("ok" if any("end" in r for r in rec) else "setup error" if any(r.get("err") for r in rec) else "crash"),rec=rec,missing=j["miss"],stderr=e.decode(errors="replace")[-200:] if not rec else "")
def loop(w):
    while True:
        try: j=Q.get_nowait()
        except queue.Empty: return
        try: r=one(j,w)
        except Exception as x: r=dict(run=j["run"],id=j["id"],which=j["which"],status="harness "+repr(x),fam=j["fam"],model=j["model"],name=j["name"],task=j["task"])
        with lock: fh.write(json.dumps(r)+"\n"); fh.flush()
ts=[threading.Thread(target=loop,args=(w,)) for w in(0,1)]
[t.start() for t in ts]; [t.join() for t in ts]; print("done")
