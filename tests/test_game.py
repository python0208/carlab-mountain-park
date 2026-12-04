"""Objective, world and save-data regression tests. Controllers are for tests only."""
import math
import tempfile
import unittest
from pathlib import Path

from park.game import Body, Car, Game, wrap
from park.server import Runtime, valid_layout
from park.terrain import wet
from park.world import BRIDGES, JOBS, LANE, PARK_X, PARK_Y, RING, ROADS, WORK, ground


def drive(game, speed, angle=0.):
    game.drive(speed,angle,"test-driver")
    game.step()


def run(game, condition, speed, angle=0., ticks=1600):
    for _ in range(ticks):
        if condition() or game.outcome:
            return
        drive(game,speed,angle)
    raise AssertionError(f"Timed out at {game.car}")


def stage(index, variant=0):
    game = Game(index,variant)
    game.job,game.mode = index,"job"
    game.reset_pose(JOBS[index]["pose"])
    game.running = True
    return game


def towards(car, x, y):
    dx,dy = x-car.x,y-car.y
    lateral = math.cos(car.yaw)*dy-math.sin(car.yaw)*dx
    return math.atan2(.52*lateral,max(.065,dx*dx+dy*dy))


def coast(game):
    run(game,lambda:abs(game.car.speed_mps)<.007,0.,ticks=375)


