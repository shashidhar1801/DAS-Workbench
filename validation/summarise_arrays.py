"""Collect verified completed runs and the two exploratory North block summaries."""
import numpy as np, json,csv,sys,hashlib
from pathlib import Path
base=Path(sys.argv[1])
def load(p):return json.loads(p.read_text())
def save(name,rows):
    with (base/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def require(x):
    if not x:raise RuntimeError('Incomplete or failed checks')
data=load(base/'comparison_summary.json')
require(data['completed']==44 and data['reopened']==12 and data['checks']==696 and not data['failures'])
full=load(base/'cases/workflows.json')
# Full native runs must match the collector's host. A Windows subset uses its separate acceptance gate.
expected_qt = {'darwin': 'cocoa', 'win32': 'windows'}.get(sys.platform)
if expected_qt is None:
    raise RuntimeError('Collect the full matrix on the native macOS or Windows host')
if len(full) != 14 or any(r['platform'] != expected_qt for r in full):
    raise RuntimeError(f'Expected 14 native {expected_qt} workflows')
require(all(r['status']=='PASS' and r['frozen'] for r in full))
require(all(x in [k[0] for k in full[0]['actions']] for x in ['stop acknowledged and discarded','modified settings rejected']))
blocks=[];scores=[]
for hr in [2,8]:
    d=load(base/f'ext{hr}/workflows.json')
    assert len(d)==12
    for r in d:
        require(r['status']=='PASS' and r['frozen'])
        s=r['statistics'];db=r['median_db']
        require(s['selected']==14 and s['sections']==54)
        scores.append(dict(hour=hr,id=r['id'],eligible_picks=s['eligible_picks'],raw_coverage=s['raw_coverage'],
            ratio_coverage=s['ratio_coverage'],bp_coverage=s['bp_coverage'],fk_coverage=s['fk_coverage'],
            raw_db=db['raw'],bp_db=db['bp'],fk_db=db['fk'],delta_fk_raw_db=db['fk']-db['raw']))
    q=scores[-12:]
    blocks.append(dict(hour=hr,n=len(q),higher_coverage=sum(t['ratio_coverage']>t['raw_coverage'] for t in q),
        higher_contrast=sum(t['fk_db']>t['raw_db'] for t in q),
        **{k:np.median([t[k] for t in q]) for k in ('raw_coverage','ratio_coverage','bp_coverage','fk_coverage','delta_fk_raw_db')}))
save('north_windows.csv',scores);save('north_blocks.csv',blocks)
direct=[]
for name in ['anchor','Trondheim','M73','North1000','North200']:
    q=load(base/'direct'/(name+'.json'))
    require(len(q)=={'North1000':2062,'North200':1034}.get(name,14) and all(t['passed'] for t in q))
    direct.append(dict(case=name,comparisons=len(q),max_relative_L2=max(t['rel_l2'] for t in q),status='PASS'))
save('direct_summary.csv',direct)
records=load(base/'legacy/workflow_summary.json')
require(len(records)==5)
compat=[]
for r in records:
    d=base/'legacy'/r['case']/'run0'
    require(r['version']=='0.4.0' and r['frozen'] and r['validation']=='passed')
    require(sha(d/'bundle/numeric.h5')==sha(d/'result/numeric.h5')==r['result_numeric_sha256'])
    require(load(d/'bundle/validation_report.json')['status']=='passed')
    for k,h in load(d/'bundle/bundle_checksums.json').items():require(sha(d/'bundle'/k)==h)
    compat.append(dict(case=r['case'],task='native open, inspect, select, analyse, validate, export, reopen',result='PASS'))
for f in sorted((base/'overview').glob('*/smoke.json')):
    q=load(f)
    require(q['passed'] and q['frozen'] and q['independently_validated_real_overview']['status']=='passed')
    compat.append(dict(case=f.parent.name,task='reopen archived validated full-fibre overview',result='PASS'))
require(len(compat)==9)
save('compatibility.csv',compat)
require(load(base/'smoke/smoke.json')['passed'] and len(load(base/'selection_transfer.json'))==5)
print('All gates passed',data,blocks,direct)

