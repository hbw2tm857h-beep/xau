# Lumn Desk flow ribbon settings (5 Dec 2026): how closely the flow score tracks the last 1 and 3
# candles' move, how often it flips sign, and how big its colour steps are, on hourly gold and Ether
# with tick volume. A choice of display settings, not a trading test: next3 (the next three candles)
# was about -0.01 for every setting.

import numpy as np, pandas as pd
from scipy.stats import spearmanr
def load(px, vol):
    p=pd.read_csv(px); p.columns=[c.lower() for c in p.columns]
    tcol='time_utc' if 'time_utc' in p.columns else p.columns[0]
    p['t']=pd.to_datetime(p[tcol]).dt.strftime('%Y-%m-%d %H:%M')
    v=pd.read_csv(vol); v['t']=pd.to_datetime(v['time_utc']).dt.strftime('%Y-%m-%d %H:%M')
    d=p.merge(v[['t','volume']],on='t').dropna().reset_index(drop=True)
    d=d[(d.high>d.low)].reset_index(drop=True)
    return d
def linreg_last(x, n):
    # value of the least-squares line at the last point of each window
    idx=np.arange(n); xm=idx.mean(); den=((idx-xm)**2).sum()
    w=(idx-xm)/den
    s=pd.Series(x)
    slope=s.rolling(n).apply(lambda a: (w*a).sum(), raw=True)
    mean=s.rolling(n).mean()
    return (mean+slope*(n-1-xm)).values
def run(d, momLen, flowLen):
    h,l,c,v=d.high.values,d.low.values,d.close.values,d.volume.values
    tr=np.maximum(h-l, np.maximum(abs(h-np.r_[c[0],c[:-1]]), abs(l-np.r_[c[0],c[:-1]])))
    atr=pd.Series(tr).ewm(alpha=1/14,adjust=False).mean().values
    hh=pd.Series(h).rolling(momLen).max().values; ll=pd.Series(l).rolling(momLen).min().values
    sm=pd.Series(c).rolling(momLen).mean().values
    m=linreg_last(c-((hh+ll)/2+sm)/2, momLen)
    clv=((c-l)-(h-c))/(h-l)
    a=2/(flowLen+1)
    pv=pd.Series(v*clv).ewm(alpha=a,adjust=False).mean().values
    ve=pd.Series(v).ewm(alpha=a,adjust=False).mean().values
    press=np.where(ve>0,pv/ve,np.nan)
    ms=np.minimum(abs(m)/(1.5*atr),1); ps=np.minimum(abs(press)/0.5,1)
    score=(np.sign(m)*ms+np.sign(press)*ps)/2
    return score, c, atr
def metrics(d, score, c, atr, sel):
    out={}
    for k in (1,3):
        back=(c-np.r_[[np.nan]*k, c[:-k]])/atr
        ok=sel & ~np.isnan(score) & ~np.isnan(back)
        out[f'now{k}']=spearmanr(score[ok],back[ok])[0]
    fwd=(np.r_[c[3:],[np.nan]*3]-c)/atr
    ok=sel & ~np.isnan(score) & ~np.isnan(fwd)
    out['next3']=spearmanr(score[ok],fwd[ok])[0]
    s=np.sign(score[sel]); s=s[~np.isnan(s)]
    out['flips100']=100*np.mean(s[1:]!=s[:-1])
    # turn lag: candles after a 3-candle move of >=1.5 ATR until the score's sign agrees
    return out
import sys
for name,px,vol in [('gold','/Users/bradleywilliams/dev/xau/data/xauusd_h1.csv','/Users/bradleywilliams/dev/xau/data/volume/xauusd_h1_vol.csv.gz'),('ether','/Users/bradleywilliams/dev/xau/data/markets/ethusd_h1.csv.gz','/Users/bradleywilliams/dev/xau/data/volume/ethusd_h1_vol.csv.gz')]:
    d=load(px,vol); yr=d.t.str[:4].astype(int)
    split=2020 if name=='gold' else 2023
    print(name, len(d), d.t.iloc[0], d.t.iloc[-1], 'hold-out from', split)
    rows=[]
    for ml in (5,8,10,14,20):
        for fl in (3,5,8,10):
            sc,c,atr=run(d,ml,fl)
            a=metrics(d,sc,c,atr,(yr<split).values); b=metrics(d,sc,c,atr,(yr>=split).values)
            rows.append((ml,fl,a['now1'],a['now3'],a['flips100'],b['now1'],b['now3'],b['next3'],b['flips100']))
    df=pd.DataFrame(rows,columns=['mom','flow','in_now1','in_now3','in_flips','out_now1','out_now3','out_next3','out_flips'])
    print(df.round(3).to_string(index=False))

# --- smoothing comparison ---
import pandas as pd, numpy as np
for name,px,vol,split in [('gold','/Users/bradleywilliams/dev/xau/data/xauusd_h1.csv','/Users/bradleywilliams/dev/xau/data/volume/xauusd_h1_vol.csv.gz',2020),('ether','/Users/bradleywilliams/dev/xau/data/markets/ethusd_h1.csv.gz','/Users/bradleywilliams/dev/xau/data/volume/ethusd_h1_vol.csv.gz',2023)]:
    d=load(px,vol); yr=d.t.str[:4].astype(int).values
    rows=[]
    for ml,fl in [(20,10),(5,5),(5,3),(8,5),(8,3),(10,5)]:
        sc,c,atr=run(d,ml,fl)
        for se in (1,2,3,4,5):
            s2=pd.Series(sc).ewm(span=se,adjust=False).mean().values if se>1 else sc
            b=metrics(d,s2,c,atr,yr>=split)
            jump=np.nanmean(np.abs(np.diff(s2[yr>=split])))
            rows.append((ml,fl,se,b['now1'],b['now3'],b['next3'],b['flips100'],jump))
    df=pd.DataFrame(rows,columns=['mom','flow','smooth','now1','now3','next3','flips100','jump'])
    print(name,'(hold-out)'); print(df.round(3).to_string(index=False))
