"""Compare two web builds on the same 1080p bridge run through Chrome."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

from websockets.sync.client import connect

from browser_smoke import Browser, CHROME, ROOT, child, fetch, port, wait

CODE="""from carlab_park import Node
car = Node('map-performance')
car.camera().open()
while car.step(.05):
    car.drive(.27, 0.)
"""
MEASURE="""new Promise(resolve => {
  const frames=[];
  const end=performance.now()+10000;
  let last=performance.now();
  function tick(now) {
    frames.push(now-last);
    last=now;
    if(now>=end) resolve(frames.slice(1));
    else requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
})"""


def sample(dist,chrome):
    with tempfile.TemporaryDirectory(prefix="carlab-map-benchmark-") as tmp:
        folder=Path(tmp)
        (folder/"progress.json").write_text(json.dumps({
            "progress":6,"mode":"free","checkpoint":[33,-4.65,1.5707963267948966]
        }),encoding="utf-8")
        server_port,browser_port=port(),port()
        base=f"http://127.0.0.1:{server_port}"
        cmd=[sys.executable,"-m","park.server","--port",str(server_port),"--data",str(folder),"--dist",str(dist)]
        with child(cmd,cwd=ROOT,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL):
            health=wait(lambda:fetch(base+"/api/health"))
            with child([str(chrome),"--headless=new","--no-first-run","--enable-unsafe-swiftshader","--use-angle=d3d11",
                        "--remote-debugging-port="+str(browser_port),"--user-data-dir="+str(folder/"chrome"),"about:blank"],
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL):
                tab=wait(lambda:fetch(f"http://127.0.0.1:{browser_port}/json/list"))
                with connect(tab[0]["webSocketDebuggerUrl"],max_size=16*1024*1024) as ws:
                    browser=Browser(ws)
                    browser.call("Emulation.setDeviceMetricsOverride",width=1920,height=1080,deviceScaleFactor=1,mobile=False)
                    browser.call("Page.navigate",url=base)
                    wait(lambda:browser.js("document.querySelector('#loading')?.hidden && document.querySelector('#live-dot')?.classList.contains('on')"),42)
                    browser.call("Page.bringToFront")
                    gpu=browser.js("""(() => {
                        const gl=document.querySelector('#world canvas').getContext('webgl2');
                        const ext=gl?.getExtension('WEBGL_debug_renderer_info');
                        return ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):null;
                    })()""")
                    browser.click("#drawer-toggle")
                    browser.js("document.querySelector('.cm-content').focus()")
                    browser.call("Input.insertText",text=CODE)
                    browser.click("#run-code")
                    browser.click("#drawer-close")
                    state=lambda:fetch(base+"/api/bootstrap")
                    initial=wait(lambda:state()["frames"].get("front"),15)
                    time.sleep(1.4)
                    initial=state()["frames"]["front"]
                    start=time.monotonic()
                    intervals=[]
                    for _ in range(3):
                        intervals.extend(browser.js(MEASURE))
                    elapsed=time.monotonic()-start
                    final=state()
                    glbs=browser.js("""performance.getEntriesByType('resource')
                        .filter(x=>x.name.endsWith('.glb')).map(x=>({file:x.name.split('/').at(-1),ms:x.duration,bytes:x.encodedBodySize}))""")
                    normalized=sorted(intervals)
                    return {"art":health["art"],"renderer":gpu,"resolution":[1920,1080],"samples":len(intervals),
                            "median_fps":1000/statistics.median(intervals),
                            "p95_frame_ms":normalized[min(len(normalized)-1,int(len(normalized)*.95))],
                            "mean_fps":len(intervals)/elapsed,
                            "camera_hz":max(0.,(final["frames"].get("front",initial)-initial)/elapsed),
                            "final_y":final["state"]["car"]["y"],"contact":final["state"]["contact"],"assets":glbs}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",type=Path,required=True)
    parser.add_argument("--candidate",type=Path,required=True)
    parser.add_argument("--chrome",type=Path,default=CHROME)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    results={}
    for name,dist in (("baseline",args.baseline),("candidate",args.candidate)):
        results[name]=sample(dist.resolve(),args.chrome)
        print(json.dumps(results[name],ensure_ascii=False),flush=True)
    baseline,candidate=results["baseline"],results["candidate"]
    regression=candidate["p95_frame_ms"]/baseline["p95_frame_ms"]-1.
    comparable=(baseline["art"]=="classic" and candidate["art"]=="jialing" and
                baseline["renderer"] is not None and baseline["renderer"]==candidate["renderer"] and
                baseline["resolution"]==candidate["resolution"] and
                all(run["camera_hz"]>0 and run["contact"] is None for run in (baseline,candidate)))
    results["gate"]={"min_fps":30,"max_p95_regression":.15,"p95_regression":regression,
                     "comparable":comparable,"passed":comparable and candidate["mean_fps"]>=30 and regression<=.15}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
    if not results["gate"]["passed"]:
        raise SystemExit("Map performance gate failed. See "+str(args.out))


if __name__=="__main__":
    main()
