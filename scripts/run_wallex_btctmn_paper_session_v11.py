#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# [ATRIA-ENGINE-V11.0-BTC] Wallex BTCTMN adaptive paper scalper
import argparse, csv, os, random, signal, time
from collections import deque
from datetime import datetime
import requests

SYMBOL="BTCTMN"; CAP=12_000_000.0; POLL=0.20; TRADE_PCT=0.20; RISK_PCT=0.0005
MIN_Q=0.0001; MAX_Q=1.0
TGT_PCT=0.00002; STP_PCT=0.00004; TGT_MIN=0.000005; TGT_MAX=0.00012; STP_MIN=0.000008; STP_MAX=0.00020
MAX_HOLD=60; TTL=1.5; FAST=0.20; SLOW=0.03; GAP_PCT=0.000002; PB_PCT=0.00002
MAX_SPRD_PCT=0.00008; CD_LOSS=8.0; CD_WIN=1.0; MAX_LOSSES=3; PAUSE=30.0
ATR_N=30; ATR_T=0.9; ATR_S=1.6; FEE=0.0
CSV_T="logs/paper_trades_btctmn_v11.csv"; CSV_K="logs/paper_ticks_btctmn_v11.csv"
running=True
def _stop(s,f):
    global running; running=False
signal.signal(signal.SIGINT,_stop); signal.signal(signal.SIGTERM,_stop)
S=requests.Session(); S.headers.update({"User-Agent":"Mozilla/5.0","Accept":"application/json"})

def fetch_live():
    try:
        r=S.get(f"https://api.wallex.ir/v1/depth?symbol={SYMBOL}&_={int(time.time()*1000)}",timeout=2.5)
        res=r.json().get("result",{})
        def side(x):
            out=[]
            if isinstance(x,dict):
                for p,q in x.items():
                    try: out.append((float(p),float(q)))
                    except: pass
            elif isinstance(x,list):
                for lv in x:
                    if isinstance(lv,dict) and lv.get("price") is not None:
                        out.append((float(lv["price"]),float(lv.get("quantity",lv.get("qty",0)))))
                    elif isinstance(lv,(list,tuple)) and len(lv)>=2:
                        out.append((float(lv[0]),float(lv[1])))
            return out
        b=side(res.get("bid",[])); a=side(res.get("ask",[]))
        if b and a:
            bp,bq=max(b,key=lambda z:z[0]); ap,aq=min(a,key=lambda z:z[0])
            if bp>0 and ap>0: return bp,bq,ap,aq
    except Exception: pass
    return None,None,None,None

class Mock:
    def __init__(self,base=10_000_000_000.0):
        self.p=base; self.t=0; self.tr=1; self.tt=0
    def fetch(self):
        self.t+=1; self.tt+=1
        if self.tt>150: self.tt=0; self.tr=-self.tr
        self.p+=self.tr*(self.p*0.000002)
        w=self.t%10; o=w if w<=5 else 10-w
        bid=round(self.p+(o-2)*(self.p*0.000006))+random.choice([-1,0,0,1])*max(1000,round(self.p*0.0000001))
        return bid,5.0,bid+max(1000.0,self.p*0.000004),5.0

