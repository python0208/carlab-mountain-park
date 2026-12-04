"""Use Chromium plus the shipped UI and SDK. Writes temporary data and optional screenshots."""
import argparse
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import build_opener, ProxyHandler, Request

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
OPEN = build_opener(ProxyHandler({}))
CHROME = Path(os.environ.get("ProgramFiles","C:/Program Files"))/"Google/Chrome/Application/chrome.exe"
PROBE = """from carlab_park import Node
node = Node('browser-test')
node.camera('front').open()
node.ultrasonic('front').open()
node.radar().open()
last = -1
while node.step(0.05):
    speed = 0.86 if node.key_pressed('KeyW') else -0.55 if node.key_pressed('KeyS') else 0
    angle = 0.27 if node.key_pressed('KeyA') else -0.27 if node.key_pressed('KeyD') else 0
    node.drive(speed, angle)
    frame = node.read_camera()
    if frame and frame.frame_id != last:
        node.show_image('测试原图', frame.image, frame.frame_id)
        last = frame.frame_id
"""
PATROL_PROBE = """import cv2
import numpy as np
from carlab_park import Node

node = Node('vision-test')
node.camera().open()
frame_id = -1
last_debug = -1
steering = 0.
detected = -1.

while node.step(.04):
    frame = node.read_camera()
    if frame is not None and frame.frame_id != frame_id:
        frame_id = frame.frame_id
        gray = cv2.cvtColor(frame.image, cv2.COLOR_BGR2GRAY)
        mask = np.uint8(gray > 168) * 255
        overlay = frame.image.copy()
        centers = []
        for y in range(90,107,2):
            hits = np.flatnonzero(mask[y])
            groups = [g for g in np.split(hits, np.flatnonzero(np.diff(hits)>1)+1) if 2 <= g.size <= 22]
            left = [g.mean() for g in groups if 5 < g.mean() < 158]
            right = [g.mean() for g in groups if 162 < g.mean() < 315]
            if not left or not right:
                continue
            l,r = min(left),max(right)
            if 65 < r-l < 304:
                centers.append((l+r)/2)
                cv2.circle(overlay, (int(l),y), 2, (30,220,200), -1)
                cv2.circle(overlay, (int(r),y), 2, (30,220,200), -1)
        if centers:
            center = float(np.median(centers))
            steering = float(np.clip((160-center)*.0038, -.25, .25))
            detected = node.time
            cv2.line(overlay,(int(center),83),(int(center),115),(0,215,255),2)
        if frame_id-last_debug>4:
            node.show_pipeline({'道路二值化':mask,'白线与中心':overlay},frame_id)
            last_debug = frame_id
    speed = .89 if node.time-detected < .62 else 0.
    node.drive(speed, steering)
"""


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        return sock.getsockname()[1]


def fetch(url):
    with OPEN.open(url,timeout=2) as response:
        return json.load(response)


def wait(check, seconds=16):
    end = time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            result = check()
            if result:
                return result
        except OSError:
            pass
        time.sleep(.12)
    raise AssertionError(f"Timeout: {check!r}")


@contextmanager
def child(command, **kwargs):
    proc = subprocess.Popen(command,**kwargs)
    try:
        yield proc
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(8)


class Browser:
    def __init__(self,socket_):
        self.socket = socket_
        self.counter = 0

    def call(self,method,**kwargs):
        self.counter += 1
        self.socket.send(json.dumps({"id":self.counter,"method":method,"params":kwargs}))
        while True:
            reply = json.loads(self.socket.recv(timeout=15))
            if reply.get("id")==self.counter:
                assert "error" not in reply, reply
                return reply["result"]

    def js(self,expression):
        result = self.call("Runtime.evaluate",expression=expression,returnByValue=True,awaitPromise=True)
        assert "exceptionDetails" not in result,result
        return result["result"].get("value")

    def click(self,selector):
        element = "document.querySelector("+json.dumps(selector)+")"
        wait(lambda: self.js(f"!!{element} && !{element}.disabled"))
        self.js(f"{element}.click()")

    def key(self,code,down):
        self.call("Input.dispatchKeyEvent",type="keyDown" if down else "keyUp",
                  code=code,key=code[-1].lower())

    def image(self,path):
        path.write_bytes(base64.b64decode(self.call("Page.captureScreenshot",format="png")["data"]))


