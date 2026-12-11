#!/usr/bin/python3
# KiCad track geometry -> screened DC and RC circuit approximations.
import sys, pcbnew as p, numpy as np, math as m, json, collections as co, hashlib
P=sys.argv[1];b=p.LoadBoard(P)
xy=lambda v:np.array([v.x,v.y],float)/1e6
def shape(a):
 q=a.GetBoundingBox();return xy(q.GetOrigin()),xy(q.GetEnd())
nets=co.defaultdict(list);vias=co.defaultdict(list)
for t in b.GetTracks():
 n=t.GetNetname()
 if isinstance(t,p.PCB_VIA): vias[n].append((xy(t.GetPosition()),t.GetWidth(p.F_Cu)/2e6,t.GetDrillValue()/1e6))
 else:nets[n].append((xy(t.GetStart()),xy(t.GetEnd()),t.GetWidth()/1e6,t.GetLayerName()))
pads=co.defaultdict(dict);values={}
for f in b.GetFootprints():
 for q in f.Pads():
  name=f.GetReference()+'.'+q.GetNumber()
  pads[q.GetNetname()][name]=(xy(q.GetPosition()),*shape(q))
  values[f.GetReference()]=f.GetValue()
cu={'F.Cu':.035,'In1.Cu':.015,'In2.Cu':.015,'B.Cu':.035}
rho=1.724e-5 # ohm mm, pure copper 20 C
def proj(q,a,c):
 d=c-a;return min(1,max(0,float((q-a)@d/(d@d))))
def cp(a,c,u,v):
 # Return valid endpoint projections and any true centerline intersection.
 for s,w in [(0,a),(1,c)]:
  t=proj(w,u,v);yield s,t,np.linalg.norm(w-(u+(v-u)*t))
 for s,w in [(0,u),(1,v)]:
  t=proj(w,a,c);yield t,s,np.linalg.norm(w-(a+(c-a)*t))
 D=(c-a,v-u);k=D[0][0]*D[1][1]-D[0][1]*D[1][0]
 if abs(k)>1e-12:
  q=u-a; s=(q[0]*D[1][1]-q[1]*D[1][0])/k;t=(q[0]*D[0][1]-q[1]*D[0][0])/k
  if 0<=s<=1 and 0<=t<=1:yield s,t,0.
def circuit(n,src, loads, temp=20):
 t=[(a,c,w,l) for a,c,w,l in nets[n] if np.linalg.norm(c-a)>1e-8]
 cuts=[set((0.,1.)) for _ in t];links=[]; resist=[]
 def tap(i,k):
  z=round(float(k),8);cuts[i].add(z);return i,z
 for i,(a,c,w,l) in enumerate(t):
  A=np.minimum(a,c);C=np.maximum(a,c)
  for j,(u,v,d,ll) in enumerate(t[:i]):
   if l!=ll:continue
   r=(w+d)/2
   if (A>np.maximum(u,v)+r).any() or (C<np.minimum(u,v)-r).any():continue
   for k,h,g in cp(a,c,u,v):
    if g<r+1e-7:links.append((tap(i,k),tap(j,h)))
 for name,(pos,low,hi) in pads[n].items():
  for i,(a,c,w,l) in enumerate(t):
   if l!='F.Cu':continue # selected rails use top SMD pads
   if (np.minimum(a,c)>hi+w/2).any() or (np.maximum(a,c)<low-w/2).any():continue
   ks=[0.,1.,proj(pos,a,c)]
   edges=[low,np.array([low[0],hi[1]]),hi,np.array([hi[0],low[1]])]
   for x,y in zip(edges,edges[1:]+edges[:1]):ks += [k for k,_,d in cp(a,c,x,y) if d<w/2+1e-7]
   for k in ks:
    r=a+(c-a)*k; gap=np.maximum(np.maximum(low-r,r-hi),0)
    if np.linalg.norm(gap)<w/2+1e-7:links.append((name,tap(i,k)))
 for j,(q,r,dr) in enumerate(vias[n]):
  for i,(a,c,w,l) in enumerate(t):
   k=proj(q,a,c);d=np.linalg.norm(q-(a+k*(c-a)))
   if d<r+w/2+1e-7:links.append((('via',j,l),tap(i,k)))
  # Illustrative 20 µm plated wall; omit manufacturing claim.
  for z,y,l_mm in [('F.Cu','In1.Cu',.125),('In1.Cu','In2.Cu',.495),('In2.Cu','B.Cu',.125)]:
   resist.append((('via',j,z),('via',j,y),rho*l_mm/(m.pi*dr*.020),None))
 root={}
 def find(s):
  if s not in root:root[s]=s
  r=s
  while root[r]!=r:r=root[r]
  while s!=r:
   w=root[s];root[s]=r;s=w
  return r
 for a,z in links:root[find(a)]=find(z)
 for a in src:root[find(a)]=find(src[0])
 Rtemp=1+.00393*(temp-20)
 for i,(a,c,w,l) in enumerate(t):
  ks=sorted(cuts[i]);length=float(np.linalg.norm(c-a))
  for q,z in zip(ks,ks[1:]):resist.append(((i,q),(i,z),length*(z-q)*rho/(w*cu[l]),(i,l,w)))
 ed=[(find(x),find(y),r*Rtemp,meta) for x,y,r,meta in resist if find(x)!=find(y)]
 vu=set(x for a,b,_,_ in ed for x in (a,b)); fixed=find(src[0]);assert fixed in vu
 # Detect floating nodes: leave unused individual via-layer nodes and pure stubs harmlessly disconnected.
 links=co.defaultdict(list)
 for a,z,r,meta in ed:links[a].append(z);links[z].append(a)
 active={fixed};queue=[fixed]
 for a in queue:
  for z in links[a]:
   if z not in active:active.add(z);queue.append(z)
 assert all(find(x) in active for x in loads),(n,[x for x in loads if find(x) not in active])
 ids={x:i for i,x in enumerate(sorted(active-{fixed},key=str))}
 M=np.zeros((len(ids),len(ids)));I=np.zeros(len(ids))
 for a,z,r,meta in ed:
  if a not in active:continue
  g=1/r
  if a!=fixed:M[ids[a],ids[a]]+=g
  if z!=fixed:M[ids[z],ids[z]]+=g
  if a!=fixed and z!=fixed:M[ids[a],ids[z]]-=g;M[ids[z],ids[a]]-=g
 for x,i in loads.items():
  a=find(x)
  if a!=fixed:I[ids[a]]+=i
 V=np.linalg.solve(M,I)
 get=lambda a:0. if a==fixed else V[ids[a]]
 vs={x:float(get(find(x))) for x in loads}
 D=[(float(abs(get(a)-get(z))/r),float((get(a)-get(z))**2/r),meta) for a,z,r,meta in ed if a in active]
 j,worst=max(vs.items(),key=lambda x:x[1])
 return dict(rail=n,load_A=sum(loads.values()), temp_C=temp,worst_pad=j,worst_drop_mV=worst*1e3,
             lowest_drop_mV=min(vs.values())*1e3,trace_dissipation_mW=1e3*sum(z for _,z,meta in D if meta), drops_mV={x:v*1e3 for x,v in vs.items()},
             max_current_per_width_layer_mA={
              f'{l} {w:g}mm':max(a for a,_,meta in D if meta and meta[1:]==(l,w))*1000
              for l,w in {meta[1:] for a,_,meta in D if meta}})
