from pathlib import Path
import sys,subprocess,concurrent.futures,shutil,json
from collections import Counter
W=Path(__file__).resolve().parent
board=W/'Atelier65-F446-1k-Backlight-4L/PCB/Atelier65-F446-1k.kicad_pcb'
k=Path('C:/Program Files/KiCad/10.0/bin');prefix=sys.argv[1]
shutil.copyfile(board,W/f'{prefix}.kicad_pcb')
def geometry():subprocess.run([k/'python.exe','-B',W/'read_geometry.py',board,W/f'{prefix}.json'],check=True)
def drc():
    with (W/f'{prefix}-drc.log').open('wb') as log:subprocess.run([k/'kicad-cli.exe','pcb','drc','--format','json','-o',W/f'{prefix}-drc.json',board],stdout=log,stderr=subprocess.STDOUT,check=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
    futures=[ex.submit(geometry),ex.submit(drc)]
    for f in futures:f.result()
z=json.loads((W/f'{prefix}-drc.json').read_text(encoding='utf-8-sig'))
print(prefix,'opens',len(z['unconnected_items']),'errors',Counter(x['type'] for x in z['violations'] if x['severity']=='error'),'warnings',Counter(x['type'] for x in z['violations'] if x['severity']=='warning'),flush=True)
