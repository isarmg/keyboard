"""Keep the ball-to-via launches and release the failed bundled escapes for redistribution."""
from measure import *
import re
name=sys.argv[1]
d=json.loads((W/f'{name}.json').read_text())
drc=json.loads((W/f'{name}-drc.json').read_text(encoding='utf-8-sig'))
nets={m[1] for row in drc['unconnected_items'] if (m:=re.search(r'\[(KEY_\d+)\]',row['items'][0]['description']))}
balls={p['net']:p['at'] for p in d['parts']['U1']['pads'] if p['net'] in nets}
rm=[]
for t in d['tracks']:
    if t['net'] not in nets:continue
    ball=balls[t['net']]
    # Retain each original fanout on the component surface and the associated through via.
    if t['layer'] not in (-1,0) or max(math.dist(t[q],ball) for q in ('a','b'))>1.25:
        rm.append(t['id'])
(W/'refan-patch.json').write_text(json.dumps(dict(remove=rm,routes=[])))
print(len(nets),'unconnected keyboard signals;',len(rm),'old congested escapes cleared')
