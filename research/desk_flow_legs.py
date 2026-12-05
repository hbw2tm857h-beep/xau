# Lumn Desk flow, round 2 (5 Dec 2026): 640 flow designs scored against hindsight legs (zigzag of
# 3 ATR or more) on hourly gold and Ether with tick volume: share of candles on the right side of
# the leg, candles to turn after a new leg starts, sign flips per 100 candles, and the average
# change per candle. Chosen on gold 2016-19; reported on gold 2020-26 and Ether 2023-26.
# A display choice, not a trading test.

import numpy as np, pandas as pd, itertools, json
def load(px, vol):
    p=pd.read_csv(px); p.columns=[c.lower() for c in p.columns]
    tcol='time_utc' if 'time_utc' in p.columns else p.columns[0]
    p['t']=pd.to_datetime(p[tcol]).dt.strftime('%Y-%m-%d %H:%M')
    v=pd.read_csv(vol); v['t']=pd.to_datetime(v['time_utc']).dt.strftime('%Y-%m-%d %H:%M')
    d=p.merge(v[['t','volume']],on='t').dropna()
    return d[d.high>d.low].reset_index(drop=True)
def ema(x,n):
    return pd.Series(x).ewm(span=n,adjust=False).mean().values if n>1 else np.asarray(x,float)
def wma(x,n):
    w=np.arange(1,n+1,dtype=float); s=pd.Series(x)
    return s.rolling(n).apply(lambda a:(a*w).sum()/w.sum(),raw=True).values
