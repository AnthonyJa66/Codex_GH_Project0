# 智能视频监控系统

## 1. 项目简介

### 1.1 项目名称
- 智能视频监控系统

### 1.2 项目定位
- 本项目是一个基于 Python 3.12、Flask、OpenCV、Ultralytics YOLO 和 SQLite 的轻量级智能视频监控系统。
- 系统支持接入普通 RTSP 摄像头和 NVR 输出的 RTSP 视频流，在网页端实时展示监控画面，并在后台完成违规检测、报警截图保存、报警事件记录和实时报警推送。

### 1.3 核心功能
- RTSP / NVR RTSP 视频流接入
- Flask 网页监控主界面
- MJPEG 方式网页实时视频播放
- 双模型检测
  - 安全检测模型：`models/ultra.pt`
  - 抽烟检测模型：`models/best.pt`
- 违规检测结果中文标签显示
- 报警事件写入 SQLite
- 报警截图保存到本地目录
- 首页右侧实时报警展示
- WebSocket 实时报警推送
- 当前选中摄像头违规数量实时统计

### 1.4 技术栈
- Python 3.12
- Flask 3.1
- Flask-Sock
- OpenCV
- Ultralytics YOLO
- SQLite
- HTML / CSS / JavaScript

### 1.5 当前已实现能力
- 支持多摄像头配置与启停管理
- 支持低延迟 `latest_frame` 视频显示链路
- 支持主画面显示与后台检测解耦
- 支持选中主画面显示违规框，未选中画面保持纯播放
- 支持独立的安全违规阈值与抽烟阈值
- 支持多违规类型实时报警聚合展示
- 支持违规数量变化触发报警状态更新

## 2. 项目目录结构说明

### 2.1 根目录说明

```text
Test1/
├─ app/                  Flask 应用主目录
├─ data/                 SQLite 数据文件目录
├─ logs/                 日志目录
├─ models/               YOLO 模型文件目录
├─ snapshots/            报警截图目录
├─ tests/                测试代码目录
├─ app.py                启动入口
├─ README.md             项目说明文档
├─ requirements.txt      Python 依赖列表
├─ settings.json         系统配置文件
└─ start.bat             Windows 启动脚本
```

### 2.2 `app/` 目录主要模块

- `app/__init__.py`
  - Flask 应用工厂 `create_app()`
  - 负责加载配置、初始化日志、创建各类服务对象、注册路由并启动后台线程

- `app/config_loader.py`
  - 负责读取、校验并标准化 `settings.json`
  - 负责将相对路径转换为项目绝对路径
  - 兼容旧版 `detection.confidence` 配置

- `app/routes/`
  - `main_routes.py`
    - 首页、报警页、健康检查、视频流输出、最新检测结果、最近报警接口
  - `camera_routes.py`
    - 摄像头增删改查、启停切换页面与提交逻辑
  - `ws_routes.py`
    - WebSocket 报警推送路由 `/ws/alarms`

- `app/services/`
  - `camera_stream.py`
    - 单路摄像头拉流线程
    - 使用 `cv2.VideoCapture(rtsp_url)` 拉流
    - 维护 `latest_frame`
  - `camera_manager.py`
    - 管理所有摄像头实例
    - 提供 `get_frame()` / `get_frame_packet()` / 状态读取
  - `video_processor.py`
    - 后台检测调度器
    - 检测线程从最新帧取样，避免拖慢显示
  - `model_manager.py`
    - 加载 `ultra.pt` 与 `best.pt`
    - 按不同模型应用不同置信度阈值
  - `detection_pipeline.py`
    - 调用模型进行检测
    - 合并多模型结果
    - 绘制违规框
  - `rule_engine.py`
    - 将检测结果转为违规事件
    - 负责持续状态、人数变化、会话判断
  - `alarm_manager.py`
    - 报警事件持久化、截图归一化、通知分发
  - `alarm_repository.py`
    - SQLite 报警记录读写
  - `snapshot_service.py`
    - 报警截图保存
  - `websocket_manager.py`
    - 实时报警 WebSocket 推送与聚合数据包装
  - `camera_settings_service.py`
    - 摄像头配置文件增删改查

