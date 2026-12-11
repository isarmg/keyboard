#!/usr/bin/env python3
"""Verify STM32G0B1CE executable load ranges, pin arrays and USB descriptors."""
import argparse, json, struct, subprocess, hashlib
from pathlib import Path
a=argparse.ArgumentParser()
a.add_argument('elf',type=Path);a.add_argument('bin',type=Path)
a.add_argument('keyboard_json',type=Path);a.add_argument('vial_json',type=Path)
args=a.parse_args()
elf=args.elf.read_bytes();img=args.bin.read_bytes()
assert elf[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',elf,18)[0]==40
entry,phoff=struct.unpack_from('<II',elf,24)
phe,phn=struct.unpack_from('<HH',elf,42)
ph=[struct.unpack_from('<IIIIIIII',elf,phoff+i*phe) for i in range(phn)]
loads=[]
for typ,off,v,p,fs,ms,fl,al in ph:
 if typ!=1 or not fs:continue
 assert 0x08000000<=p<p+fs<=0x0801c000,hex(p)
 assert img[p-0x08000000:p-0x08000000+fs]==elf[off:off+fs]
 loads.append((v,off,fs,p))
sp,reset=struct.unpack_from('<II',img)
assert 0x20000000<sp<=0x20020000 and sp%8==0 and reset==entry and reset&1
assert len(img)==max(p+fs for (v,o,fs,p) in loads)-0x08000000
syms={}
for line in subprocess.check_output(['arm-none-eabi-nm','--format=posix','--print-size',str(args.elf)],text=True).splitlines():
 fields=line.split()
 if len(fields)>=3:
  syms[fields[0]]=(int(fields[2],16),int(fields[3],16) if len(fields)>3 else None)
assert syms['__flash0_end__'][0]==0x0801c000
assert 'enable_boot0_and_nrst_pin' not in syms
for x in ('atelier_ce_flash','efl_lld_program','efl_lld_start_erase_sector','wear_leveling_init','vial_handle_cmd','matrix_read_cols_on_row'):
 assert x in syms,x
def data(name):
 addr,size=syms[name];assert size
 v,o,fs,p=next(x for x in loads if x[0]<=addr<addr+size<=x[0]+x[2])
 return elf[o+addr-v:o+addr-v+size]
k=json.loads(args.keyboard_json.read_text())
v=json.loads(args.vial_json.read_text())
for fn,base,key in [('row_pins',0x50000000,'rows'),('col_pins',0x50000400,'cols')]:
 d=data(fn);nums=struct.unpack(f'<{len(d)//4}I',d)
 assert list(nums)==[base+int(pin[1:]) for pin in k['matrix_pins'][key]]
assert k['diode_direction']=='COL2ROW'
coords=[f'{key["matrix"][0]},{key["matrix"][1]}' for key in k['layouts']['LAYOUT_ortho_70_ansi']['layout']]
assert len(set(coords))==70 and coords==[y for row in v['layouts']['keymap'] for y in row]
nr=len(k['matrix_pins']['rows']);nc=len(k['matrix_pins']['cols'])
assert (nr,nc)==(5,14) and v['matrix']=={'rows':nr,'cols':nc}
assert len(data('keymaps'))==2*nr*nc*2
d=data('DeviceDescriptor');assert len(d)==18 and d[:2]==b'\x12\x01'
assert struct.unpack_from('<HHH',d,8)==(0xfeed,0x676d,0x0060)
c=data('ConfigurationDescriptor');assert len(c)==struct.unpack_from('<H',c,2)[0]
assert c[7]&0x40==0 and c[8]*2==250
i=0;eps={};interfaces={}
while i<len(c):
 l,t=c[i:i+2]; assert l>=2 and i+l<=len(c)
 if t==4:
  iface=c[i+2];interfaces[iface]=c[i+5:i+8].hex()
 if t==5:
  n,m,s,b=struct.unpack_from('<BBHB',c,i+2);assert m&3==3 and b==1
  eps[f'0x{n:02x}']={'interface':iface,'bytes':s,'interval_ms':b}
 i+=l
assert set(eps)=={'0x81','0x82','0x03','0x84'} and eps['0x81']['bytes']==8
assert eps['0x82']['bytes']==eps['0x03']['bytes']==32
assert interfaces=={0:'030101',1:'030000',2:'030000'}
print(json.dumps({'flash_at':'0x08000000','bin_bytes':len(img),'bin_sha256':hashlib.sha256(img).hexdigest(),
 'settings_reserved':['0x0801c000','0x08020000'],'matrix':f'{nr}x{nc} COL2ROW (70 distinct keys)',
 'usb':'FEED:676D bcdDevice 0x0060, declared 250 mA','endpoints':eps,
 'physical_test':False},indent=2))
