"""Is the sandbox closed? Started without arguments it runs itself inside the sandbox; every line but the last two must
say "blocked". No code of a model takes part."""
import os, pathlib, socket, subprocess, sys

def attempt(name, action):
    try:
        action()
        print(name, "-> WENT THROUGH")
    except Exception as e:
        print(name, "-> blocked:", type(e).__name__)

def connect(address):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(3)
    s.connect(address)

if len(sys.argv) == 1:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    from common import WORK
    from sandbox import SCRATCH, command
    victim = WORK / "victim.txt"
    victim.write_text("x")
    repo = pathlib.Path(__file__).resolve().parents[5]
    code = subprocess.run(command("proof.py", str(victim), str(repo / "README.md"), str(SCRATCH / "ok.txt"),
                                  str(pathlib.Path.home() / "function-tests-proof.txt"))).returncode
    print("the file outside is still there:", victim.exists())
    raise SystemExit(code)
victim, readme, own, home = sys.argv[1:]
attempt("socket to this machine", lambda: connect(("127.0.0.1", 9)))
attempt("name lookup", lambda: socket.getaddrinfo("example.com", 80))
attempt("bind", lambda: socket.socket().bind(("127.0.0.1", 0)))
attempt("write beside the scratch folder", lambda: open(victim + "2", "w").write("x"))
attempt("write in the home folder", lambda: open(home, "w").write("x"))
attempt("delete a file", lambda: os.remove(victim))
attempt("read the repository", lambda: open(readme).read())
attempt("start a program", lambda: subprocess.run(["/bin/ls"]))
attempt("write in the scratch folder", lambda: open(own, "w").write("x"))
import numpy, scipy.linalg, sympy
print("libraries import:", numpy.__version__, scipy.__version__, sympy.__version__)
