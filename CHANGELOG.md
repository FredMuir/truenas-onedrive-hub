# OneDrive Hub v1.2.0

- Ubuntu 新增 ~/od-edit 按需读写，支持已有目录中的普通文件创建、编辑、改名和删除，单文件最大 64 MiB。
- NAS 持久队列支持中断重试、重启恢复、内容核验和冲突保留。网页增加队列状态，另提供离线副本导出工具。
- 保留单应用、原常驻同步、5 GiB 默认读缓存和只读 WebDAV。升级需单独配置 edit.key 并安装客户端，详见 INSTALL.md。
- NAS 离线时不能确认写入，历史副本需监控空间。请避免多端同时修改同一文件。

# OneDrive Hub v1.1.0

- TrueNAS 只需安装一个 od-hub，应用详情提供网盘管理和密码重置入口。保留独立容器、网络和挂载权限。
- 网页、WebDAV 端口、密码跟随与独立模式、同步规则、缓存和 Ubuntu 路径保持兼容。重启应用会同时中断两个网页及 WebDAV。
- 从 v1.0.0 升级请先阅读 INSTALL.md。先停旧 od-hub-admin，验证新版正常后再移除旧应用。不要重新初始化 private。

# OneDrive Hub v1.0.0

首个公开版本，适用于 TrueNAS SCALE 25.04 和 OneDrive 个人版。

- 在网页中按文件或目录选择常驻范围，保留目录结构，使用 rclone bisync 双向同步。
- 只读 WebDAV 提供按需访问，NAS 缓存默认 5 GiB，可查看用量、调整和清空。
- 两个 TrueNAS 应用都提供中文简介、使用方法和网页入口。支持跟随系统 admin 密码或重置独立密码。
- 随包提供 Compose 生成器、首次安装工具、Ubuntu 挂载示例和测试。

下载 ZIP 后先阅读 INSTALL.md。需要自行授权微软账号并生成本机配置。升级请保留原有 private、live 和同步记录。双向删除会传播到云端，请先用测试目录验证。
