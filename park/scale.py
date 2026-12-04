"""Metre-scale teaching chassis. Rear axle origin, +X forward, +Y left."""
from dataclasses import asdict, dataclass
import math


REAR_X = -.078
FRONT_X = .328
HALF_WIDTH = .115
LENGTH = FRONT_X - REAR_X
WIDTH = HALF_WIDTH * 2
BODY_CENTER = (FRONT_X + REAR_X) / 2
WHEELBASE = .26
WHEEL_RADIUS = .045
WHEEL_HALF_TRACK = .092
WHEEL_WIDTH = .038

PATROL_WIDTH = .96
WORKS_WIDTH = 1.82
FOLLOW_WIDTH = 1.92
BRAKE_WIDTH = 1.68
PARK_BAY_WIDTH = .54
PARK_BAY_LENGTH = .78
PARK_BAY_PITCH = .85


@dataclass(frozen=True)
class Mount:
    x: float
    y: float
    z: float
    yaw: float


CAMERA_MOUNTS = {"front":Mount(.333,0,.106,0),"rear":Mount(-.092,0,.116,math.pi)}
ULTRASONIC_MOUNTS = {
    "front":Mount(.333,0,.096,0),"rear":Mount(-.083,0,.096,math.pi),
    "left":Mount(.13,.118,.096,math.pi/2),"right":Mount(.13,-.118,.096,-math.pi/2),
}
RADAR_MOUNT = Mount(.333,0,.07,0)


def vehicle_contract():
    return {
        "length_m":LENGTH,"width_m":WIDTH,"wheelbase_m":WHEELBASE,
        "wheel_radius_m":WHEEL_RADIUS,"body_center_m":BODY_CENTER,
        "wheel_half_track_m":WHEEL_HALF_TRACK,"wheel_width_m":WHEEL_WIDTH,
        "camera":{name:asdict(mount) for name,mount in CAMERA_MOUNTS.items()},
        "ultrasonic":{name:asdict(mount) for name,mount in ULTRASONIC_MOUNTS.items()},
        "radar":asdict(RADAR_MOUNT),
    }


def driving_scale():
    return {
        "patrol_width_m":PATROL_WIDTH,"works_width_m":WORKS_WIDTH,
        "ring_width_m":FOLLOW_WIDTH,"brake_width_m":BRAKE_WIDTH,
        "parking_width_m":PARK_BAY_WIDTH,"parking_length_m":PARK_BAY_LENGTH,
        "parking_pitch_m":PARK_BAY_PITCH,
    }
