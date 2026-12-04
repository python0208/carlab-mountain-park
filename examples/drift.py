"""加速入弯，读到侧滑后反打，恢复稳定行驶。"""
from carlab_park import Node


car = Node("漂移与救车")
phase = "approach"
slip_start = None

while car.step(.04):
    motion = car.read_dynamics()
    odo = car.read_odometry()
    if phase == "approach":
        car.drive(3., 0.)
        if odo["forward_m"] >= 4.6 and motion["speed_mps"] >= 2.7:
            phase = "turn"
            print("已进入练习区，开始打舵")
    elif phase == "turn":
        car.drive(2.8, .51)
        if motion["slipping"] and abs(motion["lateral_speed_mps"]) >= .22:
            if slip_start is None:
                slip_start = car.time
            if car.time-slip_start >= .32:
                phase = "recover"
                print("已观察到持续侧滑，开始反打")
        else:
            slip_start = None
    else:
        correction = -.22*motion["yaw_rate_rps"]-.16*motion["lateral_speed_mps"]
        car.drive(1.25, max(-.27,min(.27,correction)))
