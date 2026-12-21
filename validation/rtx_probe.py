"""Measure execution and audit status for two tiny real FFT fixtures.
No hardware timing claims. Missing GPU, failed audit or fallback fails a GPU run.
"""
import hashlib,json,platform,sys
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
from das_workbench import __version__
from das_workbench.science import periodograms,spectral_errors

def require(ok,message):
    if not ok:raise ValueError(message)

def probe(fixtures,out,backend='cpu'):
    root=Path(fixtures);dest=Path(out)
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists():raise FileExistsError(dest)
    record=dict(version=__version__,utc=datetime.now(timezone.utc).isoformat(),platform=platform.system(),
                machine=platform.machine(),frozen=bool(getattr(sys,'frozen',False)),requested=backend,
                scope='Legacy phase periodograms only. Does not validate the GUI or array GPU execution.',tests=[],status='FAIL')
    try:
        require(backend in ('cpu','cupy','mlx'),'Choose cpu, mlx or cupy')
        meta=json.loads((root/'samples.json').read_text(encoding='utf8'))
        for rate in (200,1000):
            path=root/f'sample_{rate}.npz'
            require(hashlib.sha256(path.read_bytes()).hexdigest()==meta[str(rate)]['sha256'],'Changed sample')
            with np.load(path,allow_pickle=False) as z:
                x,ref=z['counts'],z['psd']
            require(x.shape==(20,10*rate) and x.dtype.kind=='i','Sample grid')
            v=np.lib.stride_tricks.sliding_window_view(x,rate,axis=-1)[:,::rate//2]
            # Integer bins occupied by 14 <= f < 28 Hz for this legacy PSD smoke
            # check only. The array map uses its separate fractional-edge contract.
            b=[dict(first_bin=14,last_bin=27)]
            y,energy,info=periodograms(v,rate,rate,backend=backend,bands=b)
            require(y.shape==ref.shape==(20,19,1+rate//2) and np.isfinite(y).all() and np.isfinite(energy).all() and np.all(y>=0),'Invalid PSD output')
            err=spectral_errors(y,ref,1.)
            rec=dict(rate=rate,frames=19,channels=20,execution=info,vs_saved_scipy=err)
            record['tests'].append(rec)
            require(info['executed']==backend and info['fallback'] is None,'Requested backend was not used')
            if backend in ('cupy','mlx'):
                require(info.get('cpu_audit_each_batch') is True and 'audit' in info,'Missing audit')
                device=info['device']['name'].lower()
                if backend=='cupy':
                    require('5090' in device and 'rtx' in device,'Unexpected GPU. Select the intended RTX 5090.')
                else:
                    require('apple' in device and platform.system()=='Darwin','Unexpected MLX device')
                require(err['relative_integrated_error']<=1e-4 and err['max_supported_bin_db_error']<=.05 and err['zero_residual_power']<=1e-12,'PSD threshold')
                actual=y[:,:,14:28].sum(-1);expected=ref[:,:,14:28].sum(-1);total=ref.sum(-1)
                require(np.all(abs(actual-expected)<=np.where(total>0,1e-4*expected+1e-10*total,1e-12)),'Band threshold')
            else:np.testing.assert_allclose(y,ref,rtol=1e-9,atol=1e-12)
        record['status']='PASS'
    except Exception as e:
        record['error']=str(e)
    dest.write_text(json.dumps(record,indent=2,allow_nan=False)+'\n',encoding='utf8')
    return 0 if record['status']=='PASS' else 2

