# Credit Checkin —— 多平台每日自动签到 / 网页签到工具

> **来源**：本仓库 [QAQ265/Credit](https://github.com/QAQ265/Credit) 基于 [tuxinlab/credit-checkin](https://github.com/tuxinlab/credit-checkin)（MIT）修改，原项目版权与核心能力归原作者。本分支新增「网页签到（自定义网站）」和「关闭页面自动停止服务」，面板链接与更新检查指向本仓库。

统一管理 **WorkBuddy / Trae / Qoder** 每日签到领积分，并可在面板里添加任意网站做**网页签到**。提供本地 Web 面板与命令行，Python 3.9+、仅标准库。

> 关键词：每日签到、自动签到、网页签到、自定义网站签到、积分领取、WorkBuddy / Trae / Qoder 签到、daily check-in、auto check-in。
>
> 免责声明：仅限个人学习与自动化实践，请只用于自己的账号并自行评估风险。

## 支持平台

| 平台 / 版本 | 状态 | 说明 |
| --- | --- | --- |
| WorkBuddy 国内版 | ✅ | 每日签到领积分 |
| Trae 国内版 | ✅ | 需要 16 位设备号 |
| Qoder 国内版 / 国际版 | ✅ | 活动列表 → 领取；国际版需要 PAT 或本机登录态 |
| 网页签到（自定义网站） | ✅ | 面板添加网站、登录/签到接口 cURL 与账号密码 |
| WorkBuddy 国际版 / Trae 国际版 | ⛔ | 没有可手动领取的签到活动，代码强制禁用 |

> Qoder 自 2026-11-19 起每日 100 Credits 仅面向 Pro 试用期及付费订阅用户，免费体验版提示「没有可领取活动」属于平台限制。

## 快速开始

### 推荐：下载 exe 双击启动（无需 Python）

1. 到 [Releases 发布页](https://github.com/QAQ265/Credit/releases/latest) 下载最新版 exe（当前 `CreditCheckin-0.1.15.exe`；`CreditCheckin.exe` 是固定名，供程序内一键更新）。
2. 放到任意文件夹（不要放 `C:\Program Files`）双击，浏览器会弹出面板 `http://127.0.0.1:8765`。
3. 按下面「在面板里配置」添加账号与凭据，点「模拟运行」或「立即签到」，再点「开启每日自动签到」。
4. **关闭面板页面约 3 秒后 exe 自动退出**，不再后台常驻（刷新页面不会误退出）。
5. 数据保存在 `%LOCALAPPDATA%\CreditCheckin\`，与 exe 位置无关；首次启动会生成空白配置（带 6 个占位账号，可删）。

### 在面板里配置

1. **账号配置 → 添加账号**：选平台/版本、填备注名，账号 ID 自动分配。
2. **配置凭据**：WorkBuddy / Trae / Qoder 可「自动获取本机凭据」，Qoder 还支持「设备授权登录」，也可手动粘贴 token；网页签到填网站账号密码。
3. **立即签到**（或先点 **模拟运行**，不发真实请求、不写库）。
4. **每日自动签到**：设置时间后点「开启每日自动签到」。

### 源码启动（可选，开发 / 自定义）

```bash
git clone https://github.com/QAQ265/Credit.git && cd Credit
python -m checkin init          # 生成 config.json + data/ logs/（首次必做）
python -m checkin web --restart # 启动面板；也可直接双击 start.bat
```

> `start.bat` 若报 `'t' 不是内部或外部命令` 或中文乱码，说明换行被存成了 LF，用编辑器另存为 CRLF，或直接执行上面的命令。
>
> 面板关闭页面约 3 秒后服务自动退出；`--no-browser` 启动且从未打开页面时会一直运行。

## 网页签到（自定义网站）

无需改代码，在面板里添加任意支持网页登录的网站，用账号密码自动登录并调用签到接口；与内置平台共用重试、按日去重、历史和每日自动签到。

1. **账号配置 → 「+ 添加网页签到」**，填网站地址。
2. **登录接口**：浏览器登录该网站 → `F12` → Network → 重新登录，找到提交账号密码的请求 → 右键「复制 → 以 cURL 格式复制」→ 粘贴并点「解析登录接口」，确认自动识别的用户名/密码字段。
3. **签到接口**：在网页点一次签到按钮，同样复制该请求的 cURL，粘贴并点「解析签到接口」。
4. （可选）调整「响应判定关键词」：已签默认 `已签到, 已领取, 已打卡, 今日已签, 已经签到, 重复签到`；失败默认 `失败, 错误, 未登录, 请登录, 请先登录, 验证码`；成功关键词留空表示 HTTP 2xx 且未命中前两类即成功。
5. 点「添加」后在「配置凭据」填网站账号和密码（DPAPI 加密保存，不写入 `config.json`，页面不回显）。
6. 「验证」只测登录、「模拟运行」不发真实请求、「立即签到」真实执行；「编辑网站」可改地址/关键词或粘贴新 cURL 替换接口（留空保持不变）。

判定顺序：HTTP 非 2xx → 失败；命中已签关键词 → 今日已签；命中失败关键词 → 失败且不重试；配置了成功关键词则必须命中；其余 2xx → 成功。

> 限制：登录请求体必须是表单或 JSON 键值；带验证码、密码前端加密或额外 CSRF 多步校验的站点暂不支持。浏览器 cURL 里的 Cookie 会被忽略，程序会重新登录获取会话。

## 开机启动与每日自动签到

两者独立：自动签到由 Windows 计划任务按天运行，不需要面板开着；开机启动只是登录后自动打开面板，可选。

- **开机启动面板**：按 `Win + R` 输入 `shell:startup`，把 `start.bat` 或 exe 的快捷方式放进去。不想弹浏览器就用 `CreditCheckin.exe web --restart --no-browser`（或改 `start.bat` 最后一行加 `--no-browser`）。
- **每日自动签到**：「账号配置 → 每日自动签到」设置主时间（默认 `10:20`）与兜底时间（默认 `15:00`），点「开启每日自动签到」注册计划任务 `CreditCheckinDaily`；到点时关机/睡眠会在开机后当天补跑，**不跨天补签**。提示拒绝访问（0x80070005）时以管理员身份运行后再开启。
- 其他方式：`python -m checkin schedule --interval-minutes 30`（守护模式）、`scripts/install_windows.ps1` 或 crontab。

## 凭据与安全

- 优先级：环境变量 / 行内凭据 → 本地保险库 `data/vault.json` → 本机客户端登录态。
- token 与网页签到密码用 Windows DPAPI 加密；网页签到配置只保存 `${username}` / `${password}` 占位符；日志、历史与 API 返回统一脱敏。
- 仓库不含凭据（`config.json`、`data/`、`logs/` 已被 `.gitignore` 排除）；面板只监听 `127.0.0.1`。
- 面板右上角版本徽章会检查本仓库 Releases，只检查、不静默替换，须用户点击确认。

## 常用命令

| 命令 | 作用 |
| --- | --- |
| `init` | 生成配置模板 |
| `validate` / `doctor` / `probe` | 校验配置 / 环境概览 / 探测本机凭据（脱敏） |
| `run [--simulate] [--force] [--platform] [--version]` | 执行签到（网页签到：`--platform web --version cn`） |
| `status` / `history` / `errors` / `drifts` | 当日状态 / 历史 / 失败日志 / 契约漂移 |
| `web [--port] [--restart] [--no-browser]` | 启动本地面板 |
| `schedule [--interval-minutes]` | 守护模式，仅在签到窗口内执行 |

## 测试

```bash
python -m unittest discover -s tests -v   # 当前 207 个测试全部通过
```

## 来源与许可证

基于 [tuxinlab/credit-checkin](https://github.com/tuxinlab/credit-checkin) 修改，当前仓库 [QAQ265/Credit](https://github.com/QAQ265/Credit)。MIT 许可证，详见 [LICENSE](LICENSE)；仅限个人学习与自动化实践，后果自负。