def play(browser, base, out, flavor, example=None):
    browser.call("Emulation.setDeviceMetricsOverride",width=1440,height=900,deviceScaleFactor=1,mobile=False)
    browser.call("Page.navigate",url=base)
    wait(lambda: browser.js("document.querySelector('#loading')?.hidden && document.querySelector('#live-dot').classList.contains('on')"),38)
    browser.call("Page.bringToFront")
    if out:
        time.sleep(.45)
        browser.image(out/("park-start.png" if flavor=="intro" else f"park-{flavor}-start.png"))
    state = lambda: fetch(base+"/api/bootstrap")
    if example is not None:
        example_trial(browser,state,out,example)
        return
    if flavor=="http-keys":
        example_trial(browser,state,out,0,http_keys=True)
        return
    if flavor=="sensors":
        instrument_trial(browser,base,state,out)
        return
    if flavor=="reward":
        reward(browser,state,out)
        return
    if flavor=="patrol":
        patrol(browser,state,out)
        return
    if flavor=="landscape":
        landscape(browser,state,out)
        return
    if flavor=="view-controls":
        view_controls(browser,base,state,out)
        return
    if flavor=="drills":
        drills(browser,state,out)
        return
    browser.click("#drawer-toggle")
    assert browser.js("document.querySelector('.cm-content').textContent.includes('在这里写下你的 Python 程序')")
    browser.click("#run-code")
    browser.key("KeyW",True)
    time.sleep(.35)
    browser.key("KeyW",False)
    assert state()["state"]["car"]["distance_m"]==0.
    browser.js("document.querySelector('.cm-content').focus()")
    browser.call("Input.insertText",text=PROBE)
    browser.click("#run-code")
    def is_live():
        snapshot = state()
        return snapshot if snapshot["frames"].get("front") and snapshot["debug"] and snapshot["state"]["radar"]["sample"] else None
    wait(is_live,35)
    browser.click("[data-tab=sensors]")
    wait(lambda: browser.js("document.querySelector('#debug-photos img')?.naturalWidth === 320"))
    if out:
        browser.image(out/"park-python-sensors.png")
    browser.click("[data-tab=code]")
    browser.js("document.querySelector('.cm-content').focus()")
    browser.key("KeyW",True)
    time.sleep(.36)
    browser.key("KeyW",False)
    assert state()["state"]["car"]["distance_m"]==0.
    browser.click("#drawer-close")
    browser.key("KeyW",True)
    wait(lambda: state()["state"]["stage"]==1,12)
    browser.key("KeyW",False)
    browser.key("KeyS",True)
    wait(lambda: state()["state"]["stage"]==2,12)
    browser.key("KeyS",False)
    time.sleep(.35)
    browser.key("KeyW",True)
    browser.key("KeyA",True)
    wait(lambda: state()["state"]["car"]["yaw"]>.52)
    browser.key("KeyA",False)
    wait(lambda: state()["state"]["stage"]==3,12)
    browser.key("KeyW",False)
    wait(lambda: state()["state"]["progress"]==1,10)
    assert state()["state"]["outcome"]=="passed"
    if out:
        browser.image(out/"park-first-commission.png")
    browser.click("#garage-open")
    wait(lambda: browser.js("!!document.querySelector('#garage-model canvas')"))
    if out:
        time.sleep(.95)
        browser.image(out/"park-garage.png")
    print("PASS blank editor, focus isolation, Python drive, live camera, radar and first commission")
    if flavor=="auto-keys":
        auto_keyboard(browser,state)


