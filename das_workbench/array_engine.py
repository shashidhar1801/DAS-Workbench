"""Interactive array work. CPU double precision. Existing analysis recipes are separate."""
from __future__ import annotations
import sys, os, time, math, json, hashlib, csv, shutil, tempfile
from pathlib import Path
import numpy as np
import scipy
from scipy import signal, fft, ndimage
import h5py
from . import __version__, adapter, native
from .contracts import atomic_json, read_json, file_hash, iso, jsonable, digest

SCHEMA = 'array-1'
MODES = ('none','constant','linear')
class Stopped(Exception): pass

def require(condition, message):
    if not condition:
        raise ValueError(message)

def inspect_files(paths):
    paths=[Path(p).resolve() for p in paths]
    require(paths,'Choose a recording.')
    if adapter.probe(paths[0]):
        roots={'array':str(Path(os.path.commonpath([p.parent for p in paths])))}
        runs,conflicts=adapter.group_runs([adapter.read_metadata(p,'array',roots['array']) for p in paths])
        require(len(runs)==1 and not conflicts,'Select one continuous acquisition. A gap, overlap or metadata change was found.')
        run=runs[0];s=run.first
        require(s.spacing_m and s.spacing_m>0 and s.start_locus is not None,'OOI channel spacing or origin is unknown.')
        note='Phase retained in radians. No conversion to strain or pressure.' if s.phase_scale else 'Unknown phase scale. Native counts retained.'
        return dict(paths=[str(adapter.assert_signature(f,roots)) for f in run.files],run=run,roots=roots,
                    groups=[dict(name='Processed phase' if s.phase_scale else 'Raw counts',profile='OOI',n=run.n,c=s.channels,
                    fs=float(s.rate),unit='rad' if s.phase_scale else 'counts',origin=iso(run.start_us),
                    coord='Along fibre (m)',physical=True,d=(np.arange(s.channels)+s.start_locus)*s.spacing_m,
                    note=note,gauge=s.gauge_m,clock='UTC',quantity='Processed phase' if s.phase_scale else 'Raw counts')])
    require(len(paths)==1,'Open one native event file at a time.')
    signals=native.open_recording(paths[0])
    groups=[]
    for s in signals:
        label,values=next(iter(s.coordinates.items()))
        groups.append(dict(name=s.group,profile=s.profile,n=s.n,c=s.c,fs=s.fs,unit=s.unit,origin=s.origin,
            coord=label,d=np.asarray(values,dtype=float),physical=label.endswith('(m)'),quantity=s.quantity,
            note=str(s.metadata.get('findings',''))+' '+str(s.calibration),clock=s.clock,
            gauge=s.metadata.get('gauge_m',s.metadata.get('gaugeLength')),source_sha=s.source.get('sha256')))
    return dict(paths=list(map(str,paths)),signals=signals,groups=groups)

def identity(desc):
    return [dict(name=Path(p).name,bytes=Path(p).stat().st_size,mtime_ns=Path(p).stat().st_mtime_ns) for p in desc['paths']]

def defaults(g):
    fs,c,n=g['fs'],g['c'],g['n']
    low,high=.10*fs,.20*fs
    return dict(schema=SCHEMA,group=g['name'],first=0,stop=min(128,c),step=1,trace=min(128,c)//2,
        start=0,end=min(n,round(30*fs)),window=min(round(fs),n),hop=max(1,round(.5*fs)),trim=0,
        lo=low,hi=high,l0=low*.5,l1=low,h0=high,h1=high+low*.5,order=4,bandpass=False,
        time_detrend='constant',detrend='constant',fk='Off',vmin=1400.,vmax=5000.,sigma=2.,width=1000. if g['physical'] else 16.,
        budget=25.,origin=None,full_fk=False)

