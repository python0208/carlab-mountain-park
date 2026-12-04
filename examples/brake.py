"""用雷达测距和相对速度判断风险，触发制动后持停。"""
from carlab_park import Node


car = Node("毫米波紧急制动")
car.radar().open()
braking = False
observed = False

while car.step(.04):
    frame = car.read_radar()
    hits = (frame or {}).get("detections",[])
    target = next((item for item in hits if abs(item["azimuth_rad"])<.34),None)
    if target is not None:
        observed = True
        distance = target["range_m"]
        closing = -target["range_rate_mps"]
        if not braking and distance<3. and closing>.92:
            braking = True
            print(f"触发制动，车距 {distance:.2f} m，闭合速度 {closing:.2f} m/s")
    speed = 1.35 if observed and not braking else 0.
    car.drive(speed,0.)
