"""Local browser game and authenticated bridge to the player's Python process."""
from collections import deque
from contextlib import asynccontextmanager, suppress
import argparse
import asyncio
import base64
import json
import math
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import time

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
import psutil
import uvicorn

from .game import BACKUP_MARKS, DT, Game
from .training import DRILLS
from .world import CHUNKS, EDIT_AREAS, JOBS, art_contract_sha256, browser_map

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT/"frontend/dist"
EMPTY_STATE = {"progress":0,"works_variant":0,"checkpoint":None,"vehicle":1}
CODE_KEYS = {"manual","patrol","works","parking","follow","brake","free"}
MAX_CODE = 128_000


def atomic_write(path, content):
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        handle.write(content)
        tmp = Path(handle.name)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError,ValueError):
        return default


def valid_layout(raw):
    if not isinstance(raw,list) or len(raw)>32:
        raise ValueError("每个挑战最多可以放置 32 件道具")
    layout = []
    for entry in raw:
        if not isinstance(entry,dict):
            raise ValueError("道具格式无效")
        kind = entry.get("kind")
        if kind not in ("cone","barrier","start","gate","finish"):
            raise ValueError("未知的道具类型")
        x,y = float(entry["x"]),float(entry["y"])
        if not any(min(a,c)<=x<=max(a,c) and min(b,d)<=y<=max(b,d) for a,b,c,d in EDIT_AREAS):
            raise ValueError("请在小地图高亮的试验场内放置道具")
        layout.append({"kind":kind,"x":round(x,3),"y":round(y,3)})
    for kind in ("start","finish"):
        if sum(item["kind"]==kind for item in layout)>1:
            raise ValueError("一个挑战只能有一个起点和一个终点")
    return layout


