# CARLAB 山地试验园教学手册

面向首次使用 CARLAB 和刚开始学习 Python 的学生。完成本手册后，你可以自行编写键盘驾驶程序、读取所有可用传感器、展示图像处理结果，并把这些能力组合到六项驾驶委托中。

适用版本为 CARLAB 山地试验园 Windows 学生版，含「嘉陵折岸」地图包。以下代码在网页的 Python 工作台运行。

**学习顺序**　先验证键盘和车速，再逐个检查传感器，最后把量测结果接入控制。初学时每次只改一个条件，例如速度、阈值或停车距离。

## 01 安装和第一次运行

1. 在 Windows 10 或 11 x64 安装 Python 3.12 x64。将学生 ZIP 完整解压到可写目录，再双击 `Start-CARLAB.cmd`。首次启动会用包内依赖建立环境。
2. 启动器会打开游戏。原版默认 `http://127.0.0.1:8790/`，嘉陵折岸学生包默认 `http://127.0.0.1:8804/`。以启动窗口显示的地址为准。打开游戏右上角的 **Python 工作台**。
3. 在 **程序** 页粘贴本手册的一整段示例。点击 **运行**。手动驾驶前点一下游戏画面，把按键交给游戏。可以收起工作台观察整幅画面。
4. 用 **传感器** 看量测或处理图，用 **日志** 看 `print()` 和报错。修改代码后重新运行。正式委托的代码按任务槽位保存，存档和代码位于游戏目录下的 `.park-data`。
5. 想单独试验时，点 **可运行示例 → 选择任务 → 试跑此关**。界面会载入该关示例。可以选中并替换为自己的代码，再点 **运行**。结束后点 **退出试跑**，回到原来的正式进度。

**你在控制什么**　网页负责游戏画面、键盘事件和车载相机取景。Python 负责读取数据、做决定和发送指令。后端按 50 Hz 推进车辆运动和碰撞，网页显示的是这辆车运行的结果。

打开工作台或在编辑器里输入，会清空驾驶按键。切换浏览器标签页会暂停，返回后点击 **继续**。关闭控制页会结束当前程序。点击 **停止** 后重新运行，设备需要由新程序重新打开。

## 02 节点和仿真循环

从 `carlab_park` 导入 `Node`。它把本机通信封装成函数调用，让程序可以按「读数据 → 算结果 → 发命令」的顺序写。通过网页运行时，平台会提供当前会话的连接信息。

```python
from carlab_park import Node

node = Node("时钟练习")
last_print = -1.0

while node.step(0.05):
    if node.time - last_print >= 0.5:
        last_print = node.time
        print(f"仿真时间 {node.time:.2f} s")
```

1. `Node(name="student")` 创建一个客户端。`name` 用于识别控制来源，可以自己命名。
2. `node.step(seconds=0.05)` 等待仿真至少推进指定秒数，再刷新 `node.time` 和按键状态。周期允许 0.02～1 秒，执行时间还取决于仿真步长和每轮处理开销。会话停止时可返回 `False`，平台也可能直接结束 Python 进程。
3. `node.time` 是最近同步到的仿真时间。用于限频、量测时效判断和任务计时。仿真暂停时，它也停下。
4. `print(...)` 在网页 **日志** 显示。例子每半秒打印一次，便于观察变化和阅读报错。

**为什么要用循环**　传感器值会随车的位置变化，按键也会随时松开。循环让程序根据每次读到的状态重算指令。需要按仿真时间等待时，把等待交给 `step()`。

**观察目标**　日志应显示仿真时间递增。暂停游戏时，日志应停止更新。这个练习只读时钟，车辆保持静止。

## 03 键盘 电机和舵机

在车库试车页运行下面的程序。先点游戏画面，再分别按 W、S、A、D。A 或 D 单独按下只改变前轮转角。按住 W 再按 A，可以看到车辆向左转弯。

