"""从相机的二值图提取左右白线。图中中心点决定舵角。"""
import cv2
import numpy as np

from carlab_park import Node


def inspect_lane(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    binary = np.uint8(gray > 168) * 255
    overlay = image.copy()
    centers = []
    for y in range(90,107,2):
        hits = np.flatnonzero(binary[y])
        runs = np.split(hits, np.flatnonzero(np.diff(hits)>1)+1)
        groups = [run.mean() for run in runs if 2 <= run.size <= 22]
        left = [x for x in groups if 5 < x < 158]
        right = [x for x in groups if 162 < x < 315]
        if not left or not right:
            continue
        a,b = min(left),max(right)
        if 65 < b-a < 304:
            centers.append((a+b)/2)
            cv2.circle(overlay,(int(a),y),2,(30,220,200),-1)
            cv2.circle(overlay,(int(b),y),2,(30,220,200),-1)
    center = int(np.median(centers)) if centers else None
    if center is not None:
        cv2.line(overlay,(center,83),(center,115),(0,215,255),2)
    return center,binary,overlay


car = Node("视觉巡检")
car.camera().open()
last_frame = last_debug = -1
seen_at = -10.
steering = 0.

while car.step(.04):
    frame = car.read_camera()
    if frame is not None and frame.frame_id != last_frame:
        last_frame = frame.frame_id
        center,binary,overlay = inspect_lane(frame.image)
        if center is not None:
            steering = float(np.clip((160-center)*.0038,-.25,.25))
            seen_at = car.time
        if frame.frame_id-last_debug>4:
            car.show_pipeline({"道路二值化":binary,"左右白线与中心":overlay},frame.frame_id)
            last_debug = frame.frame_id
    car.drive(.89 if car.time-seen_at < .62 else 0.,steering)
