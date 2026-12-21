"""Drive Qt controls with supplied file-dialog answers. No alternate numerical path."""
import time,os,sys,json,gc,shutil,traceback
from pathlib import Path
import psutil
from PySide6 import QtWidgets as Q
from das_workbench import __version__, array_engine as E

def execute(config,output):
    from das_workbench.ui import MainWindow
    from das_workbench.public_ui import PublicWindow
    out=Path(output).resolve();out.mkdir(parents=True,exist_ok=True)
    app=Q.QApplication.instance() or Q.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    D=Q.QFileDialog
    records=[];process=psutil.Process()
    for case in E.read_json(config)['cases']:
        name=case['id'];dest=out/name
        E.require(name==Path(name).name and name!='..','Expected a case name.')
        dest.mkdir();started=time.perf_counter()
        log=dict(id=name,version=__version__,frozen=bool(getattr(sys,'frozen',False)),platform=app.platformName(),
                 binary=Path(sys.executable).name,actions=[],rss_peak_sampled=0,status='FAIL')
        w=parent=None
        def step(action):
            app.processEvents();log['actions'].append([action,round(time.perf_counter()-started,3)])
            E.atomic_json(dest/'workflow.json',log)
        def wait(allow=False):
            end=time.monotonic()+600
            while w.job:
                app.processEvents();time.sleep(.012)
                log['rss_peak_sampled']=max(log['rss_peak_sampled'],process.memory_info().rss)
                if time.monotonic()>end:w.cancel();raise TimeoutError(w.status.text())
            app.processEvents()
            if not allow and w.last_error:raise ValueError(w.last_error+' '+w.last_detail)
        def click(key,allow=False):
            btn=w.buttons[key]
            E.require(btn.isEnabled(),key+' disabled. '+w.plan.text()+' '+w.status.text())
            btn.click();wait(allow);step(key)
        def shot(tag):
            app.processEvents()
            E.require(w.grab().save(str(dest/(tag+'.png'))),'Could not capture window')
        try:
            if case['preset'] in ('OOI','Default'):
                parent=MainWindow();parent.show();app.processEvents()
                parent.array_action.trigger();log['entry']='Project toolbar'
            else:
                parent=PublicWindow();parent.show();app.processEvents()
                parent.array_button.click();log['entry']='Recording analysis button'
            w=parent.array_window;app.processEvents();parent.hide()
            step('launch')
            D.getOpenFileNames=lambda *a,**k:(case['paths'],'')
            click('open')
            w.stream.setCurrentIndex(case.get('group',0))
            w.preset.setCurrentText(case['preset']);click('preset')
            if case.get('catalogue'):
                D.getOpenFileName=lambda *a,**k:(case['catalogue'],'');click('catalogue')
            for k,v in case['edits'].items():
                control=w.fields[k]
                if isinstance(control,Q.QLineEdit):control.setText(str(v))
                elif isinstance(control,Q.QCheckBox):control.setChecked(v)
                else:control.setCurrentText(v)
            step('configure')
            if case['preset']=='Svalbard':
                w.fields['fk'].setCurrentText('Hybrid')
                E.require('Nonuniform' in w.plan.text() and not w.buttons['run'].isEnabled(),'Expected geometry gate')
                step('irregular geometry blocked');w.fields['fk'].setCurrentText('Off')
            if case['preset']=='Lake':
                E.require(not w.fields['fk'].isEnabled(),'Expected index-only gate');step('index-only f–k disabled')
            if case.get('cancel'):
                w.buttons['run'].click();time.sleep(.09);app.processEvents();w.stop.click()
                E.require(w.status.text().startswith('Stopping'),'Missing Stop acknowledgement')
                wait(True);E.require('Stopped' in w.status.text() and not w.folder,'Stop published a result')
                step('stop acknowledged and discarded')
                D.getSaveFileName=lambda *a,**k:(str(dest/'input.json'),'')
                click('save');w.fields['hi'].setText('26')
                D.getOpenFileName=lambda *a,**k:(str(dest/'input.json'),'')
                click('settings');E.require(w.recipe()['hi']==28,'Recipe round trip')
            click('run')
            log.update(median_db=w.m['median_db'],statistics=w.m['statistics'],analysis_seconds=w.m['elapsed_s'])
            E.require(w.recipe()==w.m['recipe'],'Recipe mismatch')
            click('verify')
            E.require(w.status.text().startswith('PASS'),'Trace check failed')
            if case['export']:
                shot('map')
                w.scroll.verticalScrollBar().setValue(w.scroll.verticalScrollBar().maximum()//2)
                for i in range(1,4):
                    if w.tabs.isTabEnabled(i):
                        w.tabs.setCurrentIndex(i);w.branch.setCurrentIndex(w.branch.count()-1);wait()
                        shot(['','trace','envelopes','spectrum'][i])
                step('views')
                D.getSaveFileName=lambda *a,**k:(str(dest/'bundle'),'')
                click('export')
                E.require(E.file_hash(w.folder/'numeric.h5')==E.file_hash(dest/'bundle/numeric.h5'),'Export data changed')
                D.getExistingDirectory=lambda *a,**k:str(dest/'bundle')
                click('reopen');E.require(w.folder==dest/'bundle' and w.temp is None,'Reopen failed')
                shot('reopened')
                if case.get('integrity'):
                    p=dest/'altered';p.mkdir()
                    for f in w.folder.iterdir():
                        if f.name=='settings.json':(p/f.name).write_text('{}')
                        else:os.link(f,p/f.name)
                    D.getExistingDirectory=lambda *a,**k:str(p)
                    click('reopen',True)
                    E.require('Checksum mismatch' in w.last_error and w.folder==dest/'bundle','Tamper test failed')
                    for f in p.iterdir():f.unlink()
                    p.rmdir()
                    step('modified settings rejected')
            else:
                shutil.copytree(w.folder,dest/'bundle');step('internal numeric copy for audit')
            log['status']='PASS';step('complete')
        except Exception:
            log['error']=traceback.format_exc();step('error')
        finally:
            if w:
                if w.job:w.cancel();wait(True)
                w.close();w.deleteLater()
            if parent:parent.close();parent.deleteLater()
            if hasattr(app,'arrays'):app.arrays.clear()
            app.processEvents()
            del w,parent;gc.collect()
        records.append(log);E.atomic_json(out/'workflows.json',records)
    return int(any(r['status']!='PASS' for r in records))