```python
import math
from carlab_park import Node

node = Node("键盘练习")
angle = math.radians(15)

while node.step(0.05):
    forward = node.key_pressed("KeyW")
    reverse = node.key_pressed("KeyS")
    left = node.key_pressed("KeyA")
    right = node.key_pressed("KeyD")

    speed = 0.6 * forward - 0.35 * reverse
    if forward and reverse:
        speed = 0.0
    steering = angle * (left - right)

    if node.key_pressed("Space"):
        speed = 0.0
    node.drive(speed, steering)
```

| 调用或数值 | 含义 |
| --- | --- |
| `node.key_pressed("KeyW")` | 查询最近一次 `step()` 同步的物理键状态。常用键码还有 `ArrowUp`、`ArrowLeft`、`Space`。 |
| `node.drive(speed_mps, steering_rad)` | 一次设置电机对应的目标车速以及舵机对应的前轮目标转角。接口单位为 m/s 和弧度。 |
| `node.drive(0.6, 0.0)` | 目标为直行前进。`node.drive(-0.35, 0.0)` 的目标为直行倒车。 |
| `node.drive(0.5, math.radians(15))` | 目标前轮左打 15°。负角度前轮右打。倒车时仍按前轮的打角方向理解符号。 |
| `node.drive(0.0, 0.0)` | 请求停车，并把前轮目标回正。实际速度和角度逐步接近目标。 |

**为什么重复发指令**　仿真超过 0.5 秒未收到新驾驶指令时会把速度目标降为零。每轮根据按键重算速度，松开 W/S 后就会发零速度。默认前进上限 3 m/s、倒车上限 1 m/s，舵角上限约 ±30°。课堂试车可先从 0.4～0.8 m/s 开始。手动关卡判定还会检查游戏接收到的驾驶按键。

## 04 前后摄像头

前视 `front` 用于观察车道线、围挡和前方路况。后视 `rear` 用于观察倒车方向。两路相机都由浏览器从当前场景实时取景，每路目标约 10 帧/秒，实际受浏览器渲染影响。

```python
from carlab_park import Node

node = Node("双相机练习")
front_camera = node.camera("front")
rear_camera = node.camera("rear")
front_camera.open()
rear_camera.open()
last_report = -1.0

while node.step(0.05):
    if node.time - last_report < 0.5:
        continue
    last_report = node.time
    for name in ("front", "rear"):
        frame = node.read_camera(name)
        if frame is None:
            print(name, "等待画面")
            continue
        print(frame.camera, frame.frame_id, frame.time, frame.image.shape)
```

| 字段 | 怎么用 |
| --- | --- |
| `frame.image` | 320 × 240 像素的 NumPy 图像。数组形状为 `(240, 320, 3)`，通道顺序为 BGR。OpenCV 灰度转换用 `cv2.COLOR_BGR2GRAY`。 |
| `frame.frame_id` | 原始帧号。为每个相机单独记下上次处理的帧号，跳过重复帧。 |
| `frame.time` | 采集时的仿真秒数，可与 `node.time` 比较帧龄。 |
| `frame.camera` | 读取的相机名称，取值为 `front` 或 `rear`。 |

**为什么先判断有没有画面**　`.open()` 启用取景，首帧还要经过渲染和传输。关闭设备或尚未收到画面时，`read_camera()` 返回 `None`。在 **传感器 → 相机原图** 可直接查看两路画面。若本练习只需前视，可在仍运行时调用 `rear_camera.close()` 停止后视取景。

## 05 二值化 车道线和多图调试

选 **沿线巡检 → 试跑此关**，替换成下方代码。车辆保持静止。先观察起点画面的白线、采样点和拟合线，再考虑用中心偏差控制转向。