class Runtime:
    def __init__(self, folder, port):
        # The Python subprocess runs inside this directory and receives an absolute script path.
        folder = Path(folder).resolve()
        self.folder = folder
        folder.mkdir(parents=True,exist_ok=True)
        self.port = port
        saved = read_json(folder/"progress.json",EMPTY_STATE)
        self.game = Game(saved.get("progress",0),saved.get("works_variant",0),saved.get("checkpoint"))
        self.formal_game = None
        preferred = saved.get("vehicle",1)
        self.game.selected_car = preferred if preferred in self.game.unlocked_cars else 1
        if self.game.progress==len(JOBS) and saved.get("mode")=="free":
            self.game.travel(True)
            try:
                self.game.layout = valid_layout(saved.get("layout",[]))
            except (ValueError,TypeError,KeyError):
                self.game.layout = []
            self.game.bodies = self.game.objects()
        self.codes = read_json(folder/"scripts.json",{})
        self.layouts = read_json(folder/"layouts.json",{})
        self.view_key = secrets.token_urlsafe(24)
        self.view_connected = False
        self.generation = 0
        self.running_key = None
        self.running_slot = None
        self.proc = None
        self.cleanup_lock = asyncio.Lock()
        self.action_lock = asyncio.Lock()
        self.logs = deque(maxlen=60)
        self.frames = {}
        self.frame_seq = 0
        self.debug = {}
        self.keys_at = 0.
        self.view_keys = set()

    def persist(self):
        if self.formal_game is not None:
            return
        game = self.game
        atomic_write(self.folder/"progress.json",json.dumps({
            "progress":game.progress,"works_variant":game.works_variant,
            "checkpoint":game.checkpoint,"vehicle":game.selected_car,"mode":game.mode,"layout":game.layout
        },ensure_ascii=False))

    def log(self,message):
        if message:
            self.logs.append(message[-1000:])

    def clear_sensors(self):
        self.frames.clear()
        self.debug.clear()
        self.game.devices = dict.fromkeys(self.game.devices,False)
        self.game.ultrasonic = dict.fromkeys(self.game.ultrasonic,False)
        self.game.radar.enable(False)

    async def stop(self):
        async with self.cleanup_lock:
            self.running_key = None
            self.running_slot = None
            self.game.stop()
            self.game.paused = False
            proc,self.proc = self.proc,None
            if proc is None or proc.returncode is not None:
                return
            with suppress(psutil.NoSuchProcess,psutil.AccessDenied):
                for child in psutil.Process(proc.pid).children(recursive=True):
                    with suppress(psutil.NoSuchProcess,psutil.AccessDenied):
                        child.kill()
            with suppress(ProcessLookupError):
                proc.kill()
            with suppress(asyncio.TimeoutError):
                await asyncio.wait_for(proc.wait(),2)

    async def output(self, proc, generation):
        partial = ""
        while chunk := await proc.stdout.read(4096):
            if self.generation != generation:
                continue
            lines = (partial+chunk.decode("utf-8",errors="replace")).split("\n")
            partial = lines.pop()[-1000:]
            for line in lines:
                self.log(line.rstrip())
        status = await proc.wait()
        if self.generation == generation and self.proc is proc:
            self.log(partial)
            self.log(f"程序已退出（状态 {status}）。持续控制需保持循环运行。")
            self.running_key = None
            self.running_slot = None
            self.proc = None
            self.game.stop()

    def current_slot(self):
        if self.formal_game is not None:
            if self.game.drill:
                return "practice:"+self.game.drill
            return "practice:"+JOBS[self.game.job]["id"]
        if self.game.mode == "free":
            return "free"
        return JOBS[self.game.job]["id"] if self.game.job not in (None,0) else "manual"

    def manual_ready(self):
        game = self.game
        return self.formal_game is None and game.progress >= 1 and game.mode in ("travel","free")

    async def receive_keys(self, codes, captured):
        game = self.game
        game.set_keys(codes,captured and not game.paused)
        self.keys_at = asyncio.get_running_loop().time()
        new_press = game.keys-self.view_keys
        self.view_keys = set(game.keys)
        if not new_press or not self.manual_ready() or game.running:
            return
        async with self.action_lock:
            if self.game is not game or not self.view_connected or game.running or game.paused or not self.manual_ready() or not game.keys:
                return
            held_keys = sorted(game.keys)
            try:
                code = self.codes.get("manual","")
                if not isinstance(code,str) or not code.strip():
                    code = (ROOT/"examples/manual.py").read_text(encoding="utf-8")
                await self.start(code,"manual",automatic=True)
            except (OSError,ValueError) as error:
                self.log("键盘程序启动失败："+str(error))
                return
            game.set_keys(held_keys,True)
            self.keys_at = asyncio.get_running_loop().time()

    def save_script(self, key, code):
        if (not isinstance(key,str) or (key not in CODE_KEYS and not (key.startswith("free:") and 5<len(key)<=41))
                or not isinstance(code,str) or len(code.encode("utf-8"))>MAX_CODE):
            raise ValueError("程序文件无效或内容过长")
        self.codes[key] = code
        atomic_write(self.folder/"scripts.json",json.dumps(self.codes,ensure_ascii=False))

    async def start(self, code, slot, automatic=False):
        free_slot = self.game.mode=="free" and isinstance(slot,str) and (slot=="manual" or slot.startswith("free:"))
        if slot != self.current_slot() and not free_slot:
            raise ValueError("请选择当前委托的代码")
        if self.game.outcome:
            raise ValueError("请先重试或离开当前委托")
        await self.stop()
        if self.formal_game is None and not automatic:
            self.save_script(slot,code)
        elif not isinstance(code,str) or len(code.encode("utf-8"))>MAX_CODE:
            raise ValueError("程序文件无效或内容过长")
        self.clear_sensors()
        self.keys_at = 0.
        self.generation += 1
        self.running_key = secrets.token_urlsafe(24)
        self.logs.clear()
        entry = self.folder/"run.py"
        atomic_write(entry,code)
        env = {**os.environ, "CARLAB_PARK_RUN":self.running_key,"CARLAB_PARK_URL":f"http://127.0.0.1:{self.port}",
               "PYTHONPATH":str(ROOT),"PYTHONIOENCODING":"utf-8","PYTHONUNBUFFERED":"1"}
        try:
            self.proc = await asyncio.create_subprocess_exec(
                sys.executable,"-X","utf8","-u",str(entry),cwd=str(self.folder),env=env,
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT
            )
        except OSError:
            self.running_key = None
            raise
        self.running_slot = slot
        self.game.manual_control = slot=="manual"
        self.game.running = True
        asyncio.create_task(self.output(self.proc,self.generation))
        if automatic:
            self.log("键盘驾驶已启用，正在使用已保存或默认的按键程序。")
        else:
            self.log("Python 已启动。"+("点击游戏画面开始采集按键。" if self.game.manual else "等待程序发送控制指令。"))

    async def loop(self):
        loop = asyncio.get_running_loop()
        due = loop.time()
        while True:
            due += DT
            if self.game.capture_keys and loop.time()-self.keys_at>.45:
                self.game.clear_keys()
            was_running = self.game.running
            self.game.step()
            if was_running and self.game.outcome:
                self.persist()
                self.log(self.game.message)
                await self.stop()
            if loop.time()-due > .12:
                due = loop.time()
            await asyncio.sleep(max(0.,due-loop.time()))

    def ui_state(self):
        snapshot = self.game.snapshot()
        return {"state":snapshot,"logs":list(self.logs),"slot":self.current_slot(),
                "debug":[{"name":name,"frame_id":item[1],"id":item[2]} for name,item in self.debug.items()],
                "frames":{name:frame[0] for name,frame in self.frames.items()},
                "cameraMetadata":{name:{"frame_id":frame[0],"time":frame[1],"width":320,"height":240,"encoding":"jpeg"}
                                  for name,frame in self.frames.items()},
                "odometry":self.game.odometry(),"dynamics":self.game.dynamics(snapshot["car"]["pitch"]),
                "generation":self.generation,"layout":self.game.layout,"layouts":sorted(self.layouts),
                "practice":self.formal_game is not None,"manualReady":self.manual_ready(),"runningSlot":self.running_slot}


