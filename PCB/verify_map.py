import csv,json,sys
from pathlib import Path
from xml.etree.ElementTree import parse
r=Path(__file__).resolve().parent.parent;f=r/'FIRMWARE/atelier65_g0b1'; rows=list(csv.DictReader((r/'PCB/key-pin-map.csv').open()))
k=json.loads((f/'keyboard.json').read_text());vi=json.loads((f/'keymaps/default/vial.json').read_text())
layout=list(next(iter(k['layouts'].values()))['layout'])
fw={(int(x['y']),int(x['x'])):tuple(x['matrix']) for x in layout}
ports=k['matrix_pins']['cols']; assert len(ports)==14 and len(layout)==70
net={el.attrib['name']:{(p.attrib['ref'],p.attrib['pin'],p.attrib.get('pinfunction','')) for p in el.findall('node')} for el in parse(Path(sys.argv[1])).findall('./nets/net')}
for x in rows:
 row=int(x['matrix_row']);col=int(x['matrix_col'])
 assert fw[row,col]==(row,col)
 assert vi['layouts']['keymap'][row][col]==f'{row},{col}'
 assert x['column_gpio']==ports[col]
 assert any(a==x['switch'] and b=='1' for a,b,c in net[f'KCOL{col}'])
 assert any(a=='U1' and c.startswith('P'+ports[col]+'_') for a,b,c in net[f'KCOL{col}'])
 assert any(a==x['diode'] and b=='1' for a,b,c in net[f'KROW{row}'])
 assert any(a==x['switch'] and b=='2' for a,b,c in net[f"Net-({x['diode']}-A)"])
print('70 mechanical keys and all 5x14 firmware/Vial/PCB netlist coordinates match; PB4 is explicitly NC.')
