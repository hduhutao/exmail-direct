# 更新日志

## v2.0.0（2026-12-16）

首次公开发布。

- 纯 Python 标准库实现（imaplib / smtplib），零第三方依赖
- IMAP/SMTP 直连腾讯企业邮箱（993 / 465）
- 凭据支持环境变量、600 权限凭据文件、macOS 钥匙串三种方式，不落盘、不外传
- 读取走 BODY.PEEK + readonly，不改已读标志
- 发信必须显式 `--confirm`，防止误发
- 中文关键词本地过滤搜索，绕开腾讯 IMAP 编码缺陷
- 统一 JSON 输出，便于脚本与 AI Agent 解析
- MIT 许可证
