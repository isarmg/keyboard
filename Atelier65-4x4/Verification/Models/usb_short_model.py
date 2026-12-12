#!/usr/bin/env python3
"""Sensitivity screening for 4x4 U901. Units in transient solver: A,V,us,uF,uH.
No semiconductor macro-model; ramp/operating corners are assumptions as labeled.
"""
from itertools import product
from math import exp
import json, numpy as np

def hot(dt, c_low=1.15):
 cases=list(product([4.4,4.75,5,5.25],[10,150],[.15,.5,.8],[.8,1.5,2],[c_low,1.6,2.5,5.17],[.5,3],[2.178,2.222],[0,35]))
 vs,ch,r,l,ci,lim,rin,on=np.asarray(cases).T
 # U901 initially off (sub-ms input ringing is faster than rated turn-on);
 # on=35 models an additional load sensitivity corner, not its turn-on request.
 y=np.array([vs,vs*0,vs*0]);peak=np.zeros(len(vs));i_peak=peak.copy();q=peak.copy()
 def rhs(y):
  h,i,v=y
  return np.array([(np.clip((vs-h)/.1,0,lim)-i)/ch,(h-(r+rin)*i-v)/l,(i-on/1000*np.clip(v/3,0,1))/ci])
 for j in range(round(75/dt)):
  k1=rhs(y);k2=rhs(y+dt*k1/2);k3=rhs(y+dt*k2/2);k4=rhs(y+dt*k3)
  yy=y+dt*(k1+2*(k2+k3)+k4)/6
  peak=np.maximum(peak,yy[2]);i_peak=np.maximum(i_peak,yy[1])
  if j<round(20/dt):q+=dt*(np.maximum(0,y[1])+np.maximum(0,yy[1]))/2
  y=yy
 keys=['source_V','host_cap_uF','cable_ohm','cable_uH','effective_input_cap_uF','host_limit_A','pulse_resistor_ohm','added_input_load_mA']
 return dict(cases=len(cases),max_V=np.max(peak),count_gt_5p5=int(np.sum(peak>5.5)),worst=dict(zip(keys,cases[int(np.argmax(peak))])),host_peak_A=np.max(i_peak),charge20us_uC=np.max(q))

def limits():
 return [25.230/(150*1.01)**1.016,23.950/150**.977,22.980/(150*.99)**.94]

def dc():
 i_min,i_nom,i_max=limits()
 startup_max=.085+3.52e-6*5.25/.25e-3 # 0.25 ms is a sensitivity, not TI minimum slew
 min_weak_v=4.40-.085*(.8+2.222+.155+.25) # conservative board trace allowance
 min_worst_ramp_v=4.40-startup_max*(.8+2.222+.155+.25)
 short=[]
 for v,r,ri,i,td,fault_r in product([4.4,4.75,5.25],[.15,.8],[2.178,2.222],[i_min,i_nom,i_max],[.003,.0075,.011],[.01,.1,1,5,10,15,22,33,47,68]):
  for baseline in [0,.035,.085]:
   # baseline tails off near collapsed output; conservatively exclude it below 2 V.
   rb=r+ri+.155
   b=baseline if v*fault_r/(rb+fault_r)>2 else 0
   i_free=(v+b*fault_r)/(rb+fault_r)
   il=min(i,i_free)
   out=min(v-rb*il, max(0,il-b)*fault_r)
   p_f=out**2/fault_r
   p_u=il*max(v-(r+ri)*il-out,0)
   short.append(dict(fault_ohm=fault_r,base_A=baseline,lock=i_free>=i,source_V=v,input_A=il,out_V=out,fault_W=p_f,switch_mJ=p_u*td*1000,resistor_mJ=il*il*ri*td*1000))
 hard=[c for c in short if c['fault_ohm']<=.1]; leak=[c for c in short if c['fault_ohm']==33]
 return dict(limit_A=limits(),startup_demand_A=startup_max, weak_source_V=min_weak_v,weak_source_fast_ramp_V=min_worst_ramp_v, cases=len(short),hard_all_locked=all(c['lock'] for c in hard),hard_switch_mJ=max(c['switch_mJ'] for c in hard),hard_resistor_mJ=max(c['resistor_mJ'] for c in hard),leak_33ohm_not_locked=sum(not c['lock'] for c in leak),leak_33ohm_cases=len(leak),leak_max_persistent_W=max(c['fault_W'] for c in leak if not c['lock']))

if __name__=='__main__':
 print(json.dumps({'hotplug_dt_40ns':hot(.04),'hotplug_dt_20ns':hot(.02),'hotplug_extreme_0p9uF':hot(.02,.9),'dc':dc()},indent=2))
