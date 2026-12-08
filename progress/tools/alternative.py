from pathlib import Path
import json,re,sys,os,subprocess,math
import pcbnew as k
W=Path(__file__).resolve().parent
work=W/'free';work.mkdir(exist_ok=True)
board=k.LoadBoard(str(W/'Atelier65-F446-1k-Backlight-4L/PCB/Atelier65-F446-1k.kicad_pcb'))
layers=k.LSET()
for l in (k.F_Cu,k.In1_Cu,k.In2_Cu,k.B_Cu):layers.AddLayer(l)
for f in board.GetFootprints():
    for p in f.Pads():
        if not p.GetDrillSize().x:continue
        if p.GetAttribute()==k.PAD_ATTRIB_PTH:
            if f.GetReference().startswith('SW'):p.SetSize(k.VECTOR2I(k.FromMM(5.75),k.FromMM(5.75)))
            continue
        z=k.ZONE(board);z.SetIsRuleArea(True);z.SetDoNotAllowTracks(True);z.SetDoNotAllowVias(True);z.SetLayerSet(layers)
        c=p.GetPosition();rad=p.GetDrillSize().x/2+k.FromMM(1.83 if f.GetReference().startswith('SW') else 2.69)
        b=z.Outline();b.NewOutline()
        for i in range(56):
            a=2*math.pi*i/56;b.Append(round(c.x+rad*math.cos(a)),round(c.y+rad*math.sin(a)))
        board.Add(z)
for t in board.GetTracks():
    # The alternate router may displace slow signals. Preserve the USB, oscillator and regulator circuits.
    t.SetLocked(not bool(re.fullmatch(r'KEY_\d+',t.GetNetname())))
assert k.ExportSpecctraDSN(board,str(work/'alt.dsn'))
dsn=(work/'alt.dsn').read_text(encoding='utf-8')
print('clearances',re.findall(r'\(clearance[^\n]+',dsn)[:12],flush=True)
exe=Path(os.environ['TEMP'])/'atelier-matrix-router/v26/freerouting-cli.exe'
settings=work/'settings';settings.mkdir(exist_ok=True)
with (work/'routing.log').open('wb') as log:
    rc=subprocess.run([exe,'--user_data_path=settings','--logging.file.enabled=false','--usage_and_diagnostic_data.disable_analytics=true','--feature_flags.offline_mode=true','--gui.enabled=false','-de','alt.dsn','-do','alt.ses','--router.autorouter.max_passes=14','--router.optimizer.enabled=false','--router.fanout.enabled=false','--router.autorouter.ignore_net_classes=Plane,Held','--router.copper_to_edge_clearance_um=320','--router.hole_clearance_um=250'],cwd=work,stdout=log,stderr=subprocess.STDOUT)
print('alternate',rc.returncode,(work/'alt.ses').exists(),flush=True)
