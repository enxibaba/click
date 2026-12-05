# 浏览器自动化服务与扩展协同架构：问题追溯与迁移指南

> 本文档面向后续接手架构重构与系统迁移的开发者或 AI Agent，提供完整的问题根因追溯、目标架构蓝图、环境约束红线与分阶段可执行迁移方案，无需依赖历史对话上下文即可直接推进改造。

---

## 1. 文档元信息与基线快照

| 项目 | 基线说明 |
| --- | --- |
| 文档生成日期 | `2026-12-05` |
| 代码基线（宿主机） | `click` 仓库 `main` 分支 `af8dd33`（维持 `DrissionPage>=4.0.0`，未升级 5.0） |
| 宿主机核心文件 | `main.py`、`server.py`、`utils/cookie_store.py`、`utils/fingerprint.py`、`config.example.json`、`tests/test_cookie_store.py`、`tests/test_window_size.py` |
| 参考扩展项目 | `auto-bot`（`pdd-auto-bot` v1.15.x，WXT + TypeScript 扩展），核心参考文件：`wxt.config.ts`、`src/core/boot.ts`、`src/entrypoints/background/index.ts`、`src/adapters/storage-gateway.ts`、`src/handlers/login-handler.ts`、`src/adapters/pdd-auto-port-adapter.ts` |
| 当前生产环境 | **Windows Server 2012 + 固定 Chrome 109**（已停用 `fingerprint-guard` 插件） |
| 宿主机服务端口 | `127.0.0.1:9911`（由 `main.py` 启动 `server.py` 中的 `ServerThread`） |

---

## 2. 问题根因追溯（为何云主机比本地浏览器更频繁触发短信验证）

长期运行中出现的“云主机每天打开三方网站时偶发要求短信验证，而本地普通浏览器数月不触发”，由 **代码层缺陷** 与 **架构/基础设施层根因** 共同导致。

### 2.1 已于 `af8dd33` 修复的代码层问题

| 问题现象 | 涉及文件与符号 | 根因说明 | `af8dd33` 修复方式 |
| --- | --- | --- | --- |
| 旧 Cookie 倒灌覆盖最新设备凭证 | `server.py`（`_export_cookies`、`_restore_cookies`）、`utils/cookie_store.py` | 原逻辑把持久 Cookie 与 Session Cookie 一并写入 `session_cookies.json`；若用户直接关闭窗口或异常退出导致快照未刷新，下次启动时 `_restore_cookies` 会用旧快照覆盖 `user-data-dir` 中已刷新的持久 Cookie，触发风控 | 拆出 `utils/cookie_store.py`：仅原子导出 Session Cookie；回注前校验快照有效期（`SESSION_COOKIE_MAX_AGE_SECONDS = 86400`），过滤旧文件中的持久 Cookie，跳过浏览器已加载的同名同域同路径 Cookie |
| 全局 DOM 原型链污染 | `server.py`（`Scroller` 导入、`create_driver`） | 启动后通过 `page.add_init_js` 在所有页面注入未使用的 `Element.prototype.YunXi`，留下明显的自动化篡改指纹 | 删除 `DrissionPage._units.scroller.PageScroller` 导入及 `Element.prototype.YunXi` 注入代码 |
| 窗口指纹与 RDP 分辨率冲突 | `server.py`（`create_driver`、`COMMON_ASPECT_RATIOS`） | 先通过 `stable_window_size` 计算固定尺寸，随后又追加 `--start-maximized` 将其覆盖，导致随 RDP 分辨率变化而尺寸波动 | 移除 `--start-maximized`，将 `COMMON_ASPECT_RATIOS` 收敛为 `[16 / 9, 16 / 10]` |
| Windows 下强杀进程导致未落盘丢失 | `server.py`（`close_driver`、`_terminate_browser_by_port`、`cleanup_orphaned_chrome_processes`） | Windows 上 `proc.terminate()` 等价于强杀，且 `BROWSER_EXIT_WAIT_TIMEOUT = 5` 偏短，Chrome Cookies SQLite / LevelDB 来不及完整 flush | 延长退出等待至 `10` 秒，`close_driver` 优先调用 `page.quit(timeout=..., force=False)`（不兼容时回退 `page.quit()`）；`cleanup_orphaned_chrome_processes` 仅针对 `PORT_START`–`PORT_MAX` 端口范围走 `_terminate_browser_by_port` 递进退出 |
| JS 注入格式隐患与滑块匀速机器特征 | `server.py`（`create_driver`、`handle_slider_drissionpage`）、`utils/fingerprint.py`（`compute_slider_step_durations`） | `localStorage` 直接拼接 Python dict；滑块轨迹每步耗时完全均等，易拉高风控评分 | 改用双重 `json.dumps` 序列化注入 `localStorage`；新增 `compute_slider_step_durations` 实现前快后慢非均匀步长与随机微抖动 |
| 无条件定期全量重启与 UI 按钮卡死 | `main.py`（`RESTART_INTERVAL_HOURS`、`read_config_info`、`start_driver`）、`config.example.json` | 默认每 24 小时全量重启所有浏览器实例，人为中断长会话并扩大丢状态风险 | 将 `RESTART_INTERVAL_HOURS` 默认值改为 `0`（禁用无条件定时重启），将 `start_driver` 按钮置灰逻辑后移至渠道/账号校验之后 |