- `app/models/`
  - 数据模型定义
  - 包括检测结果、检测项、违规事件、视频源类型等

- `app/templates/`
  - Flask 模板文件
  - 当前包括首页、报警记录页、摄像头管理页等

- `app/static/`
  - 前端静态资源
  - `css/style.css`：页面样式
  - `js/index.js`：首页交互、摄像头切换、实时报警、统计更新

- `app/utils/`
  - 标签中文映射、实时报警聚合、检测摘要统计、时间格式化等辅助工具

### 2.3 其他目录作用

- `models/`
  - 存放 YOLO 权重文件
  - 当前使用：
    - `models/ultra.pt`
    - `models/best.pt`

- `snapshots/`
  - 存放报警截图
  - 按日期 / 摄像头名称分类保存

- `data/`
  - 存放 SQLite 数据库文件
  - 默认文件：`data/monitoring.db`

- `logs/`
  - 存放应用运行日志

- `tests/`
  - 存放规则引擎、聚合逻辑等测试代码

## 3. 运行环境要求

### 3.1 Python 版本
- 建议 Python 3.12

### 3.2 依赖库
- 依赖列表位于 `requirements.txt`
- 当前核心依赖：
  - `Flask==3.1.0`
  - `Flask-Sock==0.7.0`
  - `opencv-python==4.10.0.84`
  - `ultralytics==8.3.39`

### 3.3 系统建议
- 建议 Windows 10 / 11
- 也可迁移到 Linux，但 `start.bat` 为 Windows 启动脚本，Linux 需手动启动

### 3.4 CPU / GPU 说明
- 项目可在 CPU 上运行
- 若部署环境具备 CUDA 与合适的 PyTorch / Ultralytics 运行环境，可进一步提升检测吞吐
- 当前代码本身未强制要求 GPU

### 3.5 摄像头与网络要求
- 应用运行机器必须能访问 RTSP 设备或 NVR 地址
- 若设备在局域网内，需确认端口、账号密码和网络连通性

## 4. 启动方式

### 4.1 `start.bat` 的作用
- `start.bat` 是 Windows 下的便捷启动脚本
- 当前脚本逻辑：
  1. 切换到项目根目录
  2. 使用 `python app.py` 启动 Flask 应用
  3. 等待 5 秒
  4. 打开浏览器访问 `http://127.0.0.1:5000`

### 4.2 手动启动方式

```bash
pip install -r requirements.txt
python app.py
```

### 4.3 默认访问地址
- 默认地址由 `settings.json -> server.host / server.port` 控制
- 当前默认端口是 `5000`
- 常用访问地址：
  - `http://127.0.0.1:5000`
  - `http://localhost:5000`

### 4.4 启动入口说明
- `app.py`
  - 调用 `app.create_app()`
  - 读取 `APP_SETTINGS`
  - 启动 Flask Web 服务

### 4.5 常见启动问题

- `ModuleNotFoundError`
  - 原因：依赖未安装
  - 处理：执行 `pip install -r requirements.txt`

- 模型文件不存在
  - 原因：`models/ultra.pt` 或 `models/best.pt` 缺失
  - 处理：确认模型文件已放入 `models/` 目录

- 端口占用
  - 原因：5000 端口已被其他程序占用
  - 处理：修改 `settings.json -> server.port`

- 页面打开但没有视频
  - 原因可能是 RTSP 不通、账号密码错误、NVR 通道错误、OpenCV 无法打开流等

## 5. 配置说明

系统配置文件为根目录 `settings.json`。

### 5.1 `server`

- `host`
  - Flask 监听地址
- `port`
  - Flask 监听端口
- `debug`
  - Flask Debug 模式

### 5.2 `paths`

- `snapshot_dir`
  - 报警截图保存目录
- `db_path`
  - SQLite 数据库文件路径

### 5.3 `logging`

- `level`
  - 日志级别
- `file`
  - 日志输出文件路径

