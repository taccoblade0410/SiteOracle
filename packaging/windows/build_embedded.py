"""Build offline x64 packages on a host with Python, pip and makensis."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = "python-3.12.10-embed-amd64.zip"
SHA = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"


def build(output, wheels, runtime, compiler):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        app = work / "SiteOracle"
        lib = app / "runtime"
        if runtime is None:
            runtime = work / RUNTIME
            urlretrieve("https://www.python.org/ftp/python/3.12.10/" + RUNTIME, runtime)
        if sha256(runtime.read_bytes()).hexdigest() != SHA:
            raise ValueError("Unexpected Python runtime checksum")
        with ZipFile(runtime) as archive:
            archive.extractall(lib)
        packages = lib / "Lib" / "site-packages"
        command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                   "--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.12",
                   "--implementation", "cp", "--abi", "cp312", "--no-compile", "--target", str(packages),
                   "--require-hashes", "-r", str(ROOT / "packaging/windows/wheels.lock")]
        if wheels:
            command += ["--no-index", "--find-links", str(wheels)]
        subprocess.run(command, check=True)
        shutil.copytree(ROOT / "siteoracle", packages / "siteoracle", ignore=shutil.ignore_patterns("__pycache__"))
        (lib / "python312._pth").write_text("python312.zip\n.\nLib/site-packages\nimport site\n")
        (app / "SiteOracle.cmd").write_bytes(b'@echo off\r\nstart "" "%~dp0runtime\\pythonw.exe" -m siteoracle\r\n')
        shutil.copytree(ROOT / "data" / "sample", app / "sample")
        for name in ("README.md", "LICENSE"):
            shutil.copy2(ROOT / name, app)
        zip_path = output / "SiteOracle-portable.zip"
        shutil.make_archive(str(zip_path.with_suffix("")), "zip", work, "SiteOracle")
        installer = output / "SiteOracle-Windows-x64.exe"
        subprocess.run([compiler, "-V2" if sys.platform != "win32" else "/V2",
                        ("-D" if sys.platform != "win32" else "/D") + f"PAYLOAD={app}",
                        ("-D" if sys.platform != "win32" else "/D") + f"OUTPUT={installer}",
                        str(ROOT / "packaging/windows/embedded.nsi")], check=True)
        (output / "SHA256SUMS.txt").write_text("".join(
            f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in (installer, zip_path)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--wheels", type=Path)
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--compiler", default="makensis")
    args = parser.parse_args()
    build(args.output.resolve(), args.wheels, args.runtime, args.compiler)