### 2.2 尚未根除的架构与基础设施层根因

即使合并了 `af8dd33`，以下三项结构性根因仍然存在，需通过后续架构迁移解决：

1. **常驻 CDP（Chrome DevTools Protocol）连接特征**
   * 当前 `server.py` 依赖 DrissionPage 以 `--remote-debugging-port` 启动浏览器并全程保持 CDP 会话，通过 `page.run_js` 注入 `localStorage`，并通过遍历标签页 + `target_tab.set.activate()` + `window.postMessage` 发送 `MZ_PLUGIN_CHECK` / `MZ_PLUGIN_LOGOUT`。
   * 调试端口与页面激活切换属于典型自动化行为特征，且在业务扩展内部即可完成页面动作的情况下，宿主机常驻挂载 CDP 属于过度耦合。
2. **Windows Server 2012 + Chrome 109 落入高风险“远古指纹桶”**
   * Chrome 109 发布于 **2023 年 1 月**，是最后一个支持 Windows Server 2012 的版本。
   * 不仅 `User-Agent` / `Sec-CH-UA` 暴露 `Windows NT 6.2/6.3 + Chrome 109`，其底层 **TLS 指纹（JA3/JA4）**（Chrome 110+ 才引入 TLS 扩展随机排列，124+ 引入新密钥交换）、HTTP/2 帧特征及 Web/JS API 集合均停留在 2023 年初。
   * 叠加云主机数据中心 IP，该组合的初始风控基础分天然偏高，轻微波动即容易触及短信验证阈值。
3. **Windows 远程桌面（RDP）断开引起的会话冻结与界面异常**
   * 直接关闭 RDP 窗口会锁定或断开图形桌面会话，导致浏览器渲染降频、屏幕尺寸回落及人工/模拟鼠标操作异常。

---

## 3. 目标架构蓝图（从零设计的四层解耦方案：零常驻 CDP）

核心设计原则：**将“浏览器进程生命周期管理（宿主机）”与“页面内业务自动化（浏览器扩展）”彻底解耦。宿主机不再挂载 CDP，扩展成为一等公民通过本地安全通道与宿主机通信。**

### 3.1 架构总览

```mermaid
flowchart LR
    CP["中心控制面 (Control Plane)\n账号排班 / 扩展包分发 / 实例告警大盘"]
    HA["云主机守护进程 (Host Agent)\n进程拉起与监控 / 本地 Web 控制台 / Win32 SendInput"]
    BR["原生 Edge 或 Chrome 浏览器\n独立 user-data-dir / 无调试端口 (零 CDP)"]
    EXT["浏览器扩展 (Background + Content Script)\n状态机 / recycleTab 内存回收 / 业务自动化"]

    CP <-->|"HTTPS 心跳 / 配置下发 / 告警"| HA
    HA -->|"原生进程启动 / WM_CLOSE 优雅退出"| BR
    HA -.->|"必要时: 互斥锁 + Win32 SendInput"| BR
    EXT <-->|"HTTP 轮询 (Chrome 109) 或 Native Messaging / WS (116+)"| HA
```