def auto_keyboard(browser,state):
    browser.click("#garage-dialog .close")
    browser.click("#mission-actions .filled")
    wait(lambda: state()["state"]["mode"]=="travel" and state()["manualReady"])
    assert not state()["state"]["running"]
    assert "Node('browser-test')" in state()["codes"]["manual"]
    browser.key("KeyW",True)
    wait(lambda: state()["runningSlot"]=="manual" and state()["state"]["car"]["distance_m"]>.16)
    browser.key("KeyW",False)
    wait(lambda: abs(state()["state"]["car"]["speed_mps"])<.02)

    browser.click("#drawer-toggle")
    focused="document.querySelector('.cm-content')"
    browser.js(f"{focused}.focus()")
    browser.call("Input.dispatchKeyEvent",type="keyDown",code="KeyA",key="a",modifiers=2)
    browser.call("Input.dispatchKeyEvent",type="keyUp",code="KeyA",key="a",modifiers=2)
    custom="""from carlab_park import Node
car = Node('edited-keyboard')
while car.step(.04):
    car.drive(.38 if car.key_pressed('KeyI') else 0., 0.)
"""
    browser.call("Input.insertText",text=custom)
    browser.click("#save-code")
    wait(lambda: state()["codes"]["manual"]==custom and not state()["state"]["running"])
    before=state()["state"]["car"]["distance_m"]
    browser.key("KeyI",True)
    time.sleep(.30)
    browser.key("KeyI",False)
    assert state()["state"]["car"]["distance_m"]==before
    browser.click("#drawer-close")
    browser.key("KeyW",True)
    wait(lambda: state()["runningSlot"]=="manual" and state()["state"]["source"]=="edited-keyboard")
    assert state()["state"]["car"]["distance_m"]==before
    browser.key("KeyW",False)
    browser.key("KeyI",True)
    wait(lambda: state()["state"]["car"]["distance_m"]>before+.10)
    browser.key("KeyI",False)
    print("PASS garage unlock autostarts saved Python and saved key remap applies without Run")


def patrol(browser,state,out):
    browser.click("#mission-actions .filled")
    wait(lambda: state()["state"]["job"]==1)
    browser.js("document.querySelector('.cm-content').focus()")
    browser.call("Input.insertText",text=PATROL_PROBE)
    browser.click("#run-code")
    browser.click("[data-tab=sensors]")
    wait(lambda: state()["debug"])
    wait(lambda: state()["state"]["station"]>1.75,12)
    if out:
        browser.image(out/"park-patrol-vision.png")
    wait(lambda: state()["state"]["outcome"],60)
    ending=state()["state"]
    assert ending["outcome"]=="passed",ending
    print("PASS patrol controlled by live camera frames, with binary and fitted overlays")


def reward(browser,state,out):
    browser.click("#mission-actions .filled")
    wait(lambda: state()["state"]["mode"]=="free")
    assert state()["manualReady"] and "manual" not in state()["codes"]
    browser.key("KeyW",True)
    wait(lambda:state()["runningSlot"]=="manual" and state()["state"]["car"]["distance_m"]>.10)
    browser.key("KeyW",False)
    browser.click("#garage-open")
    browser.click("#garage-list button:nth-child(3)")
    wait(lambda: browser.js("!!document.querySelector('#garage-model canvas')"))
    if out:
        time.sleep(.95)
        browser.image(out/"park-flagship.png")
    browser.click("#use-car")
    wait(lambda: state()["state"]["vehicle"]==3)
    browser.click("#garage-dialog .close")
    browser.click("#atlas-open")
    wait(lambda: browser.js("!document.querySelector('#challenge-area').hidden"))
    add = browser.js("""(() => {
      const m=document.getElementById('atlas-map'), x=960/104, s=Math.min(x,720/82), r=m.getBoundingClientRect();
      m.dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:r.left+r.width*(.5-37*s/960),
        clientY:r.top+r.height*(.5+24*s/720)}));
      return true;
    })()""")
    assert add
    wait(lambda: state()["layout"])
    assert state()["runningSlot"] is None
    browser.js("document.querySelector('#layout-name').value='browser-test'")
    browser.click("#save-layout button")
    wait(lambda: "browser-test" in state()["layouts"])
    browser.click("#clear-props")
    wait(lambda: not state()["layout"])
    browser.js("const s=document.querySelector('#load-layout'); s.value='browser-test'; s.dispatchEvent(new Event('change'));")
    wait(lambda: state()["layout"])
    if out:
        browser.image(out/"park-open-world.png")
    browser.click("#atlas .close")
    browser.click("#drawer-toggle")
    browser.js("""const picker=document.querySelector('#code-slot');
        picker.value='free';picker.dispatchEvent(new Event('change'));""")
    browser.js("document.querySelector('.cm-content').focus()")
    browser.call("Input.insertText",text="from carlab_park import Node\ncar = Node('custom')\nwhile car.step(.04):\n    car.drive(0., 0.)\n")
    browser.click("#run-code")
    wait(lambda:state()["runningSlot"]=="free")
    browser.click("#drawer-close")
    browser.key("KeyW",True)
    time.sleep(.35)
    browser.key("KeyW",False)
    assert state()["runningSlot"]=="free"
    print("PASS open world default keyboard, flagship, challenge editing and independent Python program")


