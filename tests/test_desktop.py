"""Drive the actual Qt desktop and JSON-lines worker without a display server."""
import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication
from siteoracle.desktop import Window


class DesktopWorkflow(unittest.TestCase):
    def test_sample_run_and_reopen(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            window=Window()
            window.root=Path(tmp)
            window.load()
            window.demo()
            self.assertEqual(window.layers.rowCount(),6)
            window.run()
            end=time.monotonic()+90
            while window.proc and time.monotonic()<end:
                app.processEvents()
                time.sleep(.01)
            self.assertIsNone(window.proc)
            self.assertEqual(window.progress.value(),100,window.message.text())
            self.assertGreater(window.table.rowCount(),0)
            result=window.output
            window.load()
            self.assertEqual(result,window.output)
            for idx in range(window.layer.count()):
                window.layer.setCurrentIndex(idx)
                self.assertFalse(window.scene.items()[0].pixmap().isNull())
            window.close()
