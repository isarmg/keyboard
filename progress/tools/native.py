"""Apply the staged placement/routing to a KiCad board and refill all copper zones."""
from pathlib import Path
import sys,json,shutil,math
import pcbnew as k
W=Path(__file__).resolve().parent; dest=W/'Atelier65-F446-1k-Backlight-4L/PCB'
pcb=dest/'Atelier65-F446-1k.kicad_pcb'
src=W.parent/'Atelier65-F446-1k-Backlight-4L/PCB'/pcb.name
layers=[k.F_Cu,k.In1_Cu,k.In2_Cu,k.B_Cu]
def vu(a):return k.VECTOR2I(*(round(x*1e6) for x in a))
op=sys.argv[1]; board=k.LoadBoard(str(src if op=='base' else pcb))
if op=='base':
    moved=json.loads((W/'moves.json').read_text())
    for ref,(x,y,rot) in moved.items():
        f=board.FindFootprintByReference(ref);f.SetPosition(vu([x,y]));f.SetOrientationDegrees(rot)
    removed=set(json.loads((W/'removed.json').read_text()))
    for t in list(board.GetTracks()):
        if t.m_Uuid.AsString() in removed:board.RemoveNative(t)
    # A pad's local clearance also drives foreign-zone fill around the actual plated land.
    for f in board.GetFootprints():
        if f.GetReference().startswith('SW'):
            for p in f.Pads():
                if p.GetAttribute()==k.PAD_ATTRIB_PTH:p.SetLocalClearance(k.FromMM(1.80))
    source_rules=src.with_suffix('.kicad_dru').read_text(encoding='utf-8')
    extra='''
(rule "M2 finished bore to all copper" (condition "A.Pad_Type == 'NPTH, mechanical' && A.memberOfFootprint('H*')") (constraint hole_clearance (min 2.50mm)))
(rule "Kailh locator to routing and zones" (condition "A.Pad_Type == 'NPTH, mechanical' && A.memberOfFootprint('SW*') && (B.Type == 'Track' || B.Type == 'Via' || B.Type == 'Zone')") (constraint hole_clearance (min 1.75mm)))
(rule "Kailh plated land to foreign copper" (condition "A.Pad_Type == 'Through-hole' && A.memberOfFootprint('SW*') && A.NetName != B.NetName") (constraint clearance (min 1.80mm)))
(rule "Kailh solder drill to foreign routing" (condition "A.Pad_Type == 'Through-hole' && A.memberOfFootprint('SW*') && (B.Type == 'Track' || B.Type == 'Via') && A.NetName != B.NetName") (constraint hole_clearance (min 2.10mm)))
(rule "Elevated Kailh switch body above a front device" (condition "(A.Reference == 'SW*' && B.Type == 'Footprint' && B.Reference != 'SW*') || (B.Reference == 'SW*' && A.Type == 'Footprint' && A.Reference != 'SW*')") (severity warning) (constraint courtyard_clearance (min 0mm)))
'''
    pcb.with_suffix('.kicad_dru').write_text(source_rules+extra,encoding='utf-8')
elif op=='apply':
    data=json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
    for ref,(x,y,angle) in data.get('moves',{}).items():
        f=board.FindFootprintByReference(ref);f.SetPosition(vu([x,y]));f.SetOrientationDegrees(angle)
    rules=pcb.with_suffix('.kicad_dru')
    rule_text=rules.read_text(encoding='utf-8')
    rule_text=rule_text.replace("B.Type == 'Footprint' && B.Reference != 'SW*'","B.Type == 'Footprint' && B.Reference != 'SW*' && B.Reference != 'J1'").replace("A.Type == 'Footprint' && A.Reference != 'SW*'","A.Type == 'Footprint' && A.Reference != 'SW*' && A.Reference != 'J1'")
    rules.write_text(rule_text,encoding='utf-8')
    for p in board.FindFootprintByReference('J1').Pads():
        if p.GetNumber()=='SH':p.SetLocalZoneConnection(k.ZONE_CONNECTION_FULL)
    for t in list(board.GetTracks()):
        if t.m_Uuid.AsString() in set(data.get('remove',[])):board.RemoveNative(t)
    for net,l,a,b,w,drill in data['routes']:
        if l<0:
            t=k.PCB_VIA(board);t.SetViaType(k.VIATYPE_THROUGH);t.SetLayerPair(k.F_Cu,k.B_Cu)
            t.SetPosition(vu(a));t.SetWidth(k.FromMM(w));t.SetDrill(k.FromMM(drill))
        else:
            if vu(a)==vu(b):continue
            t=k.PCB_TRACK(board);t.SetLayer(layers[l]);t.SetStart(vu(a));t.SetEnd(vu(b));t.SetWidth(k.FromMM(w))
        t.SetNetCode(board.FindNet(net).GetNetCode());board.Add(t)
if not k.SaveBoard(str(pcb),board):raise RuntimeError(pcb)
# Reload at its destination so project-level clearance rules are applied by the native filler.
board=k.LoadBoard(str(pcb))
k.ZONE_FILLER(board).Fill(board.Zones())
assert k.SaveBoard(str(pcb),board)
print(op,len(list(board.GetTracks())),flush=True)