def preset(g,label):
    r=defaults(g);fs=g['fs'];prof=g['profile']
    if label=='OOI':
        require(prof=='OOI' and fs==200 and g['c']==32600 and g['unit']=='rad' and abs(g['d'][5876]-11998.23)<.1,
                'North preset requires the verified 200 Hz geometry and phase scale.')
        r.update(first=5876,stop=32322,step=2,trace=13760,end=12000,lo=14,hi=28,l0=7,l1=14,h0=28,h1=35,
                 order=8,bandpass=True,fk='Hybrid',sigma=40.,width=1000.,origin=12000.,trim=400)
    elif label.startswith('Med'):
        require(g.get('source_sha')==native.DOCUMENTED_SOURCES['medsea'][1],'Choose the documented Mediterranean example.')
        r.update(first=748,stop=13000,trace=8663,end=727,window=73 if label=='Med1' else 291,hop=7,
                 lo=14,hi=24,l0=8,l1=13,h0=25,h1=30,bandpass=True)
    elif label=='Svalbard':
        require(g.get('source_sha')==native.DOCUMENTED_SOURCES['svalbard'][1],'Choose the documented Svalbard example.')
        r.update(first=0,stop=2000,trace=1999,start=25806,end=77419,window=1290,hop=129,
                 lo=30,hi=60,l0=15,l1=30,h0=60,h1=75,bandpass=True,width=250.)
    elif label=='Trondheim':
        require(g.get('source_sha')==native.DOCUMENTED_SOURCES['trondheim'][1],'Choose the documented Trondheim recording.')
        r.update(first=64,stop=10500,trace=500,end=5682,lo=20,hi=90,l0=5,l1=20,h0=90,h1=145,
                 window=568,hop=57,bandpass=True)
    elif label=='Lake':
        require(g.get('source_sha')==native.LAKE_PUBLICATION_SHA256,'Choose the documented Lake Zurich recording.')
        das=g['name']=='/DAS'
        r.update(first=0,stop=g['c'],trace=820 if das else 0,start=50 if das else 393007,end=150050 if das else 1893007,
                 lo=100,hi=2000,l0=20,l1=100,h0=2000,h1=2400,window=500 if das else 5000,hop=250 if das else 2500,
                 bandpass=True,width=16 if das else 1)
    elif label!='Default':raise ValueError('Unknown preset')
    return r

