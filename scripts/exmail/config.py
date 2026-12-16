"""凭据层 —— 全工具唯一接触授权码明文的模块。

平台自适应：授权码来源按优先级探测，上层只需 get_credentials()。
  1. 环境变量 EXMAIL_AUTH（任何平台，适合临时/自动化）
  2. 本地凭据文件 ~/.config/exmail-direct/credentials.json（跨平台，须 600 权限）
  3. macOS 钥匙串 security 命令（仅 macOS）

设计约束：
  - 授权码永不写入代码、日志、记忆；凭据文件由用户本人创建并设 600
  - 上层（client/cli）拿不到来源细节，只拿到 (user, auth)
  - 无可用凭据时抛 ConfigError，并给出对应平台的配置指引（不含明文）
"""

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

IMAP_HOST = "imap.exmail.qq.com"
IMAP_PORT = 993
SMTP_HOST = "smtp.exmail.qq.com"
SMTP_PORT = 465

KEYCHAIN_SERVICE = "exmail-direct"
DEFAULT_USER = ""  # 开源版不内置任何真实账号，须由使用者配置
CRED_FILE = Path.home() / ".config" / "exmail-direct" / "credentials.json"


class ConfigError(RuntimeError):
    """凭据缺失或凭据文件不安全。"""


@dataclass(frozen=True)
class Credentials:
    user: str
    auth: str


def _default_user() -> str:
    return (os.environ.get("EXMAIL_USER") or DEFAULT_USER).strip()


def _keychain_get(account: str) -> str | None:
    """仅 macOS：从钥匙串读授权码；无该项或失败返回 None。"""
    if sys.platform != "darwin":
        return None
    try:
        r = subprocess.run(
            ["security", "find-generic-password", "-a", account,
             "-s", KEYCHAIN_SERVICE, "-w"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def _credfile_get(account: str) -> str | None:
    """从 600 权限凭据文件读取；权限过宽直接拒绝（防止明文泄露）。"""
    if not CRED_FILE.exists():
        return None
    mode = CRED_FILE.stat().st_mode & 0o777
    if mode & 0o077:
        raise ConfigError(
            f"凭据文件权限过宽（{oct(mode)}），请执行 chmod 600 {CRED_FILE}"
        )
    try:
        data = json.loads(CRED_FILE.read_text(encoding="utf-8"))
    except Exception as e:
        raise ConfigError(f"凭据文件解析失败：{e}") from e
    auth = (data.get("auth") or "").strip()
    expected = (data.get("user") or account).strip()
    if expected != account:
        raise ConfigError("凭据文件中的 user 与请求的账号不一致")
    return auth or None


def get_credentials(user: str | None = None) -> Credentials:
    """取凭据。优先级：环境变量 > 600 凭据文件 > macOS 钥匙串。"""
    u = (user or _default_user()).strip()

    env_auth = os.environ.get("EXMAIL_AUTH", "").strip()
    if env_auth:
        return Credentials(user=u, auth=env_auth)

    file_auth = _credfile_get(u)
    if file_auth:
        return Credentials(user=u, auth=file_auth)

    kc_auth = _keychain_get(u)
    if kc_auth:
        return Credentials(user=u, auth=kc_auth)

    raise ConfigError(
        "未找到授权码。三选一配置：\n"
        "  1) 环境变量：export EXMAIL_AUTH='客户端专用密码'\n"
        "  2) 凭据文件：~/.config/exmail-direct/credentials.json "
        '内容 {"user":"...","auth":"..."}，并 chmod 600\n'
        "  3) macOS：python3 exmail.py auth set <授权码> 写入钥匙串"
    )


def keychain_set(auth: str, user: str | None = None) -> dict:
    """仅 macOS：把授权码写入系统钥匙串（-U 覆盖同账号旧项）。"""
    if sys.platform != "darwin":
        raise ConfigError("钥匙串仅 macOS 可用；其他平台请用环境变量或凭据文件")
    u = (user or _default_user()).strip()
    try:
        r = subprocess.run(
            ["security", "add-generic-password", "-a", u, "-s", KEYCHAIN_SERVICE,
             "-w", auth, "-U"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ConfigError(f"钥匙串写入失败：{e}") from e
    if r.returncode != 0:
        raise ConfigError(f"钥匙串写入失败：{r.stderr.strip()}")
    return {"ok": True, "account": u, "service": KEYCHAIN_SERVICE,
            "note": "授权码已存入 macOS 钥匙串，未写入任何文件"}


def keychain_delete(user: str | None = None) -> dict:
    """仅 macOS：从钥匙串删除授权码。"""
    if sys.platform != "darwin":
        raise ConfigError("钥匙串仅 macOS 可用")
    u = (user or _default_user()).strip()
    try:
        r = subprocess.run(
            ["security", "delete-generic-password", "-a", u, "-s", KEYCHAIN_SERVICE],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ConfigError(f"钥匙串删除失败：{e}") from e
    if r.returncode != 0:
        raise ConfigError(f"钥匙串删除失败（可能本就没有）：{r.stderr.strip()}")
    return {"ok": True, "account": u, "deleted": True}


def keychain_status(user: str | None = None) -> dict:
    """只回是否配置，绝不回明文。"""
    u = (user or _default_user()).strip()
    env_set = bool(os.environ.get("EXMAIL_AUTH", "").strip())
    file_set = CRED_FILE.exists()
    kc_set = _keychain_get(u) is not None
    if env_set:
        eff = "环境变量"
    elif file_set:
        eff = "凭据文件"
    elif kc_set:
        eff = "macOS 钥匙串"
    else:
        eff = "未配置"
    return {
        "ok": True,
        "account": u,
        "env_auth_set": env_set,
        "cred_file_set": file_set,
        "keychain_auth_set": kc_set,
        "effective_source": eff,
        "configured": env_set or file_set or kc_set,
        "imap": f"{IMAP_HOST}:{IMAP_PORT}",
        "smtp": f"{SMTP_HOST}:{SMTP_PORT}",
    }
