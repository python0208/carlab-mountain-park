"""Verify exported Blender nodes and exercise geometry stay on the same scale."""
import json
from pathlib import Path
import struct
import unittest

from park.game import Car, Game
from park.scale import (CAMERA_MOUNTS, FRONT_X, LENGTH, PARK_BAY_LENGTH, PARK_BAY_WIDTH,
                        RADAR_MOUNT, REAR_X, ULTRASONIC_MOUNTS, WHEELBASE, WHEEL_HALF_TRACK, WHEEL_RADIUS, WIDTH)
from park.world import parking_bay


ASSETS = Path(__file__).resolve().parents[1]/"frontend/public/assets"


def read_glb(path):
    with path.open("rb") as file:
        magic,version,_ = struct.unpack("<4sII",file.read(12))
        assert magic==b"glTF" and version==2
        size,format_ = struct.unpack("<II",file.read(8))
        assert format_==0x4E4F534A
        return json.loads(file.read(size))


class ScaleTests(unittest.TestCase):
    def test_body_contract_and_parking_clearance(self):
        platform = Car(0.,0.,0.)
        outline = platform.outline()
        self.assertAlmostEqual(max(x for x,y in outline),FRONT_X)
        self.assertAlmostEqual(min(x for x,y in outline),REAR_X)
        self.assertAlmostEqual(max(y for x,y in outline)-min(y for x,y in outline),WIDTH)
        x0,x1,y0,y1=parking_bay(0)
        self.assertAlmostEqual(x1-x0,PARK_BAY_WIDTH)
        self.assertAlmostEqual(y1-y0,PARK_BAY_LENGTH)
        self.assertGreater(PARK_BAY_WIDTH,2*WIDTH)
        self.assertGreater(PARK_BAY_LENGTH,1.8*LENGTH)

    def test_visible_wheels_and_sensor_origins(self):
        for index in (1,2,3):
            with self.subTest(car=index):
                path=ASSETS/f"car-{index}.glb"
                visual=read_glb(path)
                nodes={node["name"]:node for node in visual["nodes"] if "name" in node}
                for side,sign in (("l",1.),("r",-1.)):
                    for axle,x in (("f",WHEELBASE),("r",0.)):
                        suffix=axle+side
                        self.assertIn("wheel_"+suffix,nodes)
                        self.assert_origin(nodes,"steer_"+suffix,(x,WHEEL_RADIUS,-sign*WHEEL_HALF_TRACK))
                mounts={**{"camera_"+n:v for n,v in CAMERA_MOUNTS.items()},
                        **{"ultrasonic_"+n:v for n,v in ULTRASONIC_MOUNTS.items()},
                        "radar_front":RADAR_MOUNT}
                for name,pose in mounts.items():
                    self.assert_origin(nodes,name,(pose.x,pose.z,-pose.y))
                triangles=sum(visual["accessors"][primitive["indices"]]["count"]//3
                              for mesh in visual["meshes"] for primitive in mesh["primitives"])
                self.assertLess(triangles,65_000)
                self.assertLess(path.stat().st_size,2_100_000)

    def assert_origin(self,nodes,name,expected):
        measured=nodes[name]["translation"]
        for source,target in zip(measured,expected):
            self.assertAlmostEqual(source,target,places=5)


if __name__=="__main__":
    unittest.main()
