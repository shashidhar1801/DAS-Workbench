"""Exercise parent selection transfer in the source Qt windows."""
import json,sys,tempfile,time
from pathlib import Path
from das_workbench.ui import MainWindow
from das_workbench.public_ui import PublicWindow
from das_workbench.project import Project
from das_workbench.contracts import iso
from PySide6.QtWidgets import QApplication
base=Path(sys.argv[1])
cases=json.loads((base/'config/cases.json').read_text())['cases']
app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False)
results=[]
def evaluate(p,name,expected):
    w=p.array_window
    stop=time.monotonic()+60
    while w.job and time.monotonic()<stop:app.processEvents();time.sleep(.015)
    assert w.job is None and not w.last_error,w.last_error
    got=w.recipe()
    assert all(got[k]==v for k,v in expected.items()),(name,got,expected)
    results.append(dict(case=name,fields=expected,success=True))
    w.close();p.close();app.processEvents()
with tempfile.TemporaryDirectory(dir=base) as tmp:
    paths=next(r['paths'] for r in cases if r['id']=='early')
    with Project(tmp) as proj:
        imported=proj.scan(paths,deep=True)
        assert imported['files']==2 and len(proj.runs()[0])==1
    win=MainWindow(tmp);win.show();app.processEvents()
    run=win.current_run()
    win.start.setText(iso(run.start_us+30*10**6));win.end.setText(iso(run.start_us+90*10**6))
    win.channels.setText('6094,6096,6098')
    win.array_action.trigger()
    evaluate(win,'OOI two files',dict(start=6000,end=18000,first=6094,stop=6099,step=2,trace=6094))
for case in json.loads((base/'config/legacy.json').read_text())['cases'][:4]:
    win=PublicWindow();win.show();app.processEvents();win.open_recording(case['path'])
    r=json.loads(Path(case['recipe']).read_text())
    win.apply_recipe(r);app.processEvents()
    a=r['signals'][0];c=a['channels']
    win.array_button.click()
    evaluate(win,case['id'],dict(group=a['group'],start=a['start'],end=a['end'],first=c[0],stop=c[-1]+1,step=c[1]-c[0],trace=a['trace']))
(base/'selection_transfer.json').write_text(json.dumps(results,indent=2))
print('Passed',len(results),'selection transfers')

