from phase2_shape_expansion import shape

def test_shapes():
    assert shape('triangle',1,(110,0),(108,.2),1,10,0)=='PASS'
    assert shape('triangle',1,(110,0),(108,-.2),1,10,0)!='PASS'
    assert shape('pennant',1,(110,-.2),(108,.2),1,10,4)=='PASS'
    assert shape('flag',1,(110,-.2),(108,-.2),1,10,4)=='PASS'
    assert shape('wedge',-1,(110,.2),(108,.5),1,10,0)=='PASS'
    assert shape('wedge',1,(110,-.5),(108,-.2),1,10,0)=='PASS'
    assert shape('flag',1,(108,-.2),(110,-.2),1,10,4)=='CROSSED_LINES'
