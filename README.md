# Multi-UAV Simulation Platform

多无人车智能仿真系统，结合自然语言指令解析、真实道路路径规划和实时可视化。后端通过 WebSocket 与前端地图界面交互，支持多任务协同、追击/包围策略、ORCA 避碰和高德驾车路径。

## ✨ Features
- **LLM 驱动指令解析**：TaskParser 将自然语言命令（如“派 3 辆车去长沙”）转成结构化任务。
- **真实道路路径**：优先调用高德驾车 API 生成带折线的路径，失败时自动回退到直线路径。
- **多任务策略**：内置 `goto / surround / chase / search / patrol` 等任务逻辑，并可在聊天里实时切换。
- **多车协同与避碰**：结合车辆分配器、ORCA 局部避碰以及可配置的追击刷新循环，保持多车辆协同比例。
- **实时前端可视化**：原生 JS + 高德地图渲染车辆、轨迹、信息面板，支持路由模式切换、轨迹开关等 UI 交互。

## 🏗️ Architecture
- **Backend (Python / asyncio)**
  - `websocket_server.py`：任务调度核心，维护车辆状态、任务分配、路径规划与广播。
  - `planning/*`：图搜索、ORCA、AMap API 客户端等模块。
  - `task/*`：围捕、搜索、指派等策略实现，`TaskParser` 借助 Qwen API 做语义解析。
- **Frontend (Node + vanilla JS)**
  - `server.js`：提供静态页面与配置脚本，并内置 WebSocket 代理。
  - `public/`：地图、UI、车辆渲染脚本与样式。
- **Messaging**：浏览器通过 WebSocket 与后端互通，推送车辆状态、任务结果与系统提示。

```
+-----------+        WebSocket        +------------+
| Frontend  | <---------------------> |  Backend   |
| (Map/UI)  |                         |  asyncio   |
+-----------+                         +------------+
        |                                   |
        |  REST (Gaode, Qwen)               |
        +-----------------------------------+
```

## 🔧 Prerequisites
- Python 3.10+
- Node.js 18+
- 高德开放平台 Web 服务 Key（`AMAP_WEB_SERVICE_KEY`）与 JS Key（前端加载地图）
- 通义千问 API Key（用于 LLM 指令解析，可在无指令时关闭）

## ⚙️ Environment Variables
在仓库根目录创建 `.env`（可加 `.env.local` 覆盖）并填入：

| 变量 | 说明 |
| --- | --- |
| `AMAP_WEB_SERVICE_KEY` / `AMAP_WEB_SERVICE_SECRET` | 高德 Web 服务认证，用于距离矩阵与驾车路径 |
| `AMAP_JS_KEY` / `AMAP_JS_SECURITY_CODE` | 前端加载 JS SDK（安全码可选） |
| `ENABLE_AMAP_ROUTING` | `true/false` 控制默认是否走真实道路 |
| `AMAP_ROUTING_STRATEGY` | 高德驾车策略（默认 `0` 最快路径） |
| `QWEN_API_KEY` | TaskParser 所需的通义千问密钥 |
| `CHASE_REFRESH_INTERVAL` | 追击模式刷新频率（秒） |

示例：

```dotenv
AMAP_WEB_SERVICE_KEY=your_web_key
AMAP_WEB_SERVICE_SECRET=your_web_secret
AMAP_JS_KEY=your_js_key
ENABLE_AMAP_ROUTING=true
QWEN_API_KEY=your_qwen_key
```

## 🚀 Setup
### 1. Backend
```powershell
cd e:/Project/multi-uav-simulation
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Frontend
```powershell
cd e:/Project/multi-uav-simulation/frontend
npm install
```

## ▶️ Run
1. 启动后端 WebSocket 服务器：
   ```powershell
   cd e:/Project/multi-uav-simulation
   .venv\Scripts\activate
   python backend/main.py
   ```
2. 启动前端地图页面：
   ```powershell
   cd e:/Project/multi-uav-simulation/frontend
   npm run start
   ```
3. 打开浏览器访问 `http://localhost:3000`，前端会连接默认 `ws://localhost:8765` 后端。

## 🕹️ Usage Tips
- 在前端聊天框输入自然语言命令，例如：
  - “派 4 辆车去长安街东口”
  - “围住玩家所在位置，开启追击模式”
  - “切换到真实道路” / “走内部路径”
- `routing_mode` 下拉或命令可切换实时路线来源；缺少高德 key 时会自动回退。
- 追击/包围任务会周期性重新规划，请确保 `CHASE_REFRESH_INTERVAL` 合理。

## 📁 Project Structure
```
backend/
  config.py            # 统一读取 .env，含高德/Qwen 配置
  websocket_server.py  # 任务调度与 WebSocket 广播
  planning/            # AMap API 客户端、图模型、ORCA 等
  task/                # 任务解析、分配、对抗策略
  vehicles/            # 车辆状态、路径应用
frontend/
  server.js            # Express + WS 代理
  public/              # index.html + JS/CSS（地图、UI、WebSocket 客户端）
requirements.txt
frontend/package.json
```

## 🧪 Testing & Troubleshooting
- 确认 `.env` 中的高德/通义 Key 生效；若前端控制台提示“未设置 AMAP_JS_KEY”，请补全。
- 后端日志默认输出到控制台，可通过 `logging.basicConfig` 自定义级别。
- 若高德 API 超限会回退到直线路径，可在日志中看到警告；适当调大 `AMAP_ROUTING_STRATEGY` 或加缓存。

## 📄 License
本仓库未提供正式许可证，如需商用请与作者确认。
