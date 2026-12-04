"""用前视图识别橙色围挡，雷达量距离，里程计控制侧移和回中。"""
import math

import cv2

from carlab_park import Node


def barrier_pixels(image):
    hsv = cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv,(2,95,115),(27,255,255))
    mask[:80] = 0
    mask[:,:52] = 0
    mask[:,268:] = 0
    contours,_ = cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    candidates = [cv2.boundingRect(area) for area in contours if cv2.contourArea(area)>10]
    if not candidates:
        return None,mask
    return max(candidates,key=lambda item:item[2]*item[3]),mask


def steer_to(odo,lateral):
    heading = odo["heading_rad"]
    target_x = .64
    target_y = lateral-odo["left_m"]
    outside = -math.sin(heading)*target_x+math.cos(heading)*target_y
    steer = math.atan2(.52*outside,target_x**2+target_y**2)
    return max(-.36,min(.36,steer))


car = Node("施工绕行")
car.camera().open()
car.radar().open()
car.ultrasonic("front").open()
last_frame = last_debug = -1
obstacle = None
last_pass = -100.

while car.step(.06):
    odo = car.read_odometry()
    distance = odo["forward_m"]
    frame = car.read_camera()
    if obstacle and distance>obstacle[0]+2.35:
        last_pass=obstacle[0]
        obstacle=None
    if frame and frame.frame_id!=last_frame:
        last_frame = frame.frame_id
        box,mask = barrier_pixels(frame.image)
        if box and obstacle is None:
            px,py,width,height = box
            center = px+width/2
            angle = math.atan((160-center)/177.)
            sample = car.read_radar() or {"detections":[]}
            targets = [hit for hit in sample["detections"]
                       if .32<hit["range_m"]<3.55 and abs(hit["azimuth_rad"]-angle)<.16]
            if targets:
                target=min(targets,key=lambda hit:hit["range_m"])
                station=distance+.333+target["range_m"]*math.cos(target["azimuth_rad"])+.14
                if station>last_pass+3.:
                    side=-1 if center<160 else 1
                    obstacle=(station,side)
                    print(f"发现围挡，距离 {target['range_m']:.2f} m，向{'左' if side>0 else '右'}绕行")
        if frame.frame_id-last_debug>5:
            draw = frame.image.copy()
            if box:
                x,y,w,h = box
                cv2.rectangle(draw,(x,y),(x+w,y+h),(0,226,255),2)
            car.show_pipeline({"橙色围挡掩码":mask,"围挡检测":draw},frame.frame_id)
            last_debug = frame.frame_id
    offset = 0.
    if obstacle is not None:
        distance_to_center=abs(distance+.64-obstacle[0])
        fraction=max(0.,min(1.,(2.46-distance_to_center)/1.68))
        offset=obstacle[1]*.57*fraction*fraction*(3-2*fraction)
    sonar=car.read_ultrasonic("front")
    stop=sonar and sonar["valid"] and sonar["distance_m"]<.16
    car.drive(0. if stop else .67,steer_to(odo,offset))