```python
import cv2
import numpy as np
from carlab_park import Node

node = Node("车道图像调试")
node.camera().open()
last_id = -1
last_time = -1.0

while node.step():
    frame = node.read_camera()
    if frame is None or frame.frame_id == last_id:
        continue
    if node.time - last_time < 0.3:
        continue
    last_id, last_time = frame.frame_id, node.time
    gray = cv2.cvtColor(frame.image, cv2.COLOR_BGR2GRAY)
    _, binary = cv2.threshold(gray, 168, 255, cv2.THRESH_BINARY)
    edges, center = frame.image.copy(), frame.image.copy()
    left, right = [], []
    for y in range(90, 107, 2):
        xs = np.flatnonzero(binary[y])
        groups = np.split(xs, np.where(np.diff(xs) > 1)[0] + 1)
        hits = [int(g.mean()) for g in groups if 2 <= g.size <= 22]
        a = [x for x in hits if 5 < x < 158]
        b = [x for x in hits if 162 < x < 315]
        if a and b and 65 < max(b) - min(a) < 304:
            left.append((y, min(a)))
            right.append((y, max(b)))
    for points in (left, right):
        for y, x in points:
            cv2.circle(edges, (x, y), 2, (0, 220, 255), -1)
    if len(left) >= 3:
        rows = [y for y, _ in left]
        fit_l = np.polyfit(rows, [x for _, x in left], 1)
        fit_r = np.polyfit(rows, [x for _, x in right], 1)
        for fit in (fit_l, fit_r):
            a, b = [int(np.polyval(fit, y)) for y in (90, 106)]
            cv2.line(edges, (a, 90), (b, 106), (0, 255, 0), 2)
        a, b = [int(np.polyval((fit_l + fit_r) / 2, y)) for y in (90, 106)]
        cv2.line(center, (a, 90), (b, 106), (0, 215, 255), 2)
    node.show_pipeline({"二值化": binary, "车道线拟合": edges,
                        "中心线": center}, frame.frame_id)
```

**为什么依次展示**　灰度把亮度集中到一个通道。二值化留下亮像素。选定扫描行后，将连续亮段判作候选标线。左右分别拟合后取中点，才能判断目标中心在图像左侧还是右侧。阈值和扫描行适用于本练习视角，遇到漏检先看采样点，再调整阈值和区域。点数不足时保留原样的中心图。

## 06 调试图显示方法

`node.show_image("我的二值化图", binary, frame.frame_id)` 上报一张图。第二次使用同一名称会更新该图卡。把同一张图分别用两个名称上报，会得到两张内容相同的图卡。要对比处理阶段，分别传入二值图、拟合叠加图和中心线图。

`node.show_pipeline(stages, frame_id)` 将名称到图像的字典逐张上报。每次支持 1～8 张，监视器共保留最多八个不同名称。建议固定名称，并使用生成这些图的原始帧号。这样能用时间和帧号定位某次误检。

**输入格式**　优先使用 NumPy 的二维灰度 `(H, W)` 或三通道 BGR `(H, W, 3)`，像素为 `uint8`。0～1 的浮点结果先乘 255，布尔掩码先转成 0 或 255。过大的图按比例缩至 960 × 540 以内，再经 JPEG 上传。图名用简短文字，避免斜杠。

**为什么单独限频**　处理图用于调试。每 0.3～0.5 仿真秒发一组通常足够看变化。控制程序可更频繁地读传感器和发驾驶指令，减少图像编码和传输挤占控制周期的机会。

**网页观察步骤**

1. 用 **传感器 → 载入诊断代码** 可打开两路相机、四向超声波和前雷达。载入会替换编辑器中的当前内容。先保留自己的代码或在独立试跑中操作。
2. 点击 **运行**，回到 **传感器** 页。**相机原图** 与 **Python 图像处理** 分开展示。用原图确认环境，用处理图检查算法找到了什么。
3. 点击 **冻结** 保存当前面板显示。车辆仿真仍继续。用 **恢复实时** 切回实时数据。**导出 JSON** 可保存数值和帧元数据。需要保存某张图的像素时，从 `read_camera()` 取得画面后由 Python 处理。

