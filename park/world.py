"""Shared map authoring data (Blender X/Y on ground, metres, Z up)."""
from dataclasses import asdict, dataclass
import hashlib
import json
import math

from .scale import BODY_CENTER, BRAKE_WIDTH, FOLLOW_WIDTH, PARK_BAY_LENGTH, PARK_BAY_PITCH, PARK_BAY_WIDTH, WORKS_WIDTH, driving_scale, vehicle_contract
from .terrain import CROSSINGS, DEPTH, WIDTH, bank_center, ground, height_data

SPAWN = (-39., -23., 0.)


def smooth(points):
    points = [points[0], *points, points[-1]]
    result = []
    for a, b, c, d in zip(points, points[1:], points[2:], points[3:]):
        count = max(2, math.ceil(math.dist(b, c) * 4))
        for i in range(count):
            t = i / count
            result.append(tuple(
                .5 * (2 * v + (-u + w) * t + (2*u - 5*v + 4*w - q) * t*t
                      + (-u + 3*v - 3*w + q) * t*t*t)
                for u, v, w, q in zip(a, b, c, d)
            ))
    return [*result, points[-1]]


class Route:
    def __init__(self, points, curved=True):
        self.points = smooth(points) if curved else list(points)
        self.stations = [0.]
        for a, b in zip(self.points, self.points[1:]):
            self.stations.append(self.stations[-1] + math.dist(a, b))
        self.length = self.stations[-1]

    def sample(self, station):
        station = max(0., min(station, self.length))
        for i, (a, b) in enumerate(zip(self.points, self.points[1:])):
            end = self.stations[i + 1]
            if station <= end:
                f = (station - self.stations[i]) / (end - self.stations[i])
                return a[0] + f*(b[0]-a[0]), a[1] + f*(b[1]-a[1]), math.atan2(b[1]-a[1], b[0]-a[0])
        raise AssertionError("route has no segments")

    def project(self, x, y):
        best = (math.inf, 0., 0.)
        for i, (a, b) in enumerate(zip(self.points, self.points[1:])):
            dx, dy = b[0]-a[0], b[1]-a[1]
            length = self.stations[i+1] - self.stations[i]
            along = ((x-a[0])*dx + (y-a[1])*dy) / length
            f = max(0., min(1., along / length))
            distance = math.hypot(x-a[0]-f*dx, y-a[1]-f*dy)
            if distance < best[0]:
                best = (distance, self.stations[i] + f*length, math.atan2(dy, dx))
        return best


LANE = Route([(-28,-14),(-24,-14),(-20,-13.8),(-16,-12.4),(-12,-9.8),(-8,-8.15),(-4,-8),(2,-8)])
WORK = Route([(1,-8),(31,-8)], curved=False)
RING = Route([(26,15),(32,15),(38,17),(42,22),(41,27),(36,30),(28,30),(21,28),
              (17,24),(17,20),(21,16),(26,15)])
BRAKE = Route([(-23,24),(-1,24)], curved=False)

ROADS = [
    ("campus", LANE, 1.82, "lane"), ("works", WORK, WORKS_WIDTH, "lane"),
    ("ring", RING, FOLLOW_WIDTH, "track"), ("runway", BRAKE, BRAKE_WIDTH, "runway"),
    ("garage", Route([(-42,-23),(-34,-23),(-29,-23),(-27,-22),(-27,-18),(-28,-14)]), 1.98, ""),
    ("south", Route([(-39,-24),(-34,-24.7),(-32,-28),(-26,-30),(-8,-30),(12,-28),(26,-25),(34,-20),(33,-14),(31,-8)]), 2.17, "dash"),
    ("ridge", Route([(-28,-14),(-30,-6),(-33,1),(-33,9),(-30,19),(-26,23),(-23,24)]), 1.86, "dash"),
    ("cross", Route([(-33,3),(-25,4),(-17,5),(-11,7),(-4,7.8),(4.8,7.8),(15,7.8),(20,9),(24,13),(26,15)]), 1.88, "dash"),
    ("east", Route([(31,-8),(33,-3),(33,3),(32,8),(30,12),(26,15)]), 1.94, "dash"),
    ("north", Route([(-1,24),(3,26),(7,30),(14,31),(21,28)]), 1.81, "dash"),
    ("spur", Route([(2,-8),(4,-5),(4.8,1),(4.8,7.8)]), 1.73, ""),
    ("view", Route([(-15,5.8),(-14,10),(-13,15),(-11,18),(-9,18)]), 1.54, ""),
    ("trail", Route([(-42,-23),(-44,-12),(-43,0),(-39,8),(-33,9)]), 1.36, ""),
    ("quarry", Route([(-13,15),(-15,17),(-18,20),(-22,20),(-25,17),(-28,15),(-31,14),(-32,13)]), 1.38, "ridge"),
    ("service", Route([(-8,-8.15),(-6,-11),(-3,-14),(4,-15.2),(11,-16),(15,-18),(21,-19),(25,-20),(29,-23)]), 1.54, "service"),
    ("canal", Route([(18,-8),(18,-4),(18,-1),(18,2),(18.8,5),(20,9)]), 1.72, "waterfront"),
    ("west-bend", Route([(-44,-12),(-46,-8),(-46,-3),(-45,3),(-42,5),(-39,8)]), 1.36, "ridge"),
]