### 3.2 四层职责划分

#### 第一层：中心调度与配置后台（Control Plane）
* **替代现状**：替代分散在各云主机的 `config.json`、`ext_path.json`、`cookie_path.json`，以及 `auto-bot/src/core/boot.ts` 中首次启动靠 `prompt()` 手动输入主机名和科室的做法。
* **核心职责**：
  * 统一维护「云主机 ↔ 业务渠道 ↔ 账号 / `loginId` / 科室 ↔ 扩展版本 ↔ 出口代理」绑定关系。
  * 接收各云主机心跳与账号运行态上报（运行中 / 已离线 / 掉登录 / 触发短信验证 / 内存占用），掉登录或风控拦截时统一推送企业微信告警。
  * 托管扩展打包产物与版本清单，支持云主机按版本号自动校验更新。

#### 第二层：云主机本地守护进程（Host Agent）
* **拆分 GUI 与后端服务**：不再将核心调度绑死在 Tkinter GUI 进程（`main.py`）中，改为后台常驻服务（Windows Service 或独立后台守护进程）+ 本地轻量 Web 管理页。
  * 若停留在 Win2012：继续在现有 Python 技术栈演进最稳（去掉 DrissionPage，保留 Flask/FastAPI + `psutil` + `ctypes`/`pywin32`）。
  * 若升级到 Server 2019/2022：可选用 Node.js/TypeScript（与扩展共享类型）或 Go（单二进制低内存）或 Python 3.12+。
* **原生拉起浏览器（零 CDP）**：
  * 直接通过 OS 子进程启动原生 Chrome/Edge，为每个 `account_type` 绑定固定 `--user-data-dir`，**严禁传入 `--remote-debugging-port`**，不注入任何 `add_init_js`。
* **OS 级进程存活与优雅退出**：
  * 使用 `psutil` / Windows PID 树监控浏览器进程是否存活，不再依赖读取 `page.url`。
  * 关闭实例时先向浏览器主窗口发送 Windows 原生 `WM_CLOSE` 消息（等待其自行完成 Cookies SQLite 与 LevelDB 刷盘后退出），仅在长时间僵死时才兜底清理。

#### 第三层：Host Agent ↔ 扩展双向通信协议
取代当前 `server.py` 中的 `window.localStorage.setItem('mz_plugins_account_info', ...)` 注入，以及 `/execute_script` 遍历标签页并 `set.activate()` 后执行 `window.postMessage`。

* **传输通道选型（受 Chrome 版本强约束）**：
  * **Chrome 109 环境（必须遵守）**：MV3 Service Worker 无事件约 30 秒休眠，会频繁断开 WebSocket。应由常驻业务页 Content Script（或由 Background 代理）每 `15~30s` 向本地 Agent 发起轻量 HTTP 轮询（或短长轮询），或使用 **Chrome Native Messaging**。
  * **Chrome 116+ / 现代 Edge 环境**：可采用 **本地 WebSocket（携带启动一次性鉴权 Token）** 或 **Native Messaging**。
* **标准消息流**：
  1. **启动注册与配置拉取**：浏览器打开后，扩展不再靠等 `localStorage`，而是向 Agent 请求当前 Profile 对应的身份与运行参数（`account`、`type`、`login_id`、`host_name`、`department`、`auto_work`、`channel_config`），由扩展写入自身的 `wxt/utils/storage`（即 `chrome.storage.local`）。
  2. **下行控制指令**：Agent 下发 `ONLINE` / `OFFLINE` / `CHECK` / `RECYCLE_TAB` / `UPDATE_CONFIG`。扩展 Background 收到后通过 `chrome.tabs.sendMessage(tabId, ...)` 精准投递给对应标签页，**无需把窗口切到前台或激活 Tab**。
  3. **上行状态与协同请求**：扩展上报心跳、登录失效（`LOGIN_EXPIRED`）、滑块/人工介入请求（`NEED_SLIDER` / `NEED_SMS_VERIFY`）。

