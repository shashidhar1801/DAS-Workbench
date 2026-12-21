import multiprocessing
from das_workbench.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    import os, traceback
    try:
        raise SystemExit(main())
    except Exception:
        # Console-free test runners need a traceback even with no standard streams.
        if not os.environ.get("DAS_DIAGNOSTIC_LOG"):
            raise
        with open(os.environ["DAS_DIAGNOSTIC_LOG"], "a", encoding="utf-8") as log:
            traceback.print_exc(file=log)
        raise SystemExit(1)