### 5.4 `cameras`

每个摄像头对象常见字段如下：

- `camera_id`
  - 摄像头唯一 ID
- `name`
  - 摄像头名称
- `source_type`
  - 视频源类型
  - 当前支持：
    - `rtsp_camera`
    - `nvr_rtsp`
- `rtsp_url`
  - RTSP 地址
- `enabled`
  - 是否启用
- `fps_target`
  - 目标 FPS 配置项
  - 当前主要用于配置描述与运行参数，不再作为显示链路的硬锁帧依据
- `retry_interval_seconds`
  - 拉流失败后重连等待秒数
- `max_reconnect_attempts`
  - 最大重连次数，`0` 表示不限次数
- `resolution.width`
  - 目标宽度
- `resolution.height`
  - 目标高度
- `location`
  - 安装位置描述
- `nvr_name` / `nvr_host` / `nvr_port` / `channel_no`
  - NVR 相关信息
- `username` / `password`
  - 摄像头或 NVR 账号信息

### 5.5 `detection`

- `confidence`
  - 历史兼容字段
  - 当新字段不存在时作为回退值
- `safety_confidence`
  - 安全违规检测阈值
  - 主要用于 `ultra.pt`
- `smoking_confidence`
  - 抽烟检测阈值
  - 主要用于 `best.pt`
- `detect_interval_seconds`
  - 后台检测线程取样间隔
- `max_inference_workers`
  - 检测线程池最大并发数

### 5.6 `alarm`

- `confirm_counts.no_helmet`
  - 无安全帽确认次数
- `confirm_counts.no_vest`
  - 无反光背心确认次数
- `confirm_counts.smoking`
  - 抽烟确认次数
- `clear_count`
  - 连续多少次未命中后清除当前违规状态
- `session_end_grace_seconds`
  - 会话结束宽限时间
- `enable_reminder_events`
  - 是否启用持续提醒事件
- `reminder_interval_seconds`
  - 提醒事件间隔

### 5.7 `display`

- `display_detection_overlay`
  - 是否默认给显示帧叠加检测框
  - 当前主逻辑是：首页选中主画面通过 `overlay=1` 单独启用显示，不依赖全局默认值

## 6. RTSP / NVR 接入说明

### 6.1 普通 RTSP 地址示例

```text
rtsp://192.168.1.10:554/stream1
```

### 6.2 带用户名密码的 RTSP 地址示例

```text
rtsp://admin:123456@192.168.1.10:554/stream1
```

### 6.3 NVR RTSP 地址示例

```text
rtsp://admin:jsjl1340@192.168.1.64:554/h264/ch1/main/av_stream
```

### 6.4 在 `settings.json` 中新增摄像头

```json
{
  "camera_id": "cam_003",
  "name": "仓库入口",
  "source_type": "nvr_rtsp",
  "rtsp_url": "rtsp://admin:password@192.168.1.64:554/h264/ch2/main/av_stream",
  "enabled": true,
  "fps_target": 25,
  "retry_interval_seconds": 5,
  "max_reconnect_attempts": 0,
  "resolution": {
    "width": 1280,
    "height": 720
  },
  "location": "仓库入口",
  "nvr_name": "主NVR",
  "nvr_host": "192.168.1.64",
  "nvr_port": 554,
  "channel_no": "2",
  "username": "admin",
  "password": "password"
}
```

### 6.5 常见 RTSP 接入失败原因

- `401 Unauthorized`
  - 用户名或密码错误

- 地址错误
  - RTSP 路径写错
  - 厂商不同，路径格式不同

- 通道号错误
  - NVR 的 `ch1 / ch2 / channel` 写错

- 账号权限不足
  - 当前账号不能拉主码流或子码流

- 网络不通
  - 应用主机无法访问设备 IP 或端口

- NVR 码流协议兼容问题
  - 某些设备需要专用路径或特定主/子码流标识

- OpenCV 后端兼容性问题
  - 当前代码优先尝试 `cv2.CAP_FFMPEG`
  - 如底层环境不完整，可能导致打开流失败

