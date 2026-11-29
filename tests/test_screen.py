import csv
import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
import rasterio
import fiona
from siteoracle.engine import screen,ramp
from siteoracle.pack import sample,inventory,digest


class Screening(unittest.TestCase):
    def test_ramp(self):
        np.testing.assert_allclose(ramp(np.array([0,2,5,8,9]),2,8),[1,1,.5,0,0])

    def test_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            pack=Path(tmp)/"pack"
            sample(pack)
            manifest,paths=inventory(pack)
            with rasterio.open(paths["dem"],"r+") as ds:
                a=ds.read(1)
                a[300:310,300:310]=ds.nodata
                a[120:130,120:130]=ds.nodata
                ds.write(a,1)
            for layer in manifest["layers"]:
                if layer["id"]=="dem":layer["sha256"]=digest(paths["dem"])
            (pack/"manifest.json").write_text(json.dumps(manifest))
            run=screen(pack,Path(tmp)/"project")
            with rasterio.open(run/"status.tif") as src:
                status=src.read(1)
                self.assertEqual(set(np.unique(status)),{0,1,2,3})
            with rasterio.open(run/"score.tif") as src:
                score=src.read(1)
                self.assertTrue(np.isnan(score[status!=1]).all())
                self.assertTrue(((score[status==1]>=0)&(score[status==1]<=100)).all())
            with (run/"results.csv").open() as f:rows=list(csv.DictReader(f))
            self.assertGreater(len(rows),0)
            self.assertTrue(all(float(r["hectares"])>=5 for r in rows))
            with fiona.open(run/"candidates.gpkg") as ds:self.assertEqual(len(ds),len(rows))
            second=screen(pack,Path(tmp)/"project")
            self.assertEqual((run/"results.csv").read_bytes(),(second/"results.csv").read_bytes())
            self.assertTrue((run/"report.pdf").read_bytes().startswith(b"%PDF"))
            with paths["water"].open("ab") as f:f.write(b"changed")
            with self.assertRaisesRegex(ValueError,"checksum"):inventory(pack)

    def test_planar_slope_matches_finite_difference(self):
        with tempfile.TemporaryDirectory() as tmp:
            pack=Path(tmp)/"pack"
            sample(pack)
            manifest,paths=inventory(pack)
            with rasterio.open(paths["dem"],"r+") as ds:
                y,x=np.indices(ds.shape)
                ds.write((.03*x*30+.04*y*30).astype("float32"),1)
            for layer in manifest["layers"]:
                if layer["id"]=="dem":layer["sha256"]=digest(paths["dem"])
            (pack/"manifest.json").write_text(json.dumps(manifest))
            run=screen(pack,Path(tmp)/"project",{"weights":[1,0,0,0],"threshold":45})
            with rasterio.open(run/"score.tif") as ds:
                values=ds.read(1,masked=True).compressed()
                self.assertGreater(len(values),1000)
                np.testing.assert_allclose(values,50,atol=.01)