**练习**　把上一节的二值化阈值从 168 改为 140，比较亮色地面是否被误当作标线。挑一张清楚的图，在日志中记录它的帧号和阈值。

![游戏内传感器监视器冻结时保留的毫米波雷达读数](../assets-source/jialing/Review/Browser/sensors/sensor-monitor.png)

## 07 四向超声波

四个探头分别为 `front`、`rear`、`left` 和 `right`。单路量程为 3 m。仿真沿探头朝向发出七条水平射线，选择符合高度条件的最近回波。前方适合看近处围挡，左和右适合比较车位遮挡，后方适合观察倒车一侧的近物。

```python
from carlab_park import Node

node = Node("四向测距")
directions = ("front", "rear", "left", "right")
for name in directions:
    node.ultrasonic(name).open()
last_report = -1.0

while node.step(0.05):
    if node.time - last_report < 0.5:
        continue
    last_report = node.time
    for name in directions:
        sample = node.read_ultrasonic(name)
        if sample is None:
            print(name, "未开启")
        elif not sample["valid"]:
            print(name, "无回波")
        else:
            print(name, f'{sample["distance_m"]:.2f} m')
```

| 字段或返回值 | 含义 |
| --- | --- |
| `None` | 该探头未开启，或所读的方向不是已有探头。 |
| `sensor` | 探头方向，用于核对日志来源。 |
| `distance_m` | 从探头开始量测的距离。无回波时返回量程值 3.0。 |
| `valid` | 是否命中有效回波。先判定它，再使用距离。 |
| `time` | 量测对应的仿真秒数。 |

**为什么无回波单独处理**　物体可能超出量程、离开波束，或不在量测高度。显示 3.0 m 且 `valid=False` 时，含义是无有效回波。搜位练习可在同一车位范围内取几次读数，与里程计位置和后视图互相验证。

**观察目标**　在 **施工绕行** 试跑中看四个方向的差异。在 **搜位入库** 靠近车位排时重点对照左侧超声波和后视画面。静态起点可能没有回波，无回波也是可观察的设备输出。

## 08 前向毫米波雷达

雷达用 `node.radar("front").open()` 开启，使用 `node.read_radar()` 读取。当前为二维前向简化模型，最大 8 m、总视场 70°、仿真采样 10 Hz。建议在 **弯道跟车** 或 **紧急制动** 试跑中运行本节，观察前车进入检测区。下面的程序只采集数据。

```python
import math
from carlab_park import Node

node = Node("雷达量测")
node.radar().open()
last_id = -1

while node.step(0.05):
    sample = node.read_radar()
    if sample is None or sample["frame_id"] == last_id:
        continue
    last_id = sample["frame_id"]
    targets = [hit for hit in sample["detections"]
               if abs(hit["azimuth_rad"]) < math.radians(20)]
    if not targets:
        print("前方扇区暂无目标")
        continue
    hit = min(targets, key=lambda item: item["range_m"])
    gap = hit["range_m"]
    angle_deg = math.degrees(hit["azimuth_rad"])
    closing = -hit["range_rate_mps"]
    print(f"{gap:.2f} m  方位 {angle_deg:+.1f} 度  闭合 {closing:+.2f} m/s")
```

| 数据 | 解读和用途 |
| --- | --- |
| `None` 与 `detections=[]` | 前者表示设备关闭或尚无帧。后者表示已经采样，本帧没有可见目标。 |
| `frame_id`、`tick`、`time` | 帧号、仿真步号和采样秒数。分别用于去重、定位和判断量测时效。 |
| `range_m` | 雷达安装点到可见反射面的距离，单位 m。 |
| `azimuth_rad` | 相对雷达正前方的弧度，正值为左，负值为右。网页表格用度。 |
| `range_rate_mps` | 径向相对速度，负值为距离缩短，正值为距离变大。闭合速度取其相反数。 |