def landscape(browser,state,out):
    world=state()["map"]
    assert len(world["roads"])>=17 and len(world["bridges"])==2
    assert max(world["terrain"]["z"])-min(world["terrain"]["z"])>4
    browser.click("#view-change")
    assert browser.js("document.querySelector('#view-change').textContent")== "全景"
    browser.click("#view-change")
    assert browser.js("document.querySelector('#view-change').textContent")== "跟车"
    time.sleep(1.8)
    if out:
        browser.image(out/"mountain-park-overview.png")
    browser.click("#atlas-open")
    if out:
        time.sleep(.4)
        browser.image(out/"mountain-park-atlas.png")
    browser.click("#atlas .close")
    browser.click("#view-change")
    browser.click("#drawer-toggle")
    wait(lambda: browser.js("document.activeElement?.classList.contains('cm-content')"))
    browser.call("Input.insertText",text="from carlab_park import Node\ncar = Node()\nwhile car.step(.05):\n    car.drive(1.25, 0.)\n")
    assert browser.js("document.querySelector('.cm-content').textContent.includes('car.drive')")
    browser.click("#run-code")
    try:
        wait(lambda: state()["state"]["running"],8)
        if not browser.js("document.querySelector('#drawer').hidden"):
            browser.click("#drawer-close")
        wait(lambda: state()["state"]["car"]["y"]>world["bridges"][1][1]+3.0,20)
    except AssertionError as error:
        last=state()
        raise AssertionError({key:last["state"][key] for key in ("car","mode","running","paused","contact","source")}
                             | {"logs":last["logs"]}) from error
    ending=state()["state"]
    assert not ending["contact"] and ending["collisions"]==0
    print("PASS overview, relief atlas and Python driving across the Red Span bridge")


