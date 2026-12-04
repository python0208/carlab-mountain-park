"""Build the Jialing preview without changing the default web distribution."""
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from park.world import CHUNKS,art_contract_sha256

PREVIEW=ROOT/".park-data/jialing-preview/dist"


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=ROOT/"assets-source/jialing/Web")
    args=parser.parse_args()
    source=args.source.resolve()
    art=json.loads((source/"map-art.json").read_text(encoding="utf-8"))
    tiles=[chunk["id"] for chunk in CHUNKS]+["horizon"]
    if (art["contract_sha256"]!=art_contract_sha256() or art["tiles"]!=tiles or
            any(not (source/(tile+".glb")).is_file() for tile in tiles)):
        raise SystemExit("地图内容或底图契约无效")
    npm="npm.cmd" if os.name=="nt" else "npm"
    if not PREVIEW.resolve().is_relative_to((ROOT/".park-data").resolve()):
        raise SystemExit("预览目标目录无效")
    subprocess.run([npm,"run","build","--","--outDir",str(PREVIEW),"--emptyOutDir"],
                   check=True,cwd=ROOT/"frontend")
    target=PREVIEW/"art/jialing"
    target.mkdir(parents=True,exist_ok=True)
    for tile in tiles:
        shutil.copy2(source/(tile+".glb"),target/(tile+".glb"))
    shutil.copy2(source/"map-art.json",PREVIEW/"map-art.json")
    print(PREVIEW)


if __name__=="__main__":
    main()
