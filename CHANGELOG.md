# OneDrive Hub v1.0.0

首个公开版本，适用于 TrueNAS SCALE 25.04 和 OneDrive 个人版。

- 在网页中按文件或目录选择常驻范围，保留目录结构，使用 rclone bisync 双向同步。
- 只读 WebDAV 提供按需访问，NAS 缓存默认 5 GiB，可查看用量、调整和清空。
- 两个 TrueNAS 应用都提供中文简介、使用方法和网页入口。支持跟随系统 admin 密码或重置独立密码。
- 随包提供 Compose 生成器、首次安装工具、Ubuntu 挂载示例和测试。

下载 ZIP 后先阅读 INSTALL.md。需要自行授权微软账号并生成本机配置。升级请保留原有 private、live 和同步记录。双向删除会传播到云端，请先用测试目录验证。