class Engine:
    def __init__(self,a):
        self.a=a; self.cap=a.capital; self.init=a.capital; self.peak=a.capital; self.dd=0.0
        self.in_pos=False; self.entry=0.0; self.qty=0.0; self.etime=0.0; self.high=0.0
        self.stop=0.0; self.sell=0.0; self.tgt=0.0; self.sdist=0.0
        self.buy_px=None; self.buy_t=0.0
        self.fema=None; self.sema=None; self.bid=0.0; self.ask=0.0; self.tick=0
        self.start=time.time(); self.last_t=None; self.trades=[]; self.fees=0.0
        self.spreads=deque(maxlen=5000); self.hist=deque(maxlen=ATR_N+1)
        self.cd=0.0; self.closs=0; self._csv()
    def _csv(self):
        os.makedirs("logs",exist_ok=True)
        if not os.path.exists(CSV_T):
            with open(CSV_T,"w",newline="") as f: csv.writer(f).writerow(["timestamp","outcome","entry_price","exit_price","qty","gross_pnl","fee","net_pnl","duration_s","capital","trades_total"])
        if not os.path.exists(CSV_K):
            with open(CSV_K,"w",newline="") as f: csv.writer(f).writerow(["timestamp","tick","bid","ask","spread","bid_qty","ask_qty","fast_ema","slow_ema","state","equity","trades_total"])
    def _upnl(self,b): return self.qty*(b-self.entry) if self.in_pos else 0.0
    def _atr(self):
        if len(self.hist)<5: return None
        m=[abs(self.hist[i]-self.hist[i-1]) for i in range(1,len(self.hist))]
        return sum(m)/len(m)
    def _params(self,px):
        atr=self._atr(); t=px*self.a.target_pct; s=px*self.a.stop_pct
        if atr is not None: t=atr*ATR_T; s=atr*ATR_S
        t=max(px*TGT_MIN,min(px*TGT_MAX,t)); s=max(px*STP_MIN,min(px*STP_MAX,s))
        return max(t,1.0),max(s,1.0)
    def _size(self,px,sd):
        q=min(self.cap*self.a.risk_pct/max(sd,1e-9), self.cap*self.a.trade_pct/px)
        return max(MIN_Q,min(MAX_Q,q))
    def _rec(self,out,ex,gross,dur):
        fee=(self.qty*self.entry+self.qty*ex)*self.a.fee; net=gross-fee
        self.cap+=net; self.fees+=fee; self.trades.append({"pnl":net,"duration":dur,"outcome":out})
        now=time.time()
        if net<0:
            self.closs+=1; self.cd=now+self.a.cooldown_loss
            if self.closs>=MAX_LOSSES: self.cd=now+PAUSE; self.closs=0; print(f"--> [RISK-PAUSE] pausing {PAUSE:.0f}s")
        else: self.closs=0; self.cd=now+self.a.cooldown_win
        with open(CSV_T,"a",newline="") as f:
            csv.writer(f).writerow([datetime.now().isoformat(),out,f"{self.entry:.2f}",f"{ex:.2f}",f"{self.qty:.8f}",f"{gross:.2f}",f"{fee:.2f}",f"{net:.2f}",dur,f"{self.cap:.2f}",len(self.trades)])
        return net,fee
    def _log(self,b,a,sp,bq,aq,st):
        with open(CSV_K,"a",newline="") as f:
            csv.writer(f).writerow([datetime.now().isoformat(),self.tick,f"{b:.2f}",f"{a:.2f}",f"{sp:.2f}",f"{bq:.6f}",f"{aq:.6f}",
                f"{self.fema:.2f}" if self.fema is not None else "",f"{self.sema:.2f}" if self.sema is not None else "",
                st,f"{self.cap+self._upnl(b):.2f}",len(self.trades)])
    def on_tick(self,b,bq,a,aq):
        self.tick+=1; now=time.time(); self.last_t=now; self.bid,self.ask=b,a
        sp=a-b; self.spreads.append(sp); self.hist.append(b)
        if self.fema is None: self.fema=self.sema=b
        else:
            self.fema=FAST*b+(1-FAST)*self.fema; self.sema=SLOW*b+(1-SLOW)*self.sema
        eq=self.cap+self._upnl(b)
        if eq>self.peak: self.peak=eq
        dd=(self.peak-eq)/self.peak*100 if self.peak>0 else 0
        if dd>self.dd: self.dd=dd
        ts=datetime.now().strftime("%H:%M:%S.%f")[:-3]
        gap=self.fema-self.sema
        up=gap>=b*GAP_PCT; spok=(sp<=b*self.a.max_spread_pct)
        if not self.in_pos:
            if self.buy_px is not None and (not up or not spok):
                print(f"[{self.tick:06d}] {ts} | CANCEL| trend/spread invalid"); self.buy_px=None
            if now<self.cd:
                st="COOLDOWN"; print(f"[{self.tick:06d}] {ts} | COOLD| Bid {b:,.0f} Ask {a:,.0f} | {self.cd-now:.1f}s left")
            elif not spok:
                st="SPREAD"; print(f"[{self.tick:06d}] {ts} | SPRD  | Bid {b:,.0f} Sprd {sp:,.0f} > {b*self.a.max_spread_pct:,.0f}")
            elif not up:
                st="NO_TREND"; print(f"[{self.tick:06d}] {ts} | TREND | Bid {b:,.0f} gap {gap:+,.0f} need +{b*GAP_PCT:,.0f}")
            else:
                pb=self.fema-b; mpb=b*PB_PCT
                if self.buy_px is None:
                    if -mpb<=pb<=mpb:
                        self.buy_px=b; self.buy_t=now; st="SCAN"
                        print(f"[{self.tick:06d}] {ts} | SCAN  | PLACE BUY @ {b:,.0f} (pb {pb:+,.0f})")
                    else:
                        st="WAIT_DIP"; print(f"[{self.tick:06d}] {ts} | WAIT  | Bid {b:,.0f} pb {pb:+,.0f} (waiting dip)")
                        self._log(b,a,sp,bq,aq,st); return
                if self.buy_px is not None:
                    if a<=self.buy_px:
                        fp=min(self.buy_px,a); t,s=self._params(fp)
                        self.qty=self._size(fp,s); self.entry=fp; self.etime=now; self.high=b
                        self.stop=fp-s; self.sell=fp+t; self.tgt=t; self.sdist=s; self.in_pos=True
                        self.buy_px=None; st="IN_POS"
                        print(f"--> [BUY FILLED] @ {fp:,.2f} | Qty {self.qty:.8f} BTC | Target +{t:,.0f} ({self.sell:,.0f}) | Stop -{s:,.0f} ({self.stop:,.0f})")
                    elif now-self.buy_t>=self.a.order_ttl:
                        old=self.buy_px; self.buy_px=b; self.buy_t=now; st="SCAN"
                        print(f"[{self.tick:06d}] {ts} | SCAN  | REPRICE BUY {old:,.0f} -> {b:,.0f}")
                    else:
                        st="SCAN"; print(f"[{self.tick:06d}] {ts} | SCAN  | Waiting BUY @ {self.buy_px:,.0f} (ask {a:,.0f})")
            self._log(b,a,sp,bq,aq,st); return
        el=now-self.etime; upnl=self._upnl(b)
        if b>self.high:
            self.high=b
            if self.high-self.entry>=self.tgt*0.6:
                ns=self.high-max(1.0,self.sdist*0.5)
                if ns>self.stop: self.stop=ns; print(f"--> [TRAIL] Stop raised to {self.stop:,.0f}")
        reason=None; ex=b
        if b>=self.sell: reason="TARGET"
        elif b<=self.stop: reason="TRAIL_PROFIT" if b>self.entry else "STOP_LOSS"
        elif el>=self.a.max_hold: reason="TIMEOUT"
        if reason:
            gross=self.qty*(ex-self.entry); net,fee=self._rec(reason,ex,gross,int(el))
            self.in_pos=False; self.buy_px=None; st="COOLDOWN" if now<self.cd else "SCAN"
            print(f"--> [{reason}] @ {ex:,.2f} | Gross {gross:+,.1f} | Fee {fee:,.1f} | Net {net:+,.1f} TMN | Cap {self.cap:,.0f} | Trades {len(self.trades)}")
        else:
            st="IN_POS"; print(f"[{self.tick:06d}] {ts} | IN_POS| Bid {b:,.0f} | Entry {self.entry:,.0f} SellLim {self.sell:,.0f} Stop {self.stop:,.0f} | uPnL {upnl:+,.0f}T | {el:.1f}s")
        self._log(b,a,sp,bq,aq,st)
    def summary(self):
        tr=self.trades; n=len(tr); w=[t for t in tr if t["pnl"]>0]; l=[t for t in tr if t["pnl"]<0]
        wr=len(w)/n*100 if n else 0; gp=sum(t["pnl"] for t in w); gl=abs(sum(t["pnl"] for t in l))
        net=sum(t["pnl"] for t in tr); un=self._upnl(self.bid) if self.in_pos else 0.0
        eq=self.cap+un; pf=gp/gl if gl>0 else (999.0 if gp>0 else 0.0)
        el=max(1e-9,(self.last_t or time.time())-self.start)
        asp=sum(self.spreads)/len(self.spreads) if self.spreads else 0.0
        print("\n"+"="*78); print("              [ATRIA-ENGINE-V11.0-BTC] SESSION SUMMARY"); print("="*78)
        print(f"Symbol / Mode          : {SYMBOL} / {'MOCK' if self.a.mock else 'LIVE'} / Maker-Limit")
        print(f"Session Duration       : {el:.1f}s ({el/60:.2f} min)")
        print(f"Total Ticks Processed  : {self.tick}")
        print(f"Avg Spread             : {asp:,.2f} TMN")
        print(f"Completed Trades       : {n}  ({n/(el/60):.1f} trades/min)")
        print(f"Win Rate (Net)         : {wr:.2f}% ({len(w)} W / {len(l)} L)")
        print(f"Gross Realized PnL     : {net+self.fees:+,.2f} TMN")
        print(f"Total Fees Paid        : {self.fees:,.2f} TMN")
        print(f"Net Realized PnL       : {net:+,.2f} TMN")
        if self.in_pos: print(f"Open Position          : {self.qty:.8f} BTC @ {self.entry:,.2f}\nUnrealized PnL         : {un:+,.2f} TMN")
        print(f"Final Equity (NAV)     : {eq:,.2f} TMN")
        print(f"Equity Delta           : {eq-self.init:+,.2f} TMN")
        print(f"Max Peak-to-Valley DD  : {self.dd:.3f}%")
        print(f"Profit Factor          : {pf:.2f}")
        print(f"Expectancy Per Trade   : {(net/n if n else 0.0):+,.2f} TMN")
        print(f"Avg Hold Time          : {(sum(t['duration'] for t in tr)/n if n else 0.0):.1f}s")
        print(f"Best / Worst Trade     : {max((t['pnl'] for t in tr),default=0.0):+,.2f} / {min((t['pnl'] for t in tr),default=0.0):+,.2f} TMN")
        print(f"Trades CSV             : {CSV_T}\nTicks CSV              : {CSV_K}")
        print("="*78)

