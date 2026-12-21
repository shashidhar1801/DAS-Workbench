"""Guards and independent synthetic checks for the array workspace."""
import numpy as np,pytest,h5py
from scipy import signal,ndimage
from das_workbench import array_engine as a

def grid(n=256,t=1000):
    g=dict(fs=200.,n=t,c=n,d=np.arange(n)*4.,physical=True,name='test')
    r=a.defaults(g)
    r.update(stop=n,end=t,trace=6,bandpass=True,fk='Hybrid',lo=14,hi=28,l0=7,l1=14,h0=28,h1=35,sigma=1.)
    return g,r
@pytest.mark.parametrize('mode',['none','constant','linear'])
@pytest.mark.parametrize('width',[73,200,291])
def test_psd(mode,width):
    v=np.random.default_rng(52).normal(size=(2,700))+np.linspace(-4,6,700)
    actual=a.powers(v,200,width,13,mode)
    for i,j in [(0,0),(1,-1)]:
        q=np.lib.stride_tricks.sliding_window_view(v[i],width)[::13][j]
        ref=signal.periodogram(q,fs=200.,window='hann',detrend=mode if mode!='none' else False)[1]
        np.testing.assert_allclose(actual[i,j],ref,atol=1e-13,rtol=1e-11)
@pytest.mark.parametrize('n,t,sigma',[(256,1000,0),(255,999,1.5),(256,999,2.0),(257,1000,40)])
def test_fk_direct_complex(tmp_path,n,t,sigma):
    g,r=grid(n,t);r.update(sigma=sigma,full_fk=True)
    x=np.sin(2*np.pi*(18*np.arange(t)/200-10*np.arange(n)[:,None]/n))
    with h5py.File(tmp_path/'test.h5','w') as h:
        u=a.transform(x,g,r,a.plan(g,r),h,lambda m:None)
        z=np.fft.fft2(x*signal.windows.tukey(t,alpha=.03))
        f=np.fft.rfftfreq(t,1/200)
        k=np.arange(n//2+1)[:,None]/(4*n)
        m=((f>=14)&(f<28)&(k>f/5000)&(k<f/1400)).astype(float)
        if sigma:m=ndimage.gaussian_filter(m,sigma,mode='mirror')
        m=m[np.abs(np.rint(np.fft.fftfreq(n)*n)).astype(int)]
        ref=np.fft.ifft2(z*m[:,np.abs(np.rint(np.fft.fftfreq(t)*t)).astype(int)]).real
        np.testing.assert_allclose(u,ref,atol=1e-12)
        np.testing.assert_allclose(h['spectrum/gain'][:],np.fft.fftshift(m,axes=0),atol=1e-13)
        peak=np.unravel_index(np.argmax(h['spectrum/power'][:]),h['spectrum/power'].shape)
        assert h['spectrum/wavenumber'][peak[0]]<0
        if not sigma:assert np.linalg.norm(u)>.9*np.linalg.norm(x)
@pytest.mark.parametrize('change',[dict(vmin=10),dict(trim=500),dict(first=16),dict(hop=0),dict(l1=15),dict(h1=120),dict(sigma=-1),dict(order=0),dict(budget=0),dict(detrend='unavailable')])
def test_gate(change):
    g,r=grid();r.update(change)
    with pytest.raises(ValueError):a.plan(g,r)
def test_bad_coordinate():
    g,r=grid();g['d'][40]+=.01
    with pytest.raises(ValueError,match='Nonuniform'):a.plan(g,r)
    g['physical']=False
    with pytest.raises(ValueError,match='verified'):a.plan(g,r)
def test_single_trace_map():
    g,r=grid();r.update(fk='Off',first=6,stop=7,trace=6)
    assert a.plan(g,r)['channels']==1

