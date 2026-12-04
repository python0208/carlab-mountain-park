"""Exercise the shipped parking and radar programs against every local placement."""
from contextlib import redirect_stdout
import io
import math
from pathlib import Path
import runpy
import sys
import types
import unittest
from unittest.mock import patch

from park.game import DT, Game
from park.world import JOBS


EXAMPLES = Path(__file__).resolve().parents[1]/"examples"


def run_example(game,name):
    class SimNode:
        def __init__(self,*_):
            self.time=game.sim_time

        def step(self,seconds):
            for _ in range(math.ceil(seconds/DT)):
                game.step()
            self.time=game.sim_time
            return not game.outcome and game.elapsed < 105.

        def read_odometry(self):
            return game.odometry()

        def read_dynamics(self):
            return game.dynamics()

        def drive(self,speed,steering):
            game.drive(speed,steering,name)

        def radar(self):
            return types.SimpleNamespace(open=lambda:game.radar.enable(True))

        def camera(self,name):
            return types.SimpleNamespace(open=lambda:game.devices.__setitem__(name,True))

        def ultrasonic(self,name):
            return types.SimpleNamespace(open=lambda:game.ultrasonic.__setitem__(name,True))

        def read_radar(self):
            return game.radar.latest

        def read_ultrasonic(self,name):
            return game.ranges().get(name)

    with patch.dict(sys.modules,{"carlab_park":types.SimpleNamespace(Node=SimNode)}), redirect_stdout(io.StringIO()):
        runpy.run_path(str(EXAMPLES/(name+".py")))


class ReferencePrograms(unittest.TestCase):
    def test_parking_searches_all_five_empty_bays(self):
        for empty in range(5):
            with self.subTest(empty=empty):
                game=Game(3,checkpoint=JOBS[3]["pose"])
                game.begin(3)
                game.empty_index=empty
                game.bodies=game.objects()
                game.running=True
                run_example(game,"parking")
                self.assertEqual(game.outcome,"passed",game.snapshot())

    def test_radar_follow_and_brake_clears(self):
        for index,name in ((4,"follow"),(5,"brake")):
            with self.subTest(name=name):
                game=Game(index,checkpoint=JOBS[index]["pose"])
                game.begin(index)
                game.running=True
                run_example(game,name)
                self.assertEqual(game.outcome,"passed",game.snapshot())

    def test_training_examples_pass_and_reset(self):
        for name in ("drift","jump"):
            with self.subTest(name=name):
                game=Game(2,drill=name)
                game.running=True
                run_example(game,name)
                self.assertEqual(game.outcome,"passed",game.snapshot())
                self.assertEqual(game.progress,2)
                result=game.drill_run.result()
                if name=="drift":
                    self.assertGreaterEqual(result["slip_s"],.28)
                    self.assertGreaterEqual(result["recovery_s"],.36)
                else:
                    self.assertGreater(result["air_time_s"],.24)
                    self.assertGreater(result["jump_distance_m"],.60)
                    self.assertAlmostEqual(result["landing_pitch_rad"],math.atan(.28/1.2))
                game.retry()
                self.assertFalse(game.outcome)
                self.assertEqual(game.stage,0)
                self.assertTrue(game.dynamics()["grounded"])

    def test_slow_jump_lands_short(self):
        game=Game(drill="jump")
        game.running=True
        airborne=[]
        for _ in range(950):
            game.drive(.9,0.,"slow")
            game.step()
            if not game.dynamics()["grounded"]:
                airborne.append(game.dynamics()["vertical_speed_mps"])
            if game.outcome:
                break
        self.assertEqual(game.outcome,"failed")
        self.assertTrue(airborne)
        self.assertLess(airborne[-1],airborne[0])
        self.assertLess(game.drill_run.result()["jump_distance_m"],.60)