PADS = [
    (-37,-23,12,8,"garage"), (9.4,9.17,10.4,4.4,"parking"),
    (-10,17.9,6,4,"lookout"), (26,14,6,3.8,"paddock"), (12,-23,10,5.6,"depot"),
    (-22,15.6,4.2,3.7,"quarry"), (36,6.2,4.7,3.6,"waterfront"), (7,-17.4,5.8,3.1,"service"),
]
PARK_X = tuple(round(7.8+i*PARK_BAY_PITCH,2) for i in range(5))
PARK_Y = 9.17
PARK_CENTER_Y = PARK_Y - BODY_CENTER
WORK_OBSTACLES = ((10.6, .09, .28, .48), (19.1, -.09, .30, .48))


def parking_bay(index):
    x = PARK_X[index]
    return (x-PARK_BAY_WIDTH/2,x+PARK_BAY_WIDTH/2,
            PARK_CENTER_Y-PARK_BAY_LENGTH/2,PARK_CENTER_Y+PARK_BAY_LENGTH/2)


@dataclass(frozen=True)
class Solid:
    id: str
    x: float
    y: float
    sx: float
    sy: float
    height: float
    style: str
    reflect: bool = True

    @property
    def z(self):
        return ground(self.x, self.y)

    @property
    def radar_box(self):
        return self.x, self.y, 0., -self.sx/2, self.sx/2, self.sy/2

    def deck(self):
        return {**asdict(self), "z": self.z}


# These volumes are the source of truth for both Blender meshes and physical contact.
SOLIDS = [
    Solid("garage", -39.5,-28, 9,1.7,2.1,"garage"),
    Solid("garage-west", -43.4,-23.8, .3,3.9,.46,"wall"),
    Solid("garage-gate-a", -28.5,-23.72,.35,.33,1.36,"post"),
    Solid("garage-gate-b", -28.5,-21.40,.35,.33,1.36,"post"),
    Solid("first-step", -36,-19.5, 2.6,.55,.19,"step"),
    Solid("lookout-stairs-1", -10,20.3, 4.6,.44,.18,"step"),
    Solid("lookout-stairs-2", -10,20.8, 4.6,.55,.36,"step"),
    Solid("lookout-stairs-3", -10,21.4, 4.6,.64,.52,"step"),
    Solid("lookout-building", -10,22.3, 5.4,1.2,1.1,"pavilion"),
    Solid("lookout-relay", -5.7,19.2, 1.25,1.24,2.95,"tower"),
    Solid("studio", -19,-6, 7.5,2.5,2.6,"campus"),
    Solid("library", -27,-1, 6.5,3.2,3.2,"campus"),
    Solid("library-annex", -23.6,1.2, 4.1,1.5,1.9,"pavilion"),
    Solid("lab", -3,-2.7, 5.6,2.7,2.1,"campus"),
    Solid("work-office", 21,-12, 7,2.6,2.05,"works"),
    Solid("depot", 14,-24.3, 12,4.1,2.9,"works"),
    Solid("containers", 1,-24, 7.2,2.0,1.55,"cargo"),
    Solid("cargo-east", 21,-23, 6.1,1.8,1.45,"cargo"),
    Solid("parking-wall", 10.6,12.4, 9.0,.3,.57,"wall"),
    Solid("parking-office", 12.5,14, 4.1,2.0,1.9,"pavilion"),
    Solid("timing", 33.1,11.7, 2.9,1.25,2.2,"pit"),
    Solid("inner-stands", 28,22.3, 11.4,2.3,1.8,"pit"),
    Solid("timing-tower", 37.8,23.7, 2.8,2.55,3.3,"tower"),
    Solid("braking", -24.5,27, 6.8,2.2,2.05,"pit"),
    Solid("west-wall-lower", -40,-9.5, .26,15,.58,"wall"),
    Solid("ridge-wall", -19,10.5, 6.2,.32,.63,"wall"),
    Solid("works-wall-west", 14.38,-5.7, 4.76,.26,.58,"guard"),
    Solid("works-wall-east", 21.62,-5.7, 4.76,.26,.58,"guard"),
    Solid("works-wall-south", 18,-10.2, 10,.26,.47,"guard"),
    Solid("runway-guard", -15,21.9, 11,.22,.54,"guard"),
]
SOLIDS.extend(Solid(f"river-{i}", x,33,5.85,.18,.51,"guard") for i,x in enumerate(range(12,43,6)))
SOLIDS.extend(Solid(f"inner-fence-{i}", x,26.6,4.7,.15,.39,"guard") for i,x in enumerate(range(24,37,5)))
BRIDGES = tuple((x,bank_center(x),label) for x,label in zip(CROSSINGS,("检修桥","赤梁桥")))
for x,y,label in BRIDGES:
    for side in (-1,1):
        SOLIDS.append(Solid(f"{label}-guard-{side}",x+side*1.13,y,.19,6.4,.66,"bridge"))

