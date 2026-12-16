def bars(m,tf):
    g=m.resample(f'{tf}min',closed='left',label='right'); return g.agg({'open':'first','high':'max','low':'min','close':'last','volume':'sum'}).loc[g.size().eq(tf)]

def __getattr__(name):
    if name.startswith('_'): raise AttributeError(name)
    import legacy_experiment
    return getattr(legacy_experiment,name)
