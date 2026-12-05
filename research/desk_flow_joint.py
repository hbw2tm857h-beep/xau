# Lumn Desk flow, round 4 (5 Dec 2026): joint search of momentum type and length, volume window,
# weighting, smoothing and dead zone; kept designs whose flips undo themselves within 5 candles no
# more than 20% of the time on gold 1h 2016-19, picked the most accurate, reported on gold 1h
# 2020-26, Ether 1h 2023-26 and gold 15m 2020-26. Needs desk_flow_legs.py beside it.
exec(open('desk_flow_legs.py').read().split('markets=[')[0])
import numpy as np, pandas as pd, itertools, sys
sys.path[:0]=['/Users/bradleywilliams/dev/xau']
def mom(kind,L,c,atr):
    if kind=='roc': return (c-np.r_[[np.nan]*L,c[:-L]])/atr
    return (ema(c,L)-ema(c,3*L))/atr
SCALE={}
def raw(B,kind,L,F,w):
    h,l,c,v,atr,clv=B
    m=mom(kind,L,c,atr); key=(kind,L)
    if key not in SCALE: SCALE[key]=np.nanpercentile(np.abs(m),80)
    ms=np.minimum(np.abs(m)/SCALE[key],1)*np.sign(m)
    if w<1 and v is not None:
        p=ema(v*clv,F)/ema(v,F); ps=np.minimum(np.abs(p)/0.5,1)*np.sign(p)
        return np.nan_to_num(w*ms+(1-w)*ps)
    return np.nan_to_num(ms)
def hyst(s,d):
    st=pd.Series(np.where(s>d,1.0,np.where(s<-d,-1.0,np.nan))).ffill().fillna(1.0).values
    return st
def ev(st,lab,starts,sel):
    ok=sel&(lab!=0); acc=np.mean(st[ok]==lab[ok]); lags=[]
    for a,b,dd in starts:
        if not sel[a] or b-a<4: continue
        seg=np.where(st[a:b+1]==dd)[0]; lags.append(seg[0] if len(seg) else b-a)
    x=st[sel]; fl=np.where(x[1:]!=x[:-1])[0]+1
    ws=sum(1 for i in fl if np.any(x[i+1:i+6]!=x[i]))/max(len(fl),1)
    return acc,float(np.median(lags)),float(np.mean(lags)),100*len(fl)/len(x),ws
def prep(d):
    B=base(d); lab,starts=legs(B[2],B[4],3.0); return B,lab,starts
g=load('/Users/bradleywilliams/dev/xau/data/xauusd_h1.csv','/Users/bradleywilliams/dev/xau/data/volume/xauusd_h1_vol.csv.gz')
gB,glab,gst=prep(g); gy=g.t.str[:4].astype(int).values
e=load('/Users/bradleywilliams/dev/xau/data/markets/ethusd_h1.csv.gz','/Users/bradleywilliams/dev/xau/data/volume/ethusd_h1_vol.csv.gz')
eB,elab,est=prep(e); ey=e.t.str[:4].astype(int).values
from aurum.data import load_m15
m=load_m15(); m=m[(m.high>m.low)&(m.t.dt.year>=2016)].reset_index(drop=True); m['volume']=np.nan
mB,mlab,mst=prep(m); my=m.t.dt.year.values; mB=(*mB[:3],None,*mB[4:])
rows=[]
for kind,L,F,w,sm,d in itertools.product(('roc','macd'),(2,3,4,5),(5,8,12),(0.5,0.7,0.85,1.0),(3,5,8,12),(0,0.05,0.1,0.15,0.2,0.25,0.3)):
    if w==1.0 and F!=8: continue
    s=ema(raw(gB,kind,L,F,w),sm); st=hyst(s,d)
    a=ev(st,glab,gst,gy<2020)
    rows.append((kind,L,F,w,sm,d)+a)
df=pd.DataFrame(rows,columns=['kind','L','F','w','sm','dead','acc','lag','lagmean','flips','ws'])
ok=df[df.ws<=0.20].sort_values(['acc','lagmean'],ascending=[False,True])
print('top in-sample (gold 1h 2016-19, whipsaw<=20%)'); print(ok.head(10).round(3).to_string(index=False))
def report(cfg,label):
    kind,L,F,w,sm,d=cfg
    out=[label]
    for name,B,lab,stt,sel in (('gold1h 20-26',gB,glab,gst,gy>=2020),('ether1h 23-26',eB,elab,est,ey>=2023),('gold15m 20-26',mB,mlab,mst,my>=2020)):
        s=ema(raw(B,kind,L,F,w),sm); a=ev(hyst(s,d),lab,stt,sel)
        out.append(f"{name}: acc {a[0]:.3f} lag {a[1]:.0f}/{a[2]:.1f} flips {a[3]:.1f} whipsaw {a[4]:.2f}")
    print(' | '.join(out))
best=tuple(ok.iloc[0][['kind','L','F','w','sm','dead']])
report(('roc',3,8,0.7,8,0.15),'CURRENT')
for i in range(5): report(tuple(ok.iloc[i][['kind','L','F','w','sm','dead']]),'#%d %s'%(i+1,tuple(ok.iloc[i][['kind','L','F','w','sm','dead']])))
print('scales',{k:round(v,3) for k,v in SCALE.items()})