#### 第四层：长跑稳态、可信输入与多扩展收敛
* **以“标签页回收（`recycleTab`）”取代“重启浏览器”**：
  * 将 `auto-bot/src/entrypoints/background/index.ts` 已实现的 `recycleTab` 机制（同一窗口创建新 Tab → 等待加载完成 → 关闭旧 Tab）推广为所有渠道扩展的通用能力。
  * 定期在业务空闲间隙重建渲染进程以释放内存，**浏览器主进程长期保持不关**，Session Cookie 自然延续，彻底淘汰 `session_cookies.json` 导出/回注补丁。
* **系统级可信输入（按需）**：
  * 页面内 JS 模拟点击无法伪造 `isTrusted: true`。极少数必须模拟真实鼠标拖动（如滑块）的场景，改为：扩展计算元素在屏幕上的绝对坐标并请求 Agent → Agent 获取全局互斥锁（防止多窗口争抢前台焦点）→ 置顶目标窗口 → 调用 Windows 原生 **`SendInput`** API 执行带加减速与微抖动的鼠标拖动，全程依然零 CDP。
* **网络与账号隔离（按需）**：
  * 避免单机过高密度并发同一平台；必要时按 Profile 绑定独立静态出口代理。
* **多扩展工程收敛**：
  * 将现有分散的拼多多、阿里、京东、天猫、美团、抖音扩展工程统一为 **pnpm Monorepo**，抽离共享包（例如 `packages/bot-runtime`），统一承载 Agent 通信客户端、上下线状态机、`recycleTab`、掉登录告警与诊断框架。

---

## 4. 环境约束对比与强制避坑清单（Do NOT）

后续 Agent 在读取本仓库与 `auto-bot` 代码做技术决策时，必须先核对目标运行环境属于左侧还是右侧：

### 4.1 两个运行环境的关键差异对照

| 维度 | 当前环境：Windows Server 2012 + Chrome 109 | 目标环境：Windows Server 2019/2022 + Chrome/Edge 130+ |
| --- | --- | --- |
| **风控基础分（TLS / JA3 / UA）** | 极差：2023 年初老旧指纹桶，逼近风控阈值 | 正常：与主流桌面用户指纹桶一致，大幅降低短信验证概率 |
| **扩展加载方式** | 原生支持命令行 `--load-extension`（未受 Chrome 137+ 限制） | Chrome 137+ 已禁止命令行 `--load-extension` 加载常规扩展，需通过企业组策略注册表 `ExtensionInstallForcelist` + 内网 `.crx` / `update.xml` 自动安装（或使用兼容策略的 Edge） |
| **MV3 Service Worker 保活** | Chrome 109 在无事件 ~30s 后休眠，**不可依赖常驻 WebSocket**；需用 Content Script HTTP 轮询或 Native Messaging | Chrome 116+ 已修复活跃 WebSocket 保活，可直接使用 WebSocket 或 Native Messaging |
| **RDP 断连与分辨率锁** | **不支持 IddCx 虚拟显示器**；断开 RDP 必须使用 `tscon` 退回控制台会话或使用 VNC / ToDesk | 支持安装 IddCx 虚拟显示器驱动（锁定固定分辨率如 1920×1080），断连不影响桌面渲染 |
| **Cookie 加密机制** | 无 v20 App-Bound Encryption，`user-data-dir` 迁移最简单 | Chrome 127+ 引入 v20 App-Bound Encryption（绑定可执行文件路径与本机系统服务），跨机迁移老 Profile 会导致加密 Cookie 失效（首次需重登） |
| **Agent 运行时支持** | 受 Win2012 限制（Go ≤ 1.20、Python 官方 ≤ 3.8），建议沿用当前 Python 环境演进 | 支持现代 Python 3.12+、Node.js LTS、现代 Go，选择无限制 |

### 4.2 强制避坑清单（Do NOT）

1. **严禁在 Chrome 109 上伪造新版 Chrome User-Agent**
   * 底层 TLS（JA3/JA4）、HTTP/2 与 JS 引擎特征仍是 109，强行改高版本 UA 会形成指纹矛盾（Fingerprint Mismatch），比直接报 Chrome 109 更易触发强验证。