rail={}
leds=[q for q in pads['LED_5V_SW'] if q.startswith('R')]
assert len(leds)==16 and {values[q.split('.')[0]] for q in leds}=={'2.7k'}
for milliamps,temp in [(1.,20),(2.,20),(2.,60)]:
 rail[f'LED_{milliamps}_{temp}']=circuit('LED_5V_SW',['U5.5','U5.6'],{x:milliamps/1000 for x in leds},temp)
for mA in (20,40,60):
 try:rail[f'3V3_{mA}']=circuit('3V3',['U3.5'],{'U1.4':mA*.5/1000,'U1.6':mA*.5/1000,'FB1.1':.001},60)
 except AssertionError as e: rail[f'3V3_{mA}']={'model_limit':str(e)}
for ib in (16,32):
 for src in ('both','left','right'):
  ss={'both':['J1.A4_B9','J1.A9_B4'],'left':['J1.A9_B4'],'right':['J1.A4_B9']}[src]
  try:rail[f'VBUS_{ib}_{src}']=circuit('VBUS',ss,{'U5.1':ib/1000,'U3.1':.060},60)
  except AssertionError as e:rail[f'VBUS_{ib}_{src}']={'model_limit':str(e)}
length={n:sum(float(np.linalg.norm(c-a)) for a,c,w,l in t) for n,t in nets.items() if n.startswith(('KROW','KCOL'))}
longest=max((x for x in length if x.startswith('KCOL')),key=length.get)
# Sensitivity, not extracted capacitance: 10 pF pad/probe-independent input allowance plus C' * total routed length.
rc=[]
for cpFmm in (.1,.2,.4,.8):
 C=10+cpFmm*length[longest]
 for r in (25,40,55):
  tau=C*r/1000
  rc.append(dict(C_per_mm_pF=cpFmm,C_total_pF=C,Rpull_kohm=r,t70_us=-m.log(.3)*tau,t90_us=-m.log(.1)*tau,t99_us=-m.log(.01)*tau))
usbnames=('USB_DP','USB_DN','PORT_DP','PORT_DN')
usb={n:{'length_mm':sum(float(np.linalg.norm(c-a)) for a,c,w,l in nets[n]),'width_mm':sorted(set(w for a,c,w,l in nets[n])),'layers':sorted(set(l for a,c,w,l in nets[n]))} for n in usbnames}
width=co.defaultdict(lambda:co.defaultdict(lambda:[0,0.]))
for n, ts in nets.items():
 c='matrix' if n.startswith(('KROW','KCOL')) else n
 if c not in ('matrix','VBUS','3V3','3V3_A','LED_5V_SW',*usbnames):continue
 for a,z,w,l in ts:
  box=width[c][f'{l} {w:g}mm']
  box[0]+=1;box[1]+=float(np.linalg.norm(z-a))
out=dict(width_by_group=width,sha256=hashlib.sha256(open(P,'rb').read()).hexdigest(),geometry={'nominal_copper_mm':cu,'20C_rho_ohm_mm':rho},matrix={'track_total_mm':length,'max_column':longest,'rc_sweep':rc},usb_geometry=usb,rails=rail)
print(json.dumps(out,indent=2))
