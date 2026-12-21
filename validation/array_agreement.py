"""Compare the frozen outputs to the archived scientific revision and its independent references."""
import csv,hashlib,json,sys,traceback
from pathlib import Path
import numpy as np,h5py
from PIL import Image
from xml.etree import ElementTree

def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_text())
def rows(p):
    with open(p) as f:return list(csv.DictReader(f))
def save(p,items):
    with open(p,'w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=items[0].keys());w.writeheader();w.writerows(items)
def main(base,prior):
    R=prior/'results'
    checks=[];summary=[];problems=[];controls=[];lake={}
    def same(label,x,y,kind='L2'):
        x,y=np.array(x,dtype=float),np.array(y,dtype=float)
        assert x.shape==y.shape,(name,label,x.shape,y.shape)
        a=abs(x-y);peak=float(a.max()) if a.size else 0.
        norm=float(np.linalg.norm(x-y)/max(np.linalg.norm(y),1e-30))
        ok={'L2':norm<=1e-9 or peak<=1e-12,'dB':peak<=1e-8,'exact':peak==0}[kind]
        checks.append(dict(case=name,measure=label,metric=kind,values=x.size,max_abs=peak,rel_L2=norm,passed=ok))
        if not ok:problems.append([name,label,peak,norm])
    def inspect():
        log=read(folder/'workflow.json')
        assert log['frozen'] and log['version']=='0.4.0' and log['status']=='PASS'
        m=read(b/'settings.json');g=m['recording'];r=m['recipe'];p=m['plan'];stats=m['statistics']
        for f,s in read(b/'checksums.json')['files'].items():assert sha(b/f)==s
        val=read(b/'validation.json')
        assert val['numeric_sha256']==sha(b/'numeric.h5') and val['settings_sha256']==sha(b/'settings.json')
        plots=list(b.glob('*.png'))
        if case['export']:
            assert len(plots)==2*len(m['branches'])+1+int(r['fk']!='Off')
            for f in plots:
                with Image.open(f) as im:assert im.size==(3000,2010);im.verify()
                ElementTree.parse(f.with_suffix('.svg'))
                data=f.with_suffix('.pdf').read_bytes()
                assert data.startswith(b'%PDF-') and data.rstrip().endswith(b'%%EOF')
            for view in ('map','trace','envelopes','reopened'):
                with Image.open(folder/(view+'.png')) as im:im.verify()
        assert r['group']==g['name'] and all(r[k]==v for k,v in case['edits'].items())
        with h5py.File(b/'numeric.h5','r') as h:
            for key in m['branches']:
                a=h[key]
                assert a['band_power'].shape==(p['channels'],p['frames'])
                assert a['density'].shape==(p['frames'],r['window']//2+1)
                assert np.isfinite(a['band_power'][:]).all()
                same(key+' time mean check',a['band_power'][:].mean(1),a['mean_power'][:])
            if name in ['anchor','early','late','context02','context08']:
                ref=np.load(R/(name+'_2_rms.npz'))
                for k in ('channel','distance'):same(k,h[k][:],ref[k],'exact')
                for k in ('raw','bp','fk'):
                    same(k+' RMS',h[k+'/rms'][:],ref[k])
                    if name=='anchor':same(k+' trace',h[k+'/trace'][:],np.load(R/'ooi_display.npz')[k+'_trace'])
                    if m['catalogue']:
                        a=h['arrivals'];use=a['flanks_valid'][:]
                        z=np.load(R/(name+'_'+k+'_contrast.npz'))
                        if k=='raw':
                            same('eligible channel',h['channel'][:][a['index'][:][use]],z['channel'],'exact')
                            same('eligible time sample',a['sample'][:][use],z['time_sample'],'exact')
                        same(k+' per-pick contrast',a[k+'_db'][:],z['db'],'dB')
                        match=next(o for o in rows(R/'ooi_coverage.csv') if o['case']==name+'_2' and o['method']==k and o['trim_s']=='2.0')
                        same(k+' eligible and retained',[stats['eligible_picks'],round(stats[k+'_coverage']*stats['eligible_picks'])],[match['eligible'],match['kept']],'exact')
                    s=rows(b/'sections.csv')
                    prior_rows=[o for o in rows(R/'ooi_sections.csv') if o['case']==name+'_2']
                    same(k+' section medians',[q[k] for q in s],[o[k] for o in prior_rows])
                    same(k+' section selection',[int(q[k+'_rank'])<=14 for q in s],[o[k+'_top'] for o in prior_rows],'exact')
            elif name.startswith('ext'):
                hour,offset=int(name[3]),int(name[5:])
                s=rows(b/'sections.csv')
                blocks=[q for q in rows(R/f'extension_{hour:02d}_sections.csv') if int(q['offset'])==offset]
                windows=[q for q in rows(R/f'extension_{hour:02d}_windows.csv') if int(q['offset_s'])==offset]
                assert len(s)==len(blocks)==54 and len(windows)==4
                for q in windows:
                    method=q['rule'];k='ratio' if method=='bandratio' else method
                    ref=np.array([float(v[method]) for v in blocks])
                    same(k+' sections',[v[k] for v in s],ref,'dB' if k=='ratio' else 'L2')
                    same(k+' selected km',np.flatnonzero([int(v[k+'_rank'])<=14 for v in s]),np.sort(np.argsort(-ref,kind='stable')[:14]),'exact')
                    if q['n'] and int(q['n'])>0:
                        count=stats['eligible_picks']
                        same(k+' pick support',[count,round(count*stats[k+'_coverage'])],[q['n'],q['retained']],'exact')
                    if q['median_db']:
                        same(k+' eligible contrast count',m['catalogue']['with_flanks'],q['n_contrast'],'exact')
                        same(k+' median',m['median_db'][k],q['median_db'],'dB')
            elif name.split('_')[0] in ['M73','M291','S1290']:
                prefix=name.split('_')[0];mode=r['detrend']
                z=np.load(R/(prefix+'.npz'));factor=r['hi']-r['lo']
                same('channel',h['channel'][:],z['chan'],'exact')
                same('frame time',h['frame_s'][:],z['frame_s'])
                same('coordinate',h['distance'][:],z['distance'])
                same('spectral contrast '+mode,h['raw/contrast_db'][:],z[mode],'dB')
                same('mean target '+mode,h['raw/mean_power'][:]/factor,z[mode+'_target'])
                if mode=='constant':
                    same('full spectral map',h['raw/band_power'][:]/factor,z['band_density'])
                    same('RMS',h['raw/rms'][:],z['rms'])
                    same('bandpass interior SD',h['bp/interior_sd'][:],z['bp'])
                    same('paired interior SD',h['raw/interior_sd'][:],z['interior'])
                    peak=h['frequency'][1+np.argmax(h['raw/welch'][1:])]
                    same('trace peak',peak,z['peak'][r['trace']-r['first']])
            elif name in ['DAS','pressure','source']:
                z=np.load(R/'lake_energy.npz')
                vals=h['raw/band_power'][:]
                parts=np.stack([vals[:,j*20:j*20+19].mean(1) for j in range(30)],axis=1)
                same('1 s power from 19 complete frames',parts,z[name][...,0].reshape(-1,30))
                lake[name]=parts
                if name=='source' and len(lake)==3:
                    order=np.argsort(parts[0],kind='stable')
                    for group,ids in [('hi',order[-7:]),('lo',order[:7])]:
                        same('source '+group,np.sort(ids),np.sort(read(prior/'inputs/lake_groups.json')['main'][group]),'exact')
                    for sensor,k in [('DAS','DAS'),('hydrophone','pressure')]:
                        y=lake[k];db=10*np.log10(np.median(y[:,order[-7:]],axis=1)/np.median(y[:,order[:7]],axis=1))
                        q=next(q for q in rows(R/'lake_summary.csv') if q['test']=='aligned' and q['group']=='main' and q['sensor']==sensor)
                        same(sensor+' aligned dB',np.median(db),float(q['median']),'dB')
            elif name=='Trondheim':
                with h5py.File(prior/'refs/benchmarks/F03/numeric.h5','r') as h0:
                    same('RMS historical native',h['raw/rms'][:],h0['signal0/rms'][:])
            if r['fk']!='Off':
                s=h['spectrum'];assert np.all(np.diff(s['wavenumber'][:])>0)
                assert ('power' in s)==r['full_fk']
                if r['fk']=='Hybrid':
                    y=s['gain_preview'][:];assert np.all((y>=0)&(y<=1+1e-12)) and np.max(y)>0
            summary.append(dict(case=name,version=log['version'],platform=log['platform'],channels=p['channels'],samples=p['samples'],fs=g['fs'],unit=g['unit'],bandpass=r['bandpass'],detrend=r['detrend'],fk=r['fk'],frames=p['frames'],eligible=(m['catalogue'] or {}).get('with_flanks'),raw_db=m['median_db'].get('raw'),bp_db=m['median_db'].get('bp'),fk_db=m['median_db'].get('fk'),sections=stats.get('sections'),figures=len(plots),reopened=case['export'],status=log['status'],numeric_sha256=val['numeric_sha256']))
    for group in ['cases','variants','ext2','ext8']:
        for case in read(base/'config'/(group+'.json'))['cases']:
            name=case['id'];folder=base/group/name;b=folder/'bundle'
            if '--partial' in sys.argv and (not (folder/'workflow.json').is_file() or read(folder/'workflow.json')['status']!='PASS'):continue
            try:inspect()
            except Exception:problems.append([name,traceback.format_exc()])
    if summary:save(base/'case_table.csv',summary)
    if checks:save(base/'comparisons.csv',checks)
    report=dict(completed=len(summary),checks=len(checks),failures=problems,figures=sum(q['figures'] for q in summary),reopened=sum(q['reopened'] for q in summary))
    (base/'comparison_summary.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2)[:1400])
    return int(bool(problems) or (len(summary)!=44 and '--partial' not in sys.argv))
if __name__=='__main__':sys.exit(main(Path(sys.argv[1]),Path(sys.argv[2])))

