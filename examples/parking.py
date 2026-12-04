"""沿车位排扫描侧向超声波，找到空位后倒车。位置来自里程计。"""
import math

from carlab_park import Node


# 场地量尺。第一位距起步线 3.00 m，中心间隔 0.85 m。
FIRST_BAY = 3.
BAY_PITCH = .85
BAY_COUNT = 5
LEFT_PROBE_AHEAD = .13
PARK_DEPTH = 1.37

car = Node("超声波搜位")
car.ultrasonic("left").open()
car.ultrasonic("rear").open()
car.camera("rear").open()

phase = "scan"
bay = 0
goal = None
phase_start = car.time

while car.step(.04):
    odo = car.read_odometry()
    x,y,yaw,v = (odo[key] for key in ("forward_m","left_m","heading_rad","speed_mps"))
    speed,steer = 0.,0.
    if phase == "scan":
        speed = .50
        center = FIRST_BAY+bay*BAY_PITCH
        if x+LEFT_PROBE_AHEAD >= center-.012:
            reading = car.read_ultrasonic("left")
            if reading is not None and (not reading["valid"] or reading["distance_m"]>1.55):
                goal,phase = center,"align"
                print(f"检测到第 {bay+1} 个车位可用")
            else:
                bay += 1
                if bay>=BAY_COUNT:
                    phase,speed = "stop",0.
                    print("本轮未检测到空位，已停车。")
    elif phase == "align":
        if x < goal+.421:
            speed = .50
        else:
            phase,phase_start = "presteer",car.time
    elif phase == "presteer":
        steer = .44
        if abs(v)<.012 and car.time-phase_start>.70:
            phase = "arc"
    elif phase == "arc":
        steer = .44
        if yaw > -math.pi/2+.158:
            speed = -.31
        else:
            phase = "settle"
    elif phase == "settle":
        if abs(v)<.012:
            phase = "reverse"
    elif phase == "reverse":
        if y < PARK_DEPTH-.124:
            speed = -.48
            steer = max(-.22,min(.22,1.6*(yaw+math.pi/2)-1.1*(x-goal)))
        else:
            phase = "stop"
            print("倒车到位，保持停车。")
    car.drive(speed,steer)