def view_controls(browser,base,state,out):
    import cv2
    import numpy as np

    def decode(data):
        return cv2.imdecode(np.frombuffer(data,dtype=np.uint8),cv2.IMREAD_COLOR)

    def screen():
        result=browser.call("Page.captureScreenshot",format="png",
                            clip={"x":360,"y":160,"width":640,"height":540,"scale":1})
        return decode(base64.b64decode(result["data"]))

    def camera_frame():
        request=Request(base+"/api/photo/front",headers={"X-Park-View":state()["view"]})
        with OPEN.open(request,timeout=3) as response:
            return decode(response.read())

    def difference(a,b):
        return cv2.absdiff(a,b).mean()

    def drag(button,start,end):
        bit=1 if button=="left" else 2
        browser.call("Input.dispatchMouseEvent",type="mousePressed",x=start[0],y=start[1],
                     button=button,buttons=bit,clickCount=1)
        for step in range(1,7):
            x=start[0]+(end[0]-start[0])*step/6
            y=start[1]+(end[1]-start[1])*step/6
            browser.call("Input.dispatchMouseEvent",type="mouseMoved",x=x,y=y,buttons=bit)
        browser.call("Input.dispatchMouseEvent",type="mouseReleased",x=end[0],y=end[1],
                     button=button,buttons=0,clickCount=1)

    browser.click("#drawer-toggle")
    browser.js("document.querySelector('.cm-content').focus()")
    browser.call("Input.insertText",text=PROBE)
    browser.click("#run-code")
    browser.click("#drawer-close")
    wait(lambda:state()["frames"].get("front"))
    time.sleep(.8)
    origin=screen()
    first=camera_frame()
    frame_id=state()["frames"]["front"]
    position=state()["state"]["car"]
    drag("left",(720,430),(985,508))
    time.sleep(.65)
    orbited=screen()
    assert difference(origin,orbited)>5
    wait(lambda:state()["frames"]["front"]>frame_id)
    assert difference(first,camera_frame())<.75
    assert state()["state"]["car"]["distance_m"]==position["distance_m"]
    assert browser.js("!document.querySelector('#world').classList.contains('dragging')")

    browser.call("Input.dispatchMouseEvent",type="mouseWheel",x=810,y=470,deltaX=0,deltaY=-480)
    time.sleep(.65)
    assert difference(orbited,screen())>2.5
    if out:
        browser.image(out/"park-orbit-zoom.png")
    browser.click("#view-reset")
    time.sleep(.85)
    assert difference(origin,screen())<1.

    browser.click("#view-change")
    browser.click("#view-change")
    assert "右键" in browser.js("document.querySelector('#view-help').textContent")
    time.sleep(1.4)
    field=screen()
    drag("right",(710,420),(985,510))
    time.sleep(.65)
    assert difference(field,screen())>4
    if out:
        browser.image(out/"park-overview-pan.png")
    browser.click("#view-reset")
    time.sleep(.8)
    assert difference(field,screen())<1.

    browser.click("#view-change")
    browser.key("KeyW",True)
    wait(lambda:state()["state"]["car"]["distance_m"]>.2)
    browser.key("KeyW",False)
    def escape():
        for action in ("keyDown","keyUp"):
            browser.call("Input.dispatchKeyEvent",type=action,code="Escape",key="Escape",windowsVirtualKeyCode=27)

    escape()
    wait(lambda:state()["state"]["paused"])
    paused=state()["state"]["time"]
    time.sleep(.24)
    assert state()["state"]["time"]==paused
    escape()
    wait(lambda:not state()["state"]["paused"] and state()["state"]["time"]>paused)
    escape()
    wait(lambda:state()["state"]["paused"])
    wait(lambda:browser.js("""(() => {
      const button=[...document.querySelectorAll('#mission-actions button')].find(x=>x.textContent==='回到起点');
      if(!button) return false;
      button.click();
      return true;
    })()"""))
    wait(lambda:not state()["state"]["running"] and state()["state"]["car"]["distance_m"]==0.)
    print("PASS mouse orbit, zoom, reset, overview pan, independent sensor frame, pause and restart")


def example_trial(browser,state,out,index,http_keys=False):
    original=state()
    browser.click("#drawer-toggle")
    assert browser.js("document.querySelector('.cm-content').textContent.includes('在这里写下你的 Python 程序')")
    browser.click("#example-open")
    assert browser.js("document.querySelectorAll('#example-list button').length")==6
    browser.click(f'#example-list [data-example="{index}"]')
    if http_keys:
        browser.js("""(() => { const select=document.querySelector('#keyboard-implementation');
          select.value='http'; select.dispatchEvent(new Event('change')); return true; })()""")
    browser.click("#example-practice")
    wait(lambda: state()["practice"] and state()["state"]["job"]==index)
    signature="from urllib.request import Request" if http_keys else "from carlab_park import Node"
    wait(lambda: browser.js("document.querySelector('.cm-content').textContent.includes("+json.dumps(signature)+")"))
    browser.click("#run-code")
    if index==0:
        browser.click("#drawer-close")
        browser.key("KeyW",True)
        wait(lambda: state()["state"]["stage"]==1,12)
        browser.key("KeyW",False)
        browser.key("KeyS",True)
        wait(lambda: state()["state"]["stage"]==2,12)
        browser.key("KeyS",False)
        time.sleep(.35)
        browser.key("KeyW",True)
        browser.key("KeyA",True)
        wait(lambda: state()["state"]["car"]["yaw"]>.52)
        browser.key("KeyA",False)
        wait(lambda: state()["state"]["stage"]==3,12)
        browser.key("KeyW",False)

    result = completed_example(state,index)
    if index==2:
        assert result["outcome"]=="again",result
        wait(lambda: browser.js("""(() => {
          const button=Array.from(document.querySelectorAll('#mission-actions button'))
            .find(item => item.textContent==='开始第二套' && !item.disabled);
          if (!button) return false;
          button.click();
          return true;
        })()"""))
        wait(lambda: state()["state"]["variant"]==1 and not state()["state"]["outcome"])
        browser.click("#run-code")
        result=completed_example(state,index)
    assert result["outcome"]=="passed",result
    if out:
        browser.image(out/f"example-{index+1}-passed.png")
    browser.js("Array.from(document.querySelectorAll('#mission-actions button')).find(x=>x.textContent==='退出试跑').click()")
    wait(lambda: not state()["practice"])
    saved=state()
    assert saved["state"]["progress"]==original["state"]["progress"]
    assert saved["codes"]==original["codes"]
    print(f"PASS example {index+1}, interactive run and clean return"+(" via standard-library HTTP" if http_keys else ""))