def hma(x,n):
    if n<2: return np.asarray(x,float)
    return wma(2*wma(x,max(n//2,1))-wma(x,n),max(int(np.sqrt(n)),1))
def linreg_last(x,n):
    idx=np.arange(n); xm=idx.mean(); w=(idx-xm)/((idx-xm)**2).sum()
    s=pd.Series(x); slope=s.rolling(n).apply(lambda a:(w*a).sum(),raw=True)
    return (s.rolling(n).mean()+slope*(n-1-xm)).values
def legs(c, atr, k):
    # hindsight zigzag: direction of the leg each candle belongs to, legs of at least k ATR
    n=len(c); lab=np.zeros(n); piv=[0]; dirn=0; ext=c[0]; exti=0
    for i in range(1,n):
        if dirn>=0:
            if c[i]>ext: ext,exti=c[i],i
            elif ext-c[i]>=k*atr[i] and dirn!=-1 or (dirn==1 and ext-c[i]>=k*atr[i]):
                piv.append(exti); dirn=-1; ext,exti=c[i],i; continue
            if dirn==0 and c[i]-c[0]>=k*atr[i]: dirn=1
        if dirn==-1:
            if c[i]<ext: ext,exti=c[i],i
            elif c[i]-ext>=k*atr[i]:
                piv.append(exti); dirn=1; ext,exti=c[i],i
    piv.append(n-1)
    starts=[]
    for a,b in zip(piv[:-1],piv[1:]):
        dd=1 if c[b]>c[a] else -1
        lab[a+1:b+1]=dd; starts.append((a+1,b,dd))
    return lab, starts
def base(d):
    h,l,c,v=d.high.values,d.low.values,d.close.values,d.volume.values
    pc=np.r_[c[0],c[:-1]]
    tr=np.maximum(h-l,np.maximum(abs(h-pc),abs(l-pc)))
    atr=pd.Series(tr).ewm(alpha=1/14,adjust=False).mean().values
    clv=((c-l)-(h-c))/(h-l)
    return h,l,c,v,atr,clv
def momentum(kind,L,h,l,c,atr):
    if kind=='sqz':
        hh=pd.Series(h).rolling(L).max().values; ll=pd.Series(l).rolling(L).min().values
        m=linreg_last(c-((hh+ll)/2+pd.Series(c).rolling(L).mean().values)/2,L)
    elif kind=='roc': m=c-np.r_[[np.nan]*L,c[:-L]]
    elif kind=='macd': m=ema(c,L)-ema(c,L*3)
    elif kind=='slope':
        m=(linreg_last(c,L)-linreg_last(np.r_[np.nan,c[:-1]],L))*L
    return m/atr
def score(cfg,B):
    h,l,c,v,atr,clv=B
    kind,L,F,w,sm,smk=cfg
    m=momentum(kind,L,h,l,c,atr)
    mstr=np.minimum(np.abs(m)/np.nanpercentile(np.abs(m),80),1)*np.sign(m)
    if w<1:
        p=ema(v*clv,F)/ema(v,F); pstr=np.minimum(np.abs(p)/0.5,1)*np.sign(p)
        s=w*mstr+(1-w)*pstr
    else: s=mstr
    if sm>1: s=ema(s,sm) if smk=='ema' else hma(s,sm)
    return s
def evaluate(s, lab, starts, sel, B):
    ok=sel&~np.isnan(s)&(lab!=0)
    sg=np.sign(s)
    acc=np.mean(sg[ok]==lab[ok])
    lags=[]
    for a,b,dd in starts:
        if not sel[a] or b-a<4: continue
        seg=np.where(sg[a:b+1]==dd)[0]
        lags.append(seg[0] if len(seg) else b-a)
    x=sg[sel]; x=x[~np.isnan(x)]
    flips=100*np.mean(x[1:]!=x[:-1])
    jump=np.nanmean(np.abs(np.diff(s[sel])))
    return acc, float(np.median(lags)), flips, jump
markets=[('gold','/Users/bradleywilliams/dev/xau/data/xauusd_h1.csv','/Users/bradleywilliams/dev/xau/data/volume/xauusd_h1_vol.csv.gz'),('ether','/Users/bradleywilliams/dev/xau/data/markets/ethusd_h1.csv.gz','/Users/bradleywilliams/dev/xau/data/volume/ethusd_h1_vol.csv.gz')]
grid=[]
for kind in ('sqz','roc','macd','slope'):
    for L in (3,5,8,12,20):
        for F in (3,5,8):
            for w in (1.0,0.7,0.5,0.3):
                if w==1.0 and F!=3: continue
                for sm,smk in ((1,'ema'),(3,'ema'),(5,'ema'),(8,'ema'),(4,'hma'),(6,'hma'),(9,'hma')):
                    grid.append((kind,L,F,w,sm,smk))
cur=('sqz',5,5,0.5,5,'ema'); old=('sqz',20,10,0.5,1,'ema')
grid+= [cur, old]
res={}
for name,px,vol in markets:
    d=load(px,vol); yr=d.t.str[:4].astype(int).values; B=base(d)
    lab,starts=legs(B[2],B[4],3.0)
    sel_in=(yr<2020) if name=='gold' else np.zeros(len(yr),bool)
    sel_out=(yr>=2020) if name=='gold' else (yr>=2023)
    for cfg in grid:
        s=score(cfg,B)
        if name=='gold': res.setdefault(cfg,{})['in']=evaluate(s,lab,starts,sel_in,B)
        res.setdefault(cfg,{})[name]=evaluate(s,lab,starts,sel_out,B)
rows=[]
for cfg,r in res.items():
    rows.append(dict(kind=cfg[0],L=cfg[1],F=cfg[2],w=cfg[3],sm=cfg[4],smk=cfg[5],
        in_acc=r['in'][0],in_lag=r['in'][1],in_flips=r['in'][2],in_jump=r['in'][3],
        g_acc=r['gold'][0],g_lag=r['gold'][1],g_flips=r['gold'][2],g_jump=r['gold'][3],
        e_acc=r['ether'][0],e_lag=r['ether'][1],e_flips=r['ether'][2],e_jump=r['ether'][3]))
df=pd.DataFrame(rows); df.to_csv('flow_max.csv',index=False)
print(len(df),'configs')
