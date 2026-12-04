"""Public player API. Start a script from the game's Python drawer."""
from dataclasses import dataclass
import json
import os
from urllib import error, parse, request


@dataclass
class CameraFrame:
    image: object
    frame_id: int
    time: float
    camera: str


class Device:
    def __init__(self, node, sensor, name):
        self.node, self.sensor, self.name = node,sensor,name

    def open(self):
        self._set(True)

    def close(self):
        self._set(False)

    def _set(self, on):
        self.node._post("device",sensor=self.sensor,name=self.name,on=on)


class Node:
    """Direct calls and a tick-driven loop. Positive steering turns left."""

    def __init__(self, name="student"):
        self.name = name
        self.url = os.environ.get("CARLAB_PARK_URL")
        self.token = os.environ.get("CARLAB_PARK_RUN")
        if not self.url or not self.token:
            raise RuntimeError("请从 CARLAB 山地试验园的代码抽屉运行 Python。")
        self.keys = set()
        self.time = 0.
        self._sync(self._get("status"))

    def _request(self, path, payload=None):
        headers = {"x-park-run":self.token}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload,ensure_ascii=False,allow_nan=False).encode("utf-8")
        req = request.Request(self.url+"/sdk/"+path,data=data,headers=headers)
        try:
            with request.urlopen(req,timeout=3) as response:
                return response.headers,response.read()
        except error.HTTPError as exc:
            if exc.code==409:
                raise ConnectionAbortedError("程序已停止。") from None
            try:
                detail = json.loads(exc.read())["detail"]
            except (ValueError,KeyError):
                detail = exc.reason
            raise RuntimeError(detail) from None

    def _get(self,path):
        _,body = self._request(path)
        return json.loads(body) if body else None

    def _post(self,kind,**payload):
        self._request("control",{"kind":kind,**payload})

    def _sync(self,snapshot):
        self.keys = set(snapshot["keys"])
        self.time = snapshot["time"]

    def step(self,seconds=.05):
        """Wait for simulation time. False indicates the run was stopped."""
        query = parse.urlencode({"after":self.time,"period":seconds})
        try:
            while True:
                state = self._get("step?"+query)
                if state["ready"]:
                    self._sync(state)
                    return True
        except ConnectionAbortedError:
            return False

    def key_pressed(self,code):
        """Read a physical browser key code, e.g. KeyW or ArrowUp."""
        return code in self.keys

    def drive(self,speed_mps,steering_rad):
        """Set target speed (negative for reverse) and front-wheel angle."""
        self._post("drive",speed=float(speed_mps),steering=float(steering_rad),node=self.name)

    def camera(self,name="front"):
        return Device(self,"camera",name)

    def ultrasonic(self,name="front"):
        return Device(self,"ultrasonic",name)

    def radar(self,name="front"):
        return Device(self,"radar",name)

    def read_camera(self,name="front"):
        """Latest BGR frame, or None until a frame has arrived."""
        import cv2
        import numpy as np

        headers, raw = self._request("camera/"+parse.quote(name,safe=""))
        if not raw:
            return None
        image = cv2.imdecode(np.frombuffer(raw,dtype=np.uint8),cv2.IMREAD_COLOR)
        if image is None:
            return None
        return CameraFrame(image,int(headers["x-frame"]),float(headers["x-time"]),name)

    def read_ultrasonic(self,name="front"):
        """Read distance_m and valid, or None if the device is closed."""
        return self._get("ultrasonic/"+parse.quote(name,safe=""))

    def read_radar(self):
        """Latest front-radar detection frame, or None until it is available."""
        return self._get("radar")

    def read_odometry(self):
        """Local wheel-based displacement, heading, speed and steering from the stage start."""
        return self._get("odometry")

    def read_dynamics(self):
        """Simulated grip, slip, yaw rate and vertical movement in SI units."""
        return self._get("dynamics")

    def show_image(self,name,image,frame_id=0):
        import base64
        import cv2
        import numpy as np

        if not isinstance(image,np.ndarray) or image.ndim not in (2,3) or image.size==0:
            raise ValueError("图像须为有效的 NumPy 数组")
        if image.dtype != np.uint8:
            image = np.clip(image,0,255).astype(np.uint8)
        height,width = image.shape[:2]
        if height>540 or width>960:
            ratio = min(540/height,960/width)
            image = cv2.resize(image,(max(1,int(width*ratio)),max(1,int(height*ratio))),interpolation=cv2.INTER_AREA)
        ok,encoded = cv2.imencode(".jpg",image,[cv2.IMWRITE_JPEG_QUALITY,78])
        if not ok:
            raise ValueError("图像编码失败")
        self._post("image",name=name,image=base64.b64encode(encoded).decode("ascii"),frame_id=int(frame_id))

    def show_pipeline(self,stages,frame_id):
        if not 1<=len(stages)<=8:
            raise ValueError("每条处理流程支持 1–8 张图")
        for name,image in stages.items():
            self.show_image(name,image,frame_id)
