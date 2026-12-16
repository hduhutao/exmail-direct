"""入口层 —— 命令解析、输出契约、发信确认把关。

职责边界：
  - 只从 config 层取凭据、只调 client 层做事，自己不碰协议细节
  - 发信的唯一闸门在这里：没有 --confirm 一律拒绝
  - 所有结果（含错误）统一 JSON，便于 Agent / 脚本解析

用法：
  python3 exmail.py test
  python3 exmail.py list [--days 1] [--limit 20]
  python3 exmail.py read <id>
  python3 exmail.py search [--subject 词] [--from 词] [--days 7] [--limit 20]
  python3 exmail.py draft --to x@y.com --subject s --body b [--file path.eml]
  python3 exmail.py send --to x@y.com --subject s --body b [--cc c@d.com] --confirm
  python3 exmail.py auth status | auth set <授权码> | auth clear

输出：默认紧凑 JSON；加 --pretty（全局参数，须放子命令前）人类可读。
"""

import argparse
import json
import sys

from . import __version__, client, config


def out(obj: dict, pretty: bool = False):
    print(json.dumps(obj, ensure_ascii=False, indent=2 if pretty else None))


def die(msg: str, pretty: bool = False):
    out({"ok": False, "error": msg}, pretty)
    sys.exit(1)


def _creds_or_die(pretty: bool):
    try:
        return config.get_credentials()
    except config.ConfigError as e:
        die(str(e), pretty)


def cmd_test(args):
    creds = _creds_or_die(args.pretty)
    try:
        with client.MailClient(creds) as c:
            folders = c.folders()
        out({"ok": True, "account": creds.user,
             "imap": f"{config.IMAP_HOST}:{config.IMAP_PORT}",
             "folders": folders[:20]}, args.pretty)
    except Exception as e:
        die(f"IMAP 登录失败：{e}", args.pretty)


def cmd_list(args):
    creds = _creds_or_die(args.pretty)
    try:
        with client.MailClient(creds) as c:
            emails = c.list_recent(days=args.days, limit=args.limit)
        out({"ok": True, "account": creds.user, "count": len(emails),
             "emails": emails}, args.pretty)
    except Exception as e:
        die(f"列邮件失败：{e}", args.pretty)


def cmd_read(args):
    creds = _creds_or_die(args.pretty)
    try:
        with client.MailClient(creds) as c:
            mail = c.read(args.message_id)
        out({"ok": True, **mail}, args.pretty)
    except Exception as e:
        die(f"读正文失败：{e}", args.pretty)


def cmd_search(args):
    creds = _creds_or_die(args.pretty)
    try:
        with client.MailClient(creds) as c:
            emails = c.search(subject=args.subject, from_=args.from_user,
                              days=args.days, limit=args.limit)
        out({"ok": True, "account": creds.user, "count": len(emails),
             "emails": emails}, args.pretty)
    except Exception as e:
        die(f"搜索失败：{e}", args.pretty)


def cmd_draft(args):
    creds = _creds_or_die(args.pretty)
    path = args.file or "draft.eml"
    try:
        msg = client.build_draft(creds.user, args.to, args.subject, args.body, args.cc)
        with open(path, "wb") as f:
            f.write(msg.as_bytes())
        out({"ok": True, "draft": path, "to": args.to, "subject": args.subject,
             "note": "仅生成草稿文件，未发出"}, args.pretty)
    except Exception as e:
        die(f"生成草稿失败：{e}", args.pretty)


def cmd_send(args):
    # 外发唯一闸门：没有 --confirm 一律拒绝，不连服务器、不发信
    if not args.confirm:
        die("发信需显式 --confirm：这是外发操作，请确认收件人和正文后重试", args.pretty)
    creds = _creds_or_die(args.pretty)
    try:
        with client.MailClient(creds) as c:
            # 发信用独立 SMTP 会话，无需 IMAP 登录，但复用同一入口保持简单
            result = c.send(args.to, args.subject, args.body, args.cc)
        out(result, args.pretty)
    except Exception as e:
        die(f"发信失败：{e}", args.pretty)


def cmd_auth(args):
    # status 子命令没有 --user，用 getattr 兜底；set/clear 才有该参数
    user = getattr(args, "user", None)
    if args.auth_cmd == "status":
        out(config.keychain_status(user), args.pretty)
    elif args.auth_cmd == "set":
        if not args.auth_code:
            die("用法：auth set <授权码>", args.pretty)
        try:
            out(config.keychain_set(args.auth_code, user), args.pretty)
        except config.ConfigError as e:
            die(str(e), args.pretty)
    elif args.auth_cmd == "clear":
        try:
            out(config.keychain_delete(user), args.pretty)
        except config.ConfigError as e:
            die(str(e), args.pretty)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="exmail",
        description="企业邮箱本地直连 CLI（零费用 · 默认只读 · 凭据不落盘）",
    )
    p.add_argument("--pretty", action="store_true", help="人类可读 JSON（放子命令前）")
    p.add_argument("--version", action="version", version=f"exmail {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("test", help="测通 IMAP 登录 + 列出文件夹").set_defaults(func=cmd_test)

    pl = sub.add_parser("list", help="列最近邮件摘要")
    pl.add_argument("--days", type=int, default=1, help="最近 N 天（默认 1）")
    pl.add_argument("--limit", type=int, default=20, help="最多 N 封（默认 20）")
    pl.set_defaults(func=cmd_list)

    pr = sub.add_parser("read", help="读正文（不改已读）")
    pr.add_argument("message_id", help="来自 list/search 的 id")
    pr.set_defaults(func=cmd_read)

    ps = sub.add_parser("search", help="搜索邮件（中文本地过滤）")
    ps.add_argument("--subject", default="", help="主题包含")
    ps.add_argument("--from", dest="from_user", default="", help="发件人包含")
    ps.add_argument("--days", type=int, default=7, help="最近 N 天（默认 7）")
    ps.add_argument("--limit", type=int, default=20)
    ps.set_defaults(func=cmd_search)

    pd = sub.add_parser("draft", help="生成草稿文件（不发出）")
    pd.add_argument("--to", required=True)
    pd.add_argument("--subject", required=True)
    pd.add_argument("--body", required=True)
    pd.add_argument("--cc")
    pd.add_argument("--file", help="输出路径，默认 draft.eml")
    pd.set_defaults(func=cmd_draft)

    pe = sub.add_parser("send", help="真正发信（必须 --confirm）")
    pe.add_argument("--to", required=True)
    pe.add_argument("--subject", required=True)
    pe.add_argument("--body", required=True)
    pe.add_argument("--cc")
    pe.add_argument("--confirm", action="store_true", help="确认外发")
    pe.set_defaults(func=cmd_send)

    pa = sub.add_parser("auth", help="授权码管理（macOS 钥匙串）")
    auth_sub = pa.add_subparsers(dest="auth_cmd", required=True)
    auth_sub.add_parser("status", help="查看凭据状态（不回明文）").set_defaults(func=cmd_auth)
    pset = auth_sub.add_parser("set", help="把授权码写入钥匙串")
    pset.add_argument("auth_code", help="客户端专用密码")
    pset.add_argument("--user", help="指定账号（默认取 EXMAIL_USER 环境变量）")
    pset.set_defaults(func=cmd_auth)
    pclr = auth_sub.add_parser("clear", help="从钥匙串删除授权码")
    pclr.add_argument("--user", help="指定账号")
    pclr.set_defaults(func=cmd_auth)
    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
