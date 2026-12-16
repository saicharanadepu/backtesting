from phase30814 import run as previous
from phase30815_profit import replay

def run(data,start,end,folder='',progress=lambda n,t,label:None):
    rec=previous(data,start,end,folder,progress)
    progress(0,1,'Adaptive profit reversal exit audit')
    return replay(rec,data)
