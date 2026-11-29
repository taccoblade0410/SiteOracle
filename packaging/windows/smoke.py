"""Exercise the shipped runtime, GUI-to-worker IPC and GIS results from a temporary project."""
import csv
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from siteoracle.desktop import Window


def main():
    bundled = Path(sys.executable).resolve().parent.parent
    app = QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        window = Window()
        window.root = Path(tmp)
        window.load()
        window.show_inventory(bundled / "sample")
        window.run()
        deadline = time.monotonic() + 120
        while window.proc and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.01)
        if window.proc or window.progress.value() != 100:
            error = window.message.text()
            window.close()
            raise RuntimeError(f"Packaged desktop worker failed: {error}")
        with (window.output / "results.csv").open() as stream:
            candidates = list(csv.DictReader(stream))
        if len(candidates) != 4 or abs(float(candidates[0]["mean"]) - 88.1828) > .01:
            raise ValueError("Packaged worker produced unexpected candidate rankings")
        window.load()
        if window.table.rowCount() != 4:
            raise ValueError("Packaged desktop could not reopen its completed project")
        window.close()
        print("Bundled Qt desktop screened the sample, exported four candidates and reopened the project.")


if __name__ == "__main__":
    main()
