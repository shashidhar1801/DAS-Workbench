"""Interactive DAS array analysis. All expensive operations are cooperative jobs."""
from pathlib import Path
import tempfile,threading,traceback
from PySide6 import QtCore as C, QtWidgets as Q
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from . import array_engine as E, array_figures as F

class Job(C.QThread):
    progress=C.Signal(str)
    def __init__(self,fn):
        super().__init__()
        self.fn=fn;self.abort=threading.Event();self.error='';self.value=None
    def check(self,msg):
        if self.abort.is_set():raise E.Stopped()
        self.progress.emit(msg)
    def run(self):
        try:
            self.check('Starting…')
            self.value=self.fn(self.check)
        except E.Stopped:self.error='Stopped. Previous completed result retained.'
        except Exception as e:
            self.error=str(e) or type(e).__name__
            self.detail=traceback.format_exc()

def label(text):
    l=Q.QLabel(text);l.setWordWrap(True);l.setTextFormat(C.Qt.PlainText);return l
def row(*items):
    w=Q.QWidget();box=Q.QHBoxLayout(w);box.setContentsMargins(0,0,0,0)
    for i in items:box.addWidget(i)
    return w
def button(text,fn):
    b=Q.QPushButton(text);b.clicked.connect(lambda:fn());return b
def combo(values):
    w=Q.QComboBox();w.addItems(values);return w

