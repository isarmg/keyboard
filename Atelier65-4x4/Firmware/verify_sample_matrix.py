"""Check the 16 physical positions, Vial keys and declared pin order."""
import json,re,sys
from pathlib import Path
p=Path(__file__).parent/'atelier65_g0b1_4x4'
k=json.loads((p/'keyboard.json').read_text())
v=json.loads((p/'keymaps/default/vial.json').read_text())
assert k['processor']=='STM32G0B1' and k['diode_direction']=='COL2ROW'
assert k['matrix_pins']['rows']==['A0','A1','A2','A3']
assert k['matrix_pins']['cols']==['B9','B0','B1','B2']
assert k['usb']['polling_interval']==1
assert k['usb']['pid']==v['productId'] and k['usb']['pid']!='0x676D'
assert [tuple(a['matrix']) for a in k['layouts']['LAYOUT_ortho_4x4']['layout']]==[(r,c) for r in range(4) for c in range(4)]
assert v['layouts']['keymap']==[[f'{r},{c}' for c in range(4)] for r in range(4)]
if len(sys.argv)>1:
 import xml.etree.ElementTree as X
 root=X.parse(sys.argv[1]).getroot()
 nets={n.attrib['name']:{(t.attrib['ref'],t.attrib['pin']) for t in n.findall('node')} for n in root.findall('./nets/net')}
 def lookup(label):
  return next(v for k,v in nets.items() if k==label or k.endswith('/'+label))
 ids=[[6,7,8,9],[20,21,22,23],[34,35,36,37],[48,49,50,51]]
 for r,pin in enumerate([11,12,13,14]):
  assert lookup(f'KROW{r}')=={('U1',str(pin)),*((f'D{200+i}','1') for i in ids[r])}
 for c,pin in enumerate([48,19,20,21]):
  assert lookup(f'KCOL{c+6}')=={('U1',str(pin)),*((f'SW{row[c]}','1') for row in ids)}
 for i in (i for row in ids for i in row):
  assert {(f'SW{i}','2'),(f'D{200+i}','2')} in nets.values()
print("Source check passed: 16 positions, matching Vial map, 4 x 4 COL2ROW, distinct development PID.")