**为什么先筛方位**　最近的点可能来自路侧物体。本例先挑前方 ±20°，再找最近检测。弯道中目标可能离开这个范围，需要调整筛选并结合连续帧。直线接近时可以用 `gap / closing` 观察恒定闭合速度下的估算剩余时间，仅在 `closing` 明显大于 0 时计算。

## 09 理想里程计和设备关闭

`node.read_odometry()` 无需开启设备。它用仿真车辆的运动得到相对位移和航向，以本次重置车姿的位置和朝向为参考。可用于测量直行距离、确认停车和切换倒车阶段。

```python
from carlab_park import Node

node = Node("里程计练习")
last_report = -1.0
while node.step(0.05):
    speed = 0.45 if node.key_pressed("KeyW") else 0.0
    node.drive(speed, 0.0)
    if node.time - last_report >= 0.5:
        last_report = node.time
        odo = node.read_odometry()
        print("前向", round(odo["forward_m"], 2),
              "实际车速", round(odo["speed_mps"], 2))
```

在车库试跑，点游戏画面后短按 W，再松开。日志里应先看到实际速度变化，再看到速度回落至接近零。重新放置车辆后，相对位移与航向归零。

| 里程计字段 | 怎么用 |
| --- | --- |
| `forward_m`、`left_m` | 相对起点沿前向和左向的位移，单位 m。它们沿起点坐标轴计算。 |
| `heading_rad` | 相对起点的航向变化，单位弧度，左转为正。 |
| `speed_mps`、`steering_rad` | 当前实际车速与前轮转角。用实际车速判断是否已经停稳。 |
| `time` | 数据对应的仿真时间。 |

**为什么区分车速和位移**　车松油或制动后仍要减速。需要停稳时，同时检查位移是否进入目标区以及实际速度是否接近零。当前里程计是理想仿真数据，可以报告车的相对运动。车位占用状态要靠场景量测判断。

**什么时候关闭设备**　当程序从搜位转为倒车，若不再需要左探头，可用 `node.ultrasonic("left").close()`。前后相机和雷达也有相同用法，例如 `node.camera("rear").close()`、`node.radar().close()`。保留下一阶段需要的设备。停掉整个程序后由平台统一关闭设备。

## 10 实训一至三

### 车库试车

先写 W/S 控制前进倒退，测试松键后停车。再加入 A/D 舵角。按任务提示越过前进线、倒退到倒车线、转入交接区并松键停稳。若画面收到按键但车无动作，先看日志和实际速度，同时确认游戏画面有焦点。

**提交**　手动代码和一组观察记录。分别写出 `drive()` 的目标车速、目标舵角与里程计中的实测变化。项目自带 `examples/manual.py` 及标准库 HTTP 版本。

### 沿线巡检

打开前相机，先让原图、二值图、左右线和中心线出现在传感器面板。图像中线在车辆图像中心左侧时，可尝试正转角。先用低速调一段弯道，限制转角大小，并为丢线设置短时间减速或停车。原项目示例使用多行亮点估算中心。

**提交**　处理图与帧号，记录一处弯道的识别结果和一次阈值调整。自带程序位于 `examples/patrol.py`。

### 施工绕行

前相机从颜色或轮廓找出围挡，雷达估计方位和距离，超声波用于近距离检查，里程计用于跟踪侧移与回中。先看感知输出，再逐步加入「接近、绕行、回到原车道」。完成第一套后，点击 **开始第二套**，用同一份程序再次运行。

**提交**　两套结果及至少一张围挡掩码或距离记录。说明程序怎样选择绕行侧，怎样恢复到原车道。自带程序位于 `examples/works.py`。

### 三个练习共用的检查顺序

1. 单独看输入，确认它随车、道路或障碍变化。
2. 在日志记录程序算出的速度和前轮目标角。
3. 查看小车与里程计的实际响应。
4. 只改一个参数，记录更改前后的差异。

## 11 实训四至六

