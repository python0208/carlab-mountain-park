"""Optional driving exercises that run outside the six commissioned jobs."""
import math

from .physics import G
from .scale import WHEELBASE
from .terrain import ground


DRILLS = {
    "drift": {
        "title": "漂移与救车", "site": "南区 · 操控试验坪", "device": "侧滑与偏航量测",
        "goal": "加速后入弯产生侧滑，再反打恢复。持续侧滑至少 0.28 秒，恢复后稳定行驶 0.36 秒。",
        "pose": (4., -31., 0.), "limits": (3., -34.3, 20.5, -27.6),
        "zones": ((8.4, -33.8, 16., -28.1, "侧滑练习区"),),
    },
    "jump": {
        "title": "坡道跳跃", "site": "南区 · 坡道试验坪", "device": "里程计与垂直运动量测",
        "goal": "用速度和方向驶上跳台，在绿色区域落地，再在停止区停稳。",
        "pose": (-3.5, -31.7, 0.), "limits": (-4.1, -33.5, 7.2, -30.),
        "ramp": {"start": 1.55, "end": 2.75, "y": -31.7, "width": 1.3, "rise": .28},
        "zones": ((3.35, -32.3, 4.12, -31.1, "落地区"),
                  (4.12, -32.4, 6.55, -31., "停止区")),
    },
}


def within(points, bounds):
    x0, y0, x1, y1 = bounds
    return all(x0 <= x <= x1 and y0 <= y <= y1 for x, y in points)


class DriftRun:
    def __init__(self):
        self.slip_time = self.best_slip = self.recovery_time = self.peak_slip = 0.

    def evaluate(self, game, dt):
        sample = game.physics.telemetry()
        lateral = abs(sample["lateral_speed_mps"])
        self.peak_slip = max(self.peak_slip, lateral)
        zones = DRILLS["drift"]["zones"]
        in_zone = within([(game.car.x, game.car.y)], zones[0][:4])
        slipping = in_zone and sample["slipping"] and lateral >= .22 and game.car.speed_mps >= 1.25
        self.slip_time = self.slip_time + dt if slipping else 0.
        self.best_slip = max(self.best_slip, self.slip_time)
        if self.best_slip < .28 - 1e-8:
            return
        game.stage = 1
        stable = (lateral < .09 and abs(sample["yaw_rate_rps"]) < .32
                  and abs(game.car.steering_rad) < .16 and game.car.speed_mps > .65)
        self.recovery_time = self.recovery_time + dt if stable else 0.
        if self.recovery_time >= .36 - 1e-8:
            game.finish("passed", "侧滑与救车完成，车辆已恢复稳定。")

    def result(self):
        return {"slip_s": round(self.best_slip, 3), "recovery_s": round(self.recovery_time, 3),
                "peak_lateral_mps": round(self.peak_slip, 3)}


