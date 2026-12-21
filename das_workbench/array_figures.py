"""Array figures rendered from saved numbers. No recomputation of spectral products."""
from pathlib import Path
import math,shutil,tempfile
import numpy as np
import h5py
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from . import array_engine as E

LABEL={'raw':'Baseline','bp':'Bandpass','fk':'Hybrid f–k'}
COL={'raw':'#305684','bp':'#cc6719','fk':'#008074'}
VIEWS=['Spectral map','Trace and PSD','Envelopes','Signed f–k']
def db(a):
    with np.errstate(divide='ignore',invalid='ignore'):
        return np.ma.masked_invalid(10*np.log10(a))
def edges(x,inc):
    if len(x)==1:return np.array([x[0]-inc/2,x[0]+inc/2])
    return np.r_[x[0]-(x[1]-x[0])/2,(x[1:]+x[:-1])/2,x[-1]+(x[-1]-x[-2])/2]
def limits(q):
    a=q.compressed() if hasattr(q,'compressed') else q.ravel()
    if len(a)<2:return -1,1
    x,y=np.percentile(a,[1,99.7])
    return (x,y) if y>x else (x-1,y+1)
def figure(folder,view,key='raw'):
    m=E.read_json(folder/'settings.json');g=m['recording'];r=m['recipe'];p=m['plan']
    fs=g['fs'];unit=g['unit'];lo,hi=r['lo'],r['hi'];n=p['samples'];duration=p['duration']
    fig=Figure(figsize=(10,6.7),layout='constrained',facecolor='white')
    label={E.native.DOCUMENTED_SOURCES[k][1]:v for k,v in [('medsea','Mediterranean'),('svalbard','Svalbard'),('trondheim','Trondheim')]}
    label[E.native.LAKE_PUBLICATION_SHA256]='Lake Zurich'
    title=label.get(g.get('source_sha'),g['profile'].split('-')[0].upper())+'   '+g['name']
    def image(ax,a,ext,label,scale=None,palette='magma'):
        vmin,vmax=limits(a) if scale is None else scale
        im=ax.imshow(a,origin='lower',extent=ext,aspect='auto',cmap=palette,vmin=vmin,vmax=vmax,interpolation='nearest')
        fig.colorbar(im,ax=ax,pad=.015,label=label,extend='both' if scale is None else 'neither',aspect=24)
    with h5py.File(folder/'numeric.h5','r') as h:
        d=h['distance'][:];physical=g['physical']
        if physical:d=d/1000
        yl=g['coord'].replace('(m)','(km)')
        di=edges(d,1);y0,y1=di[[0,-1]]
        b=h[key];f=h['frequency'][:];t=h['frame_s'][:];dt=r['hop']/fs
        t0,t1=edges(t,dt)[[0,-1]]
        if view==0:
            title+=f'   •   {LABEL[key]}   /   {lo:g}–{hi:g} Hz'
            ax,ax2=fig.subplots(2,1,height_ratios=[2.35,1])
            a=db(b['band_power'][:])
            # Exact channel coordinates including irregularly spaced arrays.
            low,high=limits(a)
            if len(d)>2 and not np.allclose(np.diff(d),np.diff(d)[0],rtol=1e-6):
                im=ax.pcolormesh(edges(t,dt),di,a,vmin=low,vmax=high,cmap='magma',rasterized=True)
                fig.colorbar(im,ax=ax,pad=.015,label=f'dB re 1 ({unit})²',extend='both')
            else:image(ax,a,[t0,t1,y0,y1],f'dB re 1 ({unit})²')
            ax.set(xlabel='Frame centre from selection start (s)',ylabel=yl)
            ax.set_title(f'A   Integrated power across {p["frames"]:,} complete frames   ·   Δf = {p["df"]:.4g} Hz',loc='left')
            ax2.plot(d,b['contrast_db'][:],'.-' if len(d)<10 else '-',color=COL[key],lw=.85)
            ax2.axhline(0,color='#69798a',lw=.8,ls='--')
            ax2.set(xlabel=yl,ylabel='Contrast (dB)',xlim=(y0,y1))
            ax2.set_title('B   Target relative to flanking bands   ·   interval mean spectral density',loc='left')
        elif view==1:
            title+=f'   •   Trace {r["trace"]:,}   /   {LABEL[key]}'
            a,ax,ax2=fig.subplots(3,1,height_ratios=[1,1.6,1])
            z=b['trace'][:]
            if n>9000:
                j=np.arange(0,n,math.ceil(n/3500))
                a.vlines(j/fs,np.minimum.reduceat(z,j),np.maximum.reduceat(z,j),color=COL[key],lw=.55,rasterized=True)
            else:a.plot(np.arange(n)/fs,z,lw=.6,color=COL[key])
            a.set(xlabel='Elapsed time (s)',ylabel=unit,xlim=(0,duration))
            a.set_title('A   Full selection'+('   ·   min/max display' if n>9000 else ''),loc='left')
            cut=r['trim']/fs
            if cut:
                for x0,x1 in [(0,cut),(duration-cut,duration)]:a.axvspan(x0,x1,color='#b58640',alpha=.2)
            df=p['df'];ref=f'dB re 1 ({unit})²/Hz'
            image(ax,db(b['density'][:].T),[t0,t1,-df/2,f[-1]+df/2],ref)
            ax.set(xlabel='Frame centre (s)',ylabel='Frequency (Hz)',ylim=(0,fs/2))
            ax.set_title('B   One-sided spectrogram   ·   periodic Hann',loc='left')
            ax2.plot(f,db(b['welch'][:]),color=COL[key],lw=1)
            ax2.axvspan(lo,hi,color='#0b988a',alpha=.15)
            ax2.set(xlabel='Frequency (Hz)',ylabel=ref,xlim=(0,fs/2))
            ax2.set_title('C   Welch PSD   ·   selected band shaded',loc='left')
        elif view==2:
            title+='   •   Analytic envelope   /   display maxima'
            axs=fig.subplots(len(m['branches']),1,squeeze=False,sharex=True)[:,0]
            for j,(k,ax) in enumerate(zip(m['branches'],axs)):
                env=h[k+'/envelope'][:]
                step=h[k].attrs['display_channel_step'];width=h[k].attrs['display_max_samples']
                xx=np.minimum(n,np.arange(env.shape[1]+1)*width)/fs
                yy=np.r_[di[::step],di[-1]] if len(d)%step else di[::step]
                im=ax.pcolormesh(xx,yy,env,cmap='inferno',vmin=0,vmax=max(np.percentile(env,99.6),1e-24),rasterized=True)
                fig.colorbar(im,ax=ax,pad=.015,label=unit,extend='max')
                ax.set(ylabel=yl)
                ax.set_title(chr(65+j)+'   '+LABEL[k]+f'   ·   every {step} channel(s), max of {width} samples',loc='left')
                if 'arrivals' in h and j==len(axs)-1:
                    picks=h['arrivals'];idx=picks['index'][:]
                    ax.scatter(picks['sample'][:]/fs,d[idx],color='#73ffe9',s=.35,alpha=.4,lw=0,rasterized=True,label='Paired picks')
                    ax.legend(loc='upper right',fontsize=8,markerscale=6)
            axs[-1].set(xlabel='Elapsed time (s)   ·   separate amplitude scales')
        else:
            title+='   •   Frequency–wavenumber'
            b=h['spectrum'];ks=b['wavenumber'][:];f=b['frequency'][:];dk=p['dk']
            axs=fig.subplots(1,2 if 'gain_preview' in b else 1,squeeze=False)[0]
            for j,ax in enumerate(axs):
                a=b['gain_preview' if j else 'power_preview'][:].T
                x=edges(ks,dk)[np.r_[np.arange(0,len(ks),b.attrs['space_bin']),len(ks)]]
                y=edges(f,1/duration)[np.r_[np.arange(0,len(f),b.attrs['frequency_bin']),len(f)]]
                z=a if j else db(a)
                vmin,vmax=(0,1) if j else limits(z)
                im=ax.pcolormesh(x,y,z,rasterized=True,cmap='viridis' if j else 'magma',vmin=vmin,vmax=vmax)
                fig.colorbar(im,ax=ax,orientation='horizontal',label='Amplitude gain' if j else f'Power (dB re 1 ({unit})²)',pad=.12,aspect=34)
                ax.set(xlabel='Signed wavenumber (cycles/m)',ylabel='Frequency (Hz)',ylim=(0,fs/2))
                ax.xaxis.set_major_locator(MaxNLocator(5))
                ax.set_title('B   Smoothed pass region' if j else 'A   Normalised Fourier power',loc='left')
                if len(axs)>1:
                    for sign in [-1,1]:
                        for v in [r['vmin'],r['vmax']]:ax.plot(sign*np.array([lo,hi])/v,[lo,hi],lw=.7,ls='--',color='white')
            fig.supxlabel(f"Display maxima   ·   {b.attrs['space_bin']} × {b.attrs['frequency_bin']} bins   ·   temporal Tukey α = 0.03",fontsize=10)
    fig.suptitle(title,color='#18334c',fontsize=14,weight='bold')
    for ax in fig.axes:
        ax.tick_params(labelsize=9);ax.title.set_fontsize(10)
        for side in ('right','top'):ax.spines[side].set_visible(False)
    return fig

