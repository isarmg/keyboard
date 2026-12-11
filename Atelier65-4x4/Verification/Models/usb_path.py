#!/usr/bin/python3
exec(open(__file__.replace('usb_path.py','electrical.py')).read().split('rail={}')[0])
import heapq
def usb(n):
 t=nets[n]; points=[set([0.,1.]) for a,c,w,l in t]; j=[]
 def tp(i,k):k=round(k,8);points[i].add(k);return i,k
 for i,(a,c,w,l) in enumerate(t):
  for u,(x,y,d,ll) in enumerate(t[:i]):
   if l==ll:
    for k,h,g in cp(a,c,x,y):
     if g<.002:j.append((tp(i,k),tp(u,h),g))
 for via_idx,(q,_,__) in enumerate(vias[n]):
  for i,(a,c,w,l) in enumerate(t):
   f=proj(q,a,c)
   if np.linalg.norm(q-(a+(c-a)*f))<.002: j.append((('via',via_idx,l),tp(i,f),0.))
  for a,b,v in [('F.Cu','In1.Cu',.125),('In1.Cu','In2.Cu',.495),('In2.Cu','B.Cu',.125)]:
   j.append((('via',via_idx,a),('via',via_idx,b),v))
 for name,(pos,low,hi) in pads[n].items():
  for i,(a,c,w,l) in enumerate(t):
   if l!='F.Cu':continue
   for q in (0,1,proj(pos,a,c)):
    z=a+(c-a)*q
    if np.logical_and(z>=low-.000002,z<=hi+.000002).all():j.append((name,tp(i,q),float(np.linalg.norm(pos-z))))
 for i,(a,c,w,l) in enumerate(t):
  order=sorted(points[i]);L=np.linalg.norm(c-a)
  for q,z in zip(order,order[1:]):j.append(((i,q),(i,z),float(L*(z-q))))
 g=co.defaultdict(list)
 for a,c,w in j:g[a].append((c,w));g[c].append((a,w))
 ans={}
 for root in (x for x in pads[n] if x.startswith('U4.')):
  h=[(0.,str(root),root)];d={root:0.}
  while h:
   f,_,k=heapq.heappop(h)
   if f>d[k]+1e-12:continue
   for z,v in g[k]:
    if f+v<d.get(z,1.e9):d[z]=f+v;heapq.heappush(h,(f+v,str(z),z))
  for z in pads[n]:
   if z.startswith(('U1.','J1.')):ans[z+'→'+root]=round(d.get(z,float('nan')),6)
 return ans
print(json.dumps({n:usb(n) for n in ('USB_DP','USB_DN','PORT_DP','PORT_DN')},ensure_ascii=False,indent=2))
