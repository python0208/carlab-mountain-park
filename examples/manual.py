"""W/S 前进与倒车，A/D 转向，松键停车。也支持方向键。"""
from carlab_park import Node


car = Node("键盘试车")

while car.step(.05):
    forward = car.key_pressed("KeyW") or car.key_pressed("ArrowUp")
    reverse = car.key_pressed("KeyS") or car.key_pressed("ArrowDown")
    left = car.key_pressed("KeyA") or car.key_pressed("ArrowLeft")
    right = car.key_pressed("KeyD") or car.key_pressed("ArrowRight")
    speed = .86 * forward - .55 * reverse if forward != reverse else 0.
    steering = .27 * (left - right)
    car.drive(speed, steering)