def args():
    p=argparse.ArgumentParser()
    p.add_argument("--mock",action="store_true"); p.add_argument("--duration",type=float,default=0.0)
    p.add_argument("--capital",type=float,default=CAP); p.add_argument("--fee",type=float,default=FEE)
    p.add_argument("--target-pct",type=float,default=TGT_PCT); p.add_argument("--stop-pct",type=float,default=STP_PCT)
    p.add_argument("--max-hold",type=float,default=MAX_HOLD); p.add_argument("--order-ttl",type=float,default=TTL)
    p.add_argument("--poll",type=float,default=POLL); p.add_argument("--trade-pct",type=float,default=TRADE_PCT)
    p.add_argument("--risk-pct",type=float,default=RISK_PCT); p.add_argument("--max-spread-pct",type=float,default=MAX_SPRD_PCT)
    p.add_argument("--cooldown-loss",type=float,default=CD_LOSS); p.add_argument("--cooldown-win",type=float,default=CD_WIN)
    return p.parse_args()

def main():
    a=args(); e=Engine(a); feed=Mock() if a.mock else None
    print("="*78); print("[ATRIA-ENGINE-V11.0-BTC] ADAPTIVE TREND-FILTERED MICRO-SCALPER")
    print(f"Symbol: {SYMBOL} | Capital: {a.capital:,.0f} TMN | Risk/Trade: {a.risk_pct*100:.3f}% | Mode: {'MOCK' if a.mock else 'LIVE'}")
    print("Ctrl+C to stop & print summary"); print("="*78)
    try:
        while running:
            if a.duration>0 and time.time()-e.start>=a.duration: break
            b,bq,ask,aq = feed.fetch() if feed else fetch_live()
            if not b or not ask:
                print(f"[{e.tick:06d}] [FEED-SYNC] Awaiting depth snapshot..."); time.sleep(max(0.05,a.poll)); continue
            e.on_tick(b,bq,ask,aq); time.sleep(max(0.01,a.poll))
    finally: e.summary()

if __name__=="__main__": main()
