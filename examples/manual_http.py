"""不用 Node，用 Python 标准库读取浏览器按键，再通过本机接口驱动车辆。"""
import json
import os
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


base = os.environ["CARLAB_PARK_URL"]
token = os.environ["CARLAB_PARK_RUN"]


def exchange(path, body=None):
    headers = {"x-park-run": token}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    request = Request(base + path, data=data, headers=headers)
    with urlopen(request, timeout=3) as response:
        return json.load(response)


try:
    after = exchange("/sdk/status")["time"]
    while True:
        query = urlencode({"after": after, "period": .05})
        frame = exchange("/sdk/step?" + query)
        if not frame["ready"]:
            continue
        after = frame["time"]
        keys = set(frame["keys"])
        forward = bool(keys & {"KeyW", "ArrowUp"})
        reverse = bool(keys & {"KeyS", "ArrowDown"})
        left = bool(keys & {"KeyA", "ArrowLeft"})
        right = bool(keys & {"KeyD", "ArrowRight"})
        speed = .86 * forward - .55 * reverse if forward != reverse else 0.
        steering = .27 * (left - right)
        exchange("/sdk/control", {
            "kind": "drive", "speed": speed, "steering": steering, "node": "HTTP 键盘控制"
        })
except HTTPError as error:
    if error.code != 409:
        raise
