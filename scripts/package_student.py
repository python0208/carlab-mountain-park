"""Bundle the Windows student game, optionally with its own Python runtime."""
import argparse
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT/"frontend/dist"
LOCK = ROOT/"requirements-lock.txt"
EMBED_SHA256 = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
FILES = ("Start-CARLAB.cmd","launch.py","carlab_park.py","requirements-lock.txt","README.md","LICENSE",
         "docs/高校试点与建模验收.md","docs/嘉陵折岸地图构建与验收.md",
         "docs/CARLAB山地试验园教学手册.md","docs/CARLAB山地试验园教学手册.docx",
         "assets-source/jialing/Review/Browser/sensors/sensor-monitor.png")


def wheel_files(folder):
    available = list(folder.glob("*.whl"))
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Za-z0-9_.-]+)==(\S+)",line)
        if match is None:
            continue
        name,version = match.groups()
        prefix = name.replace("-","_").lower()+"-"+version+"-"
        wheels = [path for path in available if path.name.lower().startswith(prefix)
                  and path.name.endswith(("win_amd64.whl","none-any.whl"))]
        if len(wheels)!=1:
            raise SystemExit(f"Expected one compatible wheel for {name}=={version}, found {wheels}")
        yield wheels[0]


def prepare_runtime(source, runtime, wheels):
    if os.name != "nt" or sys.version_info[:2] != (3,12) or struct.calcsize("P") != 8:
        raise SystemExit("Build the embedded package with Windows x64 Python 3.12.")
    with source.open("rb") as handle:
        digest = hashlib.file_digest(handle,"sha256").hexdigest()
    if digest != EMBED_SHA256:
        raise SystemExit("Expected the official Python 3.12.10 Windows x64 embeddable ZIP.")
    with zipfile.ZipFile(source) as archive:
        archive.extractall(runtime)
    packages = runtime/"Lib/site-packages"
    subprocess.run(
        [sys.executable,"-m","pip","install","--disable-pip-version-check","--no-index","--no-deps",
         "--no-compile","--target",str(packages),*(str(wheel) for wheel in wheels)],
        check=True,
    )
    # Keep third-party packages and the student SDK local, without loading the user's site-packages.
    (runtime/"python312._pth").write_text("python312.zip\n.\nLib/site-packages\n..\n",encoding="ascii")
    subprocess.run([str(runtime/"python.exe"),"-X","utf8","-B","-c",
                    "import fastapi, uvicorn, psutil, cv2, numpy, websockets"],check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheelhouse",required=True,type=Path)
    parser.add_argument("--dist",type=Path,default=DIST)
    parser.add_argument("--name",default="CARLAB-Mountain-Park-Student-Windows")
    parser.add_argument("--embed-python",type=Path,help="Official Python 3.12.10 Windows x64 embeddable ZIP")
    args = parser.parse_args()
    dist=args.dist.resolve()
    if Path(args.name).name!=args.name or not args.name:
        raise SystemExit("Invalid bundle name")
    if not (dist/"index.html").is_file():
        raise SystemExit("Run npm run build inside frontend")
    assets = list((dist/"assets").glob("*.glb"))
    if len(assets)!=10:
        raise SystemExit("Expected six world sectors, the landscape and three vehicle models")
    selected = list(wheel_files(args.wheelhouse))
    folder = ROOT/"release"
    folder.mkdir(exist_ok=True)
    out = folder/(args.name+".zip")
    prefix = "CARLAB" if args.embed_python else "CARLAB-Mountain-Park"
    with ExitStack() as stack:
        runtime = None
        if args.embed_python:
            temp = stack.enter_context(tempfile.TemporaryDirectory(prefix="carlab-embed-"))
            runtime = Path(temp)/"runtime"
            prepare_runtime(args.embed_python.resolve(),runtime,selected)
        bundle = stack.enter_context(zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=5))
        if runtime:
            bundle.write(ROOT/"docs/Windows便携版快速开始.txt",prefix+"/开始游戏.txt")
        for name in FILES:
            bundle.write(ROOT/name,prefix+"/"+name)
        for path in sorted((ROOT/"park").glob("*.py")):
            bundle.write(path,prefix+"/"+path.relative_to(ROOT).as_posix())
        for path in sorted((ROOT/"examples").glob("*.py")):
            bundle.write(path,prefix+"/"+path.relative_to(ROOT).as_posix())
        for path in sorted(dist.rglob("*")):
            if path.is_file():
                bundle.write(path,prefix+"/frontend/dist/"+path.relative_to(dist).as_posix())
        if runtime:
            for path in sorted(runtime.rglob("*")):
                relative = path.relative_to(runtime)
                if path.is_file() and relative.parts[:3] not in {("Lib","site-packages","bin"),("Lib","site-packages","Scripts")}:
                    bundle.write(path,prefix+"/runtime/"+relative.as_posix())
        else:
            for wheel in selected:
                bundle.write(wheel,prefix+"/wheelhouse/"+wheel.name)
    with zipfile.ZipFile(out) as bundle:
        invalid = bundle.testzip()
        if invalid:
            raise SystemExit(f"Archive CRC failed: {invalid}")
    with out.open("rb") as handle:
        digest = hashlib.file_digest(handle,"sha256").hexdigest()
    out.with_suffix(".sha256").write_text(f"{digest}  {out.name}\n",encoding="ascii")
    environment = f"embedded Python and {len(selected)} preinstalled packages" if args.embed_python else f"{len(selected)} wheels"
    print(f"{out} ({out.stat().st_size:,} bytes, {environment})")


if __name__=="__main__":
    main()
