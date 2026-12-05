# Lumn Desk flow, round 3 (5 Dec 2026): ways to stop brief flips (a dead zone the reading must
# clear, N confirming candles, or both), scored on gold 1h with volume and gold 15m price only,
# 2020-26, against hindsight legs of 3 ATR or more. A display choice, not a trading test.
# Needs flow_max.py (desk_flow_legs.py) beside it for load, base, ema and legs.

exec(open('desk_flow_legs.py').read().split('markets=[')[0])
import numpy as np, pandas as pd, sys
sys.path[:0]=['/Users/bradleywilliams/dev/xau']
def chosen(B, use_vol=True):
    h,l,c,v,atr,clv=B
    m=(c-np.r_[[np.nan]*3,c[:-3]])/atr
    ms=np.minimum(np.abs(m)/1.3,1)*np.sign(m)
    if use_vol:
        p=ema(v*clv,8)/ema(v,8); ps=np.minimum(np.abs(p)/0.5,1)*np.sign(p)
        s=0.7*ms+0.3*ps
    else: s=ms
    return ema(np.nan_to_num(s),8)
def state(s, hyst, confirm):
    st=np.zeros(len(s)); cur=0; pend=0; cnt=0
    for i,x in enumerate(s):
        want = 1 if x>hyst else -1 if x<-hyst else cur
        if cur==0: cur=want if want!=0 else (1 if x>0 else -1)
        if want!=cur:
            if want==pend: cnt+=1
            else: pend=want; cnt=1
            if cnt>=confirm: cur=want; pend=0; cnt=0
        else: pend=0; cnt=0
        st[i]=cur
    return st
def ev(st, lab, starts, sel):
    ok=sel&(lab!=0)
    acc=np.mean(st[ok]==lab[ok])
    lags=[]
    for a,b,dd in starts:
        if not sel[a] or b-a<4: continue
        seg=np.where(st[a:b+1]==dd)[0]; lags.append(seg[0] if len(seg) else b-a)
    x=st[sel]; fl=np.where(x[1:]!=x[:-1])[0]+1
    flips=100*len(fl)/len(x)
    # whipsaw: a flip undone within 5 candles
    ws=sum(1 for i in fl if np.any(x[i+1:i+6]!=x[i])) / max(len(fl),1)
    return acc, np.median(lags), np.mean(lags), flips, ws
cases=[]
d=load('/Users/bradleywilliams/dev/xau/data/xauusd_h1.csv','/Users/bradleywilliams/dev/xau/data/volume/xauusd_h1_vol.csv.gz')
B=base(d); yr=d.t.str[:4].astype(int).values
cases.append(('gold 1h (volume), 2020-26',chosen(B,True),B,yr>=2020))
from aurum.data import load_m15
m=load_m15(); m=m[m.high>m.low].reset_index(drop=True); m['volume']=1.0
Bm=base(m); yrm=m.t.dt.year.values
cases.append(('gold 15m (price only), 2020-26',chosen(Bm,False),Bm,yrm>=2020))
for name,s,BB,sel in cases:
    lab,starts=legs(BB[2],BB[4],3.0)
    print(name)
    rows=[]
    for hy in (0.0,0.05,0.1,0.15,0.2,0.3):
        for cf in (1,2,3,4):
            st=state(s,hy,cf)
            a,lm,lmean,f,w=ev(st,lab,starts,sel)
            rows.append((hy,cf,a,lm,lmean,f,w))
    print(pd.DataFrame(rows,columns=['deadzone','confirm','acc','lag_med','lag_mean','flips100','whipsaw']).round(3).to_string(index=False))
