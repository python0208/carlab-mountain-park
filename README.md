# CARLAB 山地试验园

用 Python 亲手驾驶一辆小车，再写程序让它看路、绕行、停车、跟车和制动。六项委托分布在同一张山地园区地图。全部通过后，车库交付「凌峰 03」，开放地图与自定义挑战布置。

## 学生启动

从 [GitHub Releases](https://github.com/python0208/carlab-mountain-park/releases/latest) 下载嘉陵折岸 Windows 学生包。Blender 地图工程和原始车模也在同一个发布页面。

1. 在 Windows 10 或 Windows 11 x64 完整解压便携学生包。包内已准备好 Python 和项目依赖。使用无 `runtime` 目录的旧学生包时，请先安装 Python 3.12 x64。
2. 双击 `Start-CARLAB.cmd`，游戏会自动打开。若浏览器未自动打开，输入启动窗口显示的地址。「嘉陵折岸」学生包默认使用 `http://127.0.0.1:8804`。
3. 点击 **Python 工作台**，在空白编辑器中写代码。可以先打开 **接口**，查看按键、转向和速度的用法。
4. 点击 **运行**，把焦点交给游戏画面。按键映射由你的 Python 程序决定。再次打开编辑器输入时，驾驶键会清空。

想验证完整程序时，打开 **Python 工作台 → 可运行示例**。六关都附有完整的 Python 文件，分别见 `examples`。选择 **试跑此关** 可直接开始测试，示例会进入编辑区，随后点击 **运行**。车库试车使用 W/S 前进或倒车、A/D 转向，其余五关自动运行。施工绕行通过第一套布置后，点击 **开始第二套**，然后再运行同一份程序。点击 **退出试跑** 可回到正式委托，试跑的结果和代码编辑会留在本次试跑会话中。正在做正式关卡时也可以选择 **载入本关** 将示例放入编辑器。

程序在你自己的电脑上运行。切换标签页时会暂停，回来后可以点击继续。游戏页面断开时会停止程序。关闭启动窗口可以退出本机服务。存档、脚本和已保存的挑战在游戏目录的 `.park-data` 中。复制这一目录可以迁移进度。

在游戏画面按住鼠标左键拖动可转动视角，滚轮缩放。全景还支持右键拖动平移。顶部圆箭头恢复当前预设视角。在普通窗口的游戏画面上按 Esc 可暂停或继续。车辆卡住时可以暂停，再点「回到起点」重新试跑。

## 任务

| 委托 | 通过方式 |
|---|---|
| 车库试车 | 通过前进线，倒退到倒车线，转向进入交接区，松键停稳。 |
| 沿线巡检 | 读取前视相机，沿两侧白线穿过校园弯道。 |
| 施工绕行 | 用相机或超声波绕开围挡，回到原车道，完成两套布置。 |
| 搜位入库 | 找出空车位，倒车入库并停稳至少两秒。 |
| 弯道跟车 | 打开前向雷达，在连续弯道中保持有效跟车间距。 |
| 紧急制动 | 根据雷达量测观察目标减速，停车并保留距离。 |

通过车库试车后，点击 **继续探索**，回到游戏画面直接按键即可驾驶。在赶路和开放探索时，平台自动启动已保存的键盘程序。旧存档没有键盘程序时，默认使用 W/S 前进和倒车、A/D 转向，也支持方向键。要更改控制方式，在 **Python 工作台 → 键盘驾驶** 编辑并点 **保存**，回到游戏画面按键即可使用新版代码。进入正式委托时，从该委托的编辑器运行自己的程序。

打开园区地图可查看地标。全关通过后，可以在高亮场地摆锥桶、围挡、起终点和顺序检查点。点击保存挑战后可再次加载。开放探索里的 **自由程序** 与 **键盘驾驶** 各自保存，运行前者时由该程序控制小车。

**可运行示例**还提供两个独立操控练习，选择练习后点 **试跑此关 → 运行**。

- 漂移与救车。用速度和舵角在标出的区域制造连续侧滑，再反打恢复。判定包含至少 0.28 秒连续侧滑、0.36 秒稳定行驶，以及碰撞和越界检查。
- 坡道跳跃。用 `drive()` 控制入坡速度和方向。车辆越过坡道末端后进入重力飞行，在绿框内落地，再在停止区停稳。平台记录起跳速度、腾空时间、跳距、落点、落地姿态和冲击速度。

练习通过 `read_dynamics()` 读取仿真运动状态。漂移使用车体横向速度、偏航角速度和抓地近似值。坡道练习增加了垂直运动，离地期间保留起跳瞬间的水平速度，空中舵角无法改变飞行轨迹。坡面和落地采用教学用简化模型。

## Python 接口

从安装、第一次控制到六关实训的完整课程，以及每个传感器和 Python 方法的示例，见 [CARLAB 山地试验园教学手册](docs/CARLAB山地试验园教学手册.md)。

完整的设备清单、字段定义、调试步骤和 HTTP 控制方法位于游戏内的 **Python 工作台 → 接口**。也可打开本机的 [原版手册](http://127.0.0.1:8790/guide/) 或 [嘉陵折岸手册](http://127.0.0.1:8804/guide/)。想快速查看数据时，打开 **传感器 → 载入诊断代码** 并运行。监视器可冻结当前数据和导出 JSON。

从 `carlab_park` 导入 `Node`，用 `Node("我的小车")` 创建一个节点。

| 调用 | 作用 |
|---|---|
| `node.step(seconds=0.05)` | 等待仿真周期并刷新按键，时间按仿真时钟推进。可用作 `while` 条件。 |
| `node.key_pressed("KeyW")` | 读取某个物理按键状态。可以把 `KeyW`、`ArrowUp` 或其他键映射成你需要的动作。 |
| `node.drive(speed_mps, steering_rad)` | 设置目标速度与前轮转角。负速度为倒车，正角度为左转。请在循环内持续发送指令。 |
| `node.read_odometry()` | 理想仿真里程计。`forward_m`、`left_m`、`heading_rad` 是相对起点的累计位移和航向，并返回当前车速、前轮转角及仿真时间。 |
| `node.read_dynamics()` | 仿真横向速度 `lateral_speed_mps`、偏航角速度 `yaw_rate_rps`、侧滑 `slipping`、接地 `grounded`、高度 `height_above_ground_m` 和垂直速度 `vertical_speed_mps`。无需开启设备。 |
| `node.camera("front").open()` | 打开相机，可用 `front` 或 `rear`。 |
| `node.read_camera("front")` | 最新 `CameraFrame`，包括 BGR `image`、`frame_id`、时间和相机名。 |
| `node.ultrasonic("front").open()` | 打开超声波，可用 `front`、`rear`、`left`、`right`。 |
| `node.read_ultrasonic("front")` | 最新距离，包含 `distance_m` 和 `valid`。设备关闭时返回 `None`。 |
| `node.radar().open()`、`node.read_radar()` | 启用并读取前向毫米波雷达。`detections` 包含 `range_m`、`azimuth_rad` 和 `range_rate_mps`。 |
| `node.show_image(name, image, frame_id)` | 在传感器面板展示一张处理图。不同名称展示不同图。 |
| `node.show_pipeline(stages, frame_id)` | 传入由阶段名和图像组成的字典，可查看最多八张处理图。 |

设备用 `.close()` 关闭。相机和雷达在第一帧到达前返回 `None`。无效超声波回波的 `valid` 为 `False`。

## 源码构建

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
npm --prefix frontend ci
npm --prefix frontend run build
.\.venv\Scripts\python.exe launch.py
```

地图和三款车的 `.blend` 源文件位于 `assets-source`。玩家首车基于 `car1.stl`，通关奖励车基于 `car2.stl`。Blender 构建流程对原稿减面、分配材质并装配动态车轮。需要从原始网格重新生成车模时，从发布页面下载 `CARLAB-Mountain-Park-Original-Vehicle-Meshes.zip`，将其中的 `assets-source` 目录解压到项目根目录。学生包和网页构建可以直接使用发布的 GLB。 `park/scale.py` 提供统一车身、车轮和传感器坐标，以及训练车道和车位尺寸。改动地图或比例后，用 Blender 重建世界和 Web 模型。

```powershell
blender -b --factory-startup --python-exit-code 1 --python scripts/build_blender.py
npm --prefix frontend run build
```

地图尺寸为 96 × 72 仿真米，教学车辆统一长 40.6 cm、宽 23 cm、轴距 26 cm。Blender 地面坐标为 X/Y，Z 向上。Three.js 中对应 X/−Z，Y 向上。后端按 50 Hz 更新车辆状态，浏览器负责表现与相机取景。墙、台阶、护栏和围挡使用与模型同源的碰撞数据。

园区有采石场回环、西坡发卡、仓区联络路与两条过渠路线。地图上的棕色线路是这些支路，地色深浅显示高差。右上角视角按钮可切换跟车、近处俯瞰和全园全景。快速调整地图时可用参数 `-- --map-only` 跳过车模的重新导出。

「嘉陵折岸」美术地图的 Blender 工程、运行预览和验收记录见 [嘉陵折岸地图构建与验收](docs/嘉陵折岸地图构建与验收.md)。预览可与学生版并行启动。

高校实训、实车校核和建模验收口径见 [高校试点与建模验收](docs/高校试点与建模验收.md)。

## 验证和打包

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test*.py' -v
.\.venv\Scripts\python.exe tests/browser_smoke.py
.\.venv\Scripts\python.exe tests/browser_smoke.py --patrol
.\.venv\Scripts\python.exe tests/browser_smoke.py --reward
.\.venv\Scripts\python.exe tests/browser_smoke.py --landscape
.\.venv\Scripts\python.exe tests/browser_smoke.py --relative-data --drills
.\.venv\Scripts\python.exe scripts/package_student.py --wheelhouse D:\path\to\wheels
```

生成便携学生包时，使用 Python 3.12 x64 运行同一个打包脚本，加上 `--embed-python`，指向 [Python 3.12.10 官方发布页](https://www.python.org/downloads/release/python-31210/) 的 Windows 64 位嵌入版 ZIP。打包时从本地轮子安装依赖，成品启动时直接使用包内运行环境。

浏览器验证使用本机 Chrome，在临时目录运行。测试程序用于验证任务规则和闭环，学生安装包只包含游戏和接口。

`park/physics.py` 和 `park/radar.py` 基于 CARLAB 智能车仿真教学平台的 MIT 许可实现迁入，保留 CARLAB contributors 版权声明。游戏和安装包可以独立启动。