SOLIDS.extend([
    Solid("quarry-face-west",-23.2,14.75,.48,4.7,1.75,"strata"),
    Solid("quarry-face-south",-20.75,13.15,4.72,.48,1.27,"strata"),
    Solid("quarry-store",-24,11.8,4.1,2.15,1.85,"works"),
    Solid("quarry-benches",-18.1,15.1,.61,3.25,1.04,"strata"),
    Solid("pump-house",37.1,6.4,4.55,2.6,2.15,"pump"),
    Solid("switchgear",39.8,4.2,2.0,1.28,1.82,"pump"),
    Solid("depot-workshop",8.6,-20,4.0,1.26,1.54,"works"),
    Solid("depot-bulk-tanks",3.8,-20.4,2.75,1.35,1.87,"tank"),
    Solid("north-paddock",33.5,21.0,5.1,2.7,1.27,"grandstand"),
    Solid("grandstand-west",22.9,24.08,4.5,2.1,1.51,"grandstand"),
    Solid("library-wing",-24.1,-3.6,3.7,1.65,1.5,"campus"),
    Solid("workshop-apron", -40.3,-27.06,6.0,.18,.38,"strata"),
])
SOLIDS.extend([
    Solid("north-edge",0,35.7,95.4,.28,.55,"guard"), Solid("south-edge",0,-35.7,95.4,.28,.55,"guard"),
    Solid("west-edge",-47.7,0,.28,71.4,.55,"guard"), Solid("east-edge",47.7,0,.28,71.4,.55,"guard"),
])
TREES = [(-41,-17),(-39,-16),(-38,-12),(-41,-5),(-36,1),(-40,4),(-42,10),(-35,15),
         (-26,14),(-25,16),(-21,14),(-18,16),(-16,17),(-8,19),(-5,17),(-4,12),
         (0,11),(1,13),(16,11),(14,17),(14,20),(9,22),(7,24),(3,20),(36,11),
         (42,13),(44,14),(44,28),(41,32),(36,33),(26,33),(-25,-8),(-23,-9),(-20,-2),
         (-13,-2),(-10,-3),(-7,-16),(-9,-20),(-6,-23),(5,-16),(8,-16),(13,-14.85),
         (23,-17),(28,-21),(31,-23),(35,-23),(-21,-26),(-24,-25),(-32,-26),(-42,-29)]