class GameTests(unittest.TestCase):
    def test_collision_stops_high_speed_and_reverse_recovers(self):
        game=Game(1)
        game.mode="free"
        game.reset_pose((-39,-19.5,0.))
        game.running=True
        game.ultrasonic["front"]=True
        run(game,lambda: game.ranges()["front"]["valid"],3.)
        reading=game.ranges()["front"]
        self.assertTrue(reading["valid"])
        self.assertLess(reading["distance_m"],3.)
        run(game,lambda: bool(game.contact),3.)
        self.assertEqual(game.contact,"first-step")
        self.assertLess(game.car.x+.328, -37.299)
        self.assertEqual(game.car.speed_mps,0.)
        x=game.car.x
        run(game,lambda:game.car.x<x-.28,-.8)
        self.assertFalse(game.contact)
        self.assertEqual(game.collisions,1)

    def test_pitch_changes_on_grade(self):
        game=Game(1)
        game.mode="free"
        game.reset_pose((-1,-18,math.pi/2))
        game.running=True
        run(game,lambda:game.car.y>-12,1.)
        s=game.car.deck()
        self.assertAlmostEqual(s["z"],ground(-1,-12),delta=.01)
        self.assertGreater(s["pitch"],.06)
        self.assertLess(abs(s["roll"]),.003)
        self.assertIsNone(game.contact)

    def test_road_connectors_are_open_for_exploration(self):
        game=Game(6)
        for name,route,_,_ in ROADS:
            with self.subTest(road=name):
                last=None
                for station in range(math.ceil(route.length*5)):
                    car=Car(*route.sample(station/5))
                    self.assertFalse([body.id for body in game.nearby(car.x,car.y,.53)
                                      if body.overlaps(car.outline(),car.yaw)])
                    self.assertFalse(any(wet(x,y) for x,y in car.outline()))
                    elevation=ground(car.x,car.y)
                    if last is not None:
                        self.assertLess(abs(elevation-last)/.2,.34)
                    last=elevation

    def test_bridges_drive_through_and_canal_bank_stops_car(self):
        for x,y,_ in BRIDGES:
            game=Game(6)
            game.mode="free"
            game.reset_pose((x,y-3.6,math.pi/2))
            game.running=True
            run(game,lambda:game.car.y>y+3.6,1.25)
            self.assertIsNone(game.contact)
            self.assertEqual(game.collisions,0)
        game=Game(6)
        game.mode="free"
        game.reset_pose((26.,-3.5,math.pi/2))
        game.running=True
        run(game,lambda:bool(game.contact),.85)
        self.assertEqual(game.contact,"canal-bank")
        self.assertFalse(any(wet(x,y) for x,y in game.car.outline()))
        last=game.car.y
        run(game,lambda:game.car.y<last-.28,-.7)
        self.assertIsNone(game.contact)

    def test_missions_and_two_roadwork_layouts(self):
        patrol=stage(1)
        patrol.devices["front"]=True
        for _ in range(2600):
            if patrol.outcome:
                break
            patrol.camera_at["front"]=patrol.sim_time
            s=LANE.project(patrol.car.x,patrol.car.y)[1]
            x,y,_=LANE.sample(s+.67)
            drive(patrol,.92,towards(patrol.car,x,y))
        self.assertEqual(patrol.outcome,"passed",patrol.snapshot())
        for variant in (0,1):
            works=stage(2,variant)
            works.ultrasonic["front"]=True
            for _ in range(2800):
                if works.outcome:
                    break
                target=works.car.x+.65
                bias=0.
                for i,center in enumerate((10.6,19.1)):
                    d=min(1.,max(0.,(2.5-abs(target-center))/1.72))
                    bias+=(-1 if variant==0 else 1)*(-1 if i else 1)*d*d*(3-2*d)*.58
                drive(works,.88,towards(works.car,target,-8+bias))
            self.assertEqual(works.outcome,"passed" if variant else "again",works.snapshot())
            if not variant:
                works.retry()
                self.assertEqual(works.variant,1)

    def test_parking_scores_actual_reverse_and_stop(self):
        for index in range(len(PARK_X)):
            game=stage(3)
            game.empty_index=index
            game.ultrasonic["left"]=True
            goal=PARK_X[index]
            run(game,lambda:game.car.x>goal+.55-.13,.56)
            coast(game)
            for _ in range(35):
                drive(game,0.,.44)
            run(game,lambda:game.car.yaw < -math.pi/2+.16,-.31,.44)
            coast(game)
            self.assertLess(abs(wrap(game.car.yaw+math.pi/2)),.157,game.snapshot())
            for _ in range(300):
                if game.car.y>=PARK_Y-.13 or game.outcome:
                    break
                drive(game,-.48,min(.22,max(-.22,1.6*wrap(game.car.yaw+math.pi/2)-1.1*(game.car.x-goal))))
            for _ in range(180):
                drive(game,0.)
            self.assertEqual(game.outcome,"passed",game.snapshot())

    def test_curved_follow_uses_radar_and_brake_waits_for_stopped_car(self):
        game=stage(4)
        game.radar.enable(True)
        for _ in range(4600):
            if game.outcome:
                break
            s=RING.project(game.car.x,game.car.y)[1]
            x,y,_=RING.sample(s+.74)
            hits=(game.radar.latest or {}).get("detections",[])
            lead=next((hit for hit in hits if abs(hit["azimuth_rad"])<.44 and hit["range_m"]<4.),None)
            speed=.61 if not lead else max(.25,min(1.25,
                game.car.speed_mps+.66*lead["range_rate_mps"]+.26*(lead["range_m"]-1.3)))
            drive(game,speed,towards(game.car,x,y))
        self.assertEqual(game.outcome,"passed",game.snapshot())
        brake=stage(5)
        brake.radar.enable(True)
        emergency=False
        for _ in range(800):
            if brake.outcome:
                break
            hits=(brake.radar.latest or {}).get("detections",[])
            target=next((hit for hit in hits if abs(hit["azimuth_rad"])<.34),None)
            emergency |= bool(target and target["range_rate_mps"]<-.92 and target["range_m"]<3.)
            drive(brake,0. if emergency else 1.35)
        self.assertEqual(brake.outcome,"passed",brake.snapshot())
        self.assertEqual(brake.unlocked_cars,[1,2,3])

    def test_unlock_saved_sandbox_and_ordered_checkpoints(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime=Runtime(Path(folder),8790)
            self.assertEqual(runtime.game.unlocked_cars,[1])
            with self.assertRaises(ValueError):
                runtime.game.travel(True)
            runtime.game=Game(6)
            runtime.game.travel(True)
            runtime.game.selected_car=3
            layout=valid_layout([{"kind":"finish","x":-34,"y":-23},{"kind":"start","x":-39,"y":-23},
                                 {"kind":"gate","x":-36.5,"y":-23}])
            runtime.game.reset_pose((-39,-23,0.))
            runtime.game.checkpoint=(-39,-23,0.)
            runtime.game.layout=layout
            runtime.game.running=True
            run(runtime.game,lambda:runtime.game.challenge_complete is not None,1.)
            self.assertEqual(runtime.game.gate_cursor,3)
            runtime.save_script("free:试车","print('ready')")
            runtime.persist()
            restored=Runtime(Path(folder),8790)
            self.assertEqual(restored.game.mode,"free")
            self.assertEqual(restored.game.selected_car,3)
            self.assertEqual(restored.game.layout,layout)
            self.assertIn("free:试车",restored.codes)
            with self.assertRaises(ValueError):
                valid_layout([{"kind":"cone","x":100,"y":0.}])

    def test_strict_box_is_not_axis_aligned_vehicle(self):
        box=Body("rotated",0,0,.4,.22,.23,"vehicle",math.pi/4)
        car=Car(.25,.25,0.)
        self.assertFalse(box.overlaps(car.outline(),car.yaw))
        car.x=.10
        car.y=.12
        self.assertTrue(box.overlaps(car.outline(),car.yaw))


if __name__=="__main__":
    unittest.main()
