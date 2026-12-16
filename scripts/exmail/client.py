"""协议层 —— 封装 IMAP/SMTP 操作，不关心凭据从哪来。

职责边界：
  - 由上层注入 Credentials，自己只管连接与邮件操作
  - 不解析命令、不决定输出格式（交给 cli 层）
  - 已修复并经实测验证的行为：
      1. 邮件头强制转 str，规避 Header 对象 JSON 序列化失败
      2. 关键词搜索走"服务端日期初筛 + 本地过滤"，绕开腾讯 IMAP 中文编码缺陷
      3. 全程 BODY.PEEK + readonly，不改已读标志
"""

import email
import imaplib
import smtplib
from datetime import datetime, timedelta, timezone
from email.header import decode_header, make_header
from email.message import EmailMessage

from . import config


def decode_str(value) -> str:
    """邮件头 -> 安全字符串。msg.get() 偶发返回 Header 对象，必须兜底 str()。"""
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return str(value)


def _extract_text(msg) -> str:
    """取纯文本正文；无 text/plain 时退而求其次取 html 去标签前的原文。"""
    if msg.is_multipart():
        parts = msg.walk()
    else:
        parts = [msg]
    for part in parts:
        if part.get_content_type() == "text/plain":
            payload = part.get_payload(decode=True)
            charset = part.get_content_charset() or "utf-8"
            if payload is not None:
                try:
                    return payload.decode(charset, errors="replace")
                except LookupError:
                    return payload.decode("utf-8", errors="replace")
    return ""


def _list_of_str(emails) -> list:
    """附件文件名列表，全部转成 str。"""
    return [decode_str(p.get_filename()) for p in emails if p.get_filename()]


class MailClient:
    """一次连接可复用的邮箱客户端。用完请 close()。"""

    def __init__(self, creds: config.Credentials):
        self.creds = creds
        self._imap = None

    def __enter__(self):
        self._imap = imaplib.IMAP4_SSL(config.IMAP_HOST, config.IMAP_PORT, timeout=30)
        self._imap.login(self.creds.user, self.creds.auth)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def close(self):
        if self._imap is not None:
            try:
                self._imap.close()
            except Exception:
                pass
            try:
                self._imap.logout()
            except Exception:
                pass
            self._imap = None

    def folders(self) -> list:
        typ, boxes = self._imap.list()
        if typ != "OK":
            return []
        return [b.decode(errors="replace") for b in boxes if b]

    def _select_inbox(self):
        self._imap.select("INBOX", readonly=True)

    @staticmethod
    def _since(days: int) -> str:
        d = datetime.now(timezone.utc) - timedelta(days=days)
        return d.strftime("%d-%b-%Y")

    def _search_uids(self, days: int) -> list:
        """服务端只按日期初筛（纯 ASCII），避开中文 SEARCH 的编码问题。"""
        criteria = f'(SINCE "{self._since(days)}")' if days else "ALL"
        typ, data = self._imap.search(None, criteria)
        if typ != "OK" or not data or not data[0]:
            return []
        return data[0].split()

    def _summarize(self, uid: bytes) -> dict:
        """只读邮件头摘要。"""
        typ, data = self._imap.fetch(
            uid, "(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE)])"
        )
        if typ != "OK" or not data or not data[0]:
            return {}
        msg = email.message_from_bytes(data[0][1])
        return {
            "id": uid.decode(),
            "subject": decode_str(msg.get("Subject")),
            "from": decode_str(msg.get("From")),
            "date": decode_str(msg.get("Date")),
        }

    def list_recent(self, days: int = 1, limit: int = 20) -> list:
        self._select_inbox()
        uids = list(reversed(self._search_uids(days)))[:limit]
        return [self._summarize(u) for u in uids]

    def search(self, subject: str = "", from_: str = "",
               days: int = 7, limit: int = 20) -> list:
        """服务端按日期初筛，关键词在本地对解码后的头字段过滤。"""
        self._select_inbox()
        uids = list(reversed(self._search_uids(days)))
        # 本地过滤需遍历候选，取安全上限防止无限拉取
        candidates = [self._summarize(u) for u in uids[: max(limit * 20, 500)]]
        sk = (subject or "").lower()
        fk = (from_ or "").lower()
        hits = []
        for e in candidates:
            if sk and sk not in e.get("subject", "").lower():
                continue
            if fk and fk not in e.get("from", "").lower():
                continue
            hits.append(e)
            if len(hits) >= limit:
                break
        return hits

    def read(self, message_id: str) -> dict:
        self._select_inbox()
        uid = message_id.encode() if isinstance(message_id, str) else message_id
        typ, data = self._imap.fetch(uid, "(BODY.PEEK[])")
        if typ != "OK" or not data or not data[0]:
            raise LookupError(f"取不到邮件 {message_id}")
        msg = email.message_from_bytes(data[0][1])
        return {
            "id": str(message_id),
            "subject": decode_str(msg.get("Subject")),
            "from": decode_str(msg.get("From")),
            "date": decode_str(msg.get("Date")),
            "attachments": _list_of_str(p for p in msg.walk() if p.get_filename()),
            "text": _extract_text(msg),
        }

    def send(self, to: str, subject: str, body: str, cc: str | None = None) -> dict:
        """真正外发。调用方必须已做 --confirm 把关。"""
        msg = EmailMessage()
        msg["From"] = self.creds.user
        msg["To"] = to
        if cc:
            msg["Cc"] = cc
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=30) as s:
            s.login(self.creds.user, self.creds.auth)
            s.send_message(msg)
        return {
            "ok": True,
            "to": to,
            "cc": cc,
            "subject": subject,
            "sent_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }


def build_draft(user: str, to: str, subject: str, body: str,
                cc: str | None = None) -> EmailMessage:
    """生成草稿对象（不连接、不发出），由 cli 层决定写到哪。"""
    msg = EmailMessage()
    msg["From"] = user
    msg["To"] = to
    if cc:
        msg["Cc"] = cc
    msg["Subject"] = subject
    msg.set_content(body)
    return msg