SOLIDS.extend(Solid(f"tree-{i}",x,y,.20,.20,2.8,"tree",False) for i,(x,y) in enumerate(TREES))
GROVES = [
    (-39.8,-17.3),(-37.4,-16.9),(-35.1,-16.5),(-33.2,-15.1),(-31.7,-13.2),
    (-30.1,-12.5),(-31.8,-1.3),(-27.5,-5.4),(-24.5,-8.6),(-20.5,-9.0),(-16.2,-6.8),
    (-20.2,9.4),(-18.4,9.2),(-16.8,9.7),(-13.7,11.1),(-17.6,14.2),(-24.5,18.7),(-26.0,20.3),
    (-41.2,14.6),(-38.1,16.3),(-39.3,19.1),(-36.7,22.2),(-32.8,27.6),
    (-12,-20.2),(-16.5,-24.5),(-18.8,-25.1),(-22.3,-23.1),(11.4,-14.6),(8.2,-13.5),
    (21.2,4.8),(23.4,3.7),(25.8,5.0),(27.0,5.2),(40.4,8.6),(41.7,9.3),
    (10.3,32.5),(15.4,32.2),(27.3,32.8),(30.7,32.8),(38.3,33.8),(43.5,31.5),
]
for i,(x,y) in enumerate(GROVES):
    if any(route.project(x,y)[0]<width/2+.41 for _,route,width,_ in ROADS):
        continue
    if any(abs(x-item.x)<item.sx/2+.25 and abs(y-item.y)<item.sy/2+.25 for item in SOLIDS):
        continue
    SOLIDS.append(Solid(f"grove-{i}",x,y,.17,.17,1.66+(i%4)*.30,"grove",False))

JOBS = [
    {"id":"garage","title":"车库试车","site":"西区 · 试验车库","pose":SPAWN,
     "goal":"写程序读取按键，依次完成前进、倒车和转弯，再在交接区松键停稳。","device":"键盘"},
    {"id":"patrol","title":"沿线巡检","site":"中坡 · 校园路","pose":LANE.sample(.65),
     "goal":"开启前视相机，让小车自主沿白线内侧越过校园弯道并完成巡检。","device":"前视相机"},
    {"id":"works","title":"施工绕行","site":"东区 · 施工路口","pose":WORK.sample(.8),
     "goal":"发现临时围挡，绕行后回到道路中心。左右两套布置都需要通过。","device":"相机 / 超声波"},
    {"id":"parking","title":"搜位入库","site":"上坡 · 停车场","pose":(4.8,7.8,0.),
     "goal":"从现场感知空车位，倒车停入后保持静止两秒。","device":"相机 / 超声波"},
    {"id":"follow","title":"弯道跟车","site":"东北 · 滨江环线","pose":RING.sample(.65),
     "goal":"开启毫米波雷达，在连续弯道跟随前车并维持合理间距。","device":"毫米波雷达 / 相机"},
    {"id":"brake","title":"紧急制动","site":"北区 · 制动试验道","pose":BRAKE.sample(.65),
     "goal":"沿试验道驶近目标车辆，检测到前车急停后及时制动。","device":"毫米波雷达"},
]
SITES = [(-37,-20,"试验车库"),(-21,-10,"校园巡检区"),(22,-5,"施工路段"),(11,12,"高地停车场"),
         (-10,18,"坡谷观景台"),(29,25,"滨江试车环线"),(-17,26,"紧急制动道"),(14,-26,"运输仓库"),
         (-21.5,18.1,"采石场回环"),(31.45,1.1,"赤梁桥"),(38.2,8.1,"河岸泵站"),(8.1,-17.2,"仓区联络路")]
CHUNKS = [{"id":f"sector-{i}-{j}","bounds":(-48+i*32,-36+j*36,-16+i*32,j*36)}
          for j in range(2) for i in range(3)]
EDIT_AREAS = [(-42,-19,-30,-26), (4,-6.55,28,-9.45), (5,12,14,7.2),
              (-22,25.25,-1,22.75), (22,15.8,30,13)]


def browser_map():
    return {"size":[WIDTH,DEPTH], "roads":[[label,path.points,width] for label,path,width,_ in ROADS],
            "solids":[s.deck() for s in SOLIDS], "pads":PADS, "sites":SITES,
            "jobs":JOBS, "chunks":CHUNKS, "editAreas":EDIT_AREAS,
            "vehicleSpec":vehicle_contract(),"drivingScale":driving_scale(),
            "parkingBays":[parking_bay(i) for i in range(len(PARK_X))],
            "terrain":height_data(),"bridges":BRIDGES}


def art_contract_sha256():
    data=json.dumps(browser_map(),sort_keys=True,ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()
