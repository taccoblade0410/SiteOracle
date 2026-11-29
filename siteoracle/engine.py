"""Metric, local-only warehouse screening on a common 30 m UTM grid."""
from contextlib import closing
import csv
import json
import math
import sqlite3
import tempfile
import uuid
from pathlib import Path
import fiona
import numpy as np
import rasterio as rio
from rasterio.features import rasterize, shapes
from rasterio.warp import reproject, Resampling, transform_geom
from scipy import ndimage as ndi
from shapely.geometry import shape, mapping, MultiPolygon
from shapely.ops import unary_union
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from .pack import CRS, inventory

DEFAULT = dict(weights=[.30,.35,.20,.15], threshold=70, min_ha=5, width_m=60,
               slope_good=2,slope_bad=8,road_good=500,road_bad=5000,water_limit=80,seed=42)
NAMES = ("slope","road","cover","water")


def geometries(path):
    with fiona.open(path) as src:
        if not src.crs:
            raise ValueError(f"Missing CRS in {path.name}")
        return [shape(transform_geom(src.crs, CRS, f["geometry"])) for f in src if f["geometry"]]


def ramp(values, good, bad):
    if bad <= good:
        raise ValueError("Upper ramp threshold must exceed lower threshold")
    return np.clip((bad-values)/(bad-good),0,1)


