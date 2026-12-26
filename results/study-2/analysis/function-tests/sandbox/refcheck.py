import ref, numpy as np, tanabesugano, inspect
from tanabesugano import matrices as M
for n in range(2,9):
    worst=0;cnt=None
    for Dq,B,C in((1137,823,3391),(1684,697,3015),(731,942,4127),(2600,640,2900)):
        s=getattr(M,f"d{n}")(Dq=Dq,B=B,C=C).solver(); a=[(float(l.energy_cm1),int(str(l.term.value if hasattr(l.term,'value') else l.term).split('_')[0])) for l in s.levels]
        a=np.array(sorted(a)); a[:,0]-=a[0,0]; t=np.array(ref.terms(n,Dq,B,C)); t[:,0]-=t[0,0]
        cnt=(len(a),len(t)); worst=max(worst,np.abs(a[:,0]-t[:,0]).max() if len(a)==len(t) else 9e9)
    print("d",n,"levels package/own",cnt,"largest difference cm-1",worst)
