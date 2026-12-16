"""Bound replay memory without sampling or rounding old decisions."""
import pickle
import tempfile
import pandas as pd

def extend(frame,extra):
    if not extra.index.is_unique or not frame.index.is_unique:
        raise ValueError('Duplicate decision close')
    if not frame.columns.intersection(extra.columns).empty:
        raise ValueError('Duplicate decision fields')
    out=frame.copy(deep=False)
    for col in extra:
        out[col]=extra[col]
    return out

class Prefix:
    def __init__(self):
        self.rows=0
        self.file=None

    def __enter__(self):
        return self

    def __exit__(self,*args):
        if self.file is not None:self.file.close()

    def check(self,current,save):
        # Only read the private, ephemeral handle created by this instance.
        if self.rows:
            self.file.seek(0)
            index,columns=pickle.load(self.file)
            pd.testing.assert_index_equal(index,current.index[:self.rows])
            pd.testing.assert_index_equal(columns,current.columns)
            for col in columns:
                prior=pd.Series(pickle.load(self.file),index=index,name=col)
                pd.testing.assert_series_equal(prior,current[col].iloc[:self.rows],
                    check_exact=True,check_dtype=False,check_freq=False)
        if save:
            if self.file is None:self.file=tempfile.TemporaryFile()
            self.file.seek(0)
            self.file.truncate()
            pickle.dump((current.index,current.columns),self.file,protocol=5)
            for col in current:
                pickle.dump(current[col].array,self.file,protocol=5)
            self.rows=len(current)
