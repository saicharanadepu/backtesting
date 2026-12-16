"""Separate structural direction, regime and movement; no automatic truth labels."""
import io,json,zipfile
import numpy as np
import pandas as pd
from phase1_v117 import read,KEY,VERSIONS
STAGES=['Phase 1.19 separate dimensions','Phase 1.19 comparable diagnostics','Phase 1.19 stratified review']

def dimensions(d):
    d=d.sort_values(KEY).copy()
    d['structure_direction']=d.v116
    d['market_regime']=np.select([d.candidate_direction.eq('SIDEWAYS'),d.condition.eq('TRANSITION'),d.candidate_direction.isin(['UP','DOWN'])],['SIDEWAYS','TRANSITION','TRENDING'],default='UNCERTAIN')
    d['movement']=np.select([d.external_event.fillna('').str.contains('REVERSAL',case=False),d.market_regime.eq('SIDEWAYS'),d.candidate_direction.isin(['UP','DOWN']) & d.structure_direction.isin(['UP','DOWN']) & d.candidate_direction.ne(d.structure_direction),d.candidate_direction.isin(['UP','DOWN']) & d.candidate_direction.eq(d.structure_direction)],['REVERSAL_EVENT','COMPRESSION_CANDIDATE','PULLBACK_CANDIDATE','EXPANSION_CANDIDATE'],default='UNCERTAIN')
    return d

def build(frames,report,extra,progress=lambda _:None):
    progress(STAGES[0]); d=dimensions(read(extra['v118_diagnostics.csv']))
    progress(STAGES[1]); rows=[]
    for role,g in d.groupby('role'):
        for v in VERSIONS:
            eligible=g.candidate_direction.isin(['UP','DOWN']) & g[v].isin(['UP','DOWN'])
            rows.append(dict(role=role,version=v,total=len(g),comparable=int(eligible.sum()),excluded=int((~eligible).sum()),directional_agreement=g.loc[eligible,v].eq(g.loc[eligible,'candidate_direction']).mean(),independent_accuracy=None))
    progress(STAGES[2]); samples=[]
    for role,g in d.groupby('role'):
        if role=='context': samples.append(g); continue
        for _,h in g.groupby(['market_regime','changed_115_116']):
            samples.append(h.sort_values(['priority','confirmed_at'],ascending=[False,True]).head(5))
    q=pd.concat(samples).drop_duplicates(KEY); q=q[KEY+['open','high','low','close']].copy()
    for col in ['expected_structure','expected_regime','expected_movement','notes']: q[col]=''
    return {'v119_dimensions.csv':d.to_csv(index=False),'v119_comparison.csv':pd.DataFrame(rows).to_csv(index=False),'v119_review_sample.csv':q.to_csv(index=False),'v119_context.csv':d[d.role.eq('context')].to_csv(index=False),'v119_breakouts.csv':d[d.potential_unreported_break].to_csv(index=False),'v119_rejections.csv':d[d.potential_rejection].to_csv(index=False),'v119_status.json':json.dumps({'phase2_allowed':False,'independent_accuracy':None,'review_sample':len(q),'candidate_only':True,'confirmation_delay':'requires independently labeled events','unseen_validation':'pending'})}

def render(st,blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        d=read(z.read('v119_dimensions.csv')); m=read(z.read('v119_comparison.csv')); q=read(z.read('v119_review_sample.csv'))
    st.subheader('Phase 1.19 · Structure, regime and movement'); st.warning('Regime and movement are provisional candidates. Directional agreement is not accuracy; excluded states are reported.')
    st.dataframe(m); role=st.selectbox('Dimension role',d.role.unique(),key='v119_role'); g=d[d.role.eq(role)]; st.dataframe(g.groupby(['structure_direction','market_regime','movement']).size().rename('candles').reset_index()); st.dataframe(g[KEY+['close','structure_direction','market_regime','movement','external_event']].tail(100)); st.download_button('Download blind stratified review sample',q.to_csv(index=False),'v119_review_sample.csv')
