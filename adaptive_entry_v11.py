"""Experimental adaptive policy; thresholds are hypotheses, not validated."""
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries, swing_structure_context
from common_pattern_confirmations import PatternConfirmations

def adaptive_entries(frame,found,rvol_min=1.2,body_min=.5,momentum_min=.25,regime_policy=False,execution_policy=False,buffer=.25,max_risk=float('inf'),nearest=False,rr=2.,simulation_cache=None, filter_mode='control', start_at=None, direction=1, lookback=20, depth=.1, age=5, breakout_buffer=0., gate='all', experiment='control', quality_family=None, quality_rule='none', strict_experiment=False, adaptive_regime=False, sweep_structure=False):
    if "volume" not in frame: raise ValueError("Volume required")
    t=frame.timestamp.to_numpy()
    o,h,l,c,v=(frame[k].to_numpy(float) for k in ("open","high","low","close","volume"))
    prev=np.r_[c[:1],c[:-1]]
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).shift(1).rolling(14).mean().to_numpy()
    prior=pd.Series(v).shift(1).rolling(20).median().to_numpy()
    fast=pd.Series(c).ewm(span=20,adjust=False,min_periods=20).mean().to_numpy()
    slow=pd.Series(c).ewm(span=50,adjust=False,min_periods=50).mean().to_numpy()
    # Simulate once, rather than rebuilding full candle arrays per formation.
    indexed=found.reset_index(drop=True).copy()
    indexed["pattern"]=[str(i) for i in range(len(indexed))]
    key=(buffer,max_risk,nearest,rr,sweep_structure)
    # Caller owns a cache restricted to one immutable frame and formation set.
    if simulation_cache is not None and key in simulation_cache:
        groups=simulation_cache[key]
    else:
        candidates=simulate_entries(frame,indexed,buffer=buffer,max_risk=max_risk,nearest=nearest,rr=rr,sweep_stop=sweep_structure)
        groups={k:g for k,g in candidates.groupby(["pattern","method","signal_at","side"])}
        if simulation_cache is not None:
            simulation_cache.clear()
            simulation_cache[key]=groups
    confirmations=PatternConfirmations(h,l,c,atr,lookback)
    swing_context=swing_structure_context(frame)
    from entry_quality_v11 import quality_features, quality_pass
    ledgers=[]; decisions=[]
    for formation_id,f in enumerate(found.to_dict("records")):
        events=[("Early",f["detected_at"],f["side"]),("Breakout",f["breakout_at"],f["breakout_side"]),("Retest",f["retest_at"],f["breakout_side"])]
        if regime_policy:
            events += [("Strong Breakout",f["breakout_at"],f["breakout_side"]),("Strong Retest",f["strong_retest_at"],f["breakout_side"])]
        events=sorted((e for e in events if pd.notna(e[1]) and pd.notna(e[2]) and e[2] in (-1,1) and e[1]>=f["detected_at"]),key=lambda e:e[1])
        for method,ts,side in events:
            if side!=direction: continue
            i=int(np.searchsorted(t,ts))
            if i<3 or i>=len(t)-1 or t[i]!=ts or not np.isfinite(atr[i]) or atr[i]<=0 or not np.isfinite(prior[i]) or prior[i]<=0: continue
            rv=v[i]/prior[i]; body=side*(c[i]-o[i])/max(h[i]-l[i],1e-12)
            momentum=side*(c[i]-c[i-3])/atr[i]
            rejection=(c[i]-l[i] if side==1 else h[i]-c[i])/max(h[i]-l[i],1e-12)
            structure=(rejection>=.7 if method=="Early" else body>=body_min)
            if method in ("Retest","Strong Retest"):
                b=int(np.searchsorted(t,f["breakout_at"])) if pd.notna(f["breakout_at"]) else -1
                if b<0 or b>=i or t[b]!=f["breakout_at"]:
                    structure=False
                else:
                    # Breakout candle close is a proxy for the reclaimed level.
                    level=c[b]
                    touch=(l[i]<=level+.25*atr[i] if side==1 else h[i]>=level-.25*atr[i])
                    hold=side*(c[i]-level)>=0
                    pullback=v[b+1:i]
                    contraction=len(pullback)>0 and np.median(pullback)<v[b]
                    structure=structure and touch and hold and contraction
            base_ok=structure and rv>=rvol_min and momentum>=momentum_min
            accepted=base_ok
            allowed=True
            regime="unknown" if not np.isfinite(slow[i]) else "uptrend" if fast[i]-slow[i]>.25*atr[i] else "downtrend" if slow[i]-fast[i]>.25*atr[i] else "sideways"
            if regime_policy:
                aligned=(regime=="uptrend" and side==1) or (regime=="downtrend" and side==-1)
                allowed=(aligned and method=="Strong Breakout") or (regime=="sideways" and method=="Strong Retest") or (aligned and method=="Early" and rejection>=.85 and rv>=1.5)
                accepted=accepted and allowed
            if start_at is not None and ts<start_at: continue
            # Recent sweep/reclaim proxy, using only closed candles.
            sweep=confirmations.sweep(i,side,depth,age)
            displacement=side*(c[i]-o[i])/atr[i]>=.6 and body>=.6
            volume_ok=rv>=1.5
            # Prior range break proxy, not a confirmed swing BOS.
            structure_ok=confirmations.breakout(i,side,breakout_buffer)
            checks={"sweep":sweep,"displacement":displacement,"volume":volume_ok,"structure":structure_ok}
            passed=all(checks.values()) if filter_mode=="combined" else True if filter_mode=="control" else checks[filter_mode]
            # Reuse the original three-bar confirmed swing analyzer.
            swing=swing_context.iloc[i]
            level=swing.swing_high if side==1 else swing.swing_low
            directional_events=("BULL_BOS","BULL_CHOCH","UP_BREAK") if side==1 else ("BEAR_BOS","BEAR_CHOCH","DOWN_BREAK")
            swing_break=bool(swing.structure_event in directional_events and np.isfinite(level) and side*(c[i]-level)>breakout_buffer*atr[i])
            early_ok=sweep and rejection>=.85 and rv>=1.5 and momentum>=max(momentum_min,.5)
            breakout_ok=swing_break and displacement and volume_ok
            retest_ok=structure and momentum>=max(momentum_min,.5) and body>=.6
            family="early" if method=="Early" else "retest" if "Retest" in method else "breakout"
            method_ok={"early":early_ok,"breakout":breakout_ok,"retest":retest_ok}[family]
            gate_ok=gate not in ("all",family) or method_ok
            checks.update(swing_structure=swing.swing_structure,structure_event=swing.structure_event,structure_scenario=swing.structure_scenario,swing_break=swing_break,early_gate=early_ok,breakout_gate=breakout_ok,retest_gate=retest_ok)
            if experiment=="early_reclaim" and family=="early":
                allowed=regime!="unknown" and early_ok
                passed=True
            elif experiment=="trend_retest" and family=="retest":
                allowed=regime!="unknown" and (regime=="sideways" or aligned) and retest_ok
            elif experiment=="breakout_context" and family=="breakout":
                allowed=regime!="unknown" and aligned and displacement and volume_ok and (swing_break or swing.swing_structure==("BULL" if side==1 else "BEAR"))
                passed=True
            if adaptive_regime:
                aligned=(regime=="uptrend" and side==1) or (regime=="downtrend" and side==-1)
                allowed=(aligned and (breakout_ok or retest_ok or early_ok)) or (regime=="sideways" and (early_ok or retest_ok)) or (regime!="unknown" and regime!="sideways" and not aligned and sweep and swing_break and displacement and volume_ok)
            accepted=base_ok and allowed and passed and gate_ok
            checks.update(base_ok=base_ok,regime_allowed=allowed,legacy_filter_pass=passed,method_gate_pass=gate_ok,rejection_strength=rejection,experiment=experiment)
            ledger=groups.get((str(formation_id),method,ts,side))
            quality=quality_features(i,side,h,l,c,atr,confirmations,swing,ledger,age)
            quality.update(sweep_confirmed=bool(sweep),structure_shift=bool(swing_break),displacement_volume=bool(displacement and volume_ok),retest_confirmed=bool(retest_ok and family=="retest"))
            sweep_age=quality["sweep_age"]
            quality["sweep_to_signal_bars"]=sweep_age
            quality["sweep_to_entry_bars"]=sweep_age+1 if np.isfinite(sweep_age) else np.nan
            quality["pre_entry_move_atr"]=side*(o[i+1]-c[i-int(sweep_age)])/atr[i] if np.isfinite(sweep_age) else np.nan
            quality["entry_gap_atr"]=side*(o[i+1]-c[i])/atr[i]
            quality["extended_entry"]=bool(quality["pre_entry_move_atr"]>1.5)
            rule=quality_rule.get(family,"none") if isinstance(quality_rule,dict) else quality_rule
            active=quality_family==family or (quality_family=="combined" and family in ("early","breakout","retest"))
            quality_ok=not active or all(quality_pass(quality,x) for x in (rule if isinstance(rule,list) else [rule]))
            if active and family=="early" and not strict_experiment:
                accepted=base_ok and early_ok and regime!="unknown"
            if sweep_structure:
                from sweep_structure_research import confirmed_sweep
                actual=confirmed_sweep(h,l,c,atr,i,side)
                quality["confirmed_pivot_sweep"]=actual is not None
                if actual is not None:
                    quality["pivot_sweep_age"]=i-actual["sweep_index"]
                    quality["pivot_sweep_depth_atr"]=actual["depth_atr"]
                    quality["pivot_sweep_reclaim_atr"]=actual["reclaim_atr"]
                    if family=="early":
                        accepted=bool(rejection>=.7 and rv>=1.2 and momentum>=.25)
            accepted=accepted and quality_ok
            checks.update(quality,quality_pass=quality_ok,quality_family=quality_family,quality_rule=rule,liquidity_unknown=not np.isfinite(quality["liquidity_room_r"]))
            reason="Confirmed structure, volume and momentum" if accepted else ("Wait for next confirmed event: "+family if not gate_ok else "Confirmation threshold not met")
            if accepted and (ledger is None or ledger.empty):
                accepted=False
                reason="No executable candidate: structure or risk constraint"
            decisions.append(dict(formation_id=formation_id,regime=regime,pattern=f["pattern"],signal_at=ts,side=side,method=method,rvol=rv,body=body,momentum=momentum,accepted=accepted,reason=reason if passed else "V5 filter rejected: "+filter_mode,filter_mode=filter_mode,gate=gate,**checks))
            if not accepted:
                if ledger is not None and not ledger.empty:
                    hypothetical=ledger.iloc[0]
                    decisions[-1].update(shadow_net_r=hypothetical.get("net_r"),shadow_status=hypothetical.get("status"),shadow_entry=hypothetical.get("entry"),shadow_sl=hypothetical.get("sl"),shadow_tp=hypothetical.get("tp"),shadow_exit_at=hypothetical.get("exit_at"))
                continue
            ledger=groups.get((str(formation_id),method,ts,side))
            if ledger is None or ledger.empty: continue
            ledger=ledger.copy()
            ledger["formation_id"]=formation_id
            ledger["pattern"]=f["pattern"]
            ledger["selected_method"]=method
            ledger["method"]="Adaptive V11"
            for name,value in quality.items(): ledger[name]=value
            ledger["regime"]=regime
            ledger["entry_family"]=family
            ledgers.append(ledger)
            break
    trades=pd.concat(ledgers,ignore_index=True) if ledgers else pd.DataFrame()
    if execution_policy:
        from trade_execution_policy import enforce
        trades,audit=enforce(trades)
        if not audit.empty:
            decisions.extend(audit.to_dict("records"))
    return trades,pd.DataFrame(decisions)
