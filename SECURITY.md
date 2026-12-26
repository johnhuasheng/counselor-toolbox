# 安全策略 / Security Policy

本工具处理学生个人信息，我们非常重视安全问题。

## 报告漏洞

**请不要在公开 Issue 中报告安全漏洞。** 请使用 GitHub 的 [私密漏洞报告](https://docs.github.com/zh/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)（仓库 Security 标签页 → Report a vulnerability）。

报告时请说明：影响的版本、复现步骤、可能的影响范围。请勿附带真实个人数据。

## 支持的版本

只对最新发布的版本提供安全修复。

## 威胁模型（简述）

本工具防护的是：

- 同一台电脑上的其他网页 / 程序通过浏览器访问本机服务（随机令牌 Cookie、Host 校验）；
- 数据库文件单独被复制或泄露（敏感字段加密）；
- 日志、临时文件、浏览器缓存中残留个人信息；
- 备份文件被他人获得（需要密码才能解密）。

本工具**不能**防护：能以你的系统账号登录这台电脑的人、恶意软件，或拿到了整个数据目录（含 `key.bin`）的人。请为电脑设置开机密码，并妥善保管备份文件和密码。
