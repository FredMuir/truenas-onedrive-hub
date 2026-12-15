# 安装与升级

适用环境为 TrueNAS SCALE 25.04 自定义应用、静态 IPv4、可通过 443 访问的系统管理 API 和一个名为 admin 的系统管理员。请先确认系统允许此账号用密码访问 API。示例 IP、路径和 UID:GID 都要换成自己的值。

## 首次安装

1. 在 NAS 创建专用 POSIX 数据集（示例 /mnt/pool/drive）和无管理权限的服务用户（示例 3101:3101）。数据集下的 live、cache 和 private 使用同一个文件系统，不能分成独立子数据集。服务用户需要读写权限。仅向可信设备开放 18443、18444、18445 TCP。确认容器能连接 NAS 的 443 端口和微软服务。
2. 在可信电脑解压发行包，用 Python 3.11 或更新版本和 [rclone](https://rclone.org/onedrive/) 完成微软授权。以下为 Bash 示例。配置文件只包含名为 od 的个人 OneDrive，勿启用配置文件密码。请在自己的私有目录操作，避免录屏或将输出写入日志。

```bash
umask 077
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
rclone config --config ./personal.conf
rclone lsd od: --config ./personal.conf
python prepare.py --ip 192.0.2.10 --config ./personal.conf
```

3. 将一次显示的 odread 密码存入密码管理器。用可信加密通道把 generated/private 整个目录放到数据集根目录，包含隐藏标记 .hub-ready 和空目录 hub-auth。确认 private 下有 rclone.conf、cert.pem、key.pem、dav.users。创建同级空目录 live、cache。将这三个目录及内容归属服务用户，private 及子目录权限 0700，私有文件 0600。禁止共享数据集根目录、private 或 cache。离线保护或移除电脑上的授权副本。
4. 核对 **TrueNAS 管理页面** 证书的 SHA-256 指纹。可用以下命令读取并和可信管理终端上的指纹比对。不要使用刚生成的 Hub 证书指纹。

```bash
openssl s_client -connect 192.0.2.10:443 </dev/null 2>/dev/null | openssl x509 -noout -fingerprint -sha256
python build.py --ip 192.0.2.10 --dataset /mnt/pool/drive --uid 3101:3101 --pin '替换为核对过的64位十六进制指纹，可带冒号'
```

5. 进入 TrueNAS「应用 → 发现应用 → 自定义应用 → 通过 YAML 安装」。仅创建 od-hub，粘贴 generated/od-hub.yaml 全文。文件使用兼容 YAML 的 JSON 语法，包含内嵌源码。需要能拉取 Python 与 rclone 镜像。
6. 用 openssl x509 -in generated/private/cert.pem -noout -fingerprint -sha256 核对两个网页证书后再输入密码。访问 https://192.0.2.10:18444/ ，用 admin 和系统密码登录。先选一个云端测试目录，等待常驻成功。分别在 live 和云端写入不同的测试文件，每次点立即同步并确认另一端出现。通过 https://192.0.2.10:18443/ 用 odread 读取文件并查看缓存用量。只读账号可读取整个云盘。

## 可选 Ubuntu 客户端

在 TrueNAS 开启 NFS，仅导出 /mnt/pool/drive/live 给指定客户端 IP，允许读写，Mapall 用户和组设为服务用户和组。NFS 只用于隔离的可信网络。只把应用公钥证书 cert.pem 复制为客户端 hub/odhub.crt，绝不分发 key.pem。

全新 Ubuntu 上检查 hub/ubuntu.sh 后以普通用户运行。它会用 sudo 安装软件、写入 /etc/fstab 并启用用户服务，按提示输入 odread 密码。已有挂载应手动整合。

```bash
NAS_IP=192.0.2.10 NFS_PATH=/mnt/pool/drive/live sh hub/ubuntu.sh
findmnt -T /mnt/od-live
systemctl --user status od-cloud.service
ls ~/od-cloud
```

在 /mnt/od-live 编辑，在 ~/od-cloud 只读浏览。客户端 rclone 只连 NAS，关闭磁盘 VFS 缓存。其配置内的混淆密码可还原，请限制文件权限。未登录时用户服务可能不会启动。

## 按需编辑挂载

先验证 od-cloud.service 已经运行。v1.2.0 的 prepare.py 在新安装时生成 private/edit.key。旧版升级只在该文件不存在时用下列命令生成，在私有目录执行，并将结果归属应用服务用户，权限 0600。禁止重跑 prepare.py。

```bash
python3 -c "import secrets,os; os.umask(0o077); open('edit.key','x').write(secrets.token_urlsafe(48))"
```

通过受信任通道仅将此密钥交给指定 Ubuntu 用户，存入 ~/.config/od-hub/edit.key，权限 0600。它允许写入全部非常驻普通文件，不能交给只读用户。不要上传到云盘或仓库。NAS 使用原来的 18444 HTTPS 端口提供 /edit。撤销时替换 NAS 上的 edit.key 并重启客户端。已有 odread 密码仍然只能读。

Ubuntu 需要 Python 3、libfuse.so.2、fusermount、curl 和用户 systemd。安装脚本校验并加载 fusepy 3.0.1。先核对安装路径，脚本管理专用的 od-edit.service 和 ~/.local/share/od-edit。以普通用户运行：

```bash
NAS_IP=192.0.2.10 sh hub/install-edit.sh
findmnt -M ~/od-edit
systemctl --user status od-edit
```

在 ~/od-edit 打开普通文件，路径与 ~/od-cloud 一致。已有常驻路径仅可通过 live 共享修改。新建、修改、文件改名和删除均会传到云端。仅支持已有目录，禁止特殊名称、仅改变大小写的改名及超过 64 MiB 的写入。编辑时需能访问 NAS。不要在挂载未就绪时写入空挂载点。该挂载面向轻量文档，避免用作数据库、虚拟磁盘或多客户端协作盘。

### 队列、冲突与恢复

- 客户端逐次通过 HTTPS 提交写入，NAS 使用 private/edits.sqlite 的 FULL 同步事务保存。应用的保存操作可能分为截断、写入等多步，确认的是每次系统调用。NAS 不可达时请检查编辑器错误并另存本地。公网断开时，已在队列中的内容保留，未缓存内容可能无法打开。
- 约 10 秒无变化后开始上传，按文件比较原内容摘要，回读核对。改名先传目标后处理源。暂停全部也会暂停出队。失败约 45 秒后重试，重启继续。云端内容与预期不符时保留两端，阻塞后续队列。检查与写入并非云端原子操作，避免多端同时编辑。网页看待上传数、错误和活动记录。
- 请监控数据集空间。只读缓存默认 5 GiB，队列、旧版本和删除前副本独立计量，历史不会自动清理。空闲不足时会拒绝写入。释放空间时优先处理其他文件，勿直接删除数据库。清缓存会中断读取，无法清除队列。已验证的编辑副本通常保留约四分钟，期间其他设备更新可能延迟可见。
- 冲突处理先停止客户端写入，暂停并等待正在上传的任务退出，停应用后完整备份 private（含 SQLite 附属文件）。在可信主机的私有目录用 `python recover_edits.py /path/to/edits.sqlite ./new-export` 导出副本。manifest.jsonl 中 files 是编辑状态、flight 是本轮待确认内容、archive 是历史副本，null 文件表示删除意图。不要将导出目录公开。对比云端和导出内容，独立保存双方版本。若决定完成当前 flight，可在备份后将云端该文件手工调整到与 flight 相同的内容，恢复后等待核对，删除意图必须单独确认。不要强制清空队列。
- 回退前先确认待上传为零并备份，停用 od-edit.service，恢复原只读入口。不得在旧版运行时丢弃新版数据库。单盘故障、强制删除数据库或多端竞争无法由软件完全兜底。

## 登录与维护

- https://192.0.2.10:18445/password 使用系统 admin 验证，可切换到独立密码或恢复跟随。浏览器可能记住 Basic 登录，改密后用隐私窗口复核。应用接收系统密码并通过固定证书指纹的 HTTPS 向 NAS 验证，使用前请审查代码并信任宿主机。不要通过证书异常的页面输入密码。
- NAS 管理证书变更时需重新核对指纹并重新构建 od-hub。Hub 自签证书有效期一年，到期前更新 private 下的证书和对应私钥，重启 od-hub并更新客户端信任。不要重新生成整个 private。

## 升级与回退

1. 在独立目录解压新版本，检查发布包校验值。关闭客户端写入，暂停全部同步，等待运行和释放任务结束。若已有编辑服务，应在暂停之前先确认待上传为零。私下备份所有旧应用的 Compose 配置及完整 private 和 live，记录暂停状态、规则和缓存上限。
2. 只按原参数运行 build.py。不要运行 prepare.py 或 Ubuntu 初装脚本。检查挂载源、UID:GID、证书指纹及三个端口。升级期间网页和只读 WebDAV 会短暂中断。
3. **仅从 v1.0.0 升级时**，先停用 od-hub-admin 以释放 18445，暂时保留该应用。用 generated/od-hub.yaml 更新 od-hub。若 TrueNAS 25.04 没有刷新应用说明，在备份后仅重新注册 od-hub，保留数据集和卷。不要同时启动两套同步任务。
4. 验证 od-hub 运行、两个网页入口、登录方式、常驻列表、NFS 和 WebDAV 读取。binary 是一次性复制程序，成功退出属正常。恢复原暂停状态，检查同步成功及缓存。全部通过后才移除旧 od-hub-admin 注册，保留数据和卷。之后只需更新 od-hub。
5. 若失败，暂停写入和同步，停止新版，恢复旧 od-hub 配置。回退到 v1.0.0 时再恢复旧 od-hub-admin。核对数据差异与任务记录再恢复同步，避免两套服务争用端口。
- 同步失败先查活动记录、授权和磁盘空间。不要删除同步清单强行重建。首次以云端为准，后续使用 rclone bisync。遇到全部文件变更且两端文件名集合相同且非空时会以 --force 重试，文件名相同不代表内容相同。批量改写前请保留独立备份。

## 本地测试

运行 python test_build.py。再在项目根目录设置 RC 指向 rclone 可执行文件，运行 python hub/test_local.py 及 python hub/test_edits.py。Windows 上另装 Chrome 与 playwright 后可运行 python hub/test_ui.py。后者需要空闲的 8443、8444 和 5572 端口，使用临时目录模拟云盘，请在隔离测试环境中执行。