class JumpRun:
    def __init__(self):
        ramp = DRILLS["jump"]["ramp"]
        self.start, self.end, self.center = ramp["start"], ramp["end"], ramp["y"]
        self.half_width = ramp["width"]/2
        self.rise = ramp["rise"]
        self.slope = self.rise/(self.end-self.start)
        self.deck_z = ground(self.end, self.center)
        self.airborne = self.landed = False
        self.air_time = self.jump_distance = self.peak_height = self.impact_speed = 0.
        self.landing_x = self.landing_y = self.landing_pitch = self.landing_yaw = self.takeoff_speed = None
        self.z = self.vz = self.vx = self.vy = self.yaw_rate = self.pitch = 0.

    def surface(self, x, y):
        if self.start <= x < self.end and abs(y-self.center) <= self.half_width:
            return self.deck_z + (x-self.start)*self.slope
        return ground(x,y)

    def altitude(self, car):
        return self.z if self.airborne else self.surface(car.x, car.y)

    def posture(self, car, ground_pitch):
        if self.airborne:
            return self.pitch
        if self.start-WHEELBASE <= car.x < self.end and abs(car.y-self.center) <= self.half_width:
            nose_on_ramp = min(1., (car.x + WHEELBASE-self.start)/WHEELBASE)
            return math.atan(self.slope)*nose_on_ramp*math.cos(car.yaw)
        return ground_pitch

    def advance(self, car, dt):
        car.x += self.vx*dt
        car.y += self.vy*dt
        car.distance_m += math.hypot(self.vx,self.vy)*dt
        car.yaw = (car.yaw+self.yaw_rate*dt+math.pi)%(2*math.pi)-math.pi
        car.speed_mps = self.vx*math.cos(car.yaw)+self.vy*math.sin(car.yaw)
        self.z += self.vz*dt - G*dt*dt/2
        self.vz -= G*dt
        self.air_time += dt
        self.peak_height = max(self.peak_height,self.z-ground(car.x,car.y))

    def after_move(self, game, old, old_z, dt):
        car = game.car
        if self.airborne and self.z <= self.surface(car.x,car.y) and self.vz < 0:
            # Locate contact within the last integration step.
            height = self.surface(car.x,car.y)
            ratio = min(1., max(0., (old_z-height)/max(1e-8,old_z-self.z)))
            self.landing_x = old[0] + (car.x-old[0])*ratio
            self.landing_y = old[1] + (car.y-old[1])*ratio
            self.impact_speed = max(0., -self.vz-G*dt*(1-ratio))
            self.air_time -= dt*(1-ratio)
            self.landing_pitch = self.pitch
            self.landing_yaw = car.yaw
            self.jump_distance = self.landing_x-self.end
            self.landed, self.airborne = True, False
            self.vz = 0.
        elif not self.airborne and not self.landed and old[0] < self.end <= car.x:
            if (abs(car.y-self.center) > self.half_width-.13 or abs(car.yaw) > .35
                    or car.speed_mps <= 0.):
                game.finish("failed", "请沿坡道中心正向起跳。")
                return
            telemetry = game.physics.telemetry()
            side = telemetry["lateral_speed_mps"]
            self.vx = car.speed_mps*math.cos(car.yaw)-side*math.sin(car.yaw)
            self.vy = car.speed_mps*math.sin(car.yaw)+side*math.cos(car.yaw)
            self.vz = self.vx*self.slope
            self.yaw_rate = telemetry["yaw_rate_rps"]
            self.pitch = math.atan(self.slope)
            self.takeoff_speed = car.speed_mps
            self.z = self.deck_z + self.rise
            self.peak_height = self.rise
            self.airborne = True
            game.stage = 1

    def evaluate(self, game, dt):
        if not self.landed:
            return
        touchdown, stop = DRILLS["jump"]["zones"]
        landing_ok = within([(self.landing_x, self.landing_y)], touchdown[:4])
        if not landing_ok or self.impact_speed > 3.2 or abs(self.landing_pitch) > .35 or abs(self.landing_yaw) > .24:
            game.finish("failed", "落点或落地姿态超出要求。请调整入坡速度和方向。")
            return
        game.stage = 2
        stopped = within(game.car.outline(), stop[:4]) and abs(game.car.speed_mps) < .05
        game.hold = game.hold+dt if stopped else 0.
        if game.hold >= .24 - 1e-8:
            game.finish("passed", "坡道跳跃完成，车辆已在停止区停稳。")

    def result(self):
        return {"air_time_s": round(self.air_time, 3), "jump_distance_m": round(self.jump_distance, 3),
                "peak_height_m": round(self.peak_height, 3), "landing_x_m": self.landing_x, "landing_y_m": self.landing_y,
                "impact_speed_mps": round(self.impact_speed, 3), "takeoff_speed_mps": self.takeoff_speed,
                "landing_pitch_rad": self.landing_pitch, "landing_heading_rad": self.landing_yaw}
