---
name: exmail-direct
description: 直连腾讯企业邮箱收发邮件（零费用、无第三方网关、无额度限制）。当用户要求查收/搜索/读取企业邮箱邮件、拉取最近邮件摘要、生成邮件草稿，或明确确认后发送邮件时使用。触发词：查邮件、收信、读邮件、搜邮件、企业邮箱、工资条、邮件摘要、发邮件（需确认）。适用于 IMAP/SMTP 直连 imap.exmail.qq.com:993 / smtp.exmail.qq.com:465 的场景。凭据由用户自行配置，绝不内嵌。
agent_created: true
---

# Exmail Direct —— 企业邮箱本地直连

## Overview

用纯 Python 标准库（imaplib/smtplib）直连腾讯企业邮箱，不经任何第三方网关，零费用、无调用额度限制。所有输出为 JSON，便于程序解析。设计为分层架构：`config`（凭据）、`client`（协议）、`cli`（入口）。

## 安全红线（必须遵守）

- **发信必须显式 `--confirm`**，且仅在用户当次明确确认收件人、主题、正文后才执行；未确认绝不发信。
- **绝不索要、记录或回显授权码明文**。凭据由用户自行配置（见下），本技能不得把授权码写入任何文件、日志、记忆或对话。
- 读取邮件走 `BODY.PEEK` + readonly，**不改已读标志**。
- 默认只读；任何写操作（发信）都需确认。

## 前置：配置凭据（三选一，按环境）

工具位于 `scripts/` 目录。凭据来源优先级：环境变量 > 凭据文件 > macOS 钥匙串。

1. **环境变量**（任意平台，临时会话）：
   ```bash
   export EXMAIL_USER='you@yourcompany.com'
   export EXMAIL_AUTH='<客户端专用密码>'
   ```
2. **凭据文件**（任意平台，长期；跨平台通用，推荐非 Mac 环境）：
   创建 `~/.config/exmail-direct/credentials.json`，内容：
   ```json
   {"user": "you@yourcompany.com", "auth": "<客户端专用密码>"}
   ```
   然后 **`chmod 600`** 该文件。权限过宽时工具会拒绝使用。
3. **macOS 钥匙串**（仅 Mac）：
   ```bash
   cd scripts
   python3 exmail.py auth set '<客户端专用密码>'
   ```

检查配置状态（不回明文）：
```bash
python3 exmail.py auth status
```

获取客户端专用密码：企业邮箱网页版 → 设置 → 收发信设置 → 开启 IMAP/SMTP → 邮箱绑定/安全登录 → 生成新密码（只显示一次）。若网页端无法开启，需管理员放行客户端协议权限。

## 运行方式

所有命令在 `scripts/` 目录执行；入口为 `python3 exmail.py <命令>`（也可用 `python3 -m exmail`）。输出默认紧凑 JSON；`--pretty` 是全局参数，**须放在子命令前**：`python3 exmail.py --pretty list`。

| 命令 | 用途 | 示例 |
|------|------|------|
| `test` | 测 IMAP 登录、列文件夹 | `python3 exmail.py test` |
| `list` | 最近邮件摘要 | `python3 exmail.py list --days 1 --limit 20` |
| `read <id>` | 读正文（id 来自 list/search） | `python3 exmail.py read 152` |
| `search` | 搜索（中文关键词本地过滤） | `python3 exmail.py search --subject 工资条 --days 7` |
| `draft` | 生成草稿文件（不发出） | `python3 exmail.py draft --to a@b.com --subject s --body b --file /tmp/d.eml` |
| `send` | 真正发信（**必须 --confirm**） | `python3 exmail.py send --to a@b.com --subject s --body b --confirm` |
| `auth` | 凭据管理 | `status` / `set <码>` / `clear` |

`search` 支持 `--subject`、`--from`、`--days`、`--limit`。服务端只按日期初筛，关键词在本地对解码后的主题/发件人过滤——这是为绕开腾讯 IMAP 对中文 SEARCH 的编码缺陷，勿改成服务端 SEARCH。

## 实施要点

1. 首次使用先跑 `python3 exmail.py test` 验证连通；失败先看 `auth status` 判断凭据是否配置。
2. 汇总邮件：先 `list --days N` 拿摘要，再对需要的具体邮件 `read <id>`，避免逐封拉取。
3. 中文搜索直接用 `--subject`/`--from`，本工具已在本地做过滤，无需额外处理编码。
4. 发信流程：先 `draft` 生成草稿供用户核对 → 用户确认后 → `send ... --confirm`。绝不跳过确认。
5. 错误统一返回 `{"ok": false, "error": "..."}`，据此向用户说明，不要臆测成功。

## 目录结构

- `scripts/exmail/`：`config.py`（凭据层）、`client.py`（协议层，MailClient）、`cli.py`（入口层）、`__init__.py`、`__main__.py`
- `scripts/exmail.py`：兼容入口 shim
- `references/commands.md`：完整命令与参数参考

## 已验证行为

- 只读链路（test/list/read/search）在 macOS 实测通过，中文主题与中文发件人搜索均命中。
- 发信确认闸门实测：无 `--confirm` 正确拒绝。发信本身因外发红线未做真发测试。
- 依赖：Python 3.10+，仅标准库，无需 pip 安装任何包。