def screen(pack, project, options=None, progress=lambda phase,pct: None):
    cfg = DEFAULT | (options or {})
    w = np.asarray(cfg["weights"], dtype=float)
    if w.shape != (4,) or not np.isclose(w.sum(),1) or not np.all(w>=0):
        raise ValueError("Four nonnegative weights must sum to one")
    if not (0<=cfg["threshold"]<=100 and cfg["min_ha"]>0 and cfg["width_m"]>=0 and 0<=cfg["water_limit"]<=100):
        raise ValueError("Invalid screening thresholds")
    manifest, paths = inventory(pack)
    progress("Aligning layers",10)
    aoi = unary_union(geometries(paths["aoi"]))
    if aoi.is_empty or not aoi.is_valid or aoi.area<=0:
        raise ValueError("A valid polygon boundary is required")
    xmin,ymin,xmax,ymax = aoi.bounds
    left,top = math.floor(xmin/30)*30-60, math.ceil(ymax/30)*30+60
    size = (math.ceil((top-ymin)/30)+2,math.ceil((xmax-left)/30)+2)
    if math.prod(size)>4_000_000:
        raise ValueError("AOI exceeds 4 million cells. Select a smaller AOI.")
    tf = rio.transform.from_origin(left,top,30,30)

    def burn(geoms,touch=False):
        return rasterize(geoms,out_shape=size,transform=tf,all_touched=touch).astype(bool) if geoms else np.zeros(size,bool)

    def read(key):
        dest = np.full(size,np.nan,np.float32)
        with rio.open(paths[key]) as src:
            reproject(rio.band(src,1),dest,dst_crs=CRS,dst_transform=tf,dst_nodata=np.nan,
                      resampling=Resampling.bilinear if key=="dem" else Resampling.nearest)
        if not np.isfinite(dest[inside]).any():
            raise ValueError(f"No usable {key} coverage")
        return dest

    inside = burn([aoi])
    dem,cover,water = map(read,("dem","cover","water"))
    dy,dx = np.gradient(dem,30)
    slope = 100*np.hypot(dx,dy)
    slope[~np.isfinite(dem)] = np.nan
    # Include roads outside the AOI up to the zero-preference distance.
    pad = math.ceil(cfg["road_bad"]/30)+1
    padded = (size[0]+2*pad,size[1]+2*pad)
    if pad<1 or math.prod(padded)>8_000_000:
        raise ValueError("Road distance buffer exceeds processing budget")
    roads = geometries(paths["roads"])
    if not roads:
        raise ValueError("Road inventory is empty")
    road_grid = rasterize(roads,out_shape=padded,transform=tf*rio.Affine.translation(-pad,-pad),all_touched=True)
    distance = ndi.distance_transform_edt(road_grid==0)[pad:-pad,pad:-pad]*30 if road_grid.any() else np.full(size,cfg["road_bad"])
    cover_pref = np.full(size,np.nan)
    for code,value in {10:.2,20:.5,30:.8,40:.7,50:0,60:1,70:0,80:0,90:.1,95:.1,100:.4}.items():
        cover_pref[cover==code] = value
    criteria = np.array([ramp(slope,cfg["slope_good"],cfg["slope_bad"]),ramp(distance,cfg["road_good"],cfg["road_bad"]),
                         cover_pref,np.where((water>=0)&(water<=100),1-water/100,np.nan)])
    reasons = (np.isin(cover,[50,80]).astype("uint8") + 2*((water>=cfg["water_limit"])&(water<=100)) +
               4*burn(geometries(paths["constraints"]),True)).astype("uint8")
    missing = ~np.all(np.isfinite(criteria),axis=0)
    status = np.where(~inside,0,np.where(reasons>0,2,np.where(missing,3,1))).astype("uint8")
    score = np.where(status==1,np.einsum("i,ijk->jk",w,criteria)*100,np.nan)
    progress("Measuring candidate zones",55)
    labels,count = ndi.label(score>=cfg["threshold"])
    records = []
    for geo, idx in shapes(labels.astype("int32"),mask=labels>0,transform=tf):
        idx=int(idx)
        geom=shape(geo).intersection(aoi)
        area=geom.area/10000
        if area<cfg["min_ha"]:
            continue
        if cfg["width_m"] and geom.buffer(-cfg["width_m"]/2).is_empty:
            continue
        mask=labels==idx
        row=dict(zone=idx,hectares=area,mean=float(score[mask].mean()),minimum=float(score[mask].min()))
        row.update({name:float(arr[mask].mean()) for name,arr in zip(NAMES,criteria)})
        records.append((geom,row))
    records.sort(key=lambda rec:(-rec[1]["mean"],rec[1]["zone"]))
    if records:
        active=w>0
        draws=np.random.default_rng(cfg["seed"]).dirichlet(w[active]*100,100)
        means=np.array([[r[n] for n in NAMES] for _,r in records])
        ranks=np.argsort(np.argsort(-(draws@means[:,active].T),axis=1,kind="stable"),axis=1)+1
        for i,(_,r) in enumerate(records):
            r.update(rank=i+1,median=float(np.median(ranks[:,i])),best=int(ranks[:,i].min()),worst=int(ranks[:,i].max()),top3=float((ranks[:,i]<=3).mean()))
    project=Path(project)
    runs=project/"runs"
    runs.mkdir(exist_ok=True,parents=True)
    run_id=uuid.uuid4().hex
    progress("Writing GIS files and report",80)
    with tempfile.TemporaryDirectory(dir=runs) as temp:
        out=Path(temp)/"output"
        out.mkdir()
        for key,arr in dict(score=score,status=status,reasons=np.where(inside,reasons,255).astype("uint8"),
                            **{n:np.where(inside,a,np.nan) for n,a in zip(NAMES,criteria)}).items():
            byte=arr.dtype==np.uint8
            with rio.open(out/(key+".tif"),"w",driver="GTiff",height=size[0],width=size[1],count=1,crs=CRS,
                          transform=tf,dtype="uint8" if byte else "float32",nodata=(0 if key=="status" else 255) if byte else np.nan,compress="deflate") as dst:
                dst.write(arr,1)
        fields={k:("int" if k in ("zone","rank","best","worst") else "float") for k in ("zone","rank","hectares","mean","minimum",*NAMES,"median","best","worst","top3")}
        with fiona.open(out/"candidates.gpkg","w",driver="GPKG",crs=CRS,schema={"geometry":"MultiPolygon","properties":fields}) as ds, (out/"results.csv").open("w",newline="") as file:
            writer=csv.DictWriter(file,fieldnames=fields)
            writer.writeheader()
            for geom,row in records:
                ds.write({"geometry":mapping(MultiPolygon([geom]) if geom.geom_type=="Polygon" else geom),"properties":row})
                writer.writerow(row)
        rgb=np.zeros((*size,3),dtype="uint8")
        rgb[:]=[236,239,231]
        for code,color in [(2,[147,91,72]),(3,[145,147,150])]:
            rgb[status==code]=color
        t=np.nan_to_num(score)/100
        rgb[status==1]=(np.array([227,215,134])+(np.array([25,109,88])-np.array([227,215,134]))*t[...,None])[status==1]
        for geom,_ in records:
            rgb[burn([geom.boundary],True)]=[21,49,53]
        img=Image.fromarray(rgb)
        img.thumbnail((1000,1000))
        img.save(out/"map.png")
        (out/"run.json").write_text(json.dumps(dict(algorithm=1,pack=manifest,config=cfg,crs=CRS,cell_m=30,
            status_counts={str(i):int((status==i).sum()) for i in (1,2,3)}),indent=2))
        eligibility=rgb.copy()
        eligibility[status==1]=[25,109,88]
        for name,array in [("eligibility",eligibility)]+[(n,None) for n in NAMES]:
            if array is None:
                value=criteria[NAMES.index(name)]
                array=(np.array([227,215,134])+np.nan_to_num(value)[...,None]*np.array([-202,-106,-46])).astype("uint8")
                array[~np.isfinite(value)]=[145,147,150]
                array[~inside]=[236,239,231]
            preview=Image.fromarray(array)
            preview.thumbnail((1000,1000))
            preview.save(out/(name+".png"))
        pdf=Canvas(str(out/"report.pdf"))
        pdf.drawString(44,790,"SiteOracle | Warehouse screening")
        pdf.drawString(44,765,f'{manifest["pack_id"]}   |   {len(records)} candidate zones   |   30 m grid')
        pdf.drawImage(str(out/"map.png"),44,300,460,440,preserveAspectRatio=True)
        pdf.drawString(44,268,"Green: suitable   Brown: excluded   Grey: unknown   Outline: candidate")
        pdf.drawString(44,240,"Preliminary screening. Verify ownership, access, zoning and site conditions.")
        pdf.showPage()
        lines=[f"{k}: {v}" for k,v in cfg.items()]+[f'{l["id"]}: {l["source"]} / {l["version"]} / {l["license"]}' for l in manifest["layers"]]
        lines += [f'Rank {r["rank"]}: zone {r["zone"]}, {r["hectares"]:.1f} ha, mean {r["mean"]:.1f}' for _,r in records]
        for i,line in enumerate(lines):
            if i and i%36==0: pdf.showPage()
            pdf.drawString(44,790-20*(i%36),line[:105])
        pdf.save()
        out.rename(runs/run_id)
    with closing(sqlite3.connect(project/"catalog.sqlite")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, pack TEXT, zones INTEGER)")
        db.execute("INSERT INTO runs VALUES (?,?,?)",(run_id,manifest["pack_id"],len(records)))
    return runs/run_id
