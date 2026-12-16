from phase30813 import run as previous
from phase30814_discovery import audit

def run(data,start,end,folder='',progress=lambda n,t,label:None):
    rec=previous(data,start,end,folder,progress)
    progress(0,1,'Independent discovery and isolated counterfactual audit')
    return audit(rec,data,start,end)