### 搜位入库

先沿车位排慢速前进，用左超声波识别各车位是否有车，用起点相对里程计确定扫描范围。发现空位后，按「行至倒车起点、打舵、倒入、回正、停稳」编写状态切换。后视相机可用于核对车位和周围物体。车身应完整进入空位，且以正确朝向稳定停住至少 2 秒。

**提交**　说明空位来自哪个传感器条件。若本次与上次的空位不同，记录程序如何重新找到它。自带程序 `examples/parking.py` 使用已知车位排尺寸，并通过量测选择空位。

### 弯道跟车

利用毫米波雷达的前车距离、方位与径向相对速度更新车速。弯道中前车不一定出现在画面中心，沿曲线还要更新前轮转角。观察直道、进弯和出弯时的距离及角度，区分目标暂时离开扇区和自车跟得过近。车辆跟完路线时还须满足稳定车距判定。

**提交**　记录三段场景的车距和相对速度，说明丢失目标时的处理。自带程序位于 `examples/follow.py`。

### 紧急制动

持续读取雷达。根据目标方位、近远和闭合趋势判断何时发出零速度命令。观察目标减速到本车停稳的全过程，用里程计验证停车，并记录停车后余距。关卡要求先实际接近目标，再用程序触发制动，停车后保持一定间距。

**提交**　记录一次制动触发时的距离、闭合速度和停止后的余距。自带程序位于 `examples/brake.py`。

### 通关后创作

解锁开放探索后，可从园区地图布置锥桶、围挡、起点、顺序检查点和终点。保存挑战后可重新加载。可以先做一个低速自动停车点，再加入传感器选择目标或自定义路径。

## 12 Python 接口速查

### 初始化与控制

| 接口 | 返回或作用 |
| --- | --- |
| `Node(name="student")` | 创建会话客户端并读取初始时钟。 |
| `node.step(seconds=0.05)` | 等仿真同步，返回是否继续。 |
| `node.time` | 最近同步的仿真秒数。 |
| `node.key_pressed(code)` | 返回物理键是否按下。 |
| `node.drive(speed_mps, steering_rad)` | 发出目标速度和舵角。本方法没有速度回读。 |

### 设备与读数

| 接口 | 返回或作用 |
| --- | --- |
| `node.camera(name="front")` | 相机开关对象，可选 `front`、`rear`。 |
| `node.ultrasonic(name="front")` | 超声波开关对象，可选 `front`、`rear`、`left`、`right`。 |
| `node.radar(name="front")` | 雷达开关对象，位置只支持 `front`。 |
| `device.open()` 与 `device.close()` | 启用或关闭所选设备。 |
| `node.read_camera(name="front")` | 最新的 `CameraFrame` 或 `None`。 |
| `node.read_ultrasonic(name="front")` | 读数词典或 `None`。 |
| `node.read_radar()` | 检测帧词典或 `None`，无名称参数。 |
| `node.read_odometry()` | 理想里程计词典，直接读取。 |

### 调试输出

| 接口 | 返回或作用 |
| --- | --- |
| `node.show_image(name, image, frame_id=0)` | 更新一个图卡。输入可关联原图帧号。 |
| `node.show_pipeline(stages, frame_id)` | 用同一帧号上报 1～8 张处理图。 |
| `print(...)` | 在工作台 **日志** 输出。 |

## 13 标准库 HTTP 和自定义按键

想了解通信协议时，可在车库试车的 **可运行示例** 中选择 **Python 标准库 HTTP**。这份程序只用 `urllib.request` 等标准库，直接读取浏览器按键及仿真时间，再发速度与转角。源码位于 `examples/manual_http.py`。可从游戏的网页手册下载，或在选择后直接试跑。

### 自写客户端所需信息

从网页点 **运行** 后，Python 进程得到环境变量 `CARLAB_PARK_URL` 和 `CARLAB_PARK_RUN`。前者作为接口基地址，后者作为每个请求的 `x-park-run` 请求头值。运行结束后凭证失效，接口返回 HTTP 409。

