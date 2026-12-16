# exmail-direct —— 企业邮箱本地直连工具

用纯 Python 标准库（`imaplib` / `smtplib`）直连腾讯企业邮箱的命令行工具，也可作为 WorkBuddy Skill 安装。零费用、无第三方网关、无调用额度限制。

> 适用：腾讯企业邮箱（`imap.exmail.qq.com:993` / `smtp.exmail.qq.com:465`）。其他邮箱服务商需自行在 `config.py` 改服务器地址。需要 Python 3.10+，仅标准库，无需 pip 安装任何包。

## 特性

- **凭据不落盘**：授权码只从环境变量、600 权限凭据文件或 macOS 钥匙串读取，不写入代码、日志或记忆。
- **默认只读**：读邮件走 `BODY.PEEK` + readonly，不改已读标志。
- **发信需确认**：`send` 必须显式 `--confirm` 才执行，防止误发。
- **中文搜索**：服务端按日期初筛、关键词本地过滤，绕开腾讯 IMAP 对中文 SEARCH 的编码缺陷。
- **统一 JSON 输出**：便于脚本与 AI Agent 解析。

## 安装

克隆本仓库：
```bash
git clone https://github.com/hduhutao/exmail-direct.git
```

作为 WorkBuddy Skill：把仓库目录整个放到 `~/.workbuddy/skills/`（用户级）或项目的 `.workbuddy/skills/` 下即可，技能以 `SKILL.md` 里的 `name` 字段识别，目录名不影响使用。

作为独立 CLI：进入 `scripts/` 目录直接运行 `python3 exmail.py <命令>`，也可用 `python3 -m exmail <命令>`。

## 配置凭据（三选一）

工具内**不含任何邮箱账号或授权码**，须由使用者自行配置。优先级：环境变量 > 凭据文件 > macOS 钥匙串。

1. **环境变量**（任意平台，临时会话）：
   ```bash
   export EXMAIL_USER='you@yourcompany.com'
   export EXMAIL_AUTH='<客户端专用密码>'
   ```
2. **凭据文件**（任意平台，长期）：创建 `~/.config/exmail-direct/credentials.json`，内容 `{"user": "you@yourcompany.com", "auth": "<客户端专用密码>"}`，并 `chmod 600`。权限过宽时工具会拒绝使用。
3. **macOS 钥匙串**（仅 Mac）：`cd scripts && python3 exmail.py auth set '<客户端专用密码>'`。

用 `python3 exmail.py auth status` 检查配置状态（不回显明文）。

**客户端专用密码**获取：企业邮箱网页版 → 设置 → 收发信设置 → 开启 IMAP/SMTP → 邮箱绑定 / 安全登录 → 生成新密码（只显示一次）。若网页端无法开启，需联系邮箱管理员放行客户端协议权限。注意这是「应用专用密码」，不是邮箱登录密码。

## 命令

| 命令 | 用途 | 示例 |
|------|------|------|
| `test` | 测 IMAP 登录、列文件夹 | `python3 exmail.py test` |
| `list` | 最近邮件摘要 | `python3 exmail.py list --days 1 --limit 20` |
| `read <id>` | 读正文（不改已读） | `python3 exmail.py read 152` |
| `search` | 搜索（中文本地过滤） | `python3 exmail.py search --subject 关键词 --days 7` |
| `draft` | 生成草稿文件（不发出） | `python3 exmail.py draft --to a@b.com --subject s --body b` |
| `send` | 真正发信（**必须 --confirm**） | `python3 exmail.py send --to a@b.com --subject s --body b --confirm` |
| `auth` | 凭据管理 | `status` / `set <码>` / `clear` |

`--pretty` 是全局参数，须放子命令前：`python3 exmail.py --pretty list`。完整参数见 `references/commands.md`。

## 安全说明（请放心使用）

- **无后门、无遥测**：源码 100% 公开可审计，仅标准库；除连接邮箱服务商的 IMAP/SMTP 外不发起任何网络请求，不上传凭据或邮件内容到任何第三方。
- **凭据保护**：授权码不写入任何文件、日志或记忆；凭据文件强制 600 权限校验；`auth status` 只回是否配置，绝不回显明文。
- **发信闸门**：`send` 缺 `--confirm` 一律拒绝，不连服务器。
- **只读默认**：所有读取用 `BODY.PEEK` + readonly，不改已读状态。

## 免责声明

- 本软件按「原样」提供，不作任何明示或默示担保，包括但不限于适销性、特定用途适用性与不侵权。作者与版权方对使用本软件造成的任何直接或间接损失不承担责任。
- **授权码由使用者自行生成、保管与撤销**。请勿将客户端专用密码提交到任何代码仓库、聊天记录或公开场所；一旦泄露请立即到邮箱后台作废并重新生成。
- 使用前请确认你所在组织允许通过 IMAP/SMTP 客户端访问企业邮箱，并遵守单位的信息安全与数据合规政策。
- 发送邮件属外发行为，务必由使用者本人核实收件人、主题与正文后再加 `--confirm` 执行。因误发、滥发产生的一切责任由使用者自行承担。
- 本工具仅用于个人合法收发邮件，请勿用于批量群发、垃圾邮件或任何违反法律法规与邮箱服务条款的用途。

## 许可

MIT License，详见 [LICENSE](LICENSE)。

---

署名：一位制造业工程师 × 灵光 × WorkBuddy