def create_app(data_dir=None,port=8790,dist=None):
    web=Path(dist or DIST).resolve()
    map_data=browser_map()
    manifest=web/"map-art.json"
    if manifest.is_file():
        art=read_json(manifest,None)
        expected=[tile["id"] for tile in CHUNKS]+["horizon"]
        if (not isinstance(art,dict) or art.get("id")!="jialing" or art.get("prefix")!="/art/jialing"
                or art.get("contract_sha256")!=art_contract_sha256() or art.get("tiles")!=expected
                or any(not (web/"art/jialing"/(name+".glb")).is_file() for name in expected)):
            raise ValueError("嘉陵折岸资产不完整或底图坐标版本不匹配")
        map_data["art"]=art
    runtime = Runtime(Path(data_dir or ROOT/".park-data"),port)
    origins = {f"http://127.0.0.1:{port}",f"http://localhost:{port}"}

    @asynccontextmanager
    async def lifecycle(_):
        clock = asyncio.create_task(runtime.loop())
        yield
        clock.cancel()
        with suppress(asyncio.CancelledError):
            await clock
        await runtime.stop()

    app = FastAPI(title="CARLAB 山地试验园",docs_url=None,redoc_url=None,lifespan=lifecycle)

    def view(request):
        if (request.headers.get("x-park-view") != runtime.view_key or
                request.headers.get("origin") not in (None,*origins)):
            raise HTTPException(403,"游戏页面凭证无效")

    def player(request):
        key = runtime.running_key
        if not key or not secrets.compare_digest(request.headers.get("x-park-run",""),key):
            raise HTTPException(409,"程序已停止")

    @app.get("/api/bootstrap")
    async def bootstrap(request: Request):
        if request.headers.get("sec-fetch-site") in {"cross-site","same-site"}:
            raise HTTPException(403,"请直接打开游戏页面")
        return {"view":runtime.view_key,"map":map_data,"codes":runtime.codes,"drills":DRILLS,**runtime.ui_state()}

    @app.websocket("/view/{key}")
    async def stream(ws: WebSocket,key: str):
        if key != runtime.view_key or ws.headers.get("origin") not in origins or runtime.view_connected:
            await ws.close(code=1008)
            return
        await ws.accept()
        runtime.view_connected = True

        async def publish():
            while True:
                await ws.send_json(runtime.ui_state())
                await asyncio.sleep(.05)

        producer = asyncio.create_task(publish())
        try:
            while True:
                packet = await ws.receive()
                game = runtime.game
                if packet["type"] == "websocket.disconnect":
                    break
                if raw := packet.get("bytes"):
                    name = {0:"front",1:"rear"}.get(raw[0])
                    if name and len(raw)>12 and len(raw)<180_000 and raw[9:11]==b"\xff\xd8" and game.devices[name]:
                        generation = int.from_bytes(raw[1:5],"big")
                        revision = int.from_bytes(raw[5:9],"big")
                        if generation == runtime.generation and revision >= runtime.frames.get(name,(0,0,b"",0))[3]:
                            runtime.frame_seq += 1
                            runtime.frames[name] = (runtime.frame_seq,game.sim_time,raw[9:],revision)
                            game.camera_at[name] = game.sim_time
                    continue
                if not packet.get("text") or len(packet["text"])>1600:
                    continue
                try:
                    msg = json.loads(packet["text"])
                except ValueError:
                    continue
                if not isinstance(msg,dict):
                    continue
                if msg.get("kind")=="keys" and isinstance(msg.get("codes"),list):
                    await runtime.receive_keys(msg["codes"],msg.get("captured") is True)
                if msg.get("kind")=="visibility" and msg.get("visible") is False and game.running:
                    game.paused = True
                    game.clear_keys()
                    game.clear_command()
                    runtime.log("页面切到后台，已暂停。")
        except (WebSocketDisconnect,RuntimeError):
            pass
        finally:
            producer.cancel()
            with suppress(asyncio.CancelledError,RuntimeError,WebSocketDisconnect):
                await producer
            async with runtime.action_lock:
                await runtime.stop()
                runtime.view_keys.clear()
                runtime.view_connected = False

    @app.post("/api/control")
    async def controls(request: Request):
        view(request)
        data = await request.json()
        async with runtime.action_lock:
            return await handle_control(data)

    async def handle_control(data):
        action = data.get("action")
        game = runtime.game
        try:
            if action in ("practice","drill"):
                if action == "drill":
                    drill = data["drill"]
                    if not isinstance(drill,str) or drill not in DRILLS:
                        raise ValueError("无效的操控练习")
                    training = Game(game.progress,drill=drill)
                else:
                    index = data["index"]
                    if type(index) is not int or not 0<=index<len(JOBS):
                        raise ValueError("无效的试跑关卡")
                    training = Game(index,checkpoint=JOBS[index]["pose"])
                    training.begin(index)
                await runtime.stop()
                if runtime.formal_game is None:
                    runtime.formal_game = game
                runtime.game = training
                runtime.clear_sensors()
                runtime.logs.clear()
            elif action == "practice-end":
                if runtime.formal_game is None:
                    raise ValueError("当前没有独立试跑")
                await runtime.stop()
                runtime.game,runtime.formal_game = runtime.formal_game,None
                runtime.clear_sensors()
                runtime.logs.clear()
            elif runtime.formal_game is not None and action not in ("run","stop","pause","resume","retry"):
                raise ValueError("请退出独立试跑后继续正式委托")
            elif action == "save":
                runtime.save_script(data["slot"],data["code"])
                if data["slot"]=="manual" and runtime.running_slot=="manual" and runtime.manual_ready():
                    await runtime.stop()
            elif action == "run":
                if not runtime.view_connected:
                    raise ValueError("场景未连接，无法启动")
                await runtime.start(data["code"],data["slot"])
            elif action == "stop":
                await runtime.stop()
            elif action == "pause":
                game.paused = True
                game.clear_keys()
                game.clear_command()
            elif action == "resume":
                game.paused = False
            elif action in ("job","retry","travel","free","visit"):
                await runtime.stop()
                if action in ("job","visit"):
                    context_move = game.begin if action=="job" else game.visit
                    if type(data["index"]) is not int or not 0<=data["index"]<len(JOBS):
                        raise ValueError("无效地点")
                    context_move(data["index"])
                elif action=="retry":
                    game.retry()
                else:
                    game.travel(action=="free")
                runtime.clear_sensors()
                runtime.persist()
            elif action == "vehicle":
                index = data["index"]
                if type(index) is not int or index not in game.unlocked_cars:
                    raise ValueError("车型尚未领取")
                game.selected_car = index
                runtime.persist()
            elif action in ("layout","layout-save","layout-open","layout-reset"):
                if game.mode != "free":
                    raise ValueError("挑战布置在通关后开放")
                if runtime.running_slot=="manual":
                    await runtime.stop()
                elif game.running:
                    raise ValueError("请先停止程序，再调整挑战")
                if action=="layout-save":
                    name = data["name"].strip()
                    if not name or len(name)>36:
                        raise ValueError("请输入 1–36 个字符的挑战名称")
                    runtime.layouts[name] = game.layout
                    atomic_write(runtime.folder/"layouts.json",json.dumps(runtime.layouts,ensure_ascii=False))
                else:
                    game.layout = (valid_layout(data["items"]) if action=="layout" else
                                   valid_layout(runtime.layouts[data["name"]]) if action=="layout-open" else [])
                    game.bodies = game.objects()
                    game.gate_cursor = 0
                    game.challenge_time = game.challenge_complete = None
                    runtime.persist()
            else:
                raise ValueError("未知操作")
        except (KeyError,ValueError,TypeError) as error:
            raise HTTPException(400,str(error)) from error
        return runtime.ui_state()

    @app.get("/api/photo/{name}")
    async def photo(request: Request,name: str):
        view(request)
        frame = runtime.frames.get(name)
        return Response(status_code=204) if frame is None else Response(
            frame[2],media_type="image/jpeg",headers={"x-frame":str(frame[0]),"x-time":str(frame[1]),"cache-control":"no-store"})

    @app.get("/api/stage/{name}")
    async def stage(request: Request,name: str):
        view(request)
        details = runtime.debug.get(name)
        return Response(status_code=204) if details is None else Response(
            details[0],media_type="image/jpeg",headers={"x-frame":str(details[1]),"x-version":str(details[2]),"cache-control":"no-store"})

    @app.get("/sdk/status")
    async def status(request: Request):
        player(request)
        game = runtime.game
        return {"time":game.sim_time,"keys":sorted(game.keys)}

    @app.get("/sdk/step")
    async def step(request: Request, after: float, period: float=.05):
        player(request)
        game = runtime.game
        if not (math.isfinite(after) and math.isfinite(period) and .02<=period<=1. and after<=game.sim_time+.01):
            raise HTTPException(400,"周期须在 0.02–1 秒之间")
        deadline = time.monotonic()+.8
        while game.sim_time+1e-7 < after+period and time.monotonic()<deadline:
            await asyncio.sleep(.012)
            player(request)
        return {"time":game.sim_time,"keys":sorted(game.keys),"ready":game.sim_time+1e-7>=after+period}

    @app.get("/sdk/camera/{name}")
    async def camera(request: Request,name: str):
        player(request)
        frame = runtime.frames.get(name)
        if frame is None or not runtime.game.devices.get(name):
            return Response(status_code=204)
        number,when,raw,_ = frame
        return Response(raw,media_type="image/jpeg",headers={"x-frame":str(number),"x-time":str(when)})

    @app.get("/sdk/ultrasonic/{name}")
    async def ultrasonic(request: Request,name: str):
        player(request)
        return runtime.game.ranges().get(name)

    @app.get("/sdk/radar")
    async def radar(request: Request):
        player(request)
        sensor = runtime.game.radar
        return sensor.latest if sensor.enabled else None

    @app.get("/sdk/odometry")
    async def odometry(request: Request):
        player(request)
        return runtime.game.odometry()

    @app.get("/sdk/dynamics")
    async def dynamics(request: Request):
        player(request)
        return runtime.game.dynamics()

    @app.post("/sdk/control")
    async def command(request: Request):
        player(request)
        data = await request.json()
        player(request)
        game = runtime.game
        kind = data.get("kind")
        try:
            if kind=="drive":
                game.drive(float(data["speed"]),float(data["steering"]),str(data.get("node","Python"))[:32])
            elif kind=="device":
                name,on = data["name"],data["on"] is True
                sensor = data["sensor"]
                if sensor=="camera" and name in game.devices:
                    if game.devices[name] != on:
                        runtime.frames.pop(name,None)
                    game.devices[name] = on
                elif sensor=="ultrasonic" and name in game.ultrasonic:
                    game.ultrasonic[name] = on
                elif sensor=="radar" and name=="front":
                    game.radar.enable(on)
                else:
                    raise ValueError("未知传感器或安装位置")
            elif kind=="image":
                name = data["name"].strip()[:64]
                if not name or "/" in name or "\\" in name or len(data["image"])>360_000:
                    raise ValueError("调试图像名称或大小无效")
                image = base64.b64decode(data["image"],validate=True)
                if not image.startswith(b"\xff\xd8"):
                    raise ValueError("调试图像编码无效")
                if name not in runtime.debug and len(runtime.debug)>=8:
                    runtime.debug.pop(next(iter(runtime.debug)))
                runtime.debug[name] = (image,int(data["frame_id"]),time.monotonic_ns())
            else:
                raise ValueError("未知设备操作")
        except (KeyError,ValueError,TypeError) as error:
            raise HTTPException(400,str(error)) from error
        return {"ok":True}

    @app.get("/api/health")
    async def health():
        return {"game":"CARLAB-park","ready":web.is_dir(),"art":map_data.get("art",{}).get("id","classic")}

    @app.get("/api/guide/code/{name}")
    async def guide_code(name: str):
        filename = {"manual-http":"manual_http.py","sensor-probe":"sensor_probe.py"}.get(name)
        if filename is None:
            raise HTTPException(404,"示例不存在")
        return FileResponse(ROOT/"examples"/filename,filename=filename,media_type="text/x-python")

    app.state.runtime = runtime
    if web.is_dir():
        app.mount("/",StaticFiles(directory=web,html=True),name="game")
    return app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8790)
    parser.add_argument("--data",type=Path)
    parser.add_argument("--dist",type=Path)
    args = parser.parse_args()
    if not (args.dist or DIST).is_dir():
        parser.error("请先在 frontend 目录构建网页")
    uvicorn.run(create_app(args.data,args.port,args.dist),host="127.0.0.1",port=args.port,
                access_log=False,ws_max_size=256_000,log_level="info",loop="asyncio")


if __name__=="__main__":
    main()
