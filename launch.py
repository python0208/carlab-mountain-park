"""Student launcher for the independent CARLAB game."""
import argparse
import json
import socket
import threading
import time
from urllib.request import build_opener, ProxyHandler
import webbrowser

import uvicorn

from park.server import DIST, create_app


def is_park(url):
    try:
        with build_opener(ProxyHandler({})).open(url+"/api/health",timeout=.5) as response:
            value = json.load(response)
        return value.get("game")=="CARLAB-park" and value.get("ready")
    except (OSError,ValueError):
        return False


def open_when_ready(url):
    for _ in range(40):
        if is_park(url):
            webbrowser.open(url)
            return
        time.sleep(.2)


def main():
    parser = argparse.ArgumentParser()
    packaged_art=(DIST/"map-art.json").is_file()
    parser.add_argument("--port",type=int,default=8804 if packaged_art else 8790)
    parser.add_argument("--no-browser",action="store_true")
    args = parser.parse_args()
    if not DIST.is_dir():
        parser.error("请先构建网页，或使用学生发行包。")
    url = f"http://127.0.0.1:{args.port}"
    if is_park(url):
        if not args.no_browser:
            webbrowser.open(url)
        print(url)
        return
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1",args.port))
        except OSError:
            parser.error(f"{args.port} 端口已被占用，可通过 --port 更换端口。")
    if not args.no_browser:
        threading.Thread(target=open_when_ready,args=(url,),daemon=True).start()
    print("CARLAB 山地试验园 · "+url,flush=True)
    uvicorn.run(create_app(port=args.port),host="127.0.0.1",port=args.port,
                access_log=False,ws_max_size=256_000,loop="asyncio")


if __name__=="__main__":
    main()
