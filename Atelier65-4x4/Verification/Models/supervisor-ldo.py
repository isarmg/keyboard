import json, re, itertools as it, subprocess as sp
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path('sup-exact');ROOT.mkdir(exist_ok=True)
def run(z):
  j,v,c,i,gap,dly=z
  t1=4.;t2=t1+gap
  tEN=t2+.001+dly
  pre=tEN-.0005
  ena='en'
  if dly==-2:
    ena='vi'
    e=''
    pre=t2-.0005
  elif dly==-1:
    e='Rdelay vi en 10k\nCdelay en 0 .1u'
    pre=t2-.0005
  else:
    e=f'VEN en 0 PWL(0 0 .8m 0 .801m {v} 4m {v} 4.001m 0 {tEN:.9g}m 0 {tEN+.001:.9g}m {v})'
  path=ROOT/f'{j}.cir'
  path.write_text(f'''TLV75533P residual voltage after disconnect
.include TLV75533P_TRANS.lib
VIN vi 0 PWL(0 0 .1m 0 .8m {v} 4m {v} 4.001m 0 {t2:.9g}m 0 {t2+.001:.9g}m {v})
{e}
XREG {ena} 0 vi vo nc TLV75533P_TRANS
Resr vo cp .025
Co cp 0 {c}u
Rl vo 0 {3.3/i}
.options method=gear reltol=0.0003
.control
set wr_singlescale
tran .7u {t2+max(dly,0)+4:.9g}m 0 .7u
meas tran remax max v(vo) from={t2:.9g}m
meas tran residual find v(vo) at={pre:.9g}m
quit
.endc
.end
''')
  r=sp.run([__import__('os').environ.get('NGSPICE',__import__('os').environ.get('NGSPICE','ngspice')),'-b',str(path)],text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=12).stdout
  def val(k):
    m=re.search('^'+k+r'\s*=\s*([0-9.e+-]+)',r,re.M)
    return float(m[1]) if m else None
  return [v,c,i,gap,dly,val('remax'),val('residual')]
def main():
  cases=it.product([4.13,5.5],[2.5,8],[.003,.06],[.05,.25,1,5,20],[-2,-1,12,20,28])
  with ThreadPoolExecutor(10) as w:
    q=list(w.map(run,((j,*x) for j,x in enumerate(cases))))
  Path('sup-results.json').write_text(json.dumps(q,indent=2))
  for k in [-2,-1,12,20,28]:
    z=[x for x in q if x[4]==k and x[5] is not None]
    print(k,len(z),sum(x[5]>3.6 for x in z),max(z,key=lambda x:x[5]),flush=True)
if __name__=='__main__':main()
