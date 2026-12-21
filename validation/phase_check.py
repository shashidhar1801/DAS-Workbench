"""Drive the production Qt project window. Supply path answers, never numeric results."""
from pathlib import Path
import shutil, sys, time, traceback
from PySide6 import QtWidgets as Q, QtCore
from das_workbench.contracts import atomic_json, read_json, file_hash
from das_workbench.ui import MainWindow, ExportDialog


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def execute(args):
    out = Path(args.output).resolve()
    out.mkdir(parents=True)
    app = Q.QApplication.instance() or Q.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    report = dict(status="FAIL", frozen=bool(getattr(sys, "frozen", False)),
                  platform=app.platformName(), requested=args.backend, steps=[],
                  expect_fallback=args.expect_fallback)
    project = out / "OOI project 海"
    project.mkdir()
    dialogs = Q.QFileDialog
    original = dialogs.getOpenFileName, dialogs.getExistingDirectory
    w = MainWindow()

    def step(name):
        report["steps"].append(name)
        atomic_json(out / "phase.json", report)

    def wait(condition, seconds=180):
        deadline = time.monotonic() + seconds
        while not condition():
            app.processEvents()
            time.sleep(.008)
            if w.last_error or time.monotonic() > deadline:
                raise RuntimeError(str(w.last_error or w.status.text()))
        app.processEvents()

    def shot(name, window=None):
        app.processEvents()
        require((window or w).grab().save(str(out / (name + ".png"))), name)
        step(name)

    def resume():
        w.jobs.setCurrentRow(0)
        next(b for b in w.findChildren(Q.QPushButton) if b.text() == "Resume selected").click()
        require(w.process is not None, "Resume did not start a worker")

    try:
        w.show()
        app.processEvents()
        report["dpi_ratio"] = w.devicePixelRatioF()
        dialogs.getExistingDirectory = lambda *a, **k: str(project)
        w.choose_project()
        recording = Path(args.recording).resolve(strict=True)
        dialogs.getOpenFileName = lambda *a, **k: (str(recording), "")
        w.open_file()
        wait(lambda: w.process is None)
        require(len(w.runs) == 1 and float(w.current_run().first.rate) == 200, "Expected 200 Hz OOI run")
        w.channels.setText("32600")
        require(not w.run_button.isEnabled(), "Invalid channel not blocked")
        report["invalid_selection"] = w.resolution.text()
        w.channels.setText("13760:13764" if args.expect_fallback else "13760:13824")
        w.window.setText("1")
        w.welch_hop.setText("0.5")
        w.stft_hop.setText("0.5")
        w.band.setText("14:28")
        w.backend.setCurrentIndex(w.backend.findData(args.backend))
        require(w.backend.currentData() == args.backend and w.run_button.isEnabled(), w.resolution.text())
        shot("01_selection")
        w.run_button.click()
        job = Path(w.current_task["directory"])
        if not args.expect_fallback:
            wait(lambda: len(list((job / "units").glob("*.json"))) >= 2)
            w.pause_button.click()
            require("Pause acknowledged" in w.status.text(), w.status.text())
            wait(lambda: w.process is None)
            paused = read_json(job / "job.json")
            require(paused["state"] == "paused" and 2 <= paused["completed_units"] < paused["total_units"], "Pause")
            report["paused_after"] = paused["completed_units"]
            shot("02_paused")
            w.close()
            w = MainWindow(str(project))
            w.show()
            app.processEvents()
            require(w.backend.currentData() == args.backend, "Saved backend")
            kept, damaged = sorted((job / "units").glob("*.h5"))[:2]
            signature = kept.stat().st_mtime_ns, file_hash(kept)
            # Only damage an output unit in this new test project.
            damaged.write_bytes(b"interrupted test unit")
            resume()
            wait(lambda: w.result is not None and w.process is None)
            final = read_json(job / "job.json")
            require(final["state"] == "completed" and paused["fingerprint"] == final["fingerprint"], "Identity")
            require(signature == (kept.stat().st_mtime_ns, file_hash(kept)), "Valid checkpoint not reused")
            require(file_hash(damaged) == read_json(damaged.with_suffix(".json"))["sha256"]
                    and damaged.stat().st_size > 100, "Invalid checkpoint not rebuilt")
            step("valid checkpoint reused and damaged unit rebuilt")
        else:
            wait(lambda: w.result is not None and w.process is None)
        manifest = read_json(job / "result_manifest.json")
        report["backends"] = manifest["backends"]
        records = [read_json(p) for p in sorted((job / "units").glob("*.json"))]
        spectral = [x["backend"] for x in records if "_rms_" not in x["unit_key"]]
        require(spectral and len(records) == read_json(job / "job.json")["total_units"], "Missing units")
        report["spectral_batches"] = len(spectral)
        report["snapshot"] = w.snapshot.text()
        w.tabs.setCurrentWidget(w.spec)
        require(w.spec_bar is not None, "Missing colour scale")
        shot("03_spectrogram")
        if args.expect_fallback:
            require("CPU fallback" in w.snapshot.text() and
                    all(x["executed"] == "cpu" and x.get("fallback") for x in spectral), "Missing fallback")
        else:
            require(all(x["executed"] == args.backend and not x.get("fallback") for x in spectral), "Backend drift")
            if args.backend in ("cupy", "mlx"):
                expected = "5090" if args.backend == "cupy" else "Apple"
                require(all(x.get("cpu_audit_each_batch") and expected in x["device"]["name"] and
                            x["audit"]["relative_integrated_error"] <= 1e-4 and
                            x["audit"]["max_supported_bin_db_error"] <= .05 and
                            x["audit"]["zero_residual_power"] <= 1e-12 for x in spectral), "Unverified GPU batch")
            parent = out / "Figure export 海"
            parent.mkdir()
            dialogs.getExistingDirectory = lambda *a, **k: str(parent)
            def accept_export():
                box = app.activeModalWidget()
                if isinstance(box, ExportDialog):
                    shot("04_export_dialog", box)
                    box.findChild(Q.QDialogButtonBox).button(Q.QDialogButtonBox.Ok).click()
                elif box:
                    box.reject()
            QtCore.QTimer.singleShot(250, accept_export)
            w.export_button.click()
            wait(lambda: w.process is None)
            bundle, = parent.iterdir()
            checks = read_json(bundle / "bundle_checksums.json")
            require({"figure.pdf", "figure.png", "figure.svg", "result.h5"} <= checks.keys() and
                    all(file_hash(bundle / name) == val for name, val in checks.items()), "Export digest")
            require(file_hash(bundle / "result.h5") == manifest["numeric_sha256"], "Numeric export")
            dialogs.getExistingDirectory = lambda *a, **k: str(bundle)
            w.browse_result()
            wait(lambda: w.process is None)
            require(Path(w.result_directory) == bundle and w.result["manifest"] == manifest, "Reopen")
            shot("05_reopened")
        report["status"] = "PASS"
        step("complete")
        return 0
    except Exception:
        report["error"] = traceback.format_exc()
        step("error")
        return 1
    finally:
        dialogs.getOpenFileName, dialogs.getExistingDirectory = original
        if w.process is None:
            w.close()