## 7. RTSP 链接在项目中的使用路径

本节重点说明 RTSP 链接从配置文件进入系统，到最终在网页端显示的完整调用路径。

### 7.1 配置读取入口

- `settings.json`
  - 保存每路摄像头的 `rtsp_url`

- `app/config_loader.py::load_settings()`
  - 读取 `settings.json`
  - 调用 `validate_settings_data()` 做合法性校验
  - 调用 `_normalize_settings()` 标准化数据结构

### 7.2 Flask 应用初始化

- `app/__init__.py::create_app()`
  - 调用 `load_settings()`
  - 创建 `CameraManager`
  - 创建 `VideoProcessor`
  - 将服务对象挂到 `app.extensions`
  - 启动 `camera_manager.start_all()` 和 `video_processor.start_all()`

### 7.3 创建摄像头拉流实例

- `app/services/camera_manager.py::CameraManager.load_from_settings()`
  - 遍历 `settings["cameras"]`
  - 调用 `CameraConfig.from_dict()` 转换配置对象
  - 通过 `StreamFactory.create()` 创建 `CameraStream`

- `app/services/camera_stream.py::CameraConfig`
  - 保存单路摄像头配置
  - `resolve_stream_url()` 返回 RTSP 地址

### 7.4 真正创建 OpenCV 拉流对象

- `app/services/camera_stream.py::CameraStream._connect()`
  - 调用 `self.config.resolve_stream_url()`
  - 调用 `_open_capture(stream_url)`
  - 由 `_open_capture()` 创建 `cv2.VideoCapture(stream_url, cv2.CAP_FFMPEG)` 或回退到 `cv2.VideoCapture(stream_url)`

职责说明：
- 这里是 RTSP 链接真正进入 OpenCV 的地方
- 成功后将底层 `VideoCapture` 句柄保存在 `self._capture`

### 7.5 最新帧缓存位置

- `app/services/camera_stream.py::CameraStream._read_frame()`
  - 连续执行 `self._capture.read()`
  - 每次读到新帧后覆盖 `self._latest_frame`
  - 同时递增 `self._latest_frame_id`

职责说明：
- 当前项目采用 `latest_frame` 覆盖机制
- 不保留长队列
- 显示链路优先拿当前最新帧，而不是消费历史积压帧

### 7.6 摄像头管理层读取帧

- `app/services/camera_manager.py::CameraManager.get_frame()`
  - 返回某路摄像头的当前最新帧

- `app/services/camera_manager.py::CameraManager.get_frame_packet()`
  - 返回包含 `frame`、`frame_id`、`captured_at` 的帧包

### 7.7 Flask 将帧输出成 MJPEG

- `app/routes/main_routes.py::video_feed(camera_id)`
  - 视频流路由
  - 返回 `multipart/x-mixed-replace` 响应

- `app/routes/main_routes.py::_mjpeg_stream(camera_id, overlay_enabled)`
  - 循环读取 `camera_manager.get_frame_packet(camera_id)`
  - 当 `frame_id` 变化时取出最新帧
  - 如启用 `overlay=1`，则调用 `video_processor.render_display_frame()` 在当前原始帧上绘制最新违规框
  - 调用 `_encode_frame(frame)` 将帧编码为 JPEG
  - 调用 `_build_mjpeg_chunk(encoded_frame)` 包装成 MJPEG 分片输出

### 7.8 前端页面获取视频流

- `app/templates/index.html`
  - 主画面使用：
    - `<img src="{{ url_for('main.video_feed', camera_id=selected_camera.id) }}?overlay=1">`

- `app/static/js/index.js`
  - 切换摄像头时使用：
    - `window.CAMERA_PAGE_CONFIG.selectedVideoFeedBaseUrl`
  - 实际请求格式类似：
    - `/video_feed/cam_001?overlay=1`

### 7.9 RTSP 使用路径关键调用顺序

1. `settings.json`
   - 读取 `rtsp_url`
2. `app/config_loader.py::load_settings()`
   - 加载和标准化配置
