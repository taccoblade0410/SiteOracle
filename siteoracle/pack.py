"""Local pack validation and reproducible fictional input generation."""
from pathlib import Path
import hashlib
import json
import fiona
import numpy as np
import rasterio as rio
from rasterio.transform import from_origin
from shapely.geometry import box, LineString, mapping

CRS = "EPSG:32643"
LAYERS = ("aoi", "dem", "cover", "water", "roads", "constraints")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(folder):
    folder = Path(folder).resolve()
    manifest = json.loads((folder / "manifest.json").read_text())
    if not isinstance(manifest.get("pack_id"),str) or not manifest["pack_id"].strip():
        raise ValueError("Missing pack ID")
    if manifest["schema_version"] != 1:
        raise ValueError("Unsupported manifest version")
    paths = {}
    for item in manifest["layers"]:
        key = item["id"]
        path = (folder / item["path"]).resolve()
        if key in paths or not path.is_relative_to(folder) or path.suffix.lower() not in {".gpkg", ".geojson", ".tif", ".tiff"}:
            raise ValueError(f"Invalid layer {key}")
        if path.stat().st_size > 2_000_000_000:
            raise ValueError(f"Layer exceeds 2 GB import limit: {key}")
        if not all(item.get(k) for k in ("source", "version", "license", "acquired_at")) or digest(path) != item["sha256"]:
            raise ValueError(f"Missing provenance or incorrect checksum for {key}")
        paths[key] = path
    if set(paths) != set(LAYERS):
        raise ValueError("Pack requires " + ", ".join(LAYERS))
    return manifest, paths


def sample(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    transform = from_origin(735000, 2541000, 30, 30)
    y, x = np.indices((680, 680))
    arrays = dict(dem=(60 + .06*x + 9*np.sin(y/39)).astype("float32"),
                  cover=np.where((x//92 + y//100)%5 == 0, 50, np.where(x%160 < 80, 60, 40)).astype("uint8"),
                  water=np.where(abs(x - 340 - 30*np.sin(y/55)) < 8, 100, 4).astype("uint8"))
    paths = {}
    for key, arr in arrays.items():
        path = folder / (key + ".tif")
        with rio.open(path, "w", driver="GTiff", crs=CRS, transform=transform, height=680, width=680,
                      count=1, dtype=arr.dtype, compress="deflate", nodata=255 if key != "dem" else -9999) as dst:
            dst.write(arr, 1)
        paths[key] = path
    for key, geoms in dict(aoi=[box(735180,2520820,755180,2540820)],
                           roads=[LineString([(735000,2527000),(755400,2537700)]),LineString([(739000,2520600),(739000,2541000)])],
                           constraints=[box(743000,2530000,746000,2535000)]).items():
        path = folder / (key + ".gpkg")
        with fiona.open(path, "w", driver="GPKG", crs=CRS, schema={"geometry":geoms[0].geom_type,"properties":{}}) as dst:
            for geom in geoms:
                dst.write({"geometry":mapping(geom),"properties":{}})
        paths[key] = path
    manifest = {"schema_version":1,"pack_id":"sanand-fictional-v1","layers":[
        dict(id=k,path=p.name,sha256=digest(p),source="SiteOracle synthetic generator",version="1",
             acquired_at="2026-11-29",license="CC0-1.0",crs=CRS) for k,p in paths.items()]}
    (folder/"manifest.json").write_text(json.dumps(manifest,indent=2))
