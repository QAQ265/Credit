# Credit Checkin —— 多平台每日自动签到 / 网页签到工具（WorkBuddy / Trae / Qoder / 自定义网站）

> **项目来源与修改声明**
>
> 本仓库 [QAQ265/Credit](https://github.com/QAQ265/Credit) 基于 [tuxinlab/credit-checkin](https://github.com/tuxinlab/credit-checkin)（MIT 协议）修改而来，原项目版权、核心架构与多平台签到能力归原作者所有。
>
> 本分支主要改动：新增 **「网页签到（自定义网站）」**；**关闭面板页面约 3 秒后自动停止服务**（exe 不再后台常驻）；面板 GitHub 链接与页脚署名、版本更新检查改为本仓库；补充启动、开机启动、自动签到与网页签到文档；修复 `.bat` 换行导致的启动乱码。

一个开源的**每日自动签到 / 打卡工具**：统一管理 **WorkBuddy / Trae / Qoder** 的国内版（`cn`）与国际版（`global`）每日签到领积分，并支持在面板里自行添加任意网站做**网页签到**（自定义网站签到）。提供 **本地 Web 面板**与**命令行**两种用法，支持 Windows 每日定时自动签到、开机启动、模拟运行、历史记录与额度查询。Python 3.9+ 即可运行，**仅依赖标准库，无需 pip install**。

> **搜索关键词 / Keywords**：每日签到、自动签到、签到脚本、网页签到、自定义网站签到、点击签到、自动打卡、积分领取、WorkBuddy 签到、WorkBuddy 每日积分、Trae 签到、Trae Credits、Qoder 签到、Qoder Credits、Windows 定时任务、Python 签到工具、daily check-in、auto check-in、web check-in、sign-in bot。

> **免责声明**：仅限个人学习与自动化实践，非商业用途，与各平台厂商无关联。签到接口来自社区逆向或网页抓包、并非官方 API，请仅用于自己的账号并自行评估风险。

---

## 平台支持

| 平台 / 版本            | 状态    | 说明                                          |
| ------------------ | ----- | ------------------------------------------- |
| WorkBuddy 国内版     | ✅ 可用  | `checkin-activity-status` → `daily-checkin` |
| Trae 国内版          | ✅ 可用  | `checkin_credits/status` → `claim`，需要 16 位设备号 |
| Qoder 国内版         | ✅ 可用  | 活动列表 → `campaigns/{id}/claim`               |
| Qoder 国际版         | ✅ 可用  | 同上（`openapi.qoder.sh`），需要 PAT 或本机登录态        |
| 网页签到（自定义网站）        | ✅ 可用  | 面板添加网站地址、登录/签到接口 cURL 与账号密码，自动登录并签到        |
| WorkBuddy 国际版     | ⛔ 已禁用 | 无手动领取入口，每日活跃奖励按使用自动发放                      |
| Trae 国际版          | ⛔ 已禁用 | 没有每日签到活动                                    |

被禁用的版本在代码中强制不执行，即使在配置里手动改成 `enabled: true` 也不会运行。

> **Qoder 签到资格**：自 **2026-11-19 10:00** 起每日 100 通用 Credits 仅面向 Pro 试用期及 Lite / Pro / Pro+ / Ultra 付费订阅用户，**体验版不再开放领取**；免费体验版提示"没有可领取活动"属于平台限制，并非工具故障。

---

## 快速开始

### 1. 下载 exe 双击启动（推荐，无需 Python）

1. 打开 [Releases 发布页](https://github.com/QAQ265/Credit/releases/latest)，下载最新版 exe（当前为 **`CreditCheckin-0.1.14.exe`**，带版本号，手动下载推荐；`CreditCheckin.exe` 是固定名，内容相同，供程序内一键更新使用）。
2. 把 exe 放到任意文件夹（建议桌面或自建目录，不要放 `C:\Program Files`），**双击打开**；浏览器会自动弹出面板 `http://127.0.0.1:8765`（没弹出就手动打开这个地址）。
3. 按下方「在面板里配置」添加账号、配置凭据，先点 **模拟运行** 或直接 **立即签到**，最后点 **开启每日自动签到**。
4. **关闭浏览器面板页面约 3 秒后，exe 会自动退出**，不再后台常驻；刷新页面不会误退出。
5. 数据保存在 `%LOCALAPPDATA%\CreditCheckin\`（含 `config.json`、`data\`、`logs\`），与 exe 放在哪里无关；首次启动会自动生成空白配置（默认带 6 个 WorkBuddy/Trae/Qoder 占位账号，不用可在面板里删掉）。

> 想自己构建单文件 exe：在装有 Python 3.9+ 的 Windows 机器上运行 `build.bat`（自动安装 PyInstaller），产物在 `dist\CreditCheckin.exe`。被计划任务以 `--run` 调用时则静默签到一次。

### 2. 在面板里配置

1. **账号配置 → 添加账号**：选平台/版本、填备注名，账号 ID 自动分配（如 `qoder-gl-01`）。
2. **配置凭据**：WorkBuddy / Trae / Qoder 支持「自动获取本机凭据」，Qoder 还支持「设备授权登录」；也可手动粘贴 token。网页签到在「+ 添加网页签到」里配置网站，再到「配置凭据」填网站账号密码。
3. **立即签到**（或先点 **模拟运行**，不发真实请求、不写库）。
4. **每日自动签到**：设置时间后点「开启每日自动签到」。

### 3. 源码启动（开发 / 自定义）

需要本机装有 **Python 3.9+**（仅标准库，无需 `pip install`）。

```bash
git clone https://github.com/QAQ265/Credit.git
cd Credit

python --version              # 需 3.9+
python -m checkin init        # 生成 config.json + data/ logs/ 目录（首次必做）
```

启动面板：

- **Windows**：直接双击 `start.bat`，会自动探测 Python、启动本地服务并打开浏览器；关掉命令行窗口即停止。
- **手动命令**（任意系统）：

```bash
python -m checkin web                 # 启动并自动打开 http://127.0.0.1:8765
python -m checkin web --restart       # 端口被旧面板占用时，先结束旧面板进程
python -m checkin web --port 9000 --no-browser
```

> 双击 `start.bat` 若出现 `'t' 不是内部或外部命令`、`'http:' 不是内部或外部命令` 或中文乱码，说明它被存成了 LF 换行（cmd 只认 CRLF）。用编辑器把 `start.bat`、`build.bat` 另存为 CRLF 即可，或直接执行 `python -m checkin web --restart`。
>
> 若提示「Failed to start. Check config.json exists: python -m checkin init」，说明还没执行 `python -m checkin init`。
>
> **关闭页面即退出服务**：面板页面每 1.5 秒向后端发一次心跳；关闭浏览器标签页（离开面板页面）约 3 秒后，后台服务会自动退出。刷新页面不会误退出；用 `--no-browser` 启动且从未打开页面时服务会保持运行。

### 4. 纯命令行（可选）

```bash
python -m checkin validate            # 校验配置与契约
python -m checkin doctor              # 查看脱敏后的环境与账号概览
python -m checkin probe               # 探测本机凭据 / 环境变量（脱敏）
python -m checkin run --simulate      # 模拟跑通流程（不发真实请求、不写库）
python -m checkin run                 # 真实签到
python -m checkin status              # 查看今日状态
python -m checkin history --limit 20  # 查看历史
```

网页签到也可单独模拟/执行：

```bash
python -m checkin run --simulate --force --platform web --version cn
python -m checkin run --platform web --version cn
```

### 版本更新检查

面板右上角版本徽章会检查本仓库 Releases（`checkin/updater.py` 中 `GITHUB_REPO = "QAQ265/Credit"`）。只检查、不后台静默替换，须用户点击确认；检查失败或暂无 Release 时静默忽略，不影响签到。本分支不再使用上游自建更新源（`UPDATE_BASE_URL` 默认为空），需要时可自行用环境变量 `CREDIT_CHECKIN_UPDATE_BASE` 或 `config.json` 的 `update.base_url` 配置。

---

## 网页签到（自定义网站）

无需改代码或契约文件，直接在面板里添加任意支持网页登录的网站，用账号密码自动登录并调用网站签到接口。网页签到账号与内置平台共用计划、重试、按日去重、历史记录与每日自动签到。

### 1. 添加网站

1. 打开面板 → **账号配置** → 点 **「+ 添加网页签到」**（或「添加账号」平台下拉选「网页签到（自定义网站）」）。
2. 填 **网站地址**（如 `https://example.com`）和可选的网站名称（留空默认用域名）。
3. 配置 **登录接口**（用账号密码换取会话）：
   - 浏览器登录该网站 → 按 `F12` → **Network**（勾选 Preserve log）；
   - 退出再重新登录，找到提交账号密码的请求（路径通常含 `login` / `signin`）；
   - 右键请求 → **复制 → 以 cURL 格式复制**（bash 或 cmd 格式均可）；
   - 粘贴到「登录接口」文本框，点 **「解析登录接口」**；
   - 解析成功后会显示方法、URL、请求体字段，并在下方出现「用户名字段 / 密码字段」下拉框（自动猜测，可手动改），确认对应账号和密码。
4. 配置 **签到接口**：回到网站点一次签到按钮，在 Network 里找到该请求并复制为 cURL，粘贴到「签到接口」文本框，点 **「解析签到接口」**。
5. （可选）展开 **「响应判定关键词」** 调整：
   - **已签关键词**（默认 `已签到, 已领取, 已打卡, 今日已签, 已经签到, 重复签到`）：响应命中任意一个即记为「今日已签」；
   - **失败关键词**（默认 `失败, 错误, 未登录, 请登录, 请先登录, 验证码`）：命中即失败且不重试；
   - **成功关键词**（默认留空）：留空表示 HTTP 2xx 且未命中上面两类即成功；填了则响应必须命中其中一个；
   - 多个关键词用逗号（中英文均可）分隔。
6. 点 **「添加」**，自动生成账号 ID（如 `web-cn-01`），表格中显示「网页签到」和网站地址。

> 浏览器 cURL 里的 `Cookie`、`Content-Length`、`Host`、`Accept-Encoding` 等环境头会被自动忽略（程序会用你保存的账号密码重新登录拿新会话）。
>
> **限制**：登录接口请求体必须是**表单**或 **JSON 键值**，才能把账号、密码字段替换为占位符；需要图形/短信验证码、密码前端加密或额外 CSRF 多步校验的站点暂不支持仅靠 cURL 自动登录。

### 2. 填写网站账号密码

在该账号行点 **「配置凭据」**，填写 **网站账号**（邮箱 / 用户名 / 手机号）和 **网站密码**，保存即可。密码经 Windows DPAPI 加密存入 `data/vault.json`（非 Windows 为明文并提示），**不会明文写入 `config.json`，页面不回显**；配置中登录请求体对应字段只保存 `${username}` / `${password}` 占位符。保存后表格「真实账号（绑定）」列显示该网站账号；修改密码需重新输入账号和密码。

### 3. 测试、执行与编辑

- **验证**：只调用登录接口检查账号密码，不触发签到。
- **模拟运行**：走流程但不发真实请求、不写库。
- **立即签到**：按「登录 → 签到」真实执行（登录响应的 `Set-Cookie` 自动带入 CookieJar，签到请求复用同一会话），结果写入历史；历史筛选里有「网页签到」。
- **编辑网站**：可改网站名称/地址、调整判定关键词，或粘贴新 cURL 替换登录/签到接口（**留空表示保持原接口不变**）。
- **每日自动签到**：启用后自动纳入「开启每日自动签到」，无需额外配置。

### 4. 判定逻辑

1. 登录/签到请求 HTTP 非 2xx → 失败（401/403 提示检查账号密码或登录状态；5xx 与网络异常按原机制重试）；
2. 签到响应命中「已签关键词」→ 今日已签（`already`）；
3. 命中「失败关键词」→ 失败且不重试；
4. 配置了「成功关键词」但未命中 → 失败并提示调整关键词；
5. 其余 HTTP 2xx → 成功（`success`）。

登录失败（密码错误、命中失败关键词）属确定性失败，不会白等重试。历史与尝试日志保留脱敏后的响应，方便排查并调整关键词。cURL 解析在本地后端完成，`/api/curl/parse` 只回传方法、URL、字段名等摘要，不回传请求体。

---

## 开机启动与每日自动签到

> 两者独立：**每日自动签到**由 Windows 计划任务负责，到点静默运行，不需要面板开着；**开机启动**只是让你登录后自动看到面板，可选。

### 开机启动面板（可选）

**方式 1：启动文件夹（最简单）**

按 `Win + R` 输入 `shell:startup` 回车，把 `start.bat`（或 exe）的快捷方式放进打开的文件夹，下次登录 Windows 会自动启动面板并打开浏览器。

> 不想每次登录都弹浏览器：复制 `start.bat`，把最后一行改为 `python -m checkin web --port %PORT% --restart --no-browser`，让启动文件夹指向它。用 exe 时，把快捷方式的目标改成 `CreditCheckin.exe web --restart --no-browser`（双击无参数会打开浏览器）。

也可用 PowerShell 一键创建快捷方式（路径改成实际目录）：

```powershell
$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut("$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\CreditCheckinPanel.lnk")
$lnk.TargetPath = "D:\你的路径\Credit\start.bat"
$lnk.WorkingDirectory = "D:\你的路径\Credit"
$lnk.Save()
```

**方式 2：任务计划程序（登录时触发）**

```powershell
schtasks /Create /TN "CreditCheckinPanel" /TR "\"D:\你的路径\Credit\start.bat\"" /SC ONLOGON /RL LIMITED
```

提示拒绝访问（0x80070005）时用管理员终端执行，或改用方式 1。取消自启：删掉启动文件夹里的快捷方式，或执行 `schtasks /Delete /TN "CreditCheckinPanel" /F`。

### 每日自动签到

在「账号配置 → 每日自动签到」里：

- **每天时间**：主触发时间，默认 `10:20`；**兜底时间**：默认 `15:00`，到点没签成再试一次（清空则只跑主时间一次）。
- 点 **「开启每日自动签到」** 注册/更新 Windows 计划任务 `CreditCheckinDaily`；「关闭」即卸载。面板显示任务状态、上次与下次运行时间。
- 源码模式任务执行 `python -m checkin run`，exe 模式执行 `CreditCheckin.exe --run`；所有启用账号（含网页签到）每天各签一次，当天已成功/已签的自动跳过。
- 任务带 `StartWhenAvailable`（到点时关机/睡眠，开机登录后当天补跑）、允许电池供电、切电池不中断、失败重启等设置；**不跨天补签**。
- 若提示 **拒绝访问（0x80070005）**，右键 `start.bat` 或 exe 选「以管理员身份运行」后再点开启。

其他方式：`python -m checkin schedule --interval-minutes 30`（守护模式，仅在 `checkin_window` 09:00–12:00 内执行）、`scripts/install_windows.ps1` 或 crontab。

---

## 凭据与安全

- 凭据优先级：**环境变量 / 行内凭据 → 本地保险库 `data/vault.json` → 本机客户端登录态**。对应环境变量存在时会盖过面板保存的凭据。
- 仓库不含任何凭据；`config.json`、`data/`、`logs/` 均已在 `.gitignore` 排除。
- token / 网页签到密码用 Windows DPAPI 加密，仅当前用户可解密；日志、历史、漂移样本与 API 返回统一脱敏。
- 网页签到配置只保存 `${username}` / `${password}` 占位符；概览、`probe`、日志均不显示密码掩码片段。
- 面板只监听 `127.0.0.1`，页面零外部资源；不要伪造设备标识或绕过平台风控。

---

## 命令参考

| 命令 | 作用 |
| --- | --- |
| `init [--force]` | 生成配置模板 |
| `validate` | 校验配置与契约 |
| `doctor` | 脱敏环境与账号概览 |
| `plan` | 查看当天签到计划 |
| `run [--date] [--platform] [--version] [--account-id] [--simulate] [--force] [--allow-local-decrypt]` | 执行签到（默认跳过已完成任务） |
| `status` / `history` / `errors` / `drifts` | 查询当日状态 / 历史 / 失败日志 / 契约漂移 |
| `contracts` | 已加载契约清单 |
| `probe [--allow-local-decrypt]` | 探测本机凭据与环境变量（脱敏） |
| `web [--port] [--no-browser] [--restart] [--simulate]` | 启动本地 Web 面板 |
| `schedule [--interval-minutes] [--simulate]` | 守护模式，仅在签到窗口内执行 |

全局参数 `--config <path>` 指定配置文件；环境变量 `CHECKIN_HOME` 指定项目根目录。更多配置项与契约格式见 [config/README.md](config/README.md)、[contracts/README.md](contracts/README.md)。

---

## 测试

```bash
python -m unittest discover -s tests -v
```

当前 207 个测试全部通过，覆盖契约解析与判定、HTTP 状态码防护、计划去重、重试/漂移/令牌续期、并发锁、凭据自动获取、额度查询、Web API、定时任务注册，以及网页签到的 cURL 解析、配置校验、适配器判定与 Web API 流程。

---

## 来源与许可证

- 本分支基于 [tuxinlab/credit-checkin](https://github.com/tuxinlab/credit-checkin) 修改，当前仓库：[QAQ265/Credit](https://github.com/QAQ265/Credit)。上游架构参考了 `88lin/workbuddy-auto-signin`、`liubinne/workbuddy-free-credits`、`crush1994/Trae-AutoCheckin`、`luoleiyong/TraeAutoCheckin`、`L0NE-6/Qoder-Daily`、`spirodelazz/ide-daily-checkin`。
- MIT 许可证，详见 [LICENSE](LICENSE)。仅限个人学习与自动化实践使用，使用本工具可能违反相关服务条款，后果由使用者自行承担。