def export(folder,dest,check):
    m=E.reopen(folder,check)
    E.require(not dest.exists(),'Choose a new folder name. Existing results are preserved.')
    E.require(shutil.disk_usage(dest.parent).free>sum(x.stat().st_size for x in folder.iterdir())+256*2**20,'Insufficient free space for export.')
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.array-') as tmp:
        tmp=Path(tmp);stage=tmp/'bundle';stage.mkdir()
        for f in E.read_json(folder/'checksums.json')['files']:
            if Path(f).suffix in ('.h5','.json','.txt','.csv'):
                check('Copying '+f);shutil.copyfile(folder/f,stage/f)
        todo=[(i,k) for k in m['branches'] for i in (0,1)]+[(2,'raw')]
        if m['recipe']['fk']!='Off':todo.append((3,'raw'))
        for i,k in todo:
            name=['map_'+k,'trace_'+k,'envelopes','fk_spectrum'][i]
            fig=figure(stage,i,k)
            for ext in ('png','pdf','svg'):
                check('Rendering '+name+'.'+ext)
                fig.savefig(stage/(name+'.'+ext),dpi=300 if ext=='png' else 220)
            fig.clear()
        E.seal(stage);E.reopen(stage,check);check('Finalising bundle…')
        E.require(not dest.exists(),'Destination appeared during export.')
        stage.rename(dest)
    return dest