3. `app/__init__.py::create_app()`
   - 初始化 `CameraManager`
4. `app/services/camera_manager.py::load_from_settings()`
   - 为每路摄像头创建 `CameraStream`
5. `app/services/camera_stream.py::CameraStream._connect()`
   - 创建 `cv2.VideoCapture(rtsp_url)`
6. `app/services/camera_stream.py::CameraStream._read_frame()`
   - 持续读帧并覆盖 `latest_frame`
7. `app/routes/main_routes.py::video_feed(camera_id)`
   - Flask 路由输出 MJPEG
8. `app/routes/main_routes.py::_mjpeg_stream()`
   - 将最新帧编码成 JPEG 流
9. `app/templates/index.html`
   - `<img>` 标签请求 `/video_feed/<camera_id>?overlay=1`
10. 浏览器
   - 将 MJPEG 响应连续显示为“实时视频”

## 8. Flask + MJPEG 网页播放原理

### 8.1 为什么网页不能直接播放 OpenCV 读出来的 `numpy.ndarray`

- OpenCV `cap.read()` 返回的是内存中的图像矩阵，通常是 `numpy.ndarray`
- 浏览器 `<img>` 标签无法直接理解 Python 进程里的内存对象
- 浏览器需要标准的图片或视频响应格式，例如 JPEG、PNG、MP4、WebM 等

### 8.2 为什么要把帧编码成 JPEG

- 当前项目每一帧都来自 OpenCV 的 BGR 图像矩阵
- 在送给浏览器之前，必须先编码成浏览器能识别的图片字节流
- 当前代码使用：
  - `app/routes/main_routes.py::_encode_frame()`
  - 内部调用 `cv2.imencode(".jpg", frame)`

### 8.3 为什么要用 `multipart/x-mixed-replace`

- `multipart/x-mixed-replace` 是一种持续输出多张图片的 HTTP 响应格式
- 服务端可以在同一个 HTTP 连接里不断发送新的 JPEG 帧
- 浏览器会持续替换 `<img>` 当前显示内容，看起来就像视频

### 8.4 Flask 是如何持续返回 JPEG 帧流的

- `app/routes/main_routes.py::video_feed()`
  - 返回 `Response(stream_with_context(_mjpeg_stream(...)))`
- `_mjpeg_stream()`
  - 是一个生成器
  - 每次 `yield` 一段 MJPEG 分片
- `_build_mjpeg_chunk()`
  - 按如下格式拼接每一帧：

```text
--frame
Content-Type: image/jpeg

<JPEG bytes>
```

### 8.5 浏览器 `<img>` 为什么能显示成实时视频

- 因为 `<img>` 请求到的不是单张静态图片，而是持续不断更新的 MJPEG 图片流
- 浏览器会不断拿到下一张 JPEG 并刷新显示
- 从视觉效果上看，用户看到的是实时视频画面

### 8.6 这种方案的优缺点

#### 优点
- 实现简单
- Flask 原生即可配合生成器输出
- 浏览器兼容性较好
- 不需要额外引入 WebRTC / HLS / MSE 等复杂流媒体方案

#### 缺点
- 带宽占用高
- 无音频
- 浏览器端只是连续图片，不是真正视频编码流
- 不适合超大规模、高并发、超低延迟场景

## 9. 视频播放链路说明

### 9.1 显示链路与检测链路已解耦

当前项目不再让主画面等待检测完成后再显示。

- 显示链路：
  - 直接从 `CameraStream.latest_frame` 读取最新帧
- 检测链路：
  - 后台独立线程按 `detect_interval_seconds` 取样检测

### 9.2 主画面显示流程

1. `CameraStream` 后台线程持续拉流
2. 最新帧覆盖到 `_latest_frame`
3. Flask `video_feed()` 调用 `_mjpeg_stream()`
4. `_mjpeg_stream()` 调用 `camera_manager.get_frame_packet()`
5. 如主画面启用 `overlay=1`，则在最新原始帧上调用 `video_processor.render_display_frame()`
6. 最终编码为 JPEG 并通过 MJPEG 输出