| 请求 | 参数和响应 |
| --- | --- |
| `GET /sdk/status` | 取得 `time` 与 `keys`，可用于程序初始化。 |
| `GET /sdk/step?after=0&period=0.05` | 将 `after` 换成上次已同步的仿真时间。返回 `time`、`keys`、`ready`。若 `ready` 为假，按原时间继续等待。 |
| `POST /sdk/control` 驾驶 | JSON 字段为 `kind="drive"`、`speed`、`steering`，还可提供 `node` 名称。 |
| `POST /sdk/control` 设备 | JSON 字段为 `kind="device"`、`sensor`、`name`、`on`。`sensor` 可用 `camera`、`ultrasonic`、`radar`。 |
| `GET /sdk/camera/front` | 返回 JPEG，读响应头 `x-frame` 与 `x-time`。无图返回 204。后视换成 `rear`。 |
| `GET /sdk/ultrasonic/left` | 返回读数 JSON 或 `null`，可换成其他方向。 |
| `GET /sdk/radar` | 返回前向检测帧 JSON 或 `null`。 |
| `GET /sdk/odometry` | 返回理想里程计 JSON。 |
| `POST /sdk/control` 图像 | JSON 字段为 `kind="image"`、`name`、`frame_id`、`image`。图像为 Base64 编码的 JPEG。 |

**何时选标准库方案**　它便于自己组织输入和控制，或者学习 HTTP。自定义的按键映射可在任一方案实现。正式车库试车仍以浏览器捕获的驾驶按键作为任务判定依据。

## 14 故障排查和课堂验收

| 现象 | 先验证 |
| --- | --- |
| 从命令行直接运行脚本报会话错误 | 将代码粘贴到游戏工作台，再点 **运行**。平台会给这次程序提供连接信息。 |
| 点击运行后车不动 | 查看 **日志**，确认循环仍在运行。手动关卡把焦点交给游戏画面，检查物理键码及速度符号。只读传感器的练习会保持停车。 |
| 相机面板有图，处理图不更新 | 解除冻结。检查是否打开相机、读取了新帧并调用图像上报。检查图名是否一致。 |
| 雷达已有帧，但没有目标 | 到跟车或制动关测试，检查距离、方位和遮挡。查看 `detections` 是空列表还是存在目标。 |
| 超声波一直显示无回波 | 核对探头朝向、距离和目标高度。检查 `valid`，避免直接用 3.0 作停车或空位结论。 |
| 车跑偏或打舵变化太慢 | 先将速度降低，核对转角单位、左右符号、实际舵角及感知帧号。再调整转向增益。 |
| 切页后时钟停了 | 返回游戏点 **继续**。冻结传感器面板时用 **恢复实时**，两种操作分别控制游戏和面板。 |
| 试跑通过后正式进度没有变化 | **试跑** 是独立实验。退出后到正式委托起点接任务，并运行当前正式代码。 |

### 建议的课堂验收材料

1. 提交一份完整 Python 文件。示例的常量应写清单位，并说明自己改了哪处判断。
2. 提交传感器截图或 JSON，并记录任务、场景、帧号和对应时间。对视觉作业，至少保留原图与一张处理图。对雷达作业，保留距离与速度的符号。
3. 提交一次通过和一次异常尝试的观察。在日志上指出数据如何改变程序决策，并说明下一次如何改。

课堂上可以分别检查 **能运行、会解释、可复验**。平台的委托状态用于核对完成情况，老师可以再据日志、代码和复测记录评价学生的实现。

**源码核对位置**　`carlab_park.py` 定义 Python API。`park/server.py` 定义本机接口。`park/game.py` 实现碰撞和任务规则。`park/scale.py` 与 `park/radar.py` 给出设备安装及雷达模型。`examples/` 存放平台可运行示例。
