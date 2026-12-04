"""用毫米波检测前车，用实测距离、径向速度和方位闭环跟车。"""
import math

from carlab_park import Node


def limit(value,low,high):
    return max(low,min(high,value))


car = Node("毫米波弯道跟车")
car.radar().open()
car.camera("front").open()
steering = 0.
last_seen = -10.

while car.step(.04):
    radar = car.read_radar()
    odo = car.read_odometry()
    hits = (radar or {}).get("detections",[])
    target = next((item for item in hits if .27<item["range_m"]<4.0 and abs(item["azimuth_rad"])<.49),None)
    if target is None:
        speed = .37 if car.time-last_seen<.36 else 0.
        steering *= .90
    else:
        last_seen = car.time
        gap = target["range_m"]
        angle = target["azimuth_rad"]
        # 补上雷达向前安装的偏心距离，再让车追随前车方向。
        lateral = gap*math.sin(angle)
        forward = .333+gap*math.cos(angle)
        demand = math.atan2(1.02*lateral,forward**2+lateral**2)
        steering = .72*steering+.28*limit(demand,-.30,.30)
        speed = limit(odo["speed_mps"]+.66*target["range_rate_mps"]+.26*(gap-1.26),0.,1.25)
    car.drive(speed,steering)
