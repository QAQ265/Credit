# Credit Checkin（网页签到增强版）

> **项目来源与修改声明**
>
> 本仓库 [QAQ265/Credit](https://github.com/QAQ265/Credit) 是基于 [tuxinlab/credit-checkin](https://github.com/tuxinlab/credit-checkin)（MIT 协议）修改而来的分支，原项目的版权、核心架构与多平台签到能力归原作者所有。
>
> 本分支相对上游的主要改动：
>
> - 新增 **「网页签到（自定义网站）」**：在面板里添加任意网站，粘贴登录/签到接口的 cURL，用「账号 + 密码」登录后自动签到，并纳入每日自动签到；
> - 面板右上角 GitHub 链接、页脚署名、版本更新检查地址改为本仓库（`QAQ265/Credit`），默认不再使用上游的自建更新源；
> - 补充启动、开机启动、自动签到与网页签到使用文档；修复 Windows 下 `.bat` 为 LF 换行时启动出现乱码的问题。
>
> 如果只需要原版内置的 WorkBuddy / Trae / Qoder 签到，可以直接使用上游项目。

一个个人使用的**多平台每日签到领积分**客户端，用一个项目统一管理 **WorkBuddy / Trae / Qoder** 的国内版（`cn`）与国际版（`global`），并支持在面板里自行添加**网页签到**（任意网站）。

提供 **本地 Web 面板**（浏览器里配置账号、获取凭据、查看状态）和 **命令行** 两种用法。Python 3.9+ 即可运行，**仅依赖标准库，无需 pip install**。

> **定位与免责声明**：本项目是个人学习与自动化实践工具，非商业用途，与腾讯、字节跳动、阿里/通义等厂商无任何隶属或背书关系。签到接口来自社区逆向项目或网页请求抓包、并非官方 API，请仅用于自己的账号，并自行评估服务条款与账号风控风险。由此产生的账号异常、积分回收等后果由使用者自行承担。

---

## 平台支持

| 平台 / 版本       | 状态    | 说明                                            |
| ------------- | ----- | --------------------------------------------- |
| WorkBuddy 国内版 | ✅ 可用  | `checkin-activity-status` → `daily-checkin`   |
| Trae 国内版      | ✅ 可用  | `checkin_credits/status` → `claim`，需要 16 位设备号 |
| Qoder 国内版     | ✅ 可用  | 活动列表 → `campaigns/{id}/claim`                 |
| Qoder 国际版     | ✅ 可用  | 同上（`openapi.qoder.sh`），需要 PAT 或本机客户端登录态       |
| 网页签到（自定义网站） | ✅ 可用  | 面板里添加网站地址、登录/签到接口 cURL 与账号密码，自动登录并签到（详见下文） |
| WorkBuddy 国际版 | ⛔ 已禁用 | 无手动领取入口，每日活跃奖励按使用自动发放                         |
| Trae 国际版      | ⛔ 已禁用 | 没有每日签到活动                                      |

被禁用的版本在代码中强制不执行：即使在配置里手动改成 `enabled: true` 也不会运行，面板会直接拒绝启用并说明原因。

> **Qoder 签到资格**：自 **2026-11-19 10:00** 起，每日领取 100 通用 Credits 仅面向 **Pro 试用期用户**，以及 **Lite / Pro / Pro+ / Ultra 个人付费订阅用户**开放；**体验版（免费）用户不再开放领取**。该活动自 2026-09-18 上线，奖励可在 Qoder 全系产品使用，每笔自领取起 30 天内有效、未到期可跨天保留；调整前已领取的 Credits 不受影响。
>
> 因此如果账号是免费体验版，签到提示"没有可领取活动"属于**平台资格限制**，并非工具故障。若确认账号符合资格仍领不到，再检查本机登录态与设备头；排障细节见 [AGENTS.md](AGENTS.md)。

---

## 特性

- **统一配置**：一个 `config.json` 管住所有平台、版本与账号；账号 ID 自动生成，不用手填。
- **网页签到**：面板里「+ 添加网页签到」→ 填网站地址 + 粘贴浏览器 cURL → 保存账号密码即可签到，可模拟、可验证、可编辑，自动纳入每日自动签到。
- **凭据不在配置文件中保存明文**：支持从本机已登录客户端一键导出 token，用 Windows DPAPI 加密存到本地保险库；页面只显示脱敏值。网页签到的网站密码同样加密保存，配置里只保留 `${username}` / `${password}` 占位符。
- **契约驱动适配**：内置平台的接口地址、鉴权头、响应字段映射都写在 `contracts/*.json`。上游改版时**优先改契约，不用改 Python**。
- **按日幂等**：去重键 = `平台:版本:账号:日期`，当天已成功/已领的账号不会重复领取；当天已有成功记录时，后续重跑不会用"跳过/失败"覆盖它。
- **不漏签**：主时间 + 可配置兜底时间两次触发、关机错过开机补跑、失败自动重试、token 自动续期、并发锁防重入。
- **凭据过期自动恢复**：签到遇到 401 等鉴权失败时，先从本机客户端重新获取凭据（客户端一直登录着就是最新的），再重试签到；本机取不到再用 refresh_token 续期。Qoder 两步都失败时会提示你在弹出的页面做一次设备授权登录，授权后自动重试。
- **契约漂移告警**：响应结构不符或业务码无法识别时记 `drift`、停止重试并告警，绝不误记成功。
- **额度查询**：面板「今日各账号状态」直接显示各平台的剩余积分、总额度、套餐与最近到期时间，只读查询、不消耗积分；网页签到与无对应接口的版本显示中性提示、不发请求、不报错。
- **可观测**：SQLite 保存签到记录、每次尝试日志和漂移事件；Web 面板提供今日概览、近 14 天积分趋势、历史与异常查询。
- **模拟运行**：不写数据库、不发真实请求，可放心验证流程。
- **数据自洁**：历史数据超过 `retention_days`（默认 180 天）自动清理，日志文件滚动（2MB × 5）。

> **关于"补签"**：平台活动按天结算，过期积分补不回来，所以本项目**不做跨天补签**。漏签保障全部放在"当天"：两次定时触发 + 开机补跑 + 失败重试。

---

## 快速开始

### 方式一：源码启动（推荐，Windows / macOS / Linux）

需要本机装有 **Python 3.9+**（仅标准库，不需要 `pip install`）。

**第 1 步：拉取代码并初始化**

```bash
git clone https://github.com/QAQ265/Credit.git
cd Credit

python --version              # 需 3.9+
python -m checkin init        # 生成 config.json + data/ logs/ 目录
```

`init` 只会创建文件，已存在时不会覆盖（要覆盖加 `--force`）。**首次使用必须执行一次**，否则启动面板会提示缺少 `config.json`。

**第 2 步：启动面板**

- **Windows**：直接双击项目目录里的 `start.bat`。它会自动探测 Python、结束占用 8765 端口的旧面板进程、启动本地服务并打开浏览器；关掉黑色命令行窗口即停止面板。
- **手动命令**（任意系统）：

```bash
python -m checkin web                 # 启动并自动打开 http://127.0.0.1:8765
python -m checkin web --restart       # 端口被旧面板占用时，自动结束旧面板进程
python -m checkin web --port 9000 --no-browser   # 换端口、不自动打开浏览器
```

> 如果双击 `start.bat` 出现 `'t' 不是内部或外部命令`、`'http:' 不是内部或外部命令` 以及中文乱码，说明这个 `.bat` 被保存成了 LF 换行（Windows 的 cmd 只认 CRLF）。把 `start.bat` 和 `build.bat` 用编辑器另存为 **CRLF** 即可；仓库里已按 CRLF 保存。也可以直接在项目目录执行 `python -m checkin web --restart` 绕过脚本。
>
> 如果弹出「Failed to start. Check config.json exists: python -m checkin init」，说明还没执行第 1 步的 `init`。

**第 3 步：在面板里配置**

1. **账号配置 → 添加账号**：选平台和版本、填个备注名即可，账号 ID 自动分配（如 `qoder-gl-01`）。
2. **配置凭据**：WorkBuddy / Trae **国内版**和 Qoder 支持**自动获取本机凭据**（Windows），Qoder 还支持**设备授权登录**（浏览器确认）；也可手动粘贴 token。网页签到则在「+ 添加网页签到」里填网站和接口，再到「配置凭据」填网站账号密码（详见[网页签到](#网页签到自定义网站)）。
3. **立即签到**（或先点 **模拟运行** 验证流程）。
4. **每日自动签到**：填好时间点，点「开启每日自动签到」注册本机计划任务（详见[开机启动与每日自动签到](#开机启动与每日自动签到)）。

面板只监听 `127.0.0.1`，局域网无法访问；所有接口返回统一脱敏，token / 密码原文绝不回显；页面零外部资源、零第三方依赖。

### 方式二：打包成 exe 使用（可选，自行构建）

本仓库是源码分支，不随仓库分发预编译 exe；如果你想要一个不依赖 Python 的单文件程序，需要一台装了 Python 3.9+ 的 Windows 机器自行构建：

```bat
build.bat
```

脚本会自动安装 PyInstaller（如未安装）、把契约和前端内置进 exe，产物在 `dist\CreditCheckin.exe`。双击 exe（无参数）= 打开面板；被系统定时任务以 `--run` 调用 = 静默签到一次。

exe 模式首次启动会在**系统用户目录**生成数据（不在 exe 旁边）：

```
%LOCALAPPDATA%\CreditCheckin\
├── config.json      账号与参数配置
├── data\            签到记录、加密凭据（DPAPI 加密）
└── logs\            运行日志
```

完整路径一般为 `C:\Users\你的用户名\AppData\Local\CreditCheckin`。exe 放在哪里都不影响数据；移动或复制 exe 后读写仍是同一份。**卸载**：删掉 exe，再删掉该目录即可（如果注册过每日自动签到，先在面板里关掉）。从旧版本升级时，首次启动会自动把 exe 同目录的旧数据**复制**到用户目录（原文件保留，可自行清理）。

### 方式三：纯命令行

完成「初始化」后，可以不打开面板直接用命令行：

```bash
python -m checkin validate            # 1. 校验配置与契约
python -m checkin doctor              # 2. 查看脱敏后的环境与账号概览
python -m checkin probe               # 3. 探测本机客户端凭据 / 环境变量（脱敏）
python -m checkin run --simulate      # 4. 模拟跑通全流程（不发真实请求、不写库）
python -m checkin run                 # 5. 真实签到
python -m checkin status              # 6. 查看今日状态
python -m checkin history --limit 20  # 7. 查看历史
```

网页签到账号也可以单独模拟或执行：

```bash
python -m checkin run --simulate --force --platform web --version cn
python -m checkin run --platform web --version cn
```

真实使用前请先按下面的「凭据」章节让至少一个账号解析到凭据。

### 版本更新检查（可选）

面板右上角的版本徽章会检查更新，地址指向本仓库 Releases（见 `checkin/updater.py` 的 `GITHUB_REPO = "QAQ265/Credit"`）。**只检查、不后台静默替换**，且必须由用户点击确认；检查失败（没网、仓库还没有 Release）会静默降级，不影响签到。

如需国内镜像兜底，可按下面方式配置自建更新源（默认留空，**不会**回退到上游服务器）：

1. 环境变量 `CREDIT_CHECKIN_UPDATE_BASE=https://dl.example.com/credit-checkin`
2. 用户目录 `config.json` 里加 `"update": {"base_url": "https://dl.example.com/credit-checkin"}`
3. 打包前改 `checkin/updater.py` 的 `UPDATE_BASE_URL` 常量

自建源目录放 `latest.json`、`CreditCheckin.exe` 和带版本号的 exe；`scripts/publish_update.py` 可生成清单和文件（不要手写 `latest.json`，哈希容易算错）；nginx 必须给 `latest.json` 加 `Cache-Control: no-store`。程序只接受 `https`、下载地址必须属于本仓库 Releases 或与 `base_url` 同域，并校验 `size` / `sha256`。

---

## 凭据

### 解析优先级

1. **环境变量 / 行内凭据**（`credential_env` / `credential`）— 最高优先级
2. **本地保险库**（Web 面板保存，DPAPI 加密，文件为 `data/vault.json`）
3. **本机客户端登录态**（需显式 `--allow-local-decrypt` 或面板的「自动获取本机凭据」）

> 如果某个 `credential_env` 对应的环境变量已设置，它会盖过面板里保存的凭据。想让页面配置生效，请确保对应环境变量为空。

### 自动获取（内置平台推荐）

在 Web 面板点「配置凭据 → 自动获取本机凭据」：

- **WorkBuddy**：借客户端自带 Electron 运行时解开加密 envelope；
- **Trae**：解本机 `storage.json` 中的登录态；
- **Qoder**：读本机客户端登录态；本机没登录过时可用「设备授权登录」，在浏览器确认后自动拿到 token。

自动获取时会**同时解析真实绑定账号**（WorkBuddy 昵称、Trae 用户名、Qoder 账号名 + 脱敏手机号），展示在表格的「真实账号（绑定）」列——它和给你自己看的「备注名」是两回事，前者才是签到实际发生的账号。

> 国际版账号如果本机没有对应客户端的登录态，真实账号一栏会留空，不会把国内版账号名冒充成国际版账号；可手动填写 token 后再看。
>
> 自动获取依赖本机客户端已登录，目前主要在 Windows 上可用；解密失败时请改用手动 token。

### 查看积分额度与到期时间

在「今日概览 → 今日各账号状态 → 账号额度与到期」可以看到每个已配置账号的**备注名、真实账号、剩余积分、总额度、套餐名和最近到期时间**，数字与客户端里的账户信息一致（例如 WorkBuddy 显示「1,938 积分、体验版、788 积分 12月17日到期」）。

- 数据来自各平台的账户接口，**只读查询，不消耗积分**，也不会发起签到。
- 结果缓存 5 分钟，点「刷新额度」可立即重新查询；凭据失效或接口暂不可用时，表格里会写明原因（通常是到「账号配置」重新获取一次凭据即可）。
- 没有签到活动的国际版（WorkBuddy / Trae 国际版）额度接口也不可用，表格里显示「未提供活动签到」，不会反复查询或报错。
- 网页签到站点没有统一的余额接口，表格显示「暂不提供积分余额查询」，不发请求、不报红。
- 需要该账号的凭据可用；尚未配置凭据的账号显示「未配置」。

> Qoder 国内版与国际版是两个独立账号体系：面板分别读取各自客户端登录态，会显示各自的真实账号名，不会串号。

### 手动环境变量

```powershell
# Windows PowerShell 示例
$env:WORKBUDDY_ACCESS_TOKEN = "..."
$env:TRAE_ACCESS_TOKEN      = "..."   # Cloud-IDE-JWT
$env:QODER_PAT              = "pt-..." # 个人访问令牌
```

常用附加字段：`WORKBUDDY_UID`、`WORKBUDDY_DOMAIN`、`WORKBUDDY_ENDPOINT`、`TRAE_DEVICE_ID`（16 位，缺失会被拒成 9074）、`QODER_EXTRA_HEADERS`（Cosy 设备头 JSON）、`QODER_MACHINE_TOKEN/CODE/TYPE`。完整列表见 [`config/README.md`](config/README.md)。

用 `python -m checkin probe` 查看每个账号实际解析到的来源（脱敏），不会打印 token / 密码原文。日志与历史里的敏感字段会统一替换为 `<redacted>`。

---

## 网页签到（自定义网站）

这是本分支新增的能力：**不写代码、不改契约文件**，直接在面板里添加任意支持网页登录的网站，用你的账号密码自动登录并调用网站自己的签到接口。网页签到账号与内置平台共用同一套计划、重试、去重、历史记录和每日自动签到。

### 1. 添加网站

1. 打开面板（`start.bat` 或 `python -m checkin web`），进入 **账号配置**。
2. 点 **「+ 添加网页签到」**（或在「添加账号」的平台下拉里选「网页签到（自定义网站）」）。
3. 填写 **网站地址**（如 `https://example.com`）和可选的网站名称（留空默认用域名）。
4. 配置 **登录接口**（用账号密码换取登录会话）：
   - 先在浏览器里登录该网站，按 `F12` 打开开发者工具 → **Network**（网络）→ 勾选 Preserve log；
   - 退出登录再重新登录一次，找到提交账号密码的那个请求（路径通常含 `login` / `signin`）；
   - 右键该请求 → **复制 → 以 cURL 格式复制**（Chrome/Edge 的 Copy as cURL (bash) 或 Copy as cURL (cmd) 都可以）；
   - 把 cURL 粘贴到面板的「登录接口」文本框，点 **「解析登录接口」**；
   - 解析成功后会显示请求方法、URL、请求体和字段列表，并在下方出现「用户名字段 / 密码字段」两个下拉框（程序会自动猜测，如猜错可手动选择），确认它们分别对应账号和密码。
5. 配置 **签到接口**（网页上点「签到」按钮触发的请求）：
   - 回到网站的签到页面，点一次签到按钮，在 Network 里找到这次请求，同法复制为 cURL；
   - 粘贴到「签到接口」文本框，点 **「解析签到接口」**。
6. （可选）展开 **「响应判定关键词」**，按需修改：
   - **已签关键词**（默认：`已签到, 已领取, 已打卡, 今日已签, 已经签到, 重复签到`）：响应内容命中任意一个即记为「今日已签」；
   - **失败关键词**（默认：`失败, 错误, 未登录, 请登录, 请先登录, 验证码`）：命中即记为失败且不重试；
   - **成功关键词**（默认留空）：留空表示 HTTP 2xx 且未命中上面两类就算成功；填了则响应必须命中其中一个才算成功；
   - 多个关键词用逗号（中英文均可）分隔。
7. 点 **「添加」**，账号 ID 自动生成（如 `web-cn-01`），表格中会显示「网页签到」和网站地址。

> **cURL 支持范围**：解析器支持单引号 / 双引号 / `$'...'` 写法与 cmd 的 `^` 转义；自动忽略 `--compressed`、`-s` 等无关开关；自动去掉浏览器环境头（`Cookie`、`Content-Length`、`Host`、`Connection`、`Accept-Encoding`）并提示。浏览器 cURL 里的 `Cookie` 不会使用——程序会用你保存的账号密码重新登录拿新会话。
>
> **限制**：登录接口的请求体必须是**表单**（`application/x-www-form-urlencoded`）或 **JSON 键值**，才能把账号、密码字段替换成占位符；需要图形验证码、短信验证码、密码前端加密或额外 CSRF 多步校验的站点，目前不能仅靠粘贴 cURL 完成自动登录。

### 2. 填写网站账号密码

1. 在该账号行点 **「配置凭据」**。
2. 填写 **网站账号**（邮箱 / 用户名 / 手机号，按网站登录要求填）和 **网站密码**，点保存。
3. 密码经 Windows DPAPI 加密保存在本机 `data/vault.json`（非 Windows 为明文并提示），**不会明文写入 `config.json`，页面也不会回显**；配置中登录请求体的对应字段只保存 `${username}` / `${password}` 占位符。
4. 保存后表格「真实账号（绑定）」列会显示你填写的网站账号；修改密码需要重新输入账号和密码。

### 3. 测试与执行

- **验证**：只调用登录接口检查账号密码是否可用，**不会触发签到**；成功显示「凭据有效」。
- **模拟运行**：走一遍流程但不发真实请求、不写数据库，用于确认配置完整。
- **立即签到**：按「登录接口 → 签到接口」顺序真实执行（登录响应里的 `Set-Cookie` 自动进入 CookieJar，签到请求带上同一会话），结果写入历史记录，可在「今日概览」和「执行历史」查看（历史筛选里有「网页签到」）。
- **编辑网站**：账号行的「编辑网站」可以改网站名称/地址、调整判定关键词，或粘贴新的 cURL 替换登录/签到接口（**留空表示保持原接口不变**）；修改后重新保存即可。
- **每日自动签到**：添加并启用后自动参与现有的「开启每日自动签到」，不需要单独配置。

### 4. 判定逻辑

1. 登录/签到请求 HTTP 非 2xx → 失败（401/403 会提示检查账号密码或登录状态；5xx 与网络异常按原机制重试）；
2. 签到响应命中「已签关键词」→ 记为「今日已签」（`already`）；
3. 命中「失败关键词」→ 失败且不重试；
4. 配置了「成功关键词」但未命中 → 失败并提示调整关键词；
5. 其余 HTTP 2xx → 成功（`success`）。

历史与「异常与漂移」/尝试日志里保留脱敏后的响应，便于排查并调整关键词。登录失败（密码错误、命中失败关键词）属于确定性失败，不会白等重试。

### 5. 说明

- 只支持**自己的账号**，请遵守目标网站的使用条款，不要高频请求。
- cURL 解析在本地后端完成，`/api/curl/parse` 只回传方法、URL、字段名等摘要，**不回传请求体**，避免浏览器里粘贴的真实密码暴露在响应里。
- 网页签到的站点配置保存在 `config.json` 的 `platforms.web.versions.cn.accounts[].metadata.web`，一般不需要手改；凭据不在这里。

---

## 开机启动与每日自动签到

> **两者独立**：**每日自动签到**由 Windows 计划任务负责，到点静默运行，不需要面板开着；**开机启动**只是让你登录 Windows 后自动看到面板，可选。

### 设置开机启动（面板自启，可选）

**方式 1：启动文件夹（最简单）**

1. 按 `Win + R`，输入 `shell:startup` 回车，打开当前用户的「启动」文件夹。
2. 右键 `start.bat`（或打包后的 `CreditCheckin.exe`）→ 创建快捷方式，把快捷方式拖进启动文件夹。
3. 下次登录 Windows 会自动运行 `start.bat` 启动面板并打开浏览器。

> 如果不想每次登录都自动弹出浏览器：复制 `start.bat` 改名为 `start_silent.bat`，把其中 `python -m checkin web --port %PORT% --restart` 改为 `python -m checkin web --port %PORT% --restart --no-browser`，再让启动文件夹指向它。

也可以用 PowerShell 一键创建快捷方式（把路径改成你的实际目录）：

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

如果提示拒绝访问（0x80070005），用「以管理员身份运行」的终端再执行，或改用方式 1。删除自启：删掉启动文件夹里的快捷方式，或执行 `schtasks /Delete /TN "CreditCheckinPanel" /F`。

### 每日自动签到（推荐：面板配置 Windows 计划任务）

在「账号配置 → 每日自动签到」里：

- **每天时间**：主触发时间，默认 `10:20`（Qoder 活动通常 10:00 开窗）。
- **兜底时间**：可选，默认 `15:00`，到点没签成时再试一次；清空则只跑主时间一次。两者都可以在面板里改。
- 点 **「开启每日自动签到」** 即注册/更新任务 `CreditCheckinDaily`；「关闭」即卸载任务。面板会显示任务状态、上次运行与下次运行时间。
- 源码模式下任务执行 `python -m checkin run`，exe 模式下执行 `CreditCheckin.exe --run`；所有启用账号（含网页签到）每天各签一次，当天已成功/已签的自动跳过。
- 任务带「错过时间后尽快运行（StartWhenAvailable）」、允许电池供电、切电池不中断、失败后重启等设置：到点时电脑关机/睡眠，开机登录后当天会补跑；但**不跨天补签**。
- 任务默认以「当前用户、仅在登录时」运行。如果经常注销，建议改用 `schedule` 守护模式，或把任务改为"不管用户是否登录都运行"并保存密码。
- 如果点「开启」时提示 **拒绝访问（0x80070005）**，关闭程序后右键 `start.bat` / exe 选「以管理员身份运行」，再点一次「开启每日自动签到」。

### 其他定时方式

- **守护模式（跨平台）**：`python -m checkin schedule --interval-minutes 30`，常驻进程每隔 N 分钟醒一次，但只在 `checkin_window`（默认 09:00–12:00）内执行。
- **PowerShell 脚本**：`powershell -ExecutionPolicy Bypass -File .\scripts\install_windows.ps1`，单触发、每天 10:20，详见 [`scripts/README.md`](scripts/README.md)。
- **crontab（macOS / Linux）**：
  ```cron
  20 10 * * * cd /path/to/Credit && /usr/bin/python3 -m checkin run >> logs/cron.log 2>&1
  ```

### 一次自动签到做了什么

```text
计划任务到点（默认 10:20，兜底 15:00）
  └─ python -m checkin run
       1. 读取 config.json（账号、窗口、重试参数）
       2. 为当天每个启用账号生成任务（去重键 = 平台:版本:账号:日期）
       3. 逐账号执行：
          a. 取凭据（环境变量 → 保险库 → 本机登录态）
          b. 内置平台按契约发请求；网页签到先登录拿 Cookie 再调签到接口
          c. 判定结果：本次领取 / 今日已领 / 跳过 / 失败 / 漂移
       4. 写入 SQLite（runs / attempt_logs / drift_events）与日志
       5. 有失败或漂移时按配置推送通知
```

### 容错设计

| 场景            | 机制                                                 |
| ------------- | -------------------------------------------------- |
| 到点时电脑关机 / 睡眠  | 计划任务开启 `StartWhenAvailable`，恢复可用后补跑（只在当天窗口内有效，不跨天） |
| 使用电池          | 允许电池供电时启动、切电池不中断                                   |
| 执行中途异常退出      | 任务带 `RestartCount=2`；僵死的 `running` 记录 10 分钟后允许重跑   |
| 连续多天没开机       | 那几天的积分已过期无法补领；从下次开机起恢复正常，当天仍有兜底触发                  |
| 网络抖动 / 临时 5xx | 指数退避重试（默认 60s / 300s / 900s）                       |
| 凭据失效（401）     | 内置平台先从本机客户端自动重新获取凭据再重试；取不到再用 refresh_token 续期；Qoder 仍失败会提示页面授权登录 |
| 网页签到密码错误     | 登录失败立刻结束并提示检查账号密码，不白等重试                         |
| 接口改版          | 内置平台结构或业务码不匹配 → 记 `drift` + 告警，不重试、不误记成功             |
| 一天跑多次 / 重复触发  | 去重键命中终态直接跳过；已有成功记录不会被后来的"跳过/失败"覆盖                  |
| 怎么确认它真的跑了     | 每次启动都写日志；面板显示上次运行、结果码与下次运行时间 |

---

## Web 面板功能

| 标签页       | 内容                                                                          |
| --------- | --------------------------------------------------------------------------- |
| **今日概览**  | 近 14 天积分趋势，各账号当日状态与积分额度/到期；「立即签到」「模拟运行」按钮         |
| **账号配置**  | 增删改账号、启停、配置凭据（自动获取 / 设备授权 / 手动 / 网页签到账号密码）、查看真实绑定账号；**添加网页签到 / 编辑网站**；每日自动签到设置；本机登录态探测；签到窗口与时区等高级参数（折叠区） |
| **执行历史**  | 按状态、平台（含「网页签到」）过滤，查看积分与耗时                                                            |
| **契约状态**  | 已加载契约清单与当前配置                                                                |
| **异常与漂移** | 漂移事件列表，可展开已脱敏的响应样本，指导契约更新                                                   |

模拟运行只走流程、不写记录，页面上有明确提示。面板右上角 GitHub 图标与页脚链接指向本仓库 `QAQ265/Credit`，页脚同时标注了上游项目 `tuxinlab/credit-checkin`。

---

## 命令参考

| 命令                                                                                                    | 作用                   |
| ----------------------------------------------------------------------------------------------------- | -------------------- |
| `init [--force]`                                                                                      | 生成配置模板               |
| `validate`                                                                                            | 校验配置与所有契约            |
| `doctor`                                                                                              | 脱敏环境与账号概览            |
| `plan [--date] [--platform] [--version] [--account-id]`                                               | 查看当天签到计划             |
| `run [--date] [--platform] [--version] [--account-id] [--simulate] [--force] [--allow-local-decrypt]` | 执行签到（默认跳过已完成任务）      |
| `status [--date]`                                                                                     | 某日执行状态               |
| `history [--limit] [--platform] [--status] [--account-id]`                                            | 历史记录                 |
| `errors [--limit]`                                                                                    | 失败记录与最近尝试日志          |
| `drifts [--limit]`                                                                                    | 契约漂移事件（需人工介入的信号）     |
| `contracts`                                                                                           | 已加载契约清单              |
| `probe [--allow-local-decrypt]`                                                                       | 探测本机客户端凭据与环境变量状态（脱敏） |
| `web [--port] [--no-browser] [--restart] [--simulate]`                                                | 启动本地 Web 面板          |
| `schedule [--interval-minutes] [--simulate] [--allow-local-decrypt]`                                  | 守护模式：仅在签到窗口内执行       |

全局参数 `--config <path>` 可指定配置文件；环境变量 `CHECKIN_HOME` 可指定项目根目录（影响凭据库与数据目录位置）。

---

## 目录结构

```text
Credit/
├── README.md                   本文件
├── config.json                 你的配置（init 生成，已加入 .gitignore，请勿提交）
├── main.py                     PyInstaller 打包入口（源码运行用不到）
├── checkin/
│   ├── __main__.py             程序入口：源码走 CLI，exe 走双模式
│   ├── paths.py                路径层：内置资源 / 固定数据目录 / 旧数据迁移
│   ├── cli.py / config.py      命令行 / 配置加载与校验
│   ├── models.py / storage.py  数据模型 / SQLite 存储
│   ├── plan.py / executor.py   每日计划 / 重试与落库
│   ├── credentials.py          凭据提供器（环境变量 / 保险库 / 本机登录态）
│   ├── vault.py                凭据保险库（Windows DPAPI 加密）
│   ├── manage.py               账号 / 凭据 / 定时任务管理（含网页签到账号）
│   ├── curlparse.py            浏览器 cURL 解析（网页签到用）
│   ├── autofill*.py            三平台本机凭据自动获取与 Qoder 设备授权
│   ├── refresher.py            token 自动续期
│   ├── notifier.py / utils.py  通知 / 时区与脱敏
│   ├── updater.py              版本检查与一键替换（指向 QAQ265/Credit）
│   ├── web.py                  本地 Web 面板后端（仅 127.0.0.1）
│   └── adapters/               契约解析、HTTP 适配器、注册表、网页签到适配器 web_site.py
├── contracts/                  6 个内置平台接口契约（含来源标注与漂移规则）
├── web/index.html              Web 面板单文件前端
├── config/README.md            配置项详解
├── contracts/README.md         契约格式与漂移处理指南
├── scripts/                    Windows 计划任务安装脚本
├── tests/                      unittest 测试（含网页签到与 Web API）
├── images/                     截图资源
├── build.bat                   一键构建单文件 exe（PyInstaller）
├── start.bat                   源码模式下双击启动面板
├── dist/                       PyInstaller 构建产物（.gitignore，发版附件从这个目录取）
├── data/                       源码模式的数据库与凭据库（.gitignore）
└── logs/                       运行日志（.gitignore）
                                  （exe 模式下 data/ logs/ 位于 %LOCALAPPDATA%\CreditCheckin）
```

---

## 扩展新平台

- **网页签到（无需写代码）**：面板「+ 添加网页签到」里配置即可，见上文[网页签到](#网页签到自定义网站)。
- **接入内置平台/契约**：

1. 在 `contracts/` 增加 `<platform>.<version>.json`，格式见 [`contracts/README.md`](contracts/README.md)。
2. 在 `config.json` 的 `platforms` 下添加账号；如果是全新平台名，同步在 `checkin/models.py` 的 `Platform` 枚举中登记。
3. 运行 `python -m checkin validate` 确认契约被加载，再用 `run --simulate` 验证流程。

若某平台鉴权需要多步（如 refreshToken 换 accessToken），可在 `steps` 中加一步并用 `${token}` / `${var.*}` 占位符串联；复杂场景可在 `adapters/` 中新增专用适配器并在 `registry.get()` 中分发（网页签到的 `WebSiteAdapter` 就是这样接入的）。

接口改版的排查流程：面板「异常与漂移」或 `python -m checkin drifts` 查看响应样本 → 更新契约的 `steps` / `verdicts` / `capture` → 递增 `contract_version` → `validate` 与 `run --simulate` 验证。

---

## 安全说明

- 仓库**不含任何凭据**；`config.json`、`data/`、`logs/` 均已在 `.gitignore` 中排除。
- 面板保存的 token / 网页签到密码用 **Windows DPAPI** 加密，只有当前用户能解密；环境变量优先级高于面板配置。
- 网页签到配置只保存 `${username}` / `${password}` 占位符，真实密码不进入 `config.json`；`/api/curl/parse` 不回传请求体；概览/探测/日志均不显示密码掩码片段。
- 日志、历史、漂移样本、Webhook 与所有 API 返回都统一脱敏（token / password / pat / cookie / authorization 等替换为 `<redacted>`）。
- Web 面板只监听 `127.0.0.1`；静态页面零外部资源、零第三方依赖。
- 不要伪造设备标识或绕过平台风控；同一账号的 refreshToken 轮换链不要在多个工具中同时刷新。

---

## 测试

```bash
python -m unittest discover -s tests -v
```

当前 204 个测试全部通过，覆盖契约解析与判定规则、HTTP 状态码防护、计划去重、执行器重试/漂移/令牌续期、并发写锁、凭据自动获取、额度查询、Web API、定时任务注册、真实响应样本，以及网页签到的 cURL 解析、配置校验、适配器判定与 Web API 流程。

---

## 参考项目与来源

- **本分支来源**：基于 [tuxinlab/credit-checkin](https://github.com/tuxinlab/credit-checkin) 修改，新增网页签到、启动/文档调整等；当前仓库：[QAQ265/Credit](https://github.com/QAQ265/Credit)。
- 上游架构设计参考了以下社区项目（按其各自许可证）：`88lin/workbuddy-auto-signin`、`liubinne/workbuddy-free-credits`、`crush1994/Trae-AutoCheckin`、`luoleiyong/TraeAutoCheckin`、`L0NE-6/Qoder-Daily`、`spirodelazz/ide-daily-checkin`。

## 许可证

MIT，详见 [LICENSE](LICENSE)。附加条款：仅限个人学习与自动化实践使用，使用本工具可能违反相关服务条款，由此产生的后果由使用者自行承担。
