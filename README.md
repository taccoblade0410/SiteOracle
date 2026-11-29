# SiteOracle

An offline desktop workbench for preliminary warehouse site screening around Ahmedabad–Sanand. The included generator creates a fictional 20 km × 20 km study area. Every run produces GIS layers and a source inventory. Use licensed, verified inputs for a real study.

## Run locally

Use Python 3.12 x64. From the repository root create a virtual environment with `python -m venv .venv`. Activate it with `.venv\Scripts\activate` on Windows or `source .venv/bin/activate` on Linux, then run:

    python -m pip install -r requirements.txt
    python -m siteoracle

Choose **Use synthetic sample**, then **Run screening**. Explore the map layers and candidate evidence. Change a weight (keeping the total at 100%) or the minimum area and rerun. **Open run exports** opens the completed run. Projects default to Documents/SiteOracle/projects/sanand-demo. Open a project folder to restore its last successful desktop run.

## CLI

    python -m siteoracle sample sample-pack
    python -m siteoracle screen sample-pack demo-project
    python -m unittest discover -s tests -v

Pass `--config config.json` to override defaults, e.g. `{"min_ha":10,"weights":[0.4,0.25,0.2,0.15]}`. Use the config object inside a previous run.json to replay its parameters against the identical pack. The Qt desktop launches the Python worker over local stdin/stdout. No server, account, or online tiles are required.

## Input contract

Use a generated sample manifest as the starting template. Import a local folder with six layers: AOI polygon, elevation (metres), WorldCover categorical codes, surface water occurrence (0–100%), qualifying road lines, and verified constraint polygons (an explicitly empty layer is supported). Each vector file contains one layer. Provide spatial references, NoData metadata, hashes and attribution. Filter roads to appropriate mapped classes before packaging and verify vector coverage across the AOI and road buffer. A pack asserts complete vector coverage. The importer cannot infer missing roads or legal restrictions. Retain source dates and licenses. The synthetic pack is CC0. Input datasets retain their own licenses.

## Interpreting a run

The engine snaps the AOI to 30 m UTM zone 43N, warps elevation bilinearly and categorical rasters with nearest-neighbour sampling. It evaluates centred slope, Euclidean road distance, cover preference and historical water occurrence. Eligibility values are 1 eligible, 2 excluded, 3 unknown, 0 outside. The reason mask combines bits 1 (built-up or water cover), 2 (water occurrence threshold), and 4 (constraint). Missing required measurements prevent ranking; verified exclusions take precedence. Check status.tif and the normalized criterion rasters alongside score.tif.

Four-connected cells meeting the cutoff form zones. Clipped area must meet the minimum. A negative polygon buffer tests whether any interior survives half the requested width; narrow appendages can remain. Zones rank by mean cell score. Candidate evidence includes component means and fixed-geometry ranks over 100 seeded Dirichlet draws. Top3 is the fraction ranking in the top three. These scores express preferences. Verify ownership, legal access, grading, hydrology and planning constraints independently.

Each completed run has its own directory containing GeoTIFFs, a GeoPackage, CSV, PDF, preview images and run.json. The SQLite catalog indexes runs. To compare two full reruns in a GIS, overlay their candidate polygons. The first implementation targets Gujarat; changing the region requires choosing an appropriate metric CRS.

## Windows builds

The portable zip contains CPython 3.12.10 x64, native GIS libraries, Qt, the application and the synthetic pack. Extract the whole archive and open SiteOracle.cmd, or run the per-user installer and open SiteOracle from Start. Pick **Use synthetic sample** and **Run screening**. Projects are stored separately under Documents. The launcher and screening workflow require no package downloads.

To reproduce both packages, install NSIS 3.11 or later with x64 stub support and run `python packaging/windows/build_embedded.py dist`. Build-time downloads use Python.org and PyPI. SHA256SUMS.txt covers both artifacts. Windows CI extracts the portable build, installs the NSIS build and invokes the shipped runtime for an offscreen GUI-to-worker smoke test on each. A clean Windows desktop release check should additionally exercise visible rendering, offline installation and uninstallation. Original source is Apache-2.0.

## Remaining blueprint milestones

Independent QGIS reference comparison, a redistribution-reviewed Gujarat pack, clean-machine Windows qualification, user interviews and a recorded field demonstration require follow-up. Network routing is a later phase. The desktop currently imports a pack-supplied boundary; drawing a new boundary and cross-run comparisons in the UI are future work.

## Demonstration results

The checked-in data/sample pack produced four candidate zones at the default settings. The highest-ranked zone had a mean of 88.18/100. On a Linux cloud instance reporting an AMD EPYC 7763 CPU, two successive engine calls in one Python process took 0.72 s and 0.50 s, including input validation and exports. Peak process RSS was approximately 232 MiB. The operating system file cache was not flushed. These timings describe the synthetic pack only.

[Desktop screenshot](docs/desktop.png) · [Example screening report](docs/sample-report.pdf)

### How a desktop run reaches the GIS worker

```mermaid
flowchart LR
    A[Qt desktop] -->|JSON request over stdin| B[Bundled Python worker]
    C[Validated local data pack] --> B
    B -->|Align, score, group and rank| D[Project run directory]
    B -->|Progress and completion over stdout| A
    D --> E[GeoTIFF, GeoPackage, CSV and PDF]
    D -->|Preview maps and candidate evidence| A
```

The Windows release builder uses the SHA-256-pinned CPython embeddable runtime and Windows wheels listed in packaging/windows/wheels.lock. The portable and installed editions contain the same application payload. Verify the two release files against SHA256SUMS.txt with PowerShell's Get-FileHash.
