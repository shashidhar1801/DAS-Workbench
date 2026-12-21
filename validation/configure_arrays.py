"""Define the real-data checks. Input files are never modified."""
import argparse,json
from pathlib import Path
def config(root,prior,target):
    target.mkdir(parents=True,exist_ok=True)
    def put(fname,obj):(target/fname).write_text(json.dumps(obj,indent=2))
    events=json.loads((Path(__file__).resolve().parents[1]/'examples/recordings.json').read_text())
    event={r['case']:str(root/'DAS_GUI_Event_Examples'/r['relative_path']) for r in events}
    public=[]
    for i,key in zip(['F01','F02','F03','F04','S01'],['svalbard','mediterranean','trondheim','lake_zurich','mediterranean']):
        recipe=key if i!='S01' else 'mediterranean_window_comparison'
        public.append(dict(id=i,path=event[key],recipe=str(Path(__file__).resolve().parents[1]/'examples/recipes'/(recipe+'.json'))))
    put('legacy.json',dict(cases=public))
    recs=sorted(next(root.glob('OOI*additional*')).joinpath('data').glob('North-*.h5'))
    def north(name,h,offset,cat=0,trim=400,full=True):
        index=60*(h-2)+offset//60;start=(offset%60)*200
        return dict(id=name,paths=[str(f) for f in recs[index:index+1+int(start!=0)]],preset='OOI',
                catalogue=str(prior/'cache'/f'{cat}.h5') if cat else '',export=full,edits=dict(start=start,end=start+12000,trim=trim))
    cases=[north('anchor',2,0,165),north('early',2,450,166),north('late',8,250,22),
           north('context02',2,1620,full=False),north('context08',8,2700,full=False)]
    cases[0].update(cancel=True,integrity=True)
    for name,source,label,group in [('S1290','svalbard','Svalbard',0),('M73','mediterranean','Med1',0),
            ('M291','mediterranean','Med4',0),('Trondheim','trondheim','Trondheim',0),
            ('DAS','lake_zurich','Lake',0),('pressure','lake_zurich','Lake',1),('source','lake_zurich','Lake',2)]:
        edits={'fk':'Hybrid'} if name in ('M73','Trondheim') else {}
        cases.append(dict(id=name,paths=[event[source]],group=group,preset=label,edits=edits,export=True))
    for hz,pattern in [(1000,'OOI*1000Hz*'),(200,'OOI*11-04_2hours')]:
        f=sorted(next(root.glob(pattern)).joinpath('data').glob('North-*.h5'))[0]
        cases.append(dict(id='North'+str(hz),paths=[str(f)],preset='Default',export=True,
             edits=dict(first=4000,stop=5024,trace=4500,end=hz*10,lo=14,hi=28,l0=7,l1=14,h0=28,h1=35,
                        bandpass=True,fk='Hybrid' if hz==1000 else 'Spectrum',full_fk=True,trim=hz,time_detrend='linear')))
    put('cases.json',dict(cases=cases))
    variants=[]
    for q in [cases[5],cases[6],cases[7]]:
        for mode in ['none','linear']:
            variants.append(dict(q,id=q['id']+'_'+mode,edits=dict(detrend=mode,time_detrend='none',bandpass=False),export=False))
    put('variants.json',dict(cases=variants))
    extra=[]
    for hour in [2,8]:
        for meta in sorted(json.loads((prior/'inputs'/f'ext{hour}.json').read_text()),key=lambda x:x['offset']):
            extra.append(north(f"ext{hour}_{meta['offset']:03d}",hour,meta['offset'],meta['id'] if meta['paired'] else 0,1000,False))
    put('extension.json',dict(cases=extra))
    for hour in [2,8]:
        put(f'ext{hour}.json',dict(cases=[c for c in extra if c['id'].startswith(f'ext{hour}_')]))
    put('pilot.json',dict(cases=[cases[6],cases[0]]))
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for k in ['ssd','prior','target']:ap.add_argument(k,type=Path)
    a=ap.parse_args();config(a.ssd.resolve(),a.prior.resolve(),a.target.resolve())

