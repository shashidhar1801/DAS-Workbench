"""Independent direct-data check. No imports from the application.
Use independently decoded source, direct spectral references, and a signed
grid with a separately evaluated smoothing kernel. See source and report.
"""
import csv,hashlib,json,sys
from pathlib import Path
import numpy as np,h5py
from scipy import signal as sig,fft

def check(out,name,x,y,tol=1e-9):
    a,b=map(lambda z:np.asarray(z,float),(x,y))
    assert a.shape==b.shape,(name,a.shape,b.shape)
    err=np.linalg.norm(a-b)/max(np.linalg.norm(b),1e-24)
    ma=np.max(np.abs(a-b))
    passed=err<=tol or ma<=1e-12
    out.append(dict(test=name,n=a.size,rel_l2=float(err),max_abs=float(ma),passed=bool(passed)))
def evaluate(row,folder):
    ref=[];d=folder/row['id']/'bundle'
    m=json.loads((d/'settings.json').read_text());g=m['recording'];r=m['recipe']
    just_phase=g['profile']=='OOI';fs=g['fs'];lo=r['lo'];hi=r['hi']
    ch=np.arange(r['first'],r['stop'],r['step']);a,b=r['start'],r['end']
    with h5py.File(row['paths'][0]) as src:
        if just_phase:
            data=src['/Acquisition/Raw[0]/RawData'][ch[0]:ch[-1]+1,a:b][::r['step']]
            dx=float(src['/Acquisition'].attrs['SpatialSamplingInterval'])*r['step']
        else:
            data=src['data'][a:b,ch[0]:ch[-1]+1].T[::r['step']]
            # Header dx is per hardware ID, not per stored column. Check independently
            # using native ID increments and the optional physical coordinate table.
            ids=src['header/channels'][:].astype(float)[ch]
            delta=np.diff(ids)
            assert delta.min()==delta.max() and delta[0]>0
            dx=float(src['header/dx'][()])*delta[0]
            if 'cableSpec/sensorDistances' in src:
                np.testing.assert_allclose(src['cableSpec/sensorDistances'][:][ch],ids*float(src['header/dx'][()]),atol=1e-9,rtol=1e-12)
    assert hashlib.sha256(np.ascontiguousarray(data).tobytes()).hexdigest()==m['decoded_sha256']
    x=data.astype(float);del data
    n,t=x.shape;trace=np.nonzero(ch==r['trace'])[0][0]
    if r['time_detrend']=='linear':x=sig.detrend(x,axis=1,type='linear')
    else:x-=np.mean(x,axis=1,keepdims=True)
    if just_phase:x*=np.pi/32768.
    def maps(key,y,h):
        s=r['trim'];signal=y[:,s:t-s]
        check(ref,key+' trace',h[key+'/trace'][:],y[trace])
        check(ref,key+' RMS',h[key+'/rms'][:],np.sqrt(np.einsum('ij,ij->i',signal,signal)/signal.shape[1]))
        width=r['window'];hop=r['hop']
        idx=np.arange(width//2+1)*fs/width
        dw=np.maximum(0,np.minimum(idx+fs/(2*width),hi)-np.maximum(idx-fs/(2*width),lo))
        vals=[]
        for start in range(0,len(y),40):
            chunks=np.lib.stride_tricks.sliding_window_view(signal[start:start+40],width,axis=1)[:,::hop]
            _,p=sig.periodogram(chunks,fs,window='hann',detrend=r['detrend'],scaling='density')
            vals.append(p@dw)
        check(ref,key+' full channel × frame power',h[key+'/band_power'][:],np.concatenate(vals))
    with h5py.File(d/'numeric.h5') as h:
        check(ref,'spacing',np.diff(h['distance'][:]),np.full(n-1,dx))
        maps('raw',x,h)
        # Direct prototype conversion and two forward recursions with explicit reflected edges.
        poles=sig.iirfilter(r['order'],[lo*2/fs,hi*2/fs],btype='band',ftype='butter',output='zpk')
        sos=sig.zpk2sos(*poles);edge=3*(1+2*len(sos))
        z0=sig.sosfilt_zi(sos)[:,None,:];u=np.empty_like(x)
        for start in range(0,n,96):
            v=x[start:start+96]
            y=np.hstack((2*v[:,0,None]-v[:,edge:0:-1],v,2*v[:,-1,None]-v[:,-2:-edge-2:-1]))
            for _ in range(2):
                y=sig.sosfilt(sos,y,axis=1,zi=z0*y[None,:,0,None])[0][:,::-1]
            u[start:start+len(v)]=y[:,edge:-edge]
        maps('bp',u,h);del u
        # Negative spatial frequencies are retained. Build a direct Tukey formula.
        sample=np.minimum(np.arange(t),np.arange(t-1,-1,-1))
        taper=np.sin(np.pi*np.minimum(.5,sample/(.03*(t-1))))**2
        z=fft.rfft(x*taper,axis=1,workers=4)
        del x
        z=fft.fft(z,axis=0,workers=4,overwrite_x=True)
        k=np.fft.fftfreq(n,d=dx);f=np.fft.rfftfreq(t,d=1/fs)
        group=h['spectrum'];ik=np.argsort(k)
        check(ref,'signed k',group['wavenumber'][:],k[ik]);check(ref,'frequency',group['frequency'][:],f)
        sk,st=group.attrs['space_bin'],group.attrs['frequency_bin']
        def spectrum(key,matrix):
            rows=[]
            for j in range(0,n,sk):
                block=matrix[ik[j:j+sk]]
                if key=='power':block=abs(block)**2/(n*t)**2
                if key in group:check(ref,key+' full grid rows '+str(j),group[key][j:j+sk],block)
                rows.append(np.maximum.reduceat(block.max(axis=0),np.arange(0,len(f),st)))
            check(ref,key+' preview',group[key+'_preview'][:],np.array(rows))
        spectrum('power',z)
        if r['fk']=='Hybrid':
            # Reflect the half grid using its endpoint convention, then convolve
            # signed rows in the temporal frequency dimension.
            hard=((abs(k[:,None])>f/r['vmax'])&(abs(k[:,None])<f/r['vmin'])&(f>=lo)&(f<hi)).astype(float)
            sigma=r['sigma'];radius=int(4*sigma+.5)
            window=sig.windows.gaussian(2*radius+1,sigma);window/=sum(window)
            half=hard[:n//2+1];pad=np.pad(half,((radius,radius),(0,0)),mode='reflect')
            mid=sig.fftconvolve(pad,window[:,None],axes=0,mode='valid')
            del pad,half,hard
            smooth=sig.fftconvolve(np.pad(mid,((0,0),(radius,radius)),mode='reflect'),window[None,:],axes=1,mode='valid')
            gain=np.vstack((smooth,smooth[1:1+(n-1)//2][::-1]))
            gain[np.abs(gain)<2e-15]=0
            spectrum('gain',gain)
            z*=gain;del gain
            zz=fft.ifft(z,axis=0,workers=4,overwrite_x=True)
            y=fft.irfft(zz,n=t,axis=1,workers=4);del zz,z
            maps('fk',y,h)
    return ref
if __name__=='__main__':
    import traceback
    base=Path(sys.argv[1]);cases=json.loads((base/'config/cases.json').read_text())['cases']
    target=base/'direct';target.mkdir(exist_ok=True)
    for name in sys.argv[2:]:
        try:
            report=evaluate(next(q for q in cases if q['id']==name),base/'cases')
            (target/(name+'.json')).write_text(json.dumps(report,indent=1))
            failed=[v for v in report if not v['passed']]
            print(name,len(report),len(failed),failed[:3],flush=True)
        except Exception:
            traceback.print_exc()
            sys.exit(1)

