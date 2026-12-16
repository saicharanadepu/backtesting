"""Persist local research timeframe preferences independently of trade databases."""
import json
import os
import tempfile
from pathlib import Path
import streamlit as st

OPTIONS=["1M","5M","15M","30M","1H","4H","6H","12H","1D","1W"]
KEY="geometry_frames_selector"
PATH=Path.home()/".btc_intelligence_v1"/"research_timeframes.json"

def load():
    try:
        value=json.loads(PATH.read_text(encoding="utf-8"))
        if isinstance(value,list):
            return [x for x in OPTIONS if x in value]
    except (OSError,ValueError):
        pass
    return OPTIONS.copy()

def save():
    temp=None
    try:
        PATH.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=PATH.parent,delete=False) as f:
            temp=Path(f.name)
            json.dump(list(st.session_state[KEY]),f)
        os.replace(temp,PATH)
    except OSError as exc:
        st.warning("Could not save research timeframe preferences: "+str(exc))
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

def research_timeframes():
    if KEY not in st.session_state:
        st.session_state[KEY]=load()
    return st.multiselect("Research timeframes",OPTIONS,key=KEY,on_change=save)