2. **严禁启用会每次生成随机噪点的反指纹扩展**
   * 例如已经停用的 `fingerprint-guard`；本地真实设备硬件指纹长期恒定，随机化指纹等于向平台宣告“每次都换新设备”。
3. **严禁将持久 Cookie 从外部快照写回并覆盖 `user-data-dir`**
   * 已在 `utils/cookie_store.py` 修复，任何迁移实现都不得恢复全量覆盖逻辑。
4. **严禁直接强杀正在运行的 Chrome 进程**
   * Windows 上 `proc.terminate()` / `proc.kill()` 会直接终止进程并丢失未落盘的 Cookies / LocalStorage；必须先温和关闭（`WM_CLOSE`）并等待进程自行退出。
5. **不要为了“解决短信验证”去盲目升级 DrissionPage 5.0**
   * DrissionPage 5.0 目前仍处于 beta 阶段且移除了 `ChromiumPage`，升级本身既不消除 CDP 特征，也不改变 Win2012 + Chrome 109 指纹；正确方向是 **逐步移除常驻 CDP**。

---

## 5. 分阶段可执行迁移计划

### Phase 0：当前基线验收与环境止血（无需大改代码）

* **操作项**：
  1. 部署已包含 commit `af8dd33` 的版本到 Windows Server 2012 生产机。
  2. 核查生产机 `config.json`：确认已清空 `"fingerprint-guard"`，且 `"restart_interval_hours"` 设为 `0`（或省略以使用默认 `0`）。
  3. 规范云主机远程运维断开方式：编写管理员 `.bat` 脚本代替直接点击 RDP 关闭按钮，防止会话锁屏或分辨率变化：
     ```bat
     @echo off
     for /f "skip=1 tokens=3" %%s in ('query user %USERNAME%') do tscon %%s /dest:console
     ```
* **观测与验收标准**：连续观测 1~2 周，统计各渠道触发短信验证频率相比改造前的下降幅度。

### Phase 1：去常驻 CDP（原生拉起浏览器 + 扩展主动轮询通信）

* **目标**：去掉 `server.py` 对 `ChromiumPage`（常驻调试端口）和 `run_js` 注入的依赖，在保持 Win2012 + Chrome 109 兼容的前提下让浏览器对外表现完全等同普通人工打开。
* **宿主机改造（`click` 仓库）**：
  1. 在 `server.py` 新增原生进程管理模块（替代 `ChromiumPage(options)`）：
     * 使用 `subprocess.Popen` 拉起 `chrome.exe`，携带 `--user-data-dir=...`、`--window-size=...`、`--no-first-run`、`--no-default-browser-check`、`--load-extension=...`（注意：**不传 `--remote-debugging-port`**），直接传入目标 URL。
     * 记录进程 PID 与创建参数，存活检测改为检查主进程及其子进程是否存在。
     * 关闭实例改为向关联窗口句柄发送 Win32 `WM_CLOSE`，等待退出（超长超时后才兜底）。
  2. 新增扩展轮询/注册接口（挂在现有 `127.0.0.1:9911` 服务下，带本地鉴权头或一次性启动参数识别）：
     * `POST /agent/register`：扩展启动时上报自身标识（如基于引导 URL query 或预置标识），拉取 `account`、`type`、`login_id`、`host_name`、`department` 与初始 `auto_work` 状态。
     * `GET /agent/poll`：扩展每 15~30s 拉取待执行指令（`ONLINE`、`OFFLINE`、`CHECK`、`RECYCLE_TAB`），替代 `/execute_script` + `window.postMessage`。
     * `POST /agent/report`：扩展上报心跳、掉登录、待人工验证或需要滑块辅助事件。
* **扩展改造（`auto-bot` 及其他渠道扩展）**：
  1. 移除对 `window.localStorage` 中 `mz_plugins_account_info` 的硬依赖与 `boot.ts` 中的 `prompt()` 弹窗，优先从本地 Agent 接口拉取配置写入 `wxt/utils/storage`（过渡期保留向后兼容降级）。
  2. 扩展内部收到指令后，直接调度 `Engine` 启停与状态切换，并在收到 `MZ_PLUGIN_LOGOUT` 类信号时自己执行保活操作。
