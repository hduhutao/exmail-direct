# exmail 命令与参数参考

入口：`python3 exmail.py <命令>`（在 `scripts/` 目录）。全局参数 `--pretty` 须放子命令前。

## test
测 IMAP 登录并列出文件夹。
```bash
python3 exmail.py test
# {"ok": true, "account": "...", "imap": "imap.exmail.qq.com:993", "folders": [...]}
```

## list
最近邮件摘要，按时间倒序。
- `--days N`：最近 N 天（默认 1）
- `--limit M`：最多 M 封（默认 20）
```bash
python3 exmail.py list --days 3 --limit 10
# {"ok": true, "count": 10, "emails": [{"id":"152","subject":"...","from":"...","date":"..."}]}
```

## read
读正文。`<id>` 来自 list/search。不改已读标志。
```bash
python3 exmail.py read 152
# {"ok": true, "id":"152", "subject":"...", "from":"...", "date":"...",
#  "attachments":["a.xlsx"], "text":"..."}
```

## search
搜索邮件。服务端按日期初筛，关键词本地过滤（支持中文）。
- `--subject KW`：主题包含
- `--from KW`：发件人包含
- `--days N`：最近 N 天（默认 7）
- `--limit M`：最多 M 封（默认 20）
```bash
python3 exmail.py search --subject 工资条 --days 30
python3 exmail.py search --from 张三 --days 7
```

## draft
生成草稿 .eml 文件，不发出。
- `--to`（必填）、`--subject`（必填）、`--body`（必填）
- `--cc`：抄送
- `--file`：输出路径（默认 draft.eml）
```bash
python3 exmail.py draft --to a@b.com --subject s --body b --file /tmp/d.eml
```

## send
真正发信。**必须 `--confirm`**，且仅在用户当次明确确认后执行。
- `--to`（必填）、`--subject`（必填）、`--body`（必填）
- `--cc`：抄送
- `--confirm`：确认外发（缺此参数一律拒绝）
```bash
python3 exmail.py send --to a@b.com --subject s --body b --confirm
```

## auth
凭据管理（仅 macOS 的 set/clear 有效；status 全平台可用）。
- `auth status`：查看配置状态，不回明文
- `auth set <码>`：写入 macOS 钥匙串
- `auth clear`：删除钥匙串中的授权码
```bash
python3 exmail.py auth status
python3 exmail.py auth set '<客户端专用密码>'
python3 exmail.py auth clear
```

## 错误格式
所有错误统一：`{"ok": false, "error": "<原因>"}`，退出码 1。
常见：未配置凭据、凭据文件权限过宽、IMAP 登录失败、取不到邮件、发信缺 --confirm。
