"""按设定速度直上坡道，用离地状态判断何时停车。"""
from carlab_park import Node


car = Node("坡道跳跃")
was_airborne = False

while car.step(.04):
    motion = car.read_dynamics()
    if not motion["grounded"] and not was_airborne:
        was_airborne = True
        print("已离地，入坡速度", round(motion["speed_mps"], 2), "m/s")
    if was_airborne and motion["grounded"]:
        car.drive(0., 0.)
    else:
        car.drive(2.55, 0.)
