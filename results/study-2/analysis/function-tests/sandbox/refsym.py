import sys
from match_c import w3,cg,ga
from sympy.physics.wigner import wigner_3j,clebsch_gordan,gaunt
import itertools; n=0;w=[0,0,0]
for a,b,c in itertools.product(range(5),repeat=3):
    if not abs(a-b)<=c<=a+b: continue
    for x in range(-a,a+1):
        for y in range(-b,b+1):
            z=-x-y
            if abs(z)>c: continue
            n+=1; w[0]=max(w[0],abs(float(wigner_3j(a,b,c,x,y,z))-w3(a,b,c,x,y,z))); w[1]=max(w[1],abs(float(clebsch_gordan(a,b,c,x,y,-z))-cg(a,b,c,x,y,-z))); w[2]=max(w[2],abs(float(gaunt(a,b,c,x,y,z))-ga(a,b,c,x,y,z)))
print(n,w)
