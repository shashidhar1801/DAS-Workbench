# Build natively on each target platform.
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, copy_metadata
root = Path(SPECPATH).parent

datas = [(str(root/'LICENSE'),'licenses')]
datas += [(str(root/'packaging/qt_notices'),'licenses/qt_notices')]
from importlib.metadata import distribution, distributions
if sys.platform == 'win32':
    # Preserve the notices supplied with the exact installed Windows wheels.
    for wheel in distributions():
        pkg = wheel.metadata['Name']
        for member in wheel.files or ():
            path = Path(str(member))
            if '..' in path.parts or path.is_absolute():
                continue
            if any(key in path.name.lower() for key in ('license','copying','notice','eula','copyright')) and wheel.locate_file(member).is_file():
                datas.append((str(wheel.locate_file(member)), 'licenses/wheels/'+pkg+'/'+str(path.parent)))
    datas.append((str(root/'THIRD_PARTY_NOTICES.md'), 'licenses'))
# Preserve every installed runtime distribution licence in the bundled notices.
for pkg in ['numpy','scipy','h5py','matplotlib','PySide6','shiboken6','PySide6_Essentials','PySide6_Addons','pyqtgraph','psutil','mlx','mlx-metal','pillow','fonttools','contourpy','cycler','kiwisolver','pyparsing','python-dateutil','six','packaging']:
    if pkg in ('mlx','mlx-metal') and sys.platform!='darwin':
        continue
    # Newer python-dateutil no longer installs six.
    if pkg == 'six' and not any(w.metadata['Name'].lower() == 'six' for w in distributions()):
        continue
    dist = distribution(pkg)
    for f in dist.files or []:
        if any(token in str(f).lower() for token in ('license','copying','notice')) and dist.locate_file(f).is_file():
            datas.append((str(dist.locate_file(f)), 'licenses/'+pkg+'/'+str(Path(str(f)).parent)))
datas += [(str(root/'validation/public_reference.py'),'validation_source')]
for package in ['numpy','scipy','h5py','matplotlib','PySide6','pyqtgraph','psutil']:
    datas += copy_metadata(package)
hiddenimports = ['scipy.signal','scipy.fft','scipy.special','matplotlib.backends.backend_agg',
                 'matplotlib.backends.backend_pdf','matplotlib.backends.backend_svg','matplotlib.backends.backend_qtagg']
binaries = []
runtime_hooks = []
if sys.platform == 'darwin':
    datas += copy_metadata('mlx')
    datas += collect_data_files('mlx')
    binaries += collect_dynamic_libs('mlx')
    # MLX's native extension imports these modules dynamically during NB_MODULE.
    hiddenimports += ['mlx.core','mlx._reprlib_fix','mlx.__array_api_info']
