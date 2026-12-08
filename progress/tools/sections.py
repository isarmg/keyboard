import sys,os,json
from pathlib import Path
W=Path(__file__).resolve().parent
dep=Path(os.environ['TEMP'])/'atelier65-step-deps'
dll=os.add_dll_directory(str(dep/'cadquery_ocp-7.7.2.data/platlib'))
sys.path[:0]=[str(dep),str(W.parent/'.f446-four-layer/solver-deps'),str(W.parent/'Atelier65-F446-1k-Backlight-4L/MECHANICAL/.step-work')]
from check_film_contact import projected_wire
from build_complete_assembly import load_shape
import cadquery as cq
from shapely.geometry import Polygon,mapping
from shapely import union_all,make_valid
upper=load_shape('UPPER')
out={}
for z in (3.95,4.18,4.21,4.78,5.08,5.29,5.63):
    plane=cq.Face.makePlane(650,320,cq.Vector(134,50,z))
    section=upper.intersect(plane)
    polys=[]
    for face in section.Faces():
        outer=face.outerWire()
        polys.append(make_valid(Polygon(projected_wire(outer),[projected_wire(w) for w in face.Wires() if not w.isSame(outer)])))
    out[str(z)]=mapping(union_all(polys))
    print(z,len(polys),flush=True)
    (W/'sections.json').write_text(json.dumps(out),encoding='utf-8')
