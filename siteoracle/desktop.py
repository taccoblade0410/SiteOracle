import csv
import json
import sys
import shutil
import tempfile
from pathlib import Path
from PySide6.QtCore import QProcess, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QApplication,QWidget,QHBoxLayout,QVBoxLayout,QLabel,QPushButton,
    QFileDialog,QMessageBox,QDoubleSpinBox,QFormLayout,QProgressBar,QTableWidget,QTableWidgetItem,QTabWidget,QComboBox,QGraphicsView,QGraphicsScene)
from .pack import inventory,sample,digest
from .engine import DEFAULT,NAMES


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SiteOracle · Warehouse screening")
        self.resize(1120,760)
        self.root=Path.home()/"Documents"/"SiteOracle"/"projects"/"sanand-demo"
        self.proc=None
        layout=QHBoxLayout(self)
        controls=QVBoxLayout()
        layout.addLayout(controls,1)
        controls.addWidget(QLabel("<h1>SiteOracle</h1>Ahmedabad–Sanand · Warehouse"))
        def button(title,callback):
            widget=QPushButton(title)
            widget.clicked.connect(callback)
            controls.addWidget(widget)
            return widget
        button("Open project folder",self.project_dialog)
        button("Use synthetic sample",self.demo)
        button("Import local pack",self.import_pack)
        self.source=QLabel()
        self.source.setWordWrap(True)
        controls.addWidget(self.source)
        form=QFormLayout()
        controls.addLayout(form)
        self.inputs={}
        for key,title,maximum in [(n,n.title()+" weight (%)",100) for n in NAMES]+[
            ("threshold","Score cutoff",100),("min_ha","Minimum hectares",40000),("width_m","Minimum width (m)",5000),
            ("slope_good","Optimal slope (%)",99),("slope_bad","Zero-score slope (%)",100),
            ("road_good","Optimal road distance (m)",10000),("road_bad","Zero-score distance (m)",10000),
            ("water_limit","Water exclusion (%)",100)]:
            box=QDoubleSpinBox()
            box.setRange(.01 if key=="min_ha" else 0,maximum)
            self.inputs[key]=box
            form.addRow(title,box)
        self.start=button("Run screening",self.run)
        self.cancel=button("Cancel run",self.stop)
        self.progress=QProgressBar()
        controls.addWidget(self.progress)
        self.message=QLabel()
        self.message.setWordWrap(True)
        controls.addWidget(self.message)
        controls.addStretch()
        self.tabs=QTabWidget()
        layout.addWidget(self.tabs,3)
        map_panel=QWidget()
        map_layout=QVBoxLayout(map_panel)
        self.layer=QComboBox()
        self.layer.addItems(["Suitability and candidate outlines","Eligibility","Slope","Road proximity","Land cover","Surface water"])
        self.layer.currentIndexChanged.connect(self.draw_map)
        map_layout.addWidget(self.layer)
        self.scene=QGraphicsScene(self)
        self.map=QGraphicsView(self.scene)
        self.map.setDragMode(QGraphicsView.ScrollHandDrag)
        map_layout.addWidget(self.map)
        nav=QHBoxLayout()
        for title,factor in [("Zoom in",1.4),("Zoom out",1/1.4)]:
            btn=QPushButton(title)
            btn.clicked.connect(lambda checked=False,f=factor:self.map.scale(f,f))
            nav.addWidget(btn)
        map_layout.addLayout(nav)
        map_layout.addWidget(QLabel("Green: higher preference    Brown: excluded    Grey: unknown    Outline: candidate"))
        self.tabs.addTab(map_panel,"Screening map")
        self.table=QTableWidget()
        self.tabs.addTab(self.table,"Candidate evidence")
        self.layers=QTableWidget()
        self.tabs.addTab(self.layers,"Source inventory")
        self.open_output=button("Open run exports",lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.output))))
        self.load()

    def load(self):
        file=self.root/"project.json"
        config=json.loads(file.read_text()) if file.exists() else {}
        self.pack=Path(config["pack"]) if config.get("pack") else None
        cfg=DEFAULT|config.get("config",{})
        for key,box in self.inputs.items():
            box.setValue(cfg["weights"][NAMES.index(key)]*100 if key in NAMES else cfg[key])
        self.source.setText(f'Project: {self.root.name}\nPack: {self.pack or "Select a pack"}')
        self.layers.clear()
        self.layers.setRowCount(0)
        if self.pack:
            try: self.show_inventory(self.pack)
            except Exception as exc: self.message.setText(str(exc))
        self.output=None
        self.scene.clear()
        self.scene.addText("Select a pack and run screening to view suitability.")
        self.table.setRowCount(0)
        self.open_output.setEnabled(False)
        last=config.get("last_run")
        if last and (self.root/"runs"/Path(last).name/"results.csv").exists():
            self.display(self.root/"runs"/Path(last).name)

    def project_dialog(self):
        if self.proc:return
        path=QFileDialog.getExistingDirectory(self,"Open or create a SiteOracle project")
        if path:
            self.root=Path(path)
            self.load()

    def demo(self):
        if self.proc:return
        try:
            folder=self.root/"sample"
            if not folder.exists():sample(folder)
            self.show_inventory(folder)
        except Exception as exc:QMessageBox.warning(self,"Sample pack",str(exc))

    def import_pack(self):
        if self.proc:return
        path=QFileDialog.getExistingDirectory(self,"Select folder containing manifest.json")
        if path:
            try:
                folder=Path(path)
                manifest,paths=inventory(folder)
                inputs=self.root/"inputs"
                inputs.mkdir(parents=True,exist_ok=True)
                snapshot=inputs/digest(folder/"manifest.json")
                if not snapshot.exists():
                    with tempfile.TemporaryDirectory(dir=inputs) as tmp:
                        stage=Path(tmp)/"pack"
                        stage.mkdir()
                        for item in manifest["layers"]:
                            target=stage/paths[item["id"]].name
                            if target.exists():raise ValueError("Layer filenames must be unique")
                            shutil.copyfile(paths[item["id"]],target)
                            item["path"]=target.name
                        (stage/"manifest.json").write_text(json.dumps(manifest,indent=2))
                        inventory(stage)
                        stage.rename(snapshot)
                self.show_inventory(snapshot)
            except Exception as exc:QMessageBox.warning(self,"Import failed",str(exc))

    def show_inventory(self,folder):
        manifest,_=inventory(folder)
        self.pack=folder
        self.source.setText(f'Project: {self.root.name}\nPack: {manifest["pack_id"]}')
        self.fill(self.layers,manifest["layers"],["id","source","version","acquired_at","license"])

    @staticmethod
    def fill(table,rows,fields):
        table.setRowCount(len(rows))
        table.setColumnCount(len(fields))
        table.setHorizontalHeaderLabels(fields)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        for i,row in enumerate(rows):
            for j,key in enumerate(fields):
                table.setItem(i,j,QTableWidgetItem(str(row[key])))
        table.resizeColumnsToContents()

    def run(self):
        if self.proc:return
        if not self.pack:
            self.message.setText("Select a data pack first.")
            return
        cfg={k:b.value() for k,b in self.inputs.items() if k not in NAMES}
        cfg["weights"]=[self.inputs[n].value()/100 for n in NAMES]
        self.root.mkdir(parents=True,exist_ok=True)
        self.settings=dict(pack=str(self.pack),config=cfg)
        self.proc=QProcess(self)
        self.proc.readyReadStandardOutput.connect(self.events)
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(lambda e:self.message.setText(str(e)))
        self.start.setEnabled(False)
        self.progress.setValue(0)
        self.proc.start(sys.executable,["worker"] if getattr(sys,"frozen",False) else ["-m","siteoracle","worker"])
        self.proc.write((json.dumps(dict(id="desktop",method="screen",params=dict(self.settings,project=str(self.root))))+"\n").encode())
        self.proc.closeWriteChannel()

    def events(self):
        while self.proc.canReadLine():
            e=json.loads(bytes(self.proc.readLine()))
            if e["event"]=="progress":
                self.progress.setValue(e["pct"])
                self.message.setText(e["phase"])
            elif e["event"]=="error":self.message.setText(e["message"])
            else:
                self.display(Path(e["directory"]))
                self.settings["last_run"]=self.output.name
                (self.root/"project.json").write_text(json.dumps(self.settings,indent=2))
                self.progress.setValue(100)
                self.message.setText("Screening complete.")

    def display(self,path):
        self.output=path
        self.draw_map()
        self.map.setToolTip("Green: higher suitability. Brown: excluded. Grey: unknown. Outlines: candidate zones.")
        with (path/"results.csv").open() as f:
            rows=csv.DictReader(f)
            self.fill(self.table,list(rows),rows.fieldnames)
        self.open_output.setEnabled(True)

    def draw_map(self):
        if not getattr(self,"output",None):return
        filename=["map","eligibility",*NAMES][self.layer.currentIndex()]
        self.scene.clear()
        item=self.scene.addPixmap(QPixmap(str(self.output/(filename+".png"))))
        self.scene.setSceneRect(item.boundingRect())
        self.map.fitInView(item,Qt.KeepAspectRatio)

    def stop(self):
        if self.proc:self.proc.kill()

    def finished(self,code):
        if code:self.message.setText("Worker stopped. Previous completed runs are available in the project.")
        self.proc.deleteLater()
        self.proc=None
        self.start.setEnabled(True)

    def closeEvent(self,event):
        if self.proc:
            proc=self.proc
            self.stop()
            proc.waitForFinished()
        event.accept()


def launch():
    app=QApplication([])
    app.setStyle("Fusion")
    window=Window()
    window.show()
    sys.exit(app.exec())