def drills(browser,state,out):
    original=state()
    browser.click("#drawer-toggle")
    for name in ("drift","jump"):
        browser.click("#example-open")
        browser.click(f'#drill-list [data-example="{name}"]')
        browser.click("#example-practice")
        wait(lambda: state()["practice"] and state()["state"]["drill"]==name)
        wait(lambda: browser.js("document.querySelector('.cm-content').textContent.includes('read_dynamics')"))
        browser.click("#run-code")
        browser.click("#drawer-close")
        if name=="jump":
            wait(lambda: not state()["dynamics"]["grounded"])
            if out:
                browser.image(out/"jump-in-air.png")
        wait(lambda: state()["state"]["outcome"],25)
        end=state()["state"]
        assert end["outcome"]=="passed",{"state":end,"logs":state()["logs"]}
        result=end["drillResult"]
        assert end["collisions"]==0
        if name=="drift":
            assert result["slip_s"]>=.28 and result["recovery_s"]>=.36,result
        else:
            assert .24<result["air_time_s"]<.5 and .6<=result["jump_distance_m"]<=1.37,result
        if out:
            browser.image(out/(name+"-passed.png"))
        browser.js("""Array.from(document.querySelectorAll('#mission-actions button'))
            .find(button => button.textContent==='退出试跑').click()""")
        wait(lambda: not state()["practice"])
        saved=state()
        assert saved["state"]["progress"]==original["state"]["progress"]
        assert saved["codes"]==original["codes"]
        print("PASS",name,result,flush=True)
        browser.click("#drawer-toggle")


def instrument_trial(browser,base,state,out):
    browser.click("#drawer-toggle")
    browser.click("#example-open")
    browser.click('#example-list [data-example="5"]')
    browser.click("#example-practice")
    wait(lambda: state()["practice"] and state()["state"]["job"]==5)
    browser.click("[data-tab=sensors]")
    browser.click("#sensor-probe")
    wait(lambda: browser.js("document.querySelector('.cm-content').textContent.includes('node.show_pipeline')"))
    browser.click("#run-code")
    browser.click("[data-tab=sensors]")
    wait(lambda: browser.js("""document.querySelectorAll('#sensor-photos img[src]').length===2 &&
      document.querySelectorAll('#debug-photos img[src]').length===2 &&
      document.querySelectorAll('#sonar-rows tr').length===4 &&
      document.querySelectorAll('#radar-rows tr').length>0"""),28)
    before=browser.js("JSON.parse(document.getElementById('sensor-json').textContent)")
    assert before["radar"]["sample"]["detections"]
    assert all(value is not None for value in before["ultrasonic"].values())
    assert all(camera["frame"]["width"]==320 for camera in before["cameras"].values())
    assert before["odometry"]["speed_mps"]==0.
    browser.click("#sensor-freeze")
    frozen=browser.js("document.getElementById('sensor-json').textContent")
    wait(lambda: state()["state"]["time"]>json.loads(frozen)["time"]+.5)
    assert browser.js("document.getElementById('sensor-json').textContent")==frozen
    if out:
        browser.js("document.getElementById('radar-plot').scrollIntoView({block:'center'})")
        browser.image(out/"sensor-monitor.png")
    browser.click("#sensor-freeze")
    wait(lambda:browser.js("document.getElementById('sensor-json').textContent")!=frozen)
    exported=browser.js("""(async () => {
       const original=HTMLAnchorElement.prototype.click;
       let url, filename;
       HTMLAnchorElement.prototype.click=function() { url=this.href; filename=this.download; };
       document.getElementById('sensor-export').click();
       HTMLAnchorElement.prototype.click=original;
       return {filename, data:await (await fetch(url)).json()};
    })()""")
    assert exported["filename"].startswith("carlab-sensors-")
    assert exported["data"]["radar"]["sample"]["detections"]
    with OPEN.open(base+"/guide/",timeout=4) as response:
        assert "传感器、坐标和单位" in response.read().decode("utf-8")
    with OPEN.open(base+"/api/guide/code/manual-http",timeout=4) as response:
        assert response.read()==(ROOT/"examples/manual_http.py").read_bytes()
    print("PASS two live cameras, four sonar channels, radar targets, freeze/export and offline guide")