# Windows builds are local candidates. External CUDA libraries still need a clean-host check.
if sys.platform=='win32':
    import os
    import importlib.util
    if os.environ.get('DAS_BUILD_CUDA')=='1':
        from PyInstaller.utils.hooks import collect_all
        if importlib.util.find_spec('cupy') is None:
            raise RuntimeError('CUDA candidate requested without a CuPy installation')
        # Include extensions loaded by Cython at runtime, without importing test suites.
        for pkg in ('cupy-cuda13x','cuda-core','cuda-pathfinder','cuda-bindings','nvmath-python'):
            dist = distribution(pkg)
            datas += copy_metadata(pkg)
            for member in dist.files or ():
                p = Path(str(member))
                if not p.parts or p.parts[0] not in ('cuda','cupy','cupyx','cupy_backends','nvmath'):
                    continue
                if p.suffix == '.pyd':
                    hiddenimports.append('.'.join((*p.parts[:-1],p.name.split('.')[0])))
                elif p.suffix in ('.h','.hpp','.cuh','.json','.inl','.cu','.jinja','.jinja2'):
                    datas.append((str(dist.locate_file(member)),str(p.parent)))
                elif p.suffix == '.py' and p.parts[0] == 'cuda':
                    hiddenimports.append('.'.join(p.with_suffix('').parts).removesuffix('.__init__'))
        hiddenimports += ['cupy.fft','nvmath.fft','nvmath.internal.tensor_ifc_cupy','nvmath.internal.package_ifc_cupy',
                          'nvmath.internal.tensor_ifc_numpy','graphlib','cupy._core._ufuncs',
                          'cupy._core._fusion_op','cupy._core._fusion_optimization','cupy.testing']
        # The merged wheel rewrites cuda.core.__path__ at import time.
        # Keep its Python modules beside the versioned Cython extensions.
        core = Path(distribution('cuda-core').locate_file('cuda/core/cu13'))
        datas += [(str(p), 'cuda/core/cu13/'+str(p.parent.relative_to(core))) for p in core.rglob('*.py')]
        # Several wheels share the same hashed MSVC runtime. A single wheel-local
        # copy can be inaccessible when a different extension is imported first.
        private = Path(distribution('cupy-cuda13x').locate_file('cupy_cuda13x.libs'))
        for dll in private.glob('msvcp140-*.dll'):
            binaries.append((str(dll), '.'))
        for pkg in ('cuda-toolkit','nvidia-cuda-runtime','nvidia-cufft','nvidia-cuda-nvrtc','nvidia-nvjitlink',
                    'nvidia-cublas','nvidia-curand','nvidia-cusolver','nvidia-cusparse'):
            datas += copy_metadata(pkg)
        ctk = Path(distribution('nvidia-cuda-runtime').locate_file('nvidia/cu13'))
        for dll in (ctk/'bin/x86_64').glob('*.dll'):
            if dll.name.lower().startswith(('cudart64','cufft64','cublas64','cublaslt64','cusparse64',
                                            'curand64','cusolver64','nvjitlink_','nvrtc64','nvrtc-builtins64')):
                datas.append((str(dll),'nvidia/cu13/bin/x86_64'))
        for name in ('cuda.h','cuda_runtime_api.h','cuComplex.h','vector_types.h','vector_functions.h',
                     'device_types.h','cuda_fp16.h','cuda_fp16.hpp','cuda_bf16.h','cuda_bf16.hpp',
                     'cuda_fp8.h','cuda_fp8.hpp','cuda_fp6.h','cuda_fp6.hpp','cuda_fp4.h','cuda_fp4.hpp'):
            if (ctk/'include'/name).is_file():
                datas.append((str(ctk/'include'/name),'nvidia/cu13/include'))
        runtime_hooks.append(str(root/'packaging/windows_cuda.py'))
    elif importlib.util.find_spec('cupy') is not None:
        raise RuntimeError('Use a clean CPU environment or set DAS_BUILD_CUDA=1 explicitly')
a = Analysis([str(root/'launch.py')], pathex=[str(root)], binaries=binaries, datas=datas,
             hiddenimports=hiddenimports, runtime_hooks=runtime_hooks,
             excludes=['PySide6.QtWebEngineCore','PySide6.QtWebEngineWidgets','PySide6.QtPdf',
                       'PySide6.QtQml','PySide6.QtQuick','tkinter','IPython','pytest'],
             noarchive=False)
# QtGui's hook collects all installed input plugins, including an unused
# GPL-only virtual keyboard. This desktop application uses native input.
# Exclude its plugin, QML resources and dependent frameworks from distribution.
def public_runtime_entry(entry):
    return not any(token in str(entry[0]).lower() or token in str(entry[1]).lower()
                   for token in ('virtualkeyboard', 'qtvirtualkeyboard'))
a.binaries = [entry for entry in a.binaries if public_runtime_entry(entry)]
a.datas = [entry for entry in a.datas if public_runtime_entry(entry)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='DAS Workbench',
          debug=False, strip=False, upx=False, console=False, target_arch='arm64' if sys.platform=='darwin' else None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='DAS Workbench')
if sys.platform == 'darwin':
    app = BUNDLE(coll, name='DAS Workbench.app', bundle_identifier='org.dasresearch.workbench',
                 info_plist={'NSHighResolutionCapable':True,'CFBundleShortVersionString':'0.4.0','CFBundleVersion':'40000',
                             'NSHumanReadableCopyright':'Copyright 2026 DAS Workbench contributors. MIT; dependency licences retained.'})