### 9.3 为什么当前主画面延迟较低

- 没有长队列积压
- 没有固定 `sleep(0.1)` 的 MJPEG 节流
- 检测不阻塞显示
- 只在 `frame_id` 更新时输出新帧

## 10. 检测链路说明

### 10.1 最新帧如何产出

- `app/services/camera_stream.py::CameraStream._read_frame()`
  - 连续从 RTSP 设备读取帧
  - 每来一帧就覆盖 `_latest_frame`

### 10.2 检测线程如何取帧

- `app/services/video_processor.py::VideoProcessor._run_scheduler_loop()`
  - 按检测间隔调度各摄像头 `StreamProcessor`

- `app/services/video_processor.py::StreamProcessor.process_latest_frame()`
  - 从 `camera_manager.get_frame(camera_id, copy=False)` 读取当前最新帧
  - 不消费历史帧队列

### 10.3 YOLO 模型如何调用

- `app/services/model_manager.py::ModelManager`
  - 加载两个模型：
    - `ultra` -> `models/ultra.pt`
    - `smoking` -> `models/best.pt`
  - 分别应用：
    - `safety_confidence`
    - `smoking_confidence`

- `app/services/detection_pipeline.py::DetectionPipeline.detect()`
  - 调用 `model_manager.predict_all(frame)`
  - 收集两个模型输出并合并为统一 `DetectionResult`

### 10.4 检测结果如何用于绘制框

- `app/services/detection_pipeline.py::annotate_frame()`
  - 仅绘制违规类型：
    - `no_helmet`
    - `no_vest`
    - `smoking`
  - 不绘制：
    - `person`
    - `helmet`
    - `vest`

### 10.5 检测结果如何用于报警

- `app/services/rule_engine.py::RuleEngine.process()`
  - 根据检测结果提取违规候选
  - 处理确认次数、持续状态、人数变化、清除逻辑
  - 生成 `ViolationEvent`

## 11. 报警链路说明

### 11.1 报警事件如何生成

- `app/services/rule_engine.py::RuleEngine.process()`
  - 输入：`DetectionResult`
  - 输出：`list[ViolationEvent]`

当前规则支持：
- 初次确认触发报警
- 同类违规人数变化触发更新事件
- 状态清除后结束当前会话

### 11.2 报警截图如何保存

- `app/services/alarm_manager.py::AlarmManager._normalize_events()`
  - 将同一 `(camera_id, timestamp)` 的事件分组
  - 对同组事件只生成一次截图

- `app/services/snapshot_service.py::AlarmSnapshotService.create_snapshot()`
  - 从 `video_processor.get_latest_snapshot_frame(camera_id)` 获取用于证据保存的帧
  - JPEG 编码后写入 `snapshots/`

### 11.3 数据库如何记录

- `app/services/alarm_repository.py::SQLiteAlarmRepository.save_event()`
  - 将 `ViolationEvent` 写入 SQLite

数据库表：
- `violation_events`

关键字段：
- `event_id`
- `camera_id`
- `violation_type`
- `timestamp`
- `confidence`
- `snapshot_path`
- `meta_json`

### 11.4 实时报警如何推送到前端

- `app/services/websocket_manager.py::WebSocketConnectionManager.notify()`
  - 接收单条 `ViolationEvent`
  - 生成适合首页展示的实时报警 payload

- `app/routes/ws_routes.py::init_websocket_routes()`
  - 注册 WebSocket 路由 `/ws/alarms`

- `app/static/js/index.js`
  - 建立 WebSocket 连接
  - 接收 `alarm_event`
  - 按 `aggregate_key` 聚合更新右侧报警卡片

### 11.5 首页右侧实时报警为何不会重复刷多张相同卡片

- 后端会给实时报警附加 `aggregate_key`
- 前端 `index.js` 使用 `aggregate_key` 合并同一批报警
- 因此同一时刻同一目标的多违规类型会显示为一张卡片

## 12. 首页实时统计说明