def completed_example(state,index):
    try:
        result=wait(lambda: value if (value:=state()["state"])["outcome"] else None,105)
    except AssertionError as error:
        current=state()
        raise AssertionError({"index":index,"state":current["state"],"logs":current["logs"]}) from error
    if result["outcome"]=="failed":
        raise AssertionError({"state":result,"logs":state()["logs"]})
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chrome",type=Path,default=CHROME)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--dist",type=Path)
    parser.add_argument("--relative-data",action="store_true",
                        help="Start the server with a relative data path as in the local preview.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--reward",action="store_true")
    mode.add_argument("--patrol",action="store_true")
    mode.add_argument("--landscape",action="store_true")
    mode.add_argument("--view-controls",action="store_true")
    mode.add_argument("--drills",action="store_true")
    mode.add_argument("--auto-keys",action="store_true")
    mode.add_argument("--example",type=int,choices=range(6))
    mode.add_argument("--http-keys",action="store_true")
    mode.add_argument("--sensors",action="store_true")
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(parents=True,exist_ok=True)
    if args.relative_data:
        (ROOT/".park-data").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="carlab-park-",dir=ROOT/".park-data" if args.relative_data else None) as tmp:
        folder = Path(tmp)
        flavor="reward" if args.reward else "patrol" if args.patrol else "landscape" if args.landscape else (
            "auto-keys" if args.auto_keys else "drills" if args.drills else "view-controls" if args.view_controls else "http-keys" if args.http_keys else
            "sensors" if args.sensors else "intro"
        )
        if flavor in ("reward","patrol","landscape"):
            sys.path.insert(0,str(ROOT))
            from park.world import BRIDGES,JOBS
            seed={"progress":6,"works_variant":1} if args.reward else {"progress":1,"checkpoint":JOBS[1]["pose"]}
            if args.landscape:
                x,y,_=BRIDGES[1]
                seed={"progress":6,"mode":"free","checkpoint":(x,y-3.85,1.5707963268)}
            (folder/"progress.json").write_text(json.dumps(seed),encoding="utf-8")
        server_port, browser_port = port(),port()
        base = f"http://127.0.0.1:{server_port}"
        data_path=folder.relative_to(ROOT) if args.relative_data else folder
        server=[sys.executable,"-m","park.server","--port",str(server_port),"--data",str(data_path)]
        if args.dist:
            server+=["--dist",str(args.dist.resolve())]
        with child(server,cwd=ROOT):
            wait(lambda:fetch(base+"/api/health"))
            with child([str(args.chrome),"--headless=new","--no-first-run","--enable-unsafe-swiftshader",
                        "--remote-debugging-port="+str(browser_port),"--user-data-dir="+str(folder/"chrome"),
                        "about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL):
                tab = wait(lambda:fetch(f"http://127.0.0.1:{browser_port}/json/list"))
                with connect(tab[0]["webSocketDebuggerUrl"],max_size=16*1024*1024) as ws:
                    play(Browser(ws),base,args.out,flavor,args.example)


if __name__=="__main__":
    main()
