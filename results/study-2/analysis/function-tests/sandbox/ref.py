"""Own configuration interaction of d^n in a cubic field: determinants over 10 complex spin orbitals."""
import numpy as np, itertools, math, functools, os
from math import factorial as f
def w3(a,b,c,x,y,z):
    if x+y+z or c<abs(a-b) or c>a+b or abs(x)>a or abs(y)>b or abs(z)>c: return 0.
    d=f(a+b-c)*f(a-b+c)*f(-a+b+c)/f(a+b+c+1); s=0
    for t in range(0,a+b+c+1):
        q=[t,c-b+t+x,c-a+t-y,a+b-c-t,a-t-x,b-t+y]
        if min(q)<0: continue
        s+=(-1)**t/math.prod(map(f,q))
    return (-1)**(a-b-z)*math.sqrt(d*math.prod(map(f,(a+x,a-x,b+y,b-y,c+z,c-z))))*s
def ck(k,m,mp): return (-1)**m*5*w3(2,k,2,0,0,0)*w3(2,k,2,-m,m-mp,mp)   # c^k(2m,2m')
MS=[-2,-1,0,1,2]
def tensor(F0,F2,F4):   # <ab|cd>, electron 1 in a and c
    V=np.zeros((5,)*4)
    for a,b,c,d in itertools.product(range(5),repeat=4):
        m=[MS[i] for i in(a,b,c,d)]
        if m[0]+m[1]==m[2]+m[3]: V[a,b,c,d]=sum(F*ck(k,m[0],m[2])*ck(k,m[3],m[1]) for k,F in((0,F0),(2,F2),(4,F4)))
    return V
CF=np.diag([1.,-4,6,-4,1]); CF[0,4]=CF[4,0]=5
@functools.lru_cache(None)
def mats(n):
    path=os.path.join(os.environ["FUNCTION_TESTS_WORK"],f"ref_d{n}.npz")
    if os.path.exists(path): z=np.load(path); return z["D"],z["B"],z["C"],z["S2"],z["ms"]
    dets=list(itertools.combinations(range(10),n)); ix={d:i for i,d in enumerate(dets)}; N=len(dets)
    def solve(h,V):
        H=np.zeros((N,N))
        for j,d in enumerate(dets):
            for p,a in enumerate(d):
                r1=d[:p]+d[p+1:]
                for b in range(10):
                    if h is not None and a//5==b//5 and h[b%5,a%5] and b not in r1:
                        q=sum(x<b for x in r1); H[ix[tuple(sorted(r1+(b,)))],j]+=(-1)**(p+q)*h[b%5,a%5]
            if V is None: continue
            for p,q in itertools.combinations(range(n),2):
                a,b=d[p],d[q]; r=[x for x in d if x not in(a,b)]; s0=(-1)**(p+q-1)
                for c,e in itertools.combinations([x for x in range(10) if x not in r],2):
                    v=0
                    if c//5==a//5 and e//5==b//5: v+=V[c%5,e%5,a%5,b%5]
                    if c//5==b//5 and e//5==a//5: v-=V[c%5,e%5,b%5,a%5]
                    if v:
                        nd=tuple(sorted(r+[c,e])); s1=(-1)**(nd.index(c)+nd.index(e)-1); H[ix[nd],j]+=s0*s1*v
        return H
    D=solve(CF,None); B=solve(None,tensor(0,49,0)); C=solve(None,tensor(1.4,7,12.6))
    Sp=np.zeros((N,N)); sz=np.array([sum(.5 if x<5 else -.5 for x in d) for d in dets])
    for j,d in enumerate(dets):
        for x in d:
            if x>=5 and x-5 not in d:
                p=d.index(x); r=tuple(y for y in d if y!=x); q=sum(y<x-5 for y in r); Sp[ix[tuple(sorted(r+(x-5,)))],j]+=(-1)**(p+q)
    S2=Sp.T@Sp+np.diag(sz*(sz+1)); np.savez(path,D=D,B=B,C=C,S2=S2,ms=sz); return D,B,C,S2,sz
@functools.lru_cache(5000)
def states(n,Dq,B,C):
    """(energies, 2S+1, ms block energies) of all determinants"""
    D,Bm,Cm,S2,sz=mats(n); lo=min(abs(sz)); i=np.where(sz==lo)[0]; g=np.ix_(i,i)
    w,v=np.linalg.eigh(Dq*D[g]+B*Bm[g]+C*Cm[g]+1e-7*S2[g]); s2=np.einsum("ij,ik,kj->j",v,S2[g],v); w=w-1e-7*s2
    return w,np.rint(np.sqrt(1+4*s2)).astype(int)
def terms(n,Dq,B,C,tol=1e-3):
    """distinct levels: energy, multiplicity, orbital degeneracy"""
    w,m=states(n,Dq,B,C); out=[]
    for e,k in sorted(zip(w,m)):
        for o in reversed(out[-6:]):
            if abs(o[0]-e)<tol and o[1]==k: o[2]+=1; break
        else: out.append([e,int(k),1])
    return out
if __name__=="__main__":
    import sys
    for n in range(1,10): 
        if 2<=n<=8: mats(n)
    print([terms(2,1000,800,3200)[:4]])
