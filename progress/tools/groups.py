"""Copper islands on individual layers; planes are handled separately by native DRC."""
from measure import *
from collections import defaultdict
def islands(data):
    entries=[]; parent={}
    def add(uid,n,shape,levels,points,ref):
        if not n:return
        parent[uid]=uid
        entries.append((uid,n,shape,levels,points,ref))
    def find(a):
        while parent[a]!=a:
            parent[a]=parent[parent[a]];a=parent[a]
        return a
    for ref,f in data['parts'].items():
        for p in f['pads']:
            if p['cu']:add(p['uuid'],p['net'],poly(p['cu']),15 if p['plated'] else 1,[p['at']],ref)
    for t in data['tracks']:
        via=t['layer']==-1
        add(t['id'],t['net'],axis(t['a'],t['b']).buffer(t['w']/2,quad_segs=12),
            15 if via else 1<<t['layer'],[t['a']] if via else [t['a'],t['b']],'via' if via else 'track')
    tree=STRtree([e[2] for e in entries])
    for i,(uid,n,s,l,_,_) in enumerate(entries):
        for j in tree.query(s,predicate='intersects'):
            if j>=i:continue
            u2,n2,_,l2,*_=entries[j]
            if n==n2 and l&l2:parent[find(uid)]=find(u2)
    group=defaultdict(list)
    for e in entries:group[find(e[0])].append(e)
    return {e[0]:group[find(e[0])] for e in entries},group