class ArrayWindow(Q.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('DAS Workbench 0.4.0  •  Array analysis')
        self.resize(1310,850);self.job=None;self.desc=None;self.folder=None;self.temp=None
        self.last_error='';self.loading=False;self.fields={};self.buttons={};self.m=None
        self.setStyleSheet("""
        QWidget {font-family:'Arial';font-size:13px;color:#18334c;background:#f5f8fa}
        QPushButton,QComboBox,QLineEdit {padding:5px;border:1px solid #b5c9d5;background:white;border-radius:4px}
        QPushButton:hover {background:#d8f2f0} QPushButton:disabled,QLineEdit:disabled,QComboBox:disabled {color:#8c9baa;background:#edf1f5}
        QGroupBox {font-weight:bold;border:1px solid #cad8df;margin-top:12px;padding-top:14px;border-radius:5px}
        QGroupBox::title {subcontrol-origin:margin;left:8px;color:#006962}
        QLabel#report {background:#e5f2ef;padding:8px;border-radius:6px}
        QLabel#title {font-size:18px;font-weight:bold}
        QTabBar::tab {padding:8px;background:#ebf0f5} QTabBar::tab:selected {background:white;color:#006962;font-weight:bold}
        """)
        root=Q.QWidget();self.setCentralWidget(root);v=Q.QVBoxLayout(root)
        def add(k,text,fn):
            self.buttons[k]=button(text,fn);return self.buttons[k]
        name=label('Array analysis');name.setObjectName('title')
        self.tools=row(name,add('open','Open recording…',self.choose),
            add('settings','Load settings…',self.load_settings),add('save','Save settings…',self.save_settings),
            add('reopen','Reopen bundle…',self.choose_reopen),add('verify','Check trace',self.validate),
            add('export','Export bundle…',self.choose_export))
        v.addWidget(self.tools)
        split=Q.QSplitter();v.addWidget(split,1)
        side=Q.QWidget();left=Q.QVBoxLayout(side);left.setContentsMargins(2,0,2,0)
        split.addWidget(side);side.setMinimumWidth(365);side.setMaximumWidth(460)
        self.source=label('Open a native event file or continuous OOI files.')
        left.addWidget(self.source)
        self.scroll=Q.QScrollArea();self.scroll.setWidgetResizable(True);left.addWidget(self.scroll,1)
        body=Q.QWidget();self.scroll.setWidget(body);form=Q.QVBoxLayout(body);form.setContentsMargins(5,3,6,6)
        self.stream=combo([]);self.stream.currentIndexChanged.connect(self.new_group)
        self.preset=combo(['Default','OOI','Svalbard','Med1','Med4','Trondheim','Lake'])
        self.preset.setToolTip('OOI North 14–28 Hz • Med1 and Med4 use 73 and 291 samples • Lake uses the selected stream')
        form.addWidget(self.stream);form.addWidget(row(self.preset,add('preset','Apply preset',self.apply_preset)))
        self.info=label('');form.addWidget(self.info)
        def box(name):
            x=Q.QGroupBox(name);form.addWidget(x)
            b=Q.QFormLayout(x);b.setFieldGrowthPolicy(Q.QFormLayout.AllNonFixedFieldsGrow);return b
        def field(keys,title,typ=None):
            lst=[]
            for k in keys.split():
                if typ=='check':w=Q.QCheckBox();w.toggled.connect(self.update_plan)
                elif typ:w=combo(typ);w.currentTextChanged.connect(self.update_plan)
                else:w=Q.QLineEdit();w.setMinimumWidth(44);w.textChanged.connect(self.update_plan)
                self.fields[k]=w;lst.append(w)
            b.addRow(title,row(*lst))
        b=box('01   Selection  ·  zero based, end excluded')
        field('first stop step','Channels  /  step')
        field('trace','Trace index');field('start end','Samples');field('trim','Cut each edge (samples)')
        b=box('02   Detrending and spectral map')
        field('time_detrend','Whole trace',E.MODES);field('detrend','Each frame',E.MODES)
        field('window hop','Window / hop (samples)')
        field('lo hi','Target (Hz)');field('l0 l1','Lower flank (Hz)');field('h0 h1','Upper flank (Hz)')
        field('bandpass','Zero-phase bandpass','check');field('order','Butterworth order')
        b=box('03   Frequency–wavenumber')
        field('fk','Mode',['Off','Spectrum','Hybrid']);field('vmin vmax','Apparent speed (m/s)')
        field('sigma','Smoothing σ (bins)');field('full_fk','Save full f–k grid','check')
        self.warn=label('');b.addRow(self.warn)
        b=box('04   Section ranking & paired picks')
        field('width','Width (m or indices)');field('origin','Origin (blank = first)');field('budget','Review (%)')
        self.cat=Q.QLineEdit();self.cat.setClearButtonEnabled(True);self.cat.setPlaceholderText('Optional North file')
        b.addRow(row(self.cat,add('catalogue','Pair HDF5…',self.choose_cat)))
        self.cat.textChanged.connect(self.update_plan)
        self.details=label('');b.addRow(self.details)
        form.addStretch()
        self.plan=label('');self.plan.setObjectName('report');left.addWidget(self.plan)
        run=add('run','Analyse selection',self.analyse)
        run.setStyleSheet('QPushButton:enabled {background:#006962;color:white;font-weight:bold;padding:8px}')
        self.stop=add('stop','Stop',self.cancel);left.addWidget(row(run,self.stop))
        right=Q.QWidget();split.addWidget(right);split.setSizes([396,904])
        col=Q.QVBoxLayout(right);col.setContentsMargins(5,0,0,0)
        self.tabs=Q.QTabBar();self.tabs.setExpanding(False)
        for s in F.VIEWS:self.tabs.addTab(s)
        self.branch=combo([]);col.addWidget(row(self.tabs,self.branch))
        self.report=label('');self.report.setObjectName('report');col.addWidget(self.report)
        self.chart=Q.QVBoxLayout();col.addLayout(self.chart,1)
        self.welcome=label('Inspect a recording, choose a stream and apply a preset or enter your own settings.\n\n'
          'Baseline retains the whole-trace detrending choice. Bandpass and hybrid f–k operate independently on that baseline. '
          'Frame detrending applies to all spectral maps. The signed spectrum needs a uniform distance grid.\n\n'
          'North example     Open the 02:00:02 UTC file from 4 November 2021. Apply OOI. Pair the matching Baseline HDF5 catalogue to measure arrival contrast.\n\n'
          'CPU float64   •   Local data   •   Export to keep results before closing')
        self.welcome.setAlignment(C.Qt.AlignCenter);self.welcome.setStyleSheet('padding:50px;font-size:16px;background:white')
        self.chart.addWidget(self.welcome)
        self.tabs.currentChanged.connect(self.draw);self.branch.currentIndexChanged.connect(self.draw)
        self.status=label('Ready');self.status.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
        v.addWidget(self.status);self.busy=Q.QProgressBar();self.busy.setRange(0,0);self.busy.setFixedHeight(4)
        v.addWidget(self.busy);self.refresh()

    def refresh(self):
        free=self.job is None
        self.busy.setVisible(not free);self.stop.setEnabled(not free)
        self.scroll.setEnabled(free and bool(self.desc));self.tools.setEnabled(free)
        self.tabs.setEnabled(free and bool(self.m));self.branch.setEnabled(free and bool(self.m))
        for k in ('verify','export'):self.buttons[k].setEnabled(bool(self.m))
        for k in ('settings','save'):self.buttons[k].setEnabled(bool(self.desc))
        self.update_plan()

    def error(self,e):
        self.last_error=str(e);self.status.setText(self.last_error[:520]);self.status.setToolTip(self.last_error)

    def start(self,fn,success):
        if self.job:return
        self.last_error='';self.last_detail='';self.job=Job(fn);self.on_done=success
        self.job.progress.connect(self.progress);self.job.finished.connect(self.finish)
        self.refresh();self.job.start()
    def progress(self,text):
        if self.job and not self.job.abort.is_set():self.status.setText(text)
    def finish(self):
        j=self.job;self.job=None
        try:
            if j.error:
                self.last_detail=getattr(j,'detail','');self.error(j.error)
            else:self.on_done(j.value)
        except Exception as e:self.last_detail=traceback.format_exc();self.error(e)
        finally:j.deleteLater();self.refresh()
    def cancel(self):
        if self.job:
            self.job.abort.set();self.status.setText('Stopping after the current read, filter, transform or file write…')
    def closeEvent(self,event):
        if self.job:
            self.status.setText('Stop the active operation and wait for it to finish before closing.');event.ignore()
        else:event.accept()

    def choose(self):
        paths=Q.QFileDialog.getOpenFileNames(self,'Choose one native event or continuous OOI files','','DAS (*.h5 *.hdf5 *.mat)')[0]
        if paths:self.open_paths(paths)
    def choose_cat(self):
        path=Q.QFileDialog.getOpenFileName(self,'North Baseline paired arrivals','','HDF5 (*.h5 *.hdf5)')[0]
        if path:self.cat.setText(path)
    def open_paths(self,paths,selection=None):
        def read(check):
            check('Reading metadata and verifying recording identity…')
            d=E.inspect_files(paths);check('Preparing selections…');return d
        def done(d):
            self.desc=d;self.loading=True;self.cat.clear()
            self.stream.clear();self.stream.addItems([g['name'] for g in d['groups']])
            if selection and 'group' in selection:self.stream.setCurrentText(selection['group'])
            self.loading=False;self.new_group()
            self.status.setText('Recording inspected. Apply a preset or customise the selection.')
            if selection:
                r=E.defaults(self.group());ids=list(selection['channels'])
                step=ids[1]-ids[0] if len(ids)>1 else 1
                E.require(step>0 and ids==list(range(ids[0],ids[-1]+1,step)),'The parent selection is irregular. Choose an explicit regular channel range here.')
                r.update(first=ids[0],stop=ids[-1]+1,step=step,trace=selection.get('trace',ids[0]),start=selection['start'],end=selection['end'])
                self.set_recipe(r);self.status.setText('Copied channel and sample indices. Check the independent array settings before analysis.')
        self.start(read,done)
    def group(self):return self.desc['groups'][self.stream.currentIndex()]
    def new_group(self,*args):
        if self.loading or not self.desc:return
        g=self.group();name=Path(self.desc['paths'][0]).name
        self.source.setText(name if len(name)<53 else name[:23]+'…'+name[-26:])
        self.source.setToolTip('\n'.join(self.desc['paths']))
        self.info.setText(f"{g['fs']:.7g} Hz   ·   {g['c']:,} channels   ·   {g['n']:,} samples\n{g['coord']}   ·   {g['unit']}")
        self.details.setText(str(g['origin'])+'  '+str(g['clock'])+'\n'+g['note'])
        self.preset.setCurrentIndex(0);self.set_recipe(E.defaults(g))
    def apply_preset(self):
        self.last_error=""
        try:self.set_recipe(E.preset(self.group(),self.preset.currentText()))
        except Exception as e:self.error(e)
    def set_recipe(self,r):
        self.loading=True
        try:
            for k,w in self.fields.items():
                if isinstance(w,Q.QCheckBox):w.setChecked(r[k])
                elif isinstance(w,Q.QComboBox):w.setCurrentText(r[k])
                else:w.setText('' if r[k] is None else str(r[k]))
        finally:self.loading=False
        self.update_plan()
    def recipe(self):
        r=E.defaults(self.group())
        for k,w in self.fields.items():
            if isinstance(w,Q.QCheckBox):r[k]=w.isChecked()
            elif isinstance(w,Q.QComboBox):r[k]=w.currentText()
            elif k=='origin' and not w.text().strip():r[k]=None
            else:r[k]=(int if type(r[k])==int else float)(w.text())
        return r
    def load_settings(self):
        self.last_error=""
        path=Q.QFileDialog.getOpenFileName(self,'Select array settings','','Settings (*.json)')[0]
        if path:
            try:
                data=E.read_json(path);r=data.get('recipe',data);E.plan(self.group(),r);self.set_recipe(r)
            except Exception as e:self.error(e)
    def save_settings(self):
        self.last_error=""
        path=Q.QFileDialog.getSaveFileName(self,'Write array settings','array_recipe.json','Settings (*.json)')[0]
        if path:
            try:
                r=self.recipe();E.plan(self.group(),r);E.atomic_json(path,r);self.status.setText('Settings saved.')
            except Exception as e:self.error(e)
    def update_plan(self,*args):
        if self.loading:return
        self.buttons['run'].setEnabled(False)
        if not self.desc:return
        try:
            r=self.recipe();g=self.group();physical=g['physical']
            self.fields['fk'].setEnabled(physical)
            for k in ('vmin','vmax','sigma'):self.fields[k].setEnabled(physical and r['fk']=='Hybrid')
            self.fields['order'].setEnabled(r['bandpass'])
            self.fields['full_fk'].setEnabled(physical and r['fk']!='Off')
            self.warn.setText('Uniform distances required. Hybrid uses the target band. Check aliasing and edge effects.' if physical else 'Unavailable. No verified channel distances in metres.')
            p=E.plan(g,r)
            self.plan.setText(f"{p['channels']:,} channels × {p['samples']:,} samples   ·   {p['duration']:.4g} s\n"
             f"{p['frames']:,} frames   ·   Δf {p['df']:.4g} Hz   ·   {p['nyquist']:.5g} Hz Nyquist\n"
             f"Est. peak {p['peak']/2**30:.2f} GiB   ·   data ~{p['output']/2**20:.0f} MiB")
            self.buttons['run'].setEnabled(self.job is None)
        except Exception as e:self.plan.setText(str(e)[:245])

    def analyse(self):
        r=self.recipe();g=self.group();desc=self.desc;cat=self.cat.text().strip()
        def calc(check):
            t=tempfile.TemporaryDirectory(prefix='das-array-')
            try:
                folder=Path(t.name)
                m=E.calculate(folder,desc,g,r,cat,check)
                check('Finishing analysis…')
                return (folder,m,t)
            except Exception:
                t.cleanup();raise
        self.start(calc,self.show_result)
    def show_result(self,data):
        self.folder,self.m,self.temp=data
        m=self.m;r=m['recipe'];p=m['plan']
        self.loading=True
        self.branch.clear()
        for k in m['branches']:self.branch.addItem(F.LABEL[k],k)
        self.tabs.setTabEnabled(3,r['fk']!='Off');self.tabs.setCurrentIndex(0)
        self.loading=False
        src=m['sources'][0]['name']
        line=f"Displayed result   •   {src}   •   {r['group']}   |   trace {r['trace']:,}   |   {p['channels']:,} channels"
        line+=f"\nSamples [{r['start']}, {r['end']})    ·    trace / frame detrend {r['time_detrend']} / {r['detrend']}    ·    {r['lo']:g}–{r['hi']:g} Hz"
        if m['catalogue']:
            q=m['catalogue']
            line+=f"\nMedian paired contrast  ({q['with_flanks']:,} eligible)     "+'     '.join(f"{F.LABEL[k]} {s:.2f} dB" for k,s in m['median_db'].items() if s is not None)
        self.report.setText(line)
        self.report.setToolTip(E.caption(m))
        self.status.setText('Selected trace checks passed. '+('Export to keep this result. ' if self.temp else 'Reopened and checksums verified. ')+'Controls affect the next analysis.')
        self.draw()
    def draw(self,*args):
        if self.loading or not self.m:return
        try:
            fig=F.figure(self.folder,self.tabs.currentIndex(),self.branch.currentData())
            while self.chart.count():
                w=self.chart.takeAt(0).widget();w.hide();w.deleteLater()
            self.canvas=FigureCanvasQTAgg(fig);self.canvas.setMinimumSize(250,260)
            self.canvas.setSizePolicy(Q.QSizePolicy.Ignored,Q.QSizePolicy.Ignored)
            self.chart.addWidget(self.canvas,1)
            self.chart.addWidget(NavigationToolbar2QT(self.canvas,self))
            self.canvas.draw_idle()
        except Exception as e:self.last_detail=traceback.format_exc();self.error(e)
    def validate(self):
        folder=self.folder
        def run(check):
            E.reopen(folder,check);return E.verify(folder,check)
        self.start(run,lambda v:self.status.setText('PASS  •  '+v['scope']))
    def choose_reopen(self):
        path=Q.QFileDialog.getExistingDirectory(self,'Open exported array bundle')
        if path:self.start(lambda check:(Path(path),E.reopen(Path(path),check),None),self.show_result)
    def choose_export(self):
        path=Q.QFileDialog.getSaveFileName(self,'Enter a new bundle folder name','DAS_array_result')[0]
        if path:
            folder=self.folder
            self.start(lambda check:F.export(folder,Path(path),check),lambda d:self.status.setText('Exported and verified  •  '+str(d)))

def launch(parent):
    win=getattr(parent,'array_window',None)
    if win and win.isVisible():
        win.raise_();win.activateWindow();return
    win=ArrayWindow();parent.array_window=win
    # Retain an independent window if the launching project closes during a job.
    store=Q.QApplication.instance()
    if not hasattr(store,'arrays'):store.arrays=[]
    store.arrays=[w for w in store.arrays if w.isVisible()]+[win]
    win.show()
    try:
        if hasattr(parent,'signals') and parent.path:
            win.open_paths([parent.path],parent.recipe()['signals'][0])
        elif hasattr(parent,'tree') and parent.tree.currentItem():
            run=parent.current_run();s=parent.get_selection();a=s.resolve(run)
            paths=[];offset=0;begin=0
            for f in run.files:
                if offset<a['stop_sample'] and offset+f.samples>a['start_sample']:
                    if not paths:begin=offset
                    paths.append(str(E.adapter.assert_signature(f,parent.roots)))
                offset+=f.samples
            win.open_paths(paths,dict(start=a['start_sample']-begin,end=a['stop_sample']-begin,channels=s.channels))
    except Exception as e:win.error(e)

