# OneDrive Hub for TrueNAS

把 OneDrive 个人版接入 TrueNAS SCALE。常用目录保留 NAS 副本并双向同步，其他文件通过只读 WebDAV 按需打开。Ubuntu 只挂载 NAS，无需保存微软授权。

**[下载 v1.1.0](https://github.com/FredMuir/truenas-onedrive-hub/releases/tag/v1.1.0)** · [安装与升级](INSTALL.md) · [版本记录](CHANGELOG.md)

## 一个应用，两个入口

| od-hub 内部服务 | 用途 | HTTPS 端口 |
|---|---|---|
| hub | 浏览、勾选常驻项、双向同步、缓存统计与只读 WebDAV | 18444 管理、18443 WebDAV |
| settings | 验证管理员身份，选择跟随 TrueNAS 密码或重置独立网页密码 | 18445 |

安装后，进入 TrueNAS 的「应用 → 已安装」，选择 od-hub查看简介和操作说明。两个服务分别使用独立的容器网络，密码服务仅挂载登录策略目录与只读 TLS 文件。整应用重启时两个入口会同时中断。两个网页均有可展开的「使用方法」。

## 日常使用

1. 在「云端文件」勾选文件或目录，点击「始终保留」。选中的目录包含之后新增的子项，不能同时选择父子路径。
2. 等「常驻管理」显示成功后，在 NAS 的 live 共享中编辑。每个任务独立保存 bisync 记录，串行执行，约每 3 分钟检查。右键或点击 ⋯ 可立即同步、暂停或重试。
3. 只需查看时使用 WebDAV。缓存默认 5 GiB，24 小时未访问时淘汰。打开中的文件可能暂时超出目标。调整或清空会短暂断开只读连接。
4. 「停止同步」会留下本地副本。要释放空间，请先关闭所有写入，使用「释放常驻空间」。它会下载比对内容，确认后移除本地文件。校验期间不能锁定外部编辑器。

## 部署范围与限制

- 面向可信局域网、单一管理员和单个 OneDrive 个人账号。实机验证环境为 TrueNAS SCALE 25.04.2.6、rclone 1.76.1。其他版本、企业盘、多人隔离和公网访问未验证。
- 跟随模式会通过固定证书指纹的 HTTPS 请求验证 TrueNAS 系统 admin。验证最多缓存 30 秒。独立模式只保存加盐 PBKDF2 校验值。重置仍需要有效的系统 admin 密码。请先阅读 [部署信任边界](INSTALL.md#登录与维护)。
- 文件名含某些通配符时请选父目录。目录缓存有延迟。Obsidian 的特殊排除规则仅对 Apps/ObsidianOneDrive 这一相对路径生效。
- 双向同步会传播删除。每次部署先用测试目录，保留独立备份。不要对相同路径同时启用 Cloud Sync、旧客户端或另一套 bisync。
- 本项目独立维护，与 TrueNAS、Microsoft 和 rclone 官方无隶属关系。rclone 与 Python 镜像由部署时拉取，发布包不含镜像或第三方二进制。

## 项目文件

- build.py 生成单个应用的 Compose 文件、TrueNAS 入口和说明。
- prepare.py 为新安装准备私有目录。升级时不要重新运行。
- hub/hub.py 和 hub/index.html 提供同步引擎与管理页，hub/access.py 和 hub/manage.py 负责登录与密码设置。
- hub/ubuntu.sh 为可选的全新 Ubuntu 客户端安装示例。已有挂载请先检查配置，不要覆盖。
