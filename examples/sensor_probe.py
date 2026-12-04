"""打开全部传感器，查看原始数据和诊断图。不发送驱动指令。"""
import cv2

from carlab_park import Node


node = Node("传感器诊断")
cameras = ("front", "rear")
directions = ("front", "rear", "left", "right")

for name in cameras:
    node.camera(name).open()
for name in directions:
    node.ultrasonic(name).open()
node.radar().open()

last_report = -1.
seen_frame = -1
while node.step(.08):
    if node.time - last_report < .5:
        continue
    last_report = node.time
    front = node.read_camera("front")
    rear = node.read_camera("rear")
    if front and front.frame_id != seen_frame:
        seen_frame = front.frame_id
        gray = cv2.cvtColor(front.image, cv2.COLOR_BGR2GRAY)
        _, binary = cv2.threshold(gray, 168, 255, cv2.THRESH_BINARY)
        node.show_pipeline({"诊断 · 灰度": gray, "诊断 · 二值化": binary}, front.frame_id)
    radar = node.read_radar()
    ranges = {name: node.read_ultrasonic(name) for name in directions}
    print(f"t={node.time:.2f}s 前帧={front.frame_id if front else '-'} 后帧={rear.frame_id if rear else '-'}")
    print("超声波", ranges)
    print("毫米波雷达", radar)
