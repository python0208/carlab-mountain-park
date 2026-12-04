"""Authoritative world, stage rules and contact/measurement geometry."""
from collections import defaultdict
from dataclasses import asdict, dataclass
import math
import re
from secrets import randbelow

from .physics import VehiclePhysics
from .radar import MAX_RANGE, Radar, local_hit
from .scale import (BODY_CENTER, BRAKE_WIDTH, CAMERA_MOUNTS, FOLLOW_WIDTH, FRONT_X, HALF_WIDTH, LENGTH,
                    PATROL_WIDTH, REAR_X, ULTRASONIC_MOUNTS, WHEELBASE, WHEEL_HALF_TRACK, WORKS_WIDTH)
from .world import BRAKE, DEPTH, JOBS, LANE, PARK_CENTER_Y, PARK_X, RING, SOLIDS, SPAWN, WIDTH, WORK, WORK_OBSTACLES, ground, parking_bay
from .terrain import wet
from .training import DRILLS, DriftRun, JumpRun, within

DT = .02
CAMERAS = tuple(CAMERA_MOUNTS)


def wrap(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


@dataclass
class Car:
    x: float
    y: float
    yaw: float
    speed_mps: float = 0.
    steering_rad: float = 0.
    distance_m: float = 0.

    def outline(self):
        cs, sn = math.cos(self.yaw), math.sin(self.yaw)
        return [(self.x + a*cs - b*sn, self.y + a*sn + b*cs)
                for a, b in ((REAR_X,-HALF_WIDTH),(FRONT_X,-HALF_WIDTH),(FRONT_X,HALF_WIDTH),(REAR_X,HALF_WIDTH))]

    def deck(self):
        cs,sn = math.cos(self.yaw),math.sin(self.yaw)
        pitch = math.atan2(ground(self.x+WHEELBASE*cs,self.y+WHEELBASE*sn)-ground(self.x,self.y),WHEELBASE)
        track = WHEEL_HALF_TRACK
        roll = math.atan2(ground(self.x-track*sn,self.y+track*cs)-ground(self.x+track*sn,self.y-track*cs),2*track)
        return {**asdict(self),"z":ground(self.x,self.y),"pitch":pitch,"roll":roll}


@dataclass(frozen=True)
class Body:
    id: str
    x: float
    y: float
    sx: float
    sy: float
    height: float
    style: str
    yaw: float = 0.
    vx: float = 0.
    vy: float = 0.
    reflect: bool = True

    @property
    def box(self):
        return self.x, self.y, self.yaw, -self.sx/2, self.sx/2, self.sy/2

    def overlaps(self, points, car_yaw):
        cs, sn = math.cos(self.yaw), math.sin(self.yaw)
        axes = ((cs,sn),(-sn,cs),(math.cos(car_yaw),math.sin(car_yaw)),(-math.sin(car_yaw),math.cos(car_yaw)))
        for dx, dy in axes:
            radius = abs(dx*cs+dy*sn)*self.sx/2 + abs(-dx*sn+dy*cs)*self.sy/2
            intervals = [(x-self.x)*dx+(y-self.y)*dy for x,y in points]
            if min(intervals) >= radius or max(intervals) <= -radius:
                return False
        return True

    def deck(self):
        return {**asdict(self),"z":ground(self.x,self.y)}


def cells(x, y, rx, ry):
    for i in range(math.floor((x-rx)/4), math.floor((x+rx)/4)+1):
        for j in range(math.floor((y-ry)/4), math.floor((y+ry)/4)+1):
            yield i,j


STATIC = defaultdict(list)
for solid in SOLIDS:
    body = Body(solid.id,solid.x,solid.y,solid.sx,solid.sy,solid.height,solid.style,reflect=solid.reflect)
    for cell in cells(body.x,body.y,body.sx/2,body.sy/2):
        STATIC[cell].append(body)


BACKUP_MARKS = (
    "先向前通过第一条白线。", "自己挂倒挡，退过车库标记。",
    "转向开进黄色交接区。", "松开所有驾驶按键，在交接区停稳。"
)


class Game:
    def __init__(self, progress=0, works_variant=0, checkpoint=None, drill=None):
        self.progress = min(len(JOBS), max(0, int(progress)))
        self.works_variant = int(bool(works_variant))
        self.tick = 0
        self.sim_time = 0.
        self.checkpoint = tuple(checkpoint or (SPAWN if not progress else JOBS[self.progress-1]["pose"]))
        self.layout = []
        self.selected_car = 1
        self.job = 0 if not progress else None
        self.mode = "job" if self.job == 0 else "travel"
        self.drill = drill
        if drill:
            self.job, self.mode = None, "training"
            self.checkpoint = DRILLS[drill]["pose"]
        self.reset_pose(self.checkpoint)

    def reset_pose(self, pose):
        self.car = Car(*pose)
        self.odo_x = self.odo_y = self.odo_yaw = 0.
        self.elapsed = 0.
        self.physics = VehiclePhysics()
        self.drill_run = {"drift": DriftRun, "jump": JumpRun}[self.drill]() if self.drill else None
        self.jump = self.drill_run if self.drill == "jump" else None
        self.radar = Radar()
        self.keys = set()
        self.capture_keys = False
        self.manual_control = False
        self.command = (0.,0.)
        self.last_drive = -math.inf
        self.command_source = ""
        self.devices = {name:False for name in CAMERAS}
        self.ultrasonic = dict.fromkeys(ULTRASONIC_MOUNTS, False)
        self.camera_at = {name:-math.inf for name in CAMERAS}
        self.contact = None
        self.collisions = 0
        self.stage, self.hold = 0, 0.
        route = {1:LANE,2:WORK,4:RING,5:BRAKE}.get(self.job)
        self.error,self.station,_ = route.project(*pose[:2]) if route else (0.,0.,0.)
        self.gap = None
        self.follow_time = self.follow_good = 0.
        self.braking_observed = self.aeb_approach = False
        self.outcome, self.message = "", ""
        self.running = False
        self.paused = False
        self.empty_index = 2 if self.works_variant == 0 else 3
        self.variant = self.works_variant if self.progress <= 2 else 0
        self.gate_cursor = 0
        self.challenge_time = None
        self.challenge_complete = None
        self.bodies = self.objects()

    @property
    def manual(self):
        return self.manual_control or self.job == 0 or self.mode == "travel"

    @property
    def unlocked_cars(self):
        return [1, *([2] if self.progress >= 3 else []), *([3] if self.progress == len(JOBS) else [])]

    def stop(self):
        self.running = False
        self.clear_keys()
        self.clear_command()
        self.manual_control = False
        self.car.speed_mps = 0.
        self.physics.reset()

    def clear_command(self):
        self.command = (0.,self.car.steering_rad)
        self.last_drive = -math.inf
        self.physics.clear_pending_drive(self.car.steering_rad)

    def clear_keys(self):
        self.keys.clear()
        self.capture_keys = False
        if self.manual:
            self.clear_command()

    def set_keys(self, codes, captured):
        self.capture_keys = bool(captured)
        self.keys = {key for key in codes[:20] if isinstance(key,str) and re.fullmatch(r"[A-Za-z0-9]{1,24}",key)}
        if not captured:
            self.clear_keys()

    def drive(self, speed, steering, name):
        if not math.isfinite(speed) or not math.isfinite(steering):
            raise ValueError("目标车速和转向角必须是有限数值")
        if not self.running or self.paused or (self.manual and not self.capture_keys):
            return
        self.command = (speed,steering)
        self.last_drive = self.sim_time
        self.command_source = name

    def can_start(self, index):
        x,y,_ = JOBS[index]["pose"]
        return index <= self.progress and math.hypot(self.car.x-x,self.car.y-y) <= 3.

    def begin(self, index):
        if not self.can_start(index):
            raise ValueError("请先开到委托起点附近")
        self.job, self.mode = index, "job"
        self.reset_pose(JOBS[index]["pose"])
        if index == 3:
            self.empty_index = randbelow(len(PARK_X))
            self.bodies = self.objects()
        self.checkpoint = tuple(JOBS[index]["pose"])

    def retry(self):
        if self.job is not None:
            variant = 1 - self.variant if self.job == 2 and self.outcome == "again" else self.variant
            empty = self.empty_index
            self.reset_pose(JOBS[self.job]["pose"])
            self.empty_index = empty
            if self.job == 2:
                self.variant = variant
            self.bodies = self.objects()
        else:
            self.reset_pose(self.checkpoint)

    def travel(self, free=False):
        if free and self.progress < len(JOBS):
            raise ValueError("完成全部委托后开放")
        pose = self.car.x,self.car.y,self.car.yaw
        self.job, self.mode = None, "free" if free else "travel"
        self.reset_pose(pose)

    def visit(self, index):
        if self.mode != "free":
            raise ValueError("请在开放世界使用地标传送")
        self.reset_pose(JOBS[index]["pose"])
        self.checkpoint = tuple(JOBS[index]["pose"])

    def objects(self):
        result = []
        if self.progress == 0:
            result.append(Body("entry-gate",-28.5,-22.56,.26,2.0,.57,"barrier"))
        if self.job == 2:
            direction = 1 if self.variant == 0 else -1
            result += [Body(f"work-{i}", x,-8+direction*y,sx,sy,.36,"barrier")
                       for i,(x,y,sx,sy) in enumerate(WORK_OBSTACLES)]
        if self.job == 3:
            result += [Body(f"parked-{i}",x,PARK_CENTER_Y,LENGTH,2*HALF_WIDTH,.23,"vehicle",-math.pi/2)
                       for i,x in enumerate(PARK_X) if i != self.empty_index]
        if self.job == 4:
            lead_speed = .74 + .10*math.sin(self.elapsed*.47)
            station = min(RING.length,2.55+.74*self.elapsed+(.10/.47)*(1-math.cos(self.elapsed*.47)))
            x,y,yaw = RING.sample(station)
            result.append(Body("lead",x+BODY_CENTER*math.cos(yaw),y+BODY_CENTER*math.sin(yaw),LENGTH,2*HALF_WIDTH,.23,"vehicle",
                               yaw,lead_speed*math.cos(yaw),lead_speed*math.sin(yaw)))
        if self.job == 5:
            t = self.elapsed
            road_time = min(t,4.)
            brake_time = max(0.,min(.45,t-4.))
            x,y,yaw = BRAKE.sample(3.15+.82*road_time+.82*(brake_time-brake_time**2/.9))
            result.append(Body("lead",x+BODY_CENTER,y,LENGTH,2*HALF_WIDTH,.23,"vehicle",yaw,.82*(1-brake_time/.45)))
        if self.mode == "free":
            for i,item in enumerate(self.layout):
                if item["kind"] in ("cone","barrier"):
                    cone = item["kind"] == "cone"
                    result.append(Body(f"prop-{i}",item["x"],item["y"],.18 if cone else .32,
                                       .18 if cone else .82,.26 if cone else .36,item["kind"]))
        return result

    def nearby(self, x, y, radius):
        bodies = {body for cell in cells(x,y,radius,radius) for body in STATIC.get(cell,())}
        return sorted(bodies, key=lambda body: body.id) + self.bodies

    def ranges(self):
        readings = {}
        car = self.car
        cs, sn = math.cos(car.yaw), math.sin(car.yaw)
        mount_lift = self.jump.altitude(car)-ground(car.x,car.y) if self.jump else 0.
        for name,mount in ULTRASONIC_MOUNTS.items():
            if not self.ultrasonic[name]:
                continue
            x,y = car.x+mount.x*cs-mount.y*sn,car.y+mount.x*sn+mount.y*cs
            z = ground(x,y)+mount.z+mount_lift
            candidates = self.nearby(x,y,3.)
            best = 3.
            for ray in range(-3,4):
                angle = car.yaw+mount.yaw+ray*math.pi/36
                direction = math.cos(angle),math.sin(angle)
                for body in candidates:
                    hit = local_hit((x,y),direction,body.box,best)
                    if hit is not None:
                        hx,hy = x+direction[0]*hit,y+direction[1]*hit
                        if ground(hx,hy) <= z <= ground(hx,hy)+body.height:
                            best = min(best, max(.026,hit))
            readings[name] = {"sensor":name,"distance_m":round(best,3),"valid":best<3.,"time":round(self.sim_time,3)}
        return readings

    def physics_tick(self, old):
        v,turn = self.command if self.sim_time-self.last_drive <= .5 else (0.,self.car.steering_rad)
        car = self.car
        jump = self.jump
        old_z = jump.altitude(car) if jump else 0.
        if jump and jump.airborne:
            jump.advance(car, DT)
        else:
            self.physics.step(car,v,turn,DT)
        distance = math.hypot(car.x-old[0],car.y-old[1])
        heading_delta = wrap(car.yaw-old[2])
        count = max(1,math.ceil((distance+abs(heading_delta)*.35)/.018))
        candidates = self.nearby(old[0],old[1],.52)
        resolved = old[:3]
        for i in range(1,count+1):
            f = i/count
            pose = old[0]+f*(car.x-old[0]),old[1]+f*(car.y-old[1]),wrap(old[2]+f*heading_delta)
            trial = Car(*pose)
            shape = trial.outline()
            bottom = None
            if jump:
                bottom = old_z+f*(jump.z-old_z) if jump.airborne else jump.surface(trial.x,trial.y)
            hit = next((body for body in candidates if body.overlaps(shape,trial.yaw) and (
                bottom is None or bottom < ground(body.x,body.y)+body.height)),None)
            invalid = abs(trial.x) >= WIDTH/2-.22 or abs(trial.y) >= DEPTH/2-.22
            water = any(wet(x,y) for x,y in shape)
            if hit or invalid or water:
                car.x,car.y,car.yaw = resolved
                car.distance_m = old[3]+distance*(i-1)/count
                car.speed_mps = 0.
                if jump and jump.airborne:
                    jump.z = old_z+(i-1)/count*(jump.z-old_z)
                self.physics.reset()
                self.clear_command()
                if not self.contact:
                    self.collisions += 1
                self.contact = hit.id if hit else "canal-bank" if water else "map-edge"
                return
            resolved = pose
        if distance > .002:
            self.contact = None
        if jump:
            was_airborne = jump.airborne
            jump.after_move(self,old,old_z,DT)
            if was_airborne and not jump.airborne:
                self.physics.reset()

    def step(self):
        if not self.running or self.paused or self.outcome:
            return
        self.tick += 1
        self.sim_time += DT
        self.elapsed += DT
        car = self.car
        old = car.x,car.y,car.yaw,car.distance_m
        self.bodies = self.objects()
        self.physics_tick(old)
        dyaw=wrap(car.yaw-old[2])
        if self.drill:
            origin = self.checkpoint[2]
            dx,dy = car.x-old[0],car.y-old[1]
            self.odo_x += math.cos(origin)*dx+math.sin(origin)*dy
            self.odo_y += -math.sin(origin)*dx+math.cos(origin)*dy
        else:
            heading=self.odo_yaw+dyaw/2
            travel=math.copysign(math.hypot(car.x-old[0],car.y-old[1]),car.speed_mps) if car.speed_mps else 0.
            self.odo_x+=math.cos(heading)*travel
            self.odo_y+=math.sin(heading)*travel
        self.odo_yaw=wrap(self.odo_yaw+dyaw)
        if self.radar.enabled and self.tick % 5 == 0:
            vx,vy = car.speed_mps*math.cos(car.yaw),car.speed_mps*math.sin(car.yaw)
            candidates = self.nearby(car.x,car.y,MAX_RANGE+.5)
            self.radar.step(self.tick,self.sim_time,car,(vx,vy),
                            [(body.box,body.vx,body.vy,body.reflect) for body in candidates])
        if self.job is not None:
            self.evaluate()
        if self.mode == "free":
            self.evaluate_layout()
        if self.drill_run and not self.outcome:
            if self.collisions:
                self.finish("failed", "发生碰撞，调整控制程序后重试。")
            elif not within(car.outline(), DRILLS[self.drill]["limits"]):
                self.finish("failed", "车身越出练习区。请先降低速度、调整转向。")
            elif self.elapsed > 30.:
                self.finish("failed", "练习超时。检查程序是否完成了全部步骤。")
            else:
                self.drill_run.evaluate(self,DT)

    def finish(self, outcome, message):
        self.outcome,self.message = outcome,message
        self.stop()

    def pass_job(self):
        if self.job == 2 and self.variant == 0:
            self.works_variant = 1
            self.finish("again","第一套布置通过。准备进入第二套布置。")
        else:
            self.progress = max(self.progress,self.job+1)
            self.checkpoint = self.car.x,self.car.y,self.car.yaw
            self.bodies = self.objects()
            self.finish("passed","委托完成。")

    def route_progress(self, route, width):
        self.error, station, heading = route.project(self.car.x,self.car.y)
        clearance = math.hypot(FRONT_X,HALF_WIDTH)
        if self.error > width or (self.error+clearance>width and
                                  any(route.project(x,y)[0]>width for x,y in self.car.outline())):
            self.finish("failed","车身离开任务道路。")
            return
        if (abs(wrap(self.car.yaw-heading)) < math.pi/2 and self.car.speed_mps > .025
                and self.station-.1 <= station <= self.station+.35):
            self.station = max(self.station,station)

    def evaluate(self):
        car = self.car
        if self.job == 0:
            driving = self.capture_keys and bool(self.keys) and self.sim_time-self.last_drive < .5
            in_pad = -35.8 <= car.x <= -31. and -22.25 <= car.y <= -19.92
            if self.stage == 0 and driving and car.x >= -36. and car.speed_mps > .07:
                self.stage = 1
            elif self.stage == 1 and driving and car.x <= -37.2 and car.speed_mps < -.07:
                self.stage = 2
            elif self.stage == 2 and driving and in_pad and abs(car.yaw) > .23:
                self.stage = 3
            elif self.stage == 3:
                self.hold = self.hold+DT if in_pad and not self.keys and abs(car.speed_mps)<.025 else 0.
                if self.hold >= .5:
                    self.pass_job()
            return
        if self.collisions:
            self.finish("failed","发生碰撞，可重新调整代码和路线。")
            return
        if self.elapsed > 145.:
            self.finish("failed","委托超时。")
            return
        camera_live = self.devices["front"] and self.sim_time-self.camera_at["front"]<1.
        radar_live = self.radar.enabled and bool(self.radar.latest and self.radar.latest["detections"])
        if self.job in (1,2):
            route = LANE if self.job == 1 else WORK
            self.route_progress(route,PATROL_WIDTH/2+.018 if self.job==1 else WORKS_WIDTH/2-.087)
            if self.outcome:
                return
            if self.job == 1 and self.station > route.length-1 and camera_live:
                self.pass_job()
            if self.job == 2 and self.station > route.length-1 and self.error < .33 and (camera_live or any(self.ultrasonic.values())):
                self.pass_job()
        elif self.job == 3:
            x0,x1,y0,y1 = parking_bay(self.empty_index)
            contained = all(x0+.014<=x<=x1-.014 and y0+.014<=y<=y1-.014 for x,y in car.outline())
            good = contained and abs(wrap(car.yaw+math.pi/2))<math.radians(11) and abs(car.speed_mps)<.025
            self.hold = self.hold+DT if good and (camera_live or any(self.ultrasonic.values()) or self.devices["rear"]) else 0.
            if self.hold >= 2.:
                self.pass_job()
        elif self.job == 4:
            self.route_progress(RING,FOLLOW_WIDTH/2-.095)
            if self.outcome:
                return
            lead = self.bodies[0]
            self.gap = max(0.,math.hypot(car.x-lead.x,car.y-lead.y)-FRONT_X-lead.sx/2)
            if self.station > 1.:
                self.follow_time += DT
                if radar_live and .52 <= self.gap <= 2.6:
                    self.follow_good += DT
            if self.station >= 27.:
                if self.follow_good / max(.02,self.follow_time) >= .78 and self.gap <= 2.6:
                    self.pass_job()
                else:
                    self.finish("failed","请提高稳定跟车的时间比例。")
        else:
            self.route_progress(BRAKE,BRAKE_WIDTH/2-.095)
            if self.outcome:
                return
            lead = self.bodies[0]
            self.gap = lead.x-lead.sx/2-car.x-FRONT_X
            self.aeb_approach |= radar_live and self.elapsed<4.8 and car.speed_mps>.57
            self.braking_observed |= (self.aeb_approach and radar_live and self.elapsed>=4.
                                      and self.command[0]<=.04 and self.sim_time-self.last_drive<.5
                                      and car.speed_mps>.15 and self.gap<3.1)
            good = self.braking_observed and .16 <= self.gap <= 1.6 and abs(car.speed_mps)<.025 and self.elapsed>=4.45
            self.hold = self.hold+DT if good else 0.
            if self.hold >= .65:
                self.pass_job()

    def evaluate_layout(self):
        marks = [i for kind in ("start","gate","finish") for i in self.layout if i["kind"]==kind]
        if (not marks or marks[0]["kind"]!="start" or marks[-1]["kind"]!="finish"
                or self.challenge_complete is not None or self.gate_cursor >= len(marks)):
            return
        mark = marks[self.gate_cursor]
        if math.hypot(self.car.x-mark["x"],self.car.y-mark["y"])>.40:
            return
        if self.gate_cursor == 0:
            self.challenge_time = self.sim_time
        self.gate_cursor += 1
        if self.gate_cursor == len(marks):
            self.challenge_complete = round(self.sim_time-self.challenge_time,2)

    def snapshot(self):
        return {"time":round(self.sim_time,4),"elapsed":round(self.elapsed,2),"running":self.running,"paused":self.paused,
                "car":self.car_deck(),"command":self.command,"source":self.command_source,"keys":sorted(self.keys),
                "job":self.job,"mode":self.mode,"progress":self.progress,"stage":self.stage,"outcome":self.outcome,
                "message":self.message,"variant":self.variant,"contact":self.contact,"collisions":self.collisions,
                "station":round(self.station,2),"error":round(self.error,3),"gap":self.gap,"hold":self.hold,
                "devices":self.devices,"ranges":self.ranges(),"radar":self.radar.state(),"objects":[b.deck() for b in self.bodies],
                "unlocked":self.unlocked_cars,"vehicle":self.selected_car,"available":[self.can_start(i) for i in range(len(JOBS))],
                "gate":self.gate_cursor,"challengeTime":self.challenge_complete,
                "drill":self.drill,"drillResult":self.drill_run.result() if self.drill_run else None}

    def car_deck(self):
        payload = self.car.deck()
        if self.jump:
            payload["z"] = self.jump.altitude(self.car)
            payload["pitch"] = self.jump.posture(self.car,payload["pitch"])
        return payload

    def dynamics(self, pitch=None):
        data = self.physics.telemetry()
        jump = self.jump
        grounded = not (jump and jump.airborne)
        height = max(0.,jump.altitude(self.car)-ground(self.car.x,self.car.y)) if jump else 0.
        if not grounded:
            lateral = -jump.vx*math.sin(self.car.yaw)+jump.vy*math.cos(self.car.yaw)
            data.update(yaw_rate_rps=jump.yaw_rate,lateral_speed_mps=lateral,cg_lateral_speed_mps=lateral,
                        lateral_accel_mps2=0.,slipping=False,front_slip_rad=0.,rear_slip_rad=0.,
                        grip_utilization=0.,grip_demand=0.,dynamic_weight=0.)
        return {**data,"grounded":grounded,"height_above_ground_m":height,
                "vertical_speed_mps":0. if grounded else jump.vz,
                "pitch_rad":self.car_deck()["pitch"] if pitch is None else pitch,
                "speed_mps":self.car.speed_mps,"time":self.sim_time}

    def odometry(self):
        return {"forward_m":self.odo_x,"left_m":self.odo_y,"heading_rad":self.odo_yaw,
                "speed_mps":self.car.speed_mps,"steering_rad":self.car.steering_rad,"time":self.sim_time}