### 12.1 数据来源

- `app/routes/main_routes.py::latest_detection(camera_id)`
  - 返回最新检测结果
  - 同时附加：
    - `no_helmet_count`
    - `no_vest_count`
    - `smoking_count`

- `app/utils/detection_summary_utils.py::summarize_violation_counts()`
  - 从当前检测结果中提取三类违规数量

### 12.2 前端展示

- `app/templates/index.html`
  - 主画面区域包含实时统计卡片

- `app/static/js/index.js`
  - 定时轮询当前选中摄像头的最新检测结果
  - 刷新实时数量：
    - 未戴安全帽
    - 未穿反光背心
    - 抽烟

## 13. 当前已知问题与后续优化建议

### 13.1 重复报警与持续状态提醒策略

当前系统已支持：
- 同一批多违规类型聚合展示
- 人数变化触发状态更新

后续仍可优化：
- 更细粒度的提醒策略
- 对持续长时间违规增加节流提醒，而非只依赖开始/更新事件

### 13.2 轻量级目标稳定匹配

当前对“同一目标”的判断主要依赖检测帧状态和规则会话，而不是目标跟踪器。

后续建议：
- 引入轻量级目标匹配或简易跟踪
- 降低遮挡、短暂抖动带来的误更新

### 13.3 NVR 接入兼容性

不同品牌 NVR 的 RTSP 路径差异较大。

后续建议：
- 增加常见品牌 RTSP 模板
- 增加连接测试页或配置校验工具

### 13.4 页面布局与交互

当前首页已偏向“监控内容优先”，但仍可继续优化：
- 多分辨率自适应布局
- 报警卡片折叠与筛选
- 多主画面切换策略

### 13.5 视频传输方案演进

当前 Flask + MJPEG 方案适合中小规模、快速交付和浏览器直接展示。

若后续规模扩大，可考虑：
- WebRTC
- HLS
- 专用流媒体网关

## 14. 维护建议

- 修改 RTSP 接入或视频流逻辑时，优先关注以下文件：
  - `app/services/camera_stream.py`
  - `app/services/camera_manager.py`
  - `app/routes/main_routes.py`
  - `app/templates/index.html`
  - `app/static/js/index.js`

- 修改检测与报警逻辑时，优先关注以下文件：
  - `app/services/video_processor.py`
  - `app/services/model_manager.py`
  - `app/services/detection_pipeline.py`
  - `app/services/rule_engine.py`
  - `app/services/alarm_manager.py`
  - `app/services/alarm_repository.py`
  - `app/services/websocket_manager.py`

- 修改配置结构时，必须同步检查：
  - `settings.json`
  - `app/config_loader.py`
  - `app/services/camera_settings_service.py`


## 8. 基金趋势助手

项目内置了一个轻量级本地网页，用于辅助查看基金净值与估算涨跌趋势。

### 8.1 访问入口

启动 Flask 应用后，在浏览器访问：

```text
http://127.0.0.1:5000/funds
```

也可以从监控首页顶部的“基金趋势助手”按钮进入。

### 8.2 功能说明

- 支持输入多个 6 位基金代码，使用英文逗号、中文逗号或空格分隔。
- 点击“刷新最新数据”后，由后端代理拉取东方财富公开基金接口数据，避免浏览器跨域问题。
- 页面展示基金名称、单位净值、估算净值、估算涨跌幅、日涨跌额、净值日期与估值时间。
- 使用原生 Canvas 绘制近 20 条净值趋势线，无需额外前端打包工具。
- 默认基金代码为 `110022`、`161725`、`320007`，可在 `app/services/fund_service.py` 的 `DEFAULT_FUND_CODES` 中调整。

### 8.3 接口说明

```text
GET /api/funds/trends?codes=110022,161725&days=20
```

参数：

- `codes`：可选，基金代码列表；无有效代码时使用默认列表。
- `days`：可选，历史净值条数，范围会限制在 5 到 90 之间。

> 基金数据来自第三方公开接口，仅用于趋势辅助查看，不构成投资建议。
