const fs = require("node:fs");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf8").replace(/^\uFEFF/, ""));
const outputPath = process.argv[3];
const step = Number(process.argv[4] || 0.1);
const margin = Number(process.argv[5] || 0.025);
const width = Number(process.argv[6] || 0.13), viaDiameter = Number(process.argv[7] || 0.40), viaDrill = Number(process.argv[8] || 0.20), clearance = 0.105;
const routeLayers = input.layer_masks || [1, 4, 8, 32];
const [x0,y0,x1,y1] = input.bounds || [0,0,270,99];
const cols = Math.ceil((x1-x0) / step), rows = Math.ceil((y1-y0) / step);
const area = cols * rows, total = area * 4;
const initial = new Uint8Array(area).fill(1);
const dx = [1, 0, -1, 0, 1, -1, -1, 1], dy = [0, 1, 0, -1, 1, 1, -1, -1];
const links = [1, 1, 1, 1, Math.SQRT2, Math.SQRT2, Math.SQRT2, Math.SQRT2];
const obstacles = input.obstacles;
const minX = (value) => Math.max(0, Math.ceil((value - x0) / step - 1e-9));
const maxX = (value) => Math.min(cols - 1, Math.floor((value - x0) / step + 1e-9));
const minY = (value) => Math.max(0, Math.ceil((value - y0) / step - 1e-9));
const maxY = (value) => Math.min(rows - 1, Math.floor((value - y0) / step + 1e-9));
const sq = (value) => value * value;
for (let row = 0; row < rows; ++row) {
    const y = y0 + row * step;
    const intersections = [];
    for (const polygon of input.polygons) {
        for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
            const a = polygon[j], b = polygon[i];
            if ((a[1] > y) !== (b[1] > y)) intersections.push(a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]));
        }
    }
    intersections.sort((a,b) => a-b);
    for (let i = 0; i + 1 < intersections.length; i += 2) {
        const a = minX(intersections[i]), b = maxX(intersections[i+1]);
        if (a <= b) initial.fill(0, row * cols + a, row * cols + b + 1);
    }
}
function circle(mask, c, radius) {
    const [x,y] = c;
    for (let row=minY(y-radius); row<=maxY(y+radius); ++row) {
        const projected = Math.sqrt(Math.max(0, sq(radius)-sq(y-y0-row*step)));
        const a=minX(x-projected), b=maxX(x+projected);
        if (a <= b) mask.fill(1,row*cols+a,row*cols+b+1);
    }
}
function box(mask, a, b, r) {
    for (let row=minY(a[1]-r); row<=maxY(b[1]+r); ++row) {
        const y = y0 + row*step;
        const yy = Math.max(0,a[1]-y,y-b[1]);
        const projected = Math.sqrt(Math.max(0,sq(r)-sq(yy)));
        const lo = minX(a[0]-projected), hi = maxX(b[0]+projected);
        if (lo <= hi) mask.fill(1,row*cols+lo,row*cols+hi+1);
    }
}
function segment(mask, p, q, radius) {
    if (p[1]>q[1]) [p,q]=[q,p];
    const vx=q[0]-p[0], vy=q[1]-p[1], len=sq(vx)+sq(vy);
    if (!len) return circle(mask,p,radius);
    for (let row=minY(p[1]-radius); row<=maxY(q[1]+radius); ++row) {
        const y=y0+row*step;
        const at1=vy ? p[0] + vx*Math.max(0,Math.min(1,(y-radius-p[1])/vy)) : p[0];
        const at2=vy ? p[0] + vx*Math.max(0,Math.min(1,(y+radius-p[1])/vy)) : q[0];
        for (let col=minX(Math.min(at1,at2)-radius); col<=maxX(Math.max(at1,at2)+radius); ++col) {
            const x=x0+col*step;
            const t=Math.max(0,Math.min(1,((x-p[0])*vx+(y-p[1])*vy)/len));
            if (sq(x-p[0]-vx*t)+sq(y-p[1]-vy*t)<sq(radius)) mask[row*cols+col]=1;
        }
    }
}
for (const p of input.polygons) for (let i=0,j=p.length-1;i<p.length;j=i++) segment(initial,p[j],p[i],input.edge_margin || .39);
function constructMasks(net) {
    const masks = routeLayers.map(() => initial.slice()), vias = initial.slice();
    for (const [type, owner, bits, a, b, size] of obstacles) {
        if(type==='bp'){if(owner!==net)circle(vias,a,b+viaDiameter/2+.055+margin);continue;}
        if(type==='cp'){if(owner!==net)box(vias,a,b,viaDiameter/2+.06+margin);continue;}
        if(type==='p'){box(vias,a,b,viaDiameter/2+.21+margin);continue;}
        if(type==='keepVia'){box(vias,a,b,viaDiameter/2+margin);continue;}
        if(type==='drill'){circle(vias,a,b+viaDrill/2+.26+margin);continue;}
        if (type === 'v') {
            if (owner !== net) circle(vias,a,b+viaDrill/2+margin);
            continue;
        }
        if (type === "h") {
            circle(vias,a,b+viaDrill/2+.25+margin);
            if (bits && !owner) for (const mask of masks) circle(mask,a,b+.25+width/2+margin);
            continue;
        }
        if (owner === net) continue;
        const gap = clearance + margin;
        for (let k = -1; k < masks.length; ++k) {
            if (k !== -1 && !(bits & routeLayers[k])) continue;
            const mask = k === -1 ? vias : masks[k], expand = (k === -1 ? viaDiameter : width)/2+gap;
            if (type === "c") circle(mask,a,b+expand);
            else if (type === "r") box(mask,a,b,expand);
            else segment(mask,a,b,size+expand);
        }
    }
    return [masks,vias];
}
class Heap {
    constructor(){this.ids=[];this.costs=[];}
    add(id,cost){
        let i=this.ids.length;
        this.ids.push(id);this.costs.push(cost);
        while(i){const p=(i-1)>>1;if(this.costs[p]<=cost)break;
            this.ids[i]=this.ids[p];this.costs[i]=this.costs[p];i=p;}
        this.ids[i]=id;this.costs[i]=cost;
    }
    pop(){
        const head=this.ids[0], id=this.ids.pop(), cost=this.costs.pop();
        if (!this.ids.length) return head;
        let i=0;
        while(2*i+1<this.ids.length){let child=2*i+1;
            if(child+1<this.ids.length&&this.costs[child+1]<this.costs[child])++child;
            if(this.costs[child]>=cost)break;
            this.ids[i]=this.ids[child];this.costs[i]=this.costs[child];i=child;}
        this.ids[i]=id;this.costs[i]=cost;return head;
    }
}
const marked=new Uint16Array(total), closed=new Uint16Array(total);
const best=new Float32Array(total), parent=new Int32Array(total);
let pass=0;
let cachedRailMasks;
const prefer = new Uint8Array(area);
for(const [c,r] of input.preferred || []) {
  for(let y=minY(c[1]-r);y<=maxY(c[1]+r);y++) for(let x=minX(c[0]-r);x<=maxX(c[0]+r);x++){
    const d=Math.hypot(x0+x*step-c[0],y0+y*step-c[1]);
    if(d<r) prefer[y*cols+x]=Math.max(prefer[y*cols+x],Math.min(160,Math.round((r-d)*28)));
  }
}
function pathFor(job) {
    const [net,start,from,goal,to,nodes=[]]=job; const startChoices=new Map();
    const isRail = net === input.rail_net;
    let permitted = routeLayers.map(bits => (!input.only_layer || bits === input.only_layer) &&
                                      (!input.allowed_layers || input.allowed_layers.includes(bits)));
    if (isRail) {
        permitted = [false, true, true, true];
        if (!cachedRailMasks) {
            cachedRailMasks = constructMasks(net);
            cachedRailMasks[0][0].fill(1);
        }
    }
    const [masks,viaMask]=isRail ? cachedRailMasks : constructMasks(net);
    for (let layer=0; layer<masks.length; layer++) if (!permitted[layer]) masks[layer].fill(1);
    const open=new Heap();
    const gx=Math.round((goal[0]-x0)/step),gy=Math.round((goal[1]-y0)/step);
    const sx=Math.round((start[0]-x0)/step),sy=Math.round((start[1]-y0)/step);
    const seen=++pass;
    const goals=new Set(), endChoices=new Map();
    function priority(x,y,layer){
        const a=Math.abs(x-gx),b=Math.abs(y-gy);
        return 1.12*(Math.max(a,b)+.41421356*Math.min(a,b)) + ((to&routeLayers[layer])?0:24) +
            (isRail && layer!==3 ? 24 : 0);
    }
    function push(node,x,y,layer,dist,from){
        if(closed[node]===seen || (marked[node]===seen && best[node]<=dist+0.001))return;
        marked[node]=seen;best[node]=dist;parent[node]=from;open.add(node,dist+priority(x,y,layer));
    }
    for(let layer=0;layer<4;++layer){
        if (!permitted[layer]) continue;
        const bits=routeLayers[layer];
        for(let ix=-1;ix<=1;++ix)for(let iy=-1;iy<=1;++iy) {
            for(const [g,goalBits] of [[goal,to],...(input.goal_options||[])]) {
            const x=Math.round((g[0]-x0)/step)+ix,y=Math.round((g[1]-y0)/step)+iy,p=y*cols+x;
            if(x<0||x>=cols||y<0||y>=rows)continue;
            if((goalBits&bits)&&!masks[layer][p]&&Math.hypot(x*step+x0-g[0],y*step+y0-g[1])<=step*1.02){goals.add(layer*area+p);endChoices.set(layer*area+p,g);}}
            
        }
    }
    for (const [mask, position] of [[from,start],...nodes]) for(let layer=0;layer<4;++layer) { if(!(mask&routeLayers[layer]))continue; const xx=Math.round((position[0]-x0)/step),yy=Math.round((position[1]-y0)/step); for(let ix=-1;ix<=1;++ix) for(let iy=-1;iy<=1;++iy){ const x=xx+ix,y=yy+iy,id=layer*area+y*cols+x; if(x<0||y<0||x>=cols||y>=rows)continue; const d=Math.hypot(x*step+x0-position[0],y*step+y0-position[1]); if(!masks[layer][y*cols+x]&&d<=step*1.22&&(!startChoices.has(id)||startChoices.get(id)[1]>d)){startChoices.set(id,[position,d]);push(id,x,y,layer,d/step,-1);} } }
    let found=-1, count=0;
    while(open.ids.length && count < 2600000){
        const current=open.pop();
        if(closed[current]===seen)continue;
        closed[current]=seen;++count;
        if(goals.has(current)){found=current;break;}
        const layer=Math.floor(current/area), pos=current-layer*area, y=Math.floor(pos/cols), x=pos-y*cols, dist=best[current];
        for(let side=0;side<8;++side){
            const x2=x+dx[side],y2=y+dy[side],p2=y2*cols+x2;
            if(x2<0||y2<0||x2>=cols||y2>=rows||masks[layer][p2])continue;
            if(side>=4 && masks[layer][y*cols+x2] && masks[layer][y2*cols+x])continue;
            const directionCost=((layer===1&&dy[side]) || (layer===2&&dx[side]) ? .045 : 0) +
                (isRail && layer!==3 ? .09 : 0);
            const prev=parent[current]; const bend=prev>=layer*area&&prev<(layer+1)*area&&current-prev!==p2-pos ? .40 : 0; push(layer*area+p2,x2,y2,layer,dist+links[side]*(1+prefer[p2]/60)+directionCost+bend+(layer===1?.13:0),current);
        }
        if(!input.avoid_new_drills && !viaMask[pos]){
            for(let l=0;l<4;++l)if(permitted[l]&&l!==layer&&!masks[l][pos])
                push(l*area+pos,x,y,l,dist+(input.via_cost||30),current);
        }
    }
    if(found<0){console.log(net,"no route; visited",count,"goals",goals.size,"seeds",startChoices.size,"win",cols,rows);return null;}
    const grid=[];
    for(let i=found;i>=0;i=parent[i]){
        const l=Math.floor(i/area),p=i-l*area,y=Math.floor(p/cols);
        grid.push([p-y*cols,y,l]);
    }
    grid.reverse();
    const [rx,ry,rl]=grid[0], anchor=startChoices.get(rl*area+ry*cols+rx)?.[0]||start;
    const compressed=[];
    let previousDirection="";
    for(let i=0;i<grid.length;++i){
        const a=grid[i], b=grid[i+1];
        const direction=b ? [Math.sign(b[0]-a[0]),Math.sign(b[1]-a[1]),b[2]-a[2]].join(",") : "end";
        if(!i||direction!==previousDirection)compressed.push(a);
        previousDirection=direction;
    }
    const route=compressed.map(([x,y,l])=>[+(x0+x*step).toFixed(5),+(y0+y*step).toFixed(5),l]);
    route.unshift([...anchor,route[0][2]]);
    route.push([...(endChoices.get(found)||goal),route[route.length-1][2]]);
    for(let i=1;i<route.length;++i){
        const a=route[i-1],b=route[i];
        if(a[2]!==b[2]){
            obstacles.push(["c",net,63,a.slice(0,2),viaDiameter/2],["h",net,63,a.slice(0,2),viaDrill/2]);
            if (isRail) circle(viaMask,a.slice(0,2),viaDrill+.25+margin);
        }else if(a[0]!==b[0]||a[1]!==b[1]){
            obstacles.push(["s",net,routeLayers[a[2]],a.slice(0,2),b.slice(0,2),width/2]);
        }
    }
    console.log(net,"routing points",route.length,"visited",count);
    return route;
}
function save() {
    fs.writeFileSync(outputPath,JSON.stringify({routes,failed,width,via_diameter:viaDiameter,via_drill:viaDrill,layer_masks:routeLayers}));
}
const requested=input.jobs;
const primary = requested.filter(x => Math.hypot(x[1][0]-x[3][0],x[1][1]-x[3][1])>40);
const secondary = requested.filter(x => !primary.includes(x));
const priority = input.priority || []; const jobs = secondary.concat(primary.sort((a,b)=>a[1][1]-b[1][1])).sort((a,b)=>(priority.includes(b[0])?1:0)-(priority.includes(a[0])?1:0));
const routes={}, failed=[];
for(const job of jobs) {
    const result=pathFor(job);
    const label=job[6] || job[0];
    if (result) routes[label]=result; else failed.push(label);
    save();
}
console.log("Routed",Object.keys(routes).length,"failed",failed);