def plan(g,r):
    require(r.get('group')==g['name'] and r.get('schema')==SCHEMA,'Check the selected stream and settings version.')
    for k in ('first','stop','step','trace','start','end','window','hop','order','trim'):
        require(type(r[k]) is int,k+' must be an integer.')
    require(all(np.isfinite(r[k]) for k in ('lo','hi','l0','l1','h0','h1','width','budget','vmin','vmax','sigma')),'Use finite values.')
    require(0<=r['first']<r['stop']<=g['c'] and r['step']>=1,'Channel indices must be in range. Stop is exclusive.')
    ch=range(r['first'],r['stop'],r['step'])
    require(r['trace'] in ch,'The trace must be a selected channel on the stride grid.')
    require(0<=r['start']<r['end']<=g['n'],'Choose a valid sample interval, with an exclusive end.')
    n=r['end']-r['start'];nc=len(ch);w=r['window'];trim=r['trim'];fs=g['fs']
    require(0<=trim and 8<=w<=n-2*trim and 1<=r['hop']<=w,'Fit at least one full window between the edge cuts. Hop must be 1 to window length.')
    require(r['time_detrend'] in MODES and r['detrend'] in MODES and r['fk'] in ('Off','Spectrum','Hybrid'),'Invalid analysis mode.')
    require(0<=r['l0']<r['l1']<=r['lo']<r['hi']<=r['h0']<r['h1']<=fs/2+1e-9,
            'Set the lower reference, target and upper reference in increasing order within Nyquist, with no overlap.')
    require(min(r['l1']-r['l0'],r['h1']-r['h0'],r['hi']-r['lo'])>=fs/w-1e-10,'Each band must span at least one frequency bin. Increase window length.')
    require(not r['bandpass'] or 0<r['lo']<r['hi']<fs/2,'Bandpass cutoffs must lie strictly between zero and Nyquist.')
    require(1<=r['order']<=12 and (not r['bandpass'] or n>3*(2*r['order']+1)),'Bandpass requires order 1–12 and enough samples for reflection padding.')
    require(r['width']>0 and 0<r['budget']<=100,'Check section width and review percentage.')
    d=g['d'][ch.start:ch.stop:ch.step]
    require(np.isfinite(d).all() and (nc==1 or (np.diff(d)>0).all()),'A strictly increasing finite coordinate axis is required.')
    dx=float((d[-1]-d[0])/(nc-1)) if nc>1 else None
    err=None
    if dx:
        err=float(np.max(np.abs(d-(d[0]+dx*np.arange(nc)))))
    if r['fk']!='Off':
        require(g['physical'] and nc>=8,'f–k requires at least eight channels with verified distances in metres.')
        require(err<dx*1e-6,'f–k blocked. Nonuniform distances or missing channels. No spatial interpolation is applied.')
        if r['fk']=='Hybrid':
            require(0<r['vmin']<r['vmax'] and 0<=r['sigma']<=80,'Use increasing positive speeds and smoothing from 0 to 80 bins.')
            require(r['hi']/r['vmin']<.5/dx,'Spatial alias risk. Reduce the channel step or high frequency, or raise the lower apparent speed.')
            require(r['hi']/r['vmin']>1/(nc*dx),'Aperture too short to resolve the selected speed band.')
    origin=d[0] if r['origin'] is None else r['origin']
    require(np.isfinite(origin) and d[0]<=origin<=d[-1], 'Section origin must be within the selected cable.')
    nf=(n-2*trim-w)//r['hop']+1
    variants=1+int(r['bandpass'])+int(r['fk']=='Hybrid')
    fk=r['fk']!='Off'
    # Peak memory includes input, branch, transform workspace, map products and tile temporaries.
    peak=int(1024*2**20+nc*n*(81 if fk else 32)+nc*nf*24+variants*w*32+max(0,n-2000000)*96)
    output=int(8*(variants*(nc*nf+nf*(w//2+1)+n+2_000_000)+
              (nc*(n//2+1)*2 if fk and r['full_fk'] else 2_000_000))+16*2**20)
    require(n<=8_000_000 and (not fk or n<=500000) and peak<=32*2**30 and nc*nf<=50_000_000 and nf*(w//2+1)<=12_000_000 and w<=500000,
            f'Estimated peak {peak/2**30:.1f} GiB. Reduce channels or duration, or increase hop. No settings changed.')
    return dict(channels=nc,samples=n,frames=nf,df=fs/w,dx=dx,residual_m=err if g['physical'] else None,
                peak=peak,output=output,origin=float(origin),duration=n/fs,nyquist=fs/2,
                k_nyquist=.5/dx if fk else None,dk=1/(nc*dx) if fk else None)

def read_array(desc,g,r,ch,check):
    a,b=r['start'],r['end'];n=b-a
    x=np.empty((len(ch),n),float);h=hashlib.sha256()
    if 'run' in desc:
        run=desc['run'];reader=adapter.RunReader(run,desc['roots'],strict=True)
    else:
        s=next(s for s in desc['signals'] if s.group==g['name'])
    bs=max(1,min(1024,8_000_000//n))
    for j in range(0,len(ch),bs):
        check(f'Reading channels {j+1:,}–{min(j+bs,len(ch)):,} of {len(ch):,}')
        ids=ch[j:j+bs]
        if 'run' in desc:
            # Dense hyperslabs avoid point-selection overhead on compressed files.
            if ids[-1]-ids[0]+1<=max(1,32_000_000//n) and r['step']<=4:
                z,ok,_=reader.read(list(range(ids[0],ids[-1]+1)),a,b)
                z=z[::r['step']]
            else:
                z,ok,_=reader.read(ids.tolist(),a,b)
            require(ok.all(),'OOI status flags invalidate this selection. Filtering across flagged samples is blocked.')
            require(z.min()>-2147483648 and z.max()<2147483647,'Integer extrema in OOI input. Inspect source quality first.')
        else:
            z=s.read(a,b,ids).T
            if s.profile=='lake-hdf5-2' and s.group=='/DAS':
                require(not np.any((z==-32768)|(z==32767)),'Extreme DAS codes found. Exclude the suspect samples before array analysis.')
        require(np.isfinite(z).all(),'Nonfinite input. Select a continuous valid interval before filtering.')
        x[j:j+len(ids)]=z;h.update(np.ascontiguousarray(z).tobytes())
    if 'run' in desc:reader.close()
    return x,h.hexdigest()

def integration(f,a,b):
    step=f[1]
    return np.clip(np.minimum(f+step*.5,b)-np.maximum(f-step*.5,a),0,None)

def powers(v,fs,n,hop,mode):
    """Complete periodic Hann frames. No temporal averaging of the map."""
    a=np.lib.stride_tricks.sliding_window_view(v,n,axis=1)[:,::hop]
    if mode!='none':
        a=a-a.mean(2,keepdims=True)
        if mode=='linear':
            t=np.arange(n)-(n-1)/2
            a-=((a@t)/(t@t))[:,:,None]*t
    w=signal.windows.hann(n,sym=False)
    q=np.abs(fft.rfft(a*w,axis=2,workers=4))**2
    q*=2/(fs*(w@w));q[:,:,0]*=.5
    if n%2==0:q[:,:,-1]*=.5
    return q

def smooth_mask(nx,nt,dx,fs,r):
    f=fft.rfftfreq(nt,1/fs)
    k=np.arange(nx//2+1)/(nx*dx)
    # Outside the finite Gaussian kernel support the exact gain is zero.
    radius=int(4*r['sigma']+.5)
    nfreq=len(f);nk=len(k)
    start=max(0,int(np.searchsorted(f,r['lo']))-radius-1)
    stop=min(nfreq,int(np.searchsorted(f,r['hi']))+radius+1)
    top=min(nk,int(np.searchsorted(k,r['hi']/r['vmin']))+radius+1)
    f=f[start:stop];k=k[:top]
    m=((f>=r['lo'])&(f<r['hi'])&(k[:,None]>f/r['vmax'])&(k[:,None]<f/r['vmin'])).astype(float)
    require(m.any(),'No resolvable bins inside the speed and frequency band. Increase the aperture or duration.')
    if r['sigma']>0:
        ndimage.gaussian_filter(m,r['sigma'],mode='mirror',output=m,truncate=4)
    out=np.zeros((nk,nfreq));out[:top,start:stop]=m
    return out

def transform(x,g,r,p,h,check):
    n,t=x.shape;dx=p['dx'];fs=g['fs']
    check('Applying the 3% temporal Tukey taper and computing the two-dimensional transform…')
    z=fft.rfft2(x*signal.windows.tukey(t,.03),workers=6)
    hybrid=r['fk']=='Hybrid'
    mask=smooth_mask(n,t,dx,fs,r) if hybrid else None
    f=fft.rfftfreq(t,1/fs);ks=fft.fftshift(fft.fftfreq(n,dx))
    ids=fft.fftshift(np.arange(n))
    group=h.create_group('spectrum')
    # Separate preview from optional full grid. Retain the strongest cell per displayed bin.
    ds=max(1,math.ceil(n/1100));dt=max(1,math.ceil(len(f)/1100))
    group.attrs.update(space_bin=ds,frequency_bin=dt,scale='abs(FFT/(channels*samples))^2',taper='Tukey temporal alpha 0.03')
    group['frequency']=f;group['wavenumber']=ks
    out={}
    for name in (['power','gain'] if hybrid else ['power']):
        out[name]=group.create_dataset(name+'_preview',(math.ceil(n/ds),math.ceil(len(f)/dt)),dtype='f8')
        if r['full_fk']:group.create_dataset(name,(n,len(f)),dtype='f8',chunks=True)
    block=ds*max(1,min(512,2000000//len(f))//ds)
    for start in range(0,n,block):
        check('Mapping signed spatial frequencies…')
        ix=ids[start:start+block]
        a=z[ix];power=np.abs(a/(n*t))**2
        fields={'power':power}
        if hybrid:
            gain=mask[np.minimum(ix,n-ix)]
            fields['gain']=gain
            z[ix]=a*gain
        for key,v in fields.items():
            if r['full_fk']:group[key][start:start+len(ix)]=v
            out[key][start//ds:start//ds+math.ceil(len(ix)/ds)]=np.maximum.reduceat(
                np.maximum.reduceat(v,np.arange(0,len(f),dt),axis=1),np.arange(0,len(ix),ds),axis=0)
    if not hybrid:return None
    check('Reconstructing hybrid waveform…')
    return fft.irfft2(z,s=x.shape,workers=6)

def paired(path,g,r,p,desc,channel,h):
    """Read paired North arrival picks in the public OOI association format."""
    from datetime import datetime,timezone
    require(g['profile']=='OOI' and g['fs']==200 and g['unit']=='rad' and g['c']==32600 and
            abs(g['d'][5876]-11998.23)<.1,'Paired arrivals require the 200 Hz OOI North phase profile.')
    require(r['lo']==14 and r['hi']==28 and r['detrend']=='constant','Paired contrast uses 14–28 Hz and constant frame detrending.')
    require(desc['run'].first.acquisition_id=='ca9a4692-8cd0-4409-a8bf-da325a3f0539','Catalogue is restricted to the reviewed North acquisition.')
    require(Path(path).stat().st_size<128*2**20,'Choose one Baseline association file.')
    source=file_hash(path)
    with h5py.File(path,'r') as f:
        md=f['metadata/north'].attrs
        require(float(md['fs'])==200 and abs(float(md['dx'])-g['d'][1])<1e-6 and
                list(md['selected_channels'])==[5876,32322,2] and list(md['data_shape'])==[13223,14000],
                'Association grid does not match North.')
        ref=datetime.strptime(native.text(md['fileBeginTimeUTC']),'%Y-%m-%d_%H:%M:%S').replace(tzinfo=timezone.utc)
        origin=int(ref.timestamp())*1000000+25000
        delta=desc['run'].start_us+r['start']*5000-origin
        require(delta%5000==0 and 0<=delta//5000<=14000-p['samples'],'Catalogue time does not cover this selection. Check start, end and date.')
        items=[];labels=[]
        for kind in ('hf','lf'):
            for item,a in f['assoc_pair/north/'+kind].items():
                require(a.ndim==2 and a.shape[0]==2 and a.shape[1]<=13223 and a.dtype.kind in 'iu' and len(labels)<100,'Unexpected pick array.')
                pos,t=a[:].astype('i8')
                require(((pos>=0)&(pos<13223)&(t>=0)&(t<14000)).all(),'Invalid catalogue pick.')
                ii=5876+2*pos-r['first']
                ok=(ii>=0)&(ii%r['step']==0)&(ii//r['step']<len(channel))
                items.append(np.column_stack((ii[ok]//r['step'],t[ok]-delta//5000,np.full(ok.sum(),len(labels)))))
                labels.append(kind+'_'+item)
    require(items,'No paired North items found.')
    i,t,events=np.vstack(items).T
    good=(t>=r['trim'])&(t<p['samples']-r['trim'])
    require(good.any(),'No catalogue picks in this selection. Remove catalogue or expand selection.')
    safe=good&(g['d'][channel[i]]>=p['origin'])&(t>=r['trim']+500)&(t<=p['samples']-r['trim']-500)
    codes=np.sort(i*30000+t)
    for j in (-400,400):
        m=i*30000+t+j
        safe&=np.searchsorted(codes,m-199)==np.searchsorted(codes,m+200)
    a=h.create_group('arrivals')
    a['index']=i[good];a['sample']=t[good];a['item']=events[good];a['flanks_valid']=safe[good]
    a.attrs['items']=json.dumps(labels)
    require(source==file_hash(path),'Catalogue changed while reading.')
    return dict(sha256=source,filename=Path(path).name,source='Paired North arrivals',origin_us=origin,
                valid=int(good.sum()),with_flanks=int(safe.sum()),assumed_alignment_ms=25)

def arrivals_score(u,h,name,check):
    a=h['arrivals'];ok=a['flanks_valid'][:];idx=a['index'][:][ok];t=a['sample'][:][ok]
    samples=np.arange(-100,100)
    weights=integration(np.arange(101),14,28)
    out=[]
    for j in range(0,len(t),8192):
        check('Measuring arrival contrast against adjacent times…')
        power=[]
        for off in [0,-400,400]:
            v=u[idx[j:j+8192,None],t[j:j+8192,None]+off+samples]
            power.append(powers(v,200.,200,200,'constant')[:,0,:]@weights)
        with np.errstate(invalid='ignore',divide='ignore'):
            out.append(10*np.log10(2*power[0]/(power[1]+power[2])))
    values=np.concatenate(out) if out else np.array([])
    a[name+'_db']=values
    v=values[np.isfinite(values)]
    return float(np.median(v)) if len(v) else None

def sections(g,r,p,d,scores,arr,folder):
    origin=p['origin'];width=r['width']
    # OOI North preset spans the 54 nominal km to within two grid steps.
    edge=d[-1]+(2*p['dx'] if r['origin'] is not None and p['dx'] else 0.)
    n=int((edge-origin)/width)
    if len(d)==1:n=1
    if not g['physical']:n=max(1,math.ceil((d[-1]-origin+1)/width))
    require(n<=100000,'Use wider sections.')
    if n<1:return [],{}
    ids=np.floor((d-origin)/width).astype(int)
    start=np.searchsorted(ids,np.arange(n+1))
    rows=[];valid=[]
    for j,(a,b) in enumerate(zip(start,start[1:])):
        if b<=a:continue
        values={k:float(np.median(s[a:b])) for k,s in scores.items()}
        rows.append(dict(left=origin+j*width,right=origin+(j+1)*width,channels=int(b-a),**values))
        valid.append(j)
    if not rows:return [],{}
    q=math.ceil(len(rows)*r['budget']/100)
    stats={'sections':len(rows),'selected':q}
    if arr is not None:
        ix=ids[arr['index'][:]]
        use=np.isin(ix,valid)
        stats['eligible_picks']=int(use.sum())
    for k in scores:
        a=np.array([row[k] for row in rows]);order=np.argsort(-a,kind='stable')
        rank=np.argsort(order)+1
        picks=np.array(valid)[order[:q]] if np.all(np.isfinite(a)) else []
        for row,rk in zip(rows,rank):row[k+'_rank']=int(rk) if len(picks) else None
        if arr is not None and len(picks) and use.any():stats[k+'_coverage']=float(np.mean(np.isin(ix[use],picks)))
    write_table(folder/'sections.csv',rows)
    return rows,stats

def write_table(path,rows):
    with open(path,'w',newline='',encoding='utf8') as fp:
        writer=csv.DictWriter(fp,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

def process_branch(name,u,g,r,p,h,ch,scores,check):
    fs=g['fs'];w,hop=r['window'],r['hop'];cut=r['trim'];frames=p['frames'];nt=p['samples']
    use=slice(cut,nt-cut);tr=int(np.searchsorted(ch,r['trace']))
    b=h.create_group(name);b['trace']=u[tr]
    f=fft.rfftfreq(w,1/fs)
    target=integration(f,r['lo'],r['hi'])
    flanks=integration(f,r['l0'],r['l1'])+integration(f,r['h0'],r['h1'])
    data=b.create_dataset('band_power',(len(ch),frames),dtype='f8',chunks=True)
    contrast=np.empty(len(ch));rms=np.empty(len(ch));meanpower=np.empty(len(ch))
    # Bounded frame batches. Each channel retains every complete frame.
    bs=max(1,min(256,2_000_000//(w*frames)))
    frame_chunk=max(1,2_000_000//(bs*w))
    spec=b.create_dataset('density',(frames,len(f)),dtype='f8',chunks=True)
    for j in range(0,len(ch),bs):
        if j%max(bs,bs*(max(1,512//bs)))==0:check(f'{name} map · {j:,} / {len(ch):,} channels')
        sub=u[j:j+bs,use];a=slice(j,j+len(sub))
        rms[a]=np.sqrt(np.einsum('ij,ij->i',sub,sub)/sub.shape[1])
        avg=np.zeros((len(sub),len(f)))
        for k in range(0,frames,frame_chunk):
            v=powers(sub[:,k*hop:min(frames-1,k+frame_chunk-1)*hop+w],fs,w,hop,r['detrend'])
            data[a,k:k+v.shape[1]]=v@target
            avg+=v.sum(1)
            if j<=tr<j+len(sub):spec[k:k+len(v[tr-j])]=v[tr-j]
        avg/=frames
        meanpower[a]=avg@target
        den=avg@flanks/flanks.sum()
        with np.errstate(divide='ignore',invalid='ignore'):
            contrast[a]=10*np.log10(meanpower[a]/target.sum()/den)
    b['rms']=rms;b['contrast_db']=contrast;b['mean_power']=meanpower
    b['welch']=np.mean(spec[:],axis=0)
    if 'edge_samples' in p and nt>2*p['edge_samples']:
        edge=p['edge_samples']
        b['interior_sd']=np.concatenate([u[j:j+bs,edge:-edge].std(1) for j in range(0,len(u),bs)])
    istr=max(1,math.ceil(len(ch)/1800));binwidth=max(1,math.ceil(nt/1200))
    ix=np.arange(0,len(ch),istr)
    env=np.empty((len(ix),math.ceil(nt/binwidth)))
    batch=max(1,min(64,2000000//nt))
    for j in range(0,len(ix),batch):
        check('Building '+name+' envelope…')
        envelope=np.abs(signal.hilbert(u[ix[j:j+batch]],axis=1))
        env[j:j+len(envelope)]=np.maximum.reduceat(envelope,np.arange(0,nt,binwidth),axis=1)
    b['envelope']=env
    b.attrs.update(display_channel_step=istr,display_max_samples=binwidth)
    scores[name]=rms
    if name=='raw':scores['ratio']=contrast
    if 'arrivals' in h:return arrivals_score(u,h,name,check)
    return None

def calculate(folder,desc,g,r,catalogue='',check=lambda msg:None):
    import psutil
    t0=time.perf_counter()
    p=plan(g,r)
    require(p['peak']<psutil.virtual_memory().available*.86,'Insufficient available memory for this grid. Reduce duration or channel count.')
    require(shutil.disk_usage(folder).free>p['output']+256*2**20,'Insufficient free space.')
    original=identity(desc)
    ch=np.arange(r['first'],r['stop'],r['step'])
    d=g['d'][ch]
    fs=g['fs']
    scores={};contrasts={}
    x,sha=read_array(desc,g,r,ch,check)
    scale=desc['run'].first.phase_scale if 'run' in desc else None
    for j in range(0,len(ch),max(1,2000000//p['samples'])):
        a=x[j:j+max(1,2000000//p['samples'])]
        if r['time_detrend']!='none':
            a-=a.mean(1,keepdims=True)
            if r['time_detrend']=='linear':
                tt=np.arange(x.shape[1])-(x.shape[1]-1)/2
                a-=((a@tt)/(tt@tt))[:,None]*tt
        if scale:a*=scale
    pairing=None
    if r['bandpass']:
        sos=signal.butter(r['order'],[r['lo'],r['hi']],btype='bandpass',output='sos',fs=fs)
        radius=max(abs(signal.sos2zpk(sos)[1]))
        require(radius<1,'Unstable bandpass. Increase bandwidth.')
        p['edge_samples']=max(math.ceil(math.log(1e-5)/math.log(radius)),3*(2*len(sos)+1))
    with h5py.File(folder/'numeric.h5','w') as h:
        h.attrs.update(schema=SCHEMA,unit=g['unit'],coordinate=g['coord'],frame_time='midpoint from selection start (s)')
        h['channel']=ch;h['distance']=d
        h['frame_s']=(np.arange(p['frames'])*r['hop']+r['trim']+(r['window']-1)/2)/fs
        h['frequency']=fft.rfftfreq(r['window'],1/fs)
        if catalogue:pairing=paired(catalogue,g,r,p,desc,ch,h)
        def branch(key,y):
            contrasts[key]=process_branch(key,y,g,r,p,h,ch,scores,check)
            require(np.isfinite(scores[key]).all(),'Nonfinite waveform output. Inspect input and processing settings.')
        branch('raw',x)
        if r['bandpass']:
            h['sos']=sos
            u=np.empty_like(x)
            block=max(1,min(256,2000000//p['samples']))
            for j in range(0,len(ch),block):
                check('Filtering forward and backward with second-order sections…')
                u[j:j+block]=signal.sosfiltfilt(sos,x[j:j+block],axis=1)
            branch('bp',u)
            del u
        if r['fk']!='Off':
            y=transform(x,g,r,p,h,check)
            if y is not None:branch('fk',y)
            del y
        rows,stats=sections(g,r,p,d,scores,h.get('arrivals'),folder)
    require(original==identity(desc),'Recording changed during analysis. Reopen the original.')
    info={k:v for k,v in g.items() if k!='d'}
    record=dict(schema=SCHEMA,version=__version__,backend='CPU float64',numpy=np.__version__,scipy=scipy.__version__,
                recording=info,sources=original,decoded_sha256=sha,scale=scale,recipe=r,plan=p,
                branches=list(contrasts),catalogue=pairing,median_db=contrasts,statistics=stats,elapsed_s=time.perf_counter()-t0)
    atomic_json(folder/'settings.json',record)
    (folder/'caption.txt').write_text(caption(record),encoding='utf8')
    check('Verifying displayed trace, PSD and map row…')
    atomic_json(folder/'validation.json',verify(folder,check))
    seal(folder)
    return record

def caption(m):
    g=m['recording'];r=m['recipe'];p=m['plan']
    return ' '.join([
        f"{m['sources'][0]['name']} · {g['name']} · {g['quantity']} ({g['unit']}).",
        f"Zero-based channels [{r['first']}, {r['stop']}) step {r['step']}, trace {r['trace']}. Samples [{r['start']}, {r['end']}) at {g['fs']:.10g} Hz.",
        f"Whole-trace detrend {r['time_detrend']}. Frame detrend {r['detrend']}. One-sided PSD using periodic Hann, {r['window']} samples, hop {r['hop']}, no zero padding.",
        f"Target {r['lo']:g}–{r['hi']:g} Hz. Fractional-bin power and mean density contrast against {r['l0']:g}–{r['l1']:g} and {r['h0']:g}–{r['h1']:g} Hz. RMS and frame grid exclude {r['trim']} samples per edge.",
        'All complete frames retained. Envelope previews show block maxima. Full-length traces include edges.',
        f"Parallel zero-phase Butterworth bandpass, prototype order {r['order']}, odd reflection. Pole-decay guide {p['edge_samples']} samples per edge. Edge transients may remain." if r['bandpass'] else '',
        'Signed k in cycles/m. Temporal Tukey taper α = 0.03. Spectrum shows maximum cell power in display bins, without a one-sided factor. Apparent speed depends on geometry.' if r['fk']!='Off' else '',
        f"Parallel two-dimensional filter on baseline, {r['vmin']:g} < f/|k| < {r['vmax']:g} m/s, Gaussian σ {r['sigma']:g} bins per axis. Mask smoothing leaks outside nominal bounds. Finite-aperture and wraparound effects can affect edges." if r['fk']=='Hybrid' else '',
        'Paired North catalogue associations with assumed +25 ms origin. Pick contrast compares 1 s target-band power against the mean of two 1 s flanks centred ±2 s. Associations are dependent observations, without independent species confirmation.' if m['catalogue'] else '',
        g['note']]).strip()+'\n'

def verify(folder,check=lambda msg:None):
    m=read_json(folder/'settings.json');r=m['recipe'];p=m['plan'];g=m['recording']
    out={}
    with h5py.File(folder/'numeric.h5','r') as h:
        i=int(np.searchsorted(h['channel'][:],r['trace']))
        for key in m['branches']:
            check('Checking '+key+' trace using SciPy periodograms…')
            b=h[key];u=b['trace'][:]
            if key=='bp':
                np.testing.assert_allclose(u,signal.sosfiltfilt(h['sos'][:],h['raw/trace'][:]),rtol=1e-9,atol=1e-10)
            v=u[r['trim']:len(u)-r['trim']]
            np.testing.assert_allclose(np.sqrt(np.mean(v*v)),b['rms'][i],rtol=1e-9,atol=1e-12)
            z=np.lib.stride_tricks.sliding_window_view(v,r['window'])[::r['hop']]
            assert len(z)==p['frames']
            peak=0.;total=0
            step=max(1,1000000//r['window'])
            for j in range(0,len(z),step):
                f,q=signal.periodogram(z[j:j+step],g['fs'],window='hann',detrend=False if r['detrend']=='none' else r['detrend'],scaling='density')
                actual=b['density'][j:j+step]
                err=np.max(abs(actual-q))
                peak=max(peak,float(err))
                np.testing.assert_allclose(actual,q,rtol=1e-8,atol=max(1e-28,np.max(q)*1e-11))
                weights=np.maximum(0,np.minimum(r['hi'],f+p['df']/2)-np.maximum(r['lo'],f-p['df']/2))
                np.testing.assert_allclose(b['band_power'][i,j:j+step],q@weights,rtol=1e-8,atol=max(1e-28,np.max(q)*1e-11*g['fs']))
                total+=q.sum(0)
            np.testing.assert_allclose(b['welch'][:],total/len(z),rtol=1e-8,atol=max(1e-28,np.max(total)*1e-11/len(z)))
            out[key]=dict(frames=len(z),max_abs_psd_error=peak)
    return dict(status='PASS',version=__version__,scope='Saved selected trace only. RMS, all PSD frames, target map row, Welch and bandpass replay when enabled. Excludes source calibration, other channels, f–k reconstruction and biological interpretation.',checks=out,
                settings_sha256=file_hash(folder/'settings.json'),numeric_sha256=file_hash(folder/'numeric.h5'))

def seal(folder):
    files={f.name:file_hash(f) for f in folder.iterdir() if f.is_file() and f.name!='checksums.json'}
    atomic_json(folder/'checksums.json',dict(schema=SCHEMA,files=files))

def reopen(folder,check=lambda msg:None):
    m=read_json(folder/'checksums.json')
    require(m['schema']==SCHEMA and {'numeric.h5','settings.json','validation.json','caption.txt'}<=set(m['files']),'Incomplete array bundle.')
    for k,v in m['files'].items():
        check('Checking '+k+'…')
        require(Path(k).name==k and not (folder/k).is_symlink() and file_hash(folder/k)==v,'Checksum mismatch for '+k)
    a=read_json(folder/'settings.json')
    require(a['schema']==SCHEMA,'Unsupported array version.')
    v=read_json(folder/'validation.json')
    require(v['status']=='PASS' and all(v[k+'_sha256']==m['files'][k+ext] for k,ext in [('numeric','.h5'),('settings','.json')]),'Stale validation record.')
    return a

