"""Extend the project's grid router with assembly-hole protection and clearance preference."""
from pathlib import Path
W=Path(__file__).resolve().parent
s=(W.parent/'.f446-four-layer/routing-alt/secondary_router.cjs').read_text(encoding='utf-8')
s=s.replace('let cachedRailMasks;', '''let cachedRailMasks;
const prefer = new Uint8Array(area);
for(const [c,r] of input.preferred || []) {
  for(let y=minY(c[1]-r);y<=maxY(c[1]+r);y++) for(let x=minX(c[0]-r);x<=maxX(c[0]+r);x++){
    const d=Math.hypot(x0+x*step-c[0],y0+y*step-c[1]);
    if(d<r) prefer[y*cols+x]=Math.max(prefer[y*cols+x],Math.min(160,Math.round((r-d)*28)));
  }
}''')
s=s.replace("if (type === 'v') {", """if(type==='bp'){if(owner!==net)circle(vias,a,b+viaDiameter/2+.055+margin);continue;}
        if(type==='cp'){if(owner!==net)box(vias,a,b,viaDiameter/2+.06+margin);continue;}
        if(type==='p'){box(vias,a,b,viaDiameter/2+.21+margin);continue;}
        if(type==='keepVia'){box(vias,a,b,viaDiameter/2+margin);continue;}
        if(type==='drill'){circle(vias,a,b+viaDrill/2+.26+margin);continue;}
        if (type === 'v') {""")
s=s.replace('y:','y:')  # Keep all normal geometric obstacles active.
s=s.replace('dist+links[side]+directionCost+bend','dist+links[side]*(1+prefer[p2]/60)+directionCost+bend+(layer===1?.13:0)')
s=s.replace('count < 1450000','count < 2600000')
s=s.replace('console.log(net,"no route; visited",count)', 'console.log(net,"no route; visited",count,"goals",goals.size,"seeds",startChoices.size,"win",cols,rows)')
s=s.replace('const goals=new Set();','const goals=new Set(), endChoices=new Map();')
s=s.replace('const x=gx+ix,y=gy+iy,p=y*cols+x;', '''for(const g of [goal,...(input.additional_goals||[])]) {
            const x=Math.round((g[0]-x0)/step)+ix,y=Math.round((g[1]-y0)/step)+iy,p=y*cols+x;
            if(x<0||x>=cols||y<0||y>=rows)continue;''')
s=s.replace('Math.hypot(x*step+x0-goal[0],y*step+y0-goal[1])<=step*1.15)goals.add(layer*area+p);','Math.hypot(x*step+x0-g[0],y*step+y0-g[1])<=step*1.02){goals.add(layer*area+p);endChoices.set(layer*area+p,g);}}')
s=s.replace('route.push([...goal,route[route.length-1][2]]);','route.push([...(endChoices.get(found)||goal),route[route.length-1][2]]);')
s=s.replace('for(const g of [goal,...(input.additional_goals||[])]) {','for(const [g,goalBits] of [[goal,to],...(input.goal_options||[])]) {')
s=s.replace('if((to&bits)&&!masks[layer][p]', 'if((goalBits&bits)&&!masks[layer][p]')
s=s.replace('dist+30,current','dist+(input.via_cost||30),current')
(W/'router.cjs').write_text(s,encoding='utf-8')