* **验收标准**：Chrome 启动参数中不再出现 `--remote-debugging-port`；上下线切换不再激活或抢占浏览器窗口焦点；进程关闭后 `user-data-dir` Cookies 完整保留。

### Phase 2：长跑稳态与可信输入（全渠道 `recycleTab` + Win32 `SendInput`）

* **目标**：彻底清除 `DrissionPage` 依赖与 `session_cookies.json` 临时补丁。
* **关键任务**：
  1. 将 `auto-bot/src/entrypoints/background/index.ts` 的 `recycleTab`（创建新 Tab 加载就绪后关闭旧 Tab）抽取为通用模块，所有渠道扩展按空闲周期自动回收页面内存。
  2. 禁用一切整浏览器定期重启逻辑，移除 `utils/cookie_store.py` 导出/回注链路（仅靠原生浏览器生命周期维持长连接和登录态）。
  3. 对仍需要滑块/硬件点击的渠道，改造 `/simulate_slider` 与 `/simulate_click`：
     * 扩展计算目标元素屏幕矩形（结合 `window.screenX`/`screenY` 与 `devicePixelRatio`）上报 Agent。
     * Agent 使用线程互斥锁保证同一时间只有一个实例占用鼠标，置顶对应浏览器窗口，调用 Win32 `SendInput` 结合 `compute_slider_step_durations` 完成拟人拖动。
  4. 从 `requirements.txt` 移除 `DrissionPage`。
* **验收标准**：连续运行 7 天以上不重启浏览器主进程，内存稳定在阈值内，且 `requirements.txt` 不再依赖浏览器自动化框架。

### Phase 3：基础设施升级与中心化运维

* **目标**：彻底解决 Windows Server 2012 + Chrome 109 的远古指纹桶限制与单机运维瓶颈。
* **关键任务**：
  1. **系统与浏览器升级**：迁移云主机至 **Windows Server 2019 / 2022** + 最新稳定版 **Edge / Chrome**。
     * 配合安装固定分辨率虚拟显示器（如 1920×1080）。
     * 若使用现代 Chrome（137+），切换为 **Windows 组策略 `ExtensionInstallForcelist` + 内网自托管 `.crx`/`update.xml`** 部署扩展；或选用支持相应扩展策略的 Edge。
     * 注意首次迁移时由于 Chrome 127+ App-Bound Cookie 加密与新环境指纹变化，每个账号需按预期完成一次正常人工登录以建立新设备信任。
  2. **中心化控制面落地**：将 `config.json`、渠道排班、扩展包分发、机器/账号健康监控收拢至中心后台，支持按账号配置独立静态代理。
  3. **扩展 Monorepo 化**：将 `auto-bot` 与其余渠道扩展收敛为 pnpm Monorepo，抽取统一通信、状态机、登录监控与 `recycleTab` 运行时包。

---

## 6. 后续 Agent 接手执行检查清单

在开始执行任何迁移任务前，Agent 必须先与用户确认或从现场核查以下 5 项前置条件：

1. **当前环境核查**：目标机器是否仍为 **Windows Server 2012 + Chrome 109**，还是已经升级为 Server 2019/2022 与新版 Chrome/Edge？（直接决定采用轮询还是 WebSocket、采用 `--load-extension` 还是组策略安装。）
2. **当前迁移阶段**：明确本次任务要实施 **Phase 1**、**Phase 2** 还是 **Phase 3**，避免一次性跨多阶段修改导致生产停机。
3. **涉及扩展范围**：除了 `auto-bot`（拼多多全职开方），同步改造哪些其他渠道扩展仓库（阿里、京东、天猫、美团、抖音）及其 Manifest 版本（MV2/MV3）。
4. **生产配置现状**：核对目标机器当前 `config.json` 启用了哪些渠道（`auto: true/false`）、是否仍有滑块处理需求（是否还调用 `/simulate_slider`）。
5. **验证方式**：按项目约定补齐单元测试，并在修改后说明实际执行的检查命令与适用边界；涉及原生 Windows API 或浏览器运行时的改动，必须在对应 Windows 环境下完成实机启动、上下线切换与关闭重启后登录态留存验证。
