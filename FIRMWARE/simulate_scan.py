"""Run the actual Cortex-M0+ row scan instructions with simulated GPIO contacts."""
from pathlib import Path
import json,struct,subprocess,sys
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_PC,UC_CPU_ARM_CORTEX_M0
elf,bin,layout=map(Path,sys.argv[1:4]);img=bin.read_bytes()
sym={v[2]:int(v[0],16) for l in subprocess.check_output(['arm-none-eabi-nm',str(elf)],text=True).splitlines() if len(v:=l.split())==3}
PIN={'A':0x50000000,'B':0x50000400}
base=0x08000000;ram=0x20000000; stop=base+0x1bfc0; mat=ram+0x4000; stack=ram+0x10000
u=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS);u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M0)
u.mem_map(base,0x20000);u.mem_write(base,img);u.mem_map(ram,0x20000);u.mem_map(PIN['A'],0x1000)
j=json.loads(layout.read_text());cols=[int(x[1:]) for x in j['matrix_pins']['cols']]
keys=[tuple(k['matrix']) for k in j['layouts']['LAYOUT_ortho_70_ansi']['layout']]
active=set();strobes=[];curr=None
def mem(uc,access,addr,size,value,data):
 if addr==PIN['A']+0x1a:
  strobes.append(value)
def code(uc,addr,size,data):
 if addr==sym['matrix_output_select_delay']:
  assert strobes[-1]==1<<curr,(curr,strobes)
  bits=0xffff
  for r,c in active:
   if r==curr:bits&=~(1<<cols[c])
  uc.mem_write(PIN['B']+0x10,struct.pack('<I',bits))
  uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR))
 if addr==sym['matrix_output_unselect_delay']:
  uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR))
 if addr==stop:uc.emu_stop()
u.hook_add(UC_HOOK_CODE,code);u.hook_add(UC_HOOK_MEM_WRITE,mem,begin=PIN['A'],end=PIN['A']+0x1f)
def scan(pressed):
 global active,curr
 active=set(pressed)
 u.mem_write(mat,b'\x00'*10);strobes.clear()
 for curr in range(5):
  u.reg_write(UC_ARM_REG_SP,stack);u.reg_write(UC_ARM_REG_LR,stop|1)
  u.reg_write(UC_ARM_REG_R0,mat);u.reg_write(UC_ARM_REG_R1,curr)
  u.emu_start(sym['matrix_read_cols_on_row']|1,stop|1,count=4000)
 assert strobes==[1,2,4,8,16]
 observed={(r,c) for r,word in enumerate(struct.unpack('<5H',u.mem_read(mat,10))) for c in range(len(cols)) if (word>>c)&1}
 assert observed==active,(pressed,observed)
scan([])
for k in keys:scan([k])
for pressed in (keys[0:14],keys[0:70:2],keys[1:70:2],keys):scan(pressed)
print('PASS: empty, all 70 single keys, same-row chord, two cross-row chords, all 70; GPIO writes select each row once.')
