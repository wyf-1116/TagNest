# TagNest 0.2.0 群晖（Synology）首次安装与升级

适用于 DSM 7.2+。本教程全程使用 DSM 图形界面（File Station、文本编辑器、Container Manager 和浏览器），**不需要 SSH，也不要使用 Docker 命令行**。首次构建需要联网下载基础镜像和 Rust 依赖。

本包是 GitHub v0.2.0 的源码部署包 `TagNest-0.2.0-Synology.zip`。包内 `tagnest/Dockerfile` 是不依赖 BuildKit 的兼容版本（与仓库根 `Dockerfile` 的构建步骤和运行配置一致，仅去掉 BuildKit 语法和缓存挂载）；在 DSM 中请使用包内这个兼容 `Dockerfile`，不要替换为仓库根目录的 BuildKit 版本。

**安全提示**：首次试用只挂载少量歌曲的副本目录，不要直接挂载整个正式曲库；标签和歌词会写回挂载目录。`.env` 中的登录密码、`data/secret.key` 等属于敏感信息，不要公开、提交或发给他人。

## 1. 准备

1. 在「套件中心」安装 **Container Manager**（无需安装 Web Station）。
2. 用 File Station 将 `TagNest-0.2.0-Synology.zip` 上传到共享文件夹（如 `/volume1/docker`），右键解压。
3. 打开解压后的目录，确认只有单层 `tagnest/` 目录，且其中包含 `Dockerfile`、`docker-compose.yml`、`env.example`、`NAS.md`、`uid-check/compose-example.yaml`、`Cargo.toml`、`Cargo.lock`、`src/`、`web/`、`docker/entrypoint.sh`、`LICENSE`、`.dockerignore`（隐藏文件需在 File Station 开启显示）。
4. 在 File Station 新建专门的歌曲副本文件夹（如 `/volume1/docker/tagnest-trial-music`），只复制少量歌曲用于试用；**试用只挂载这个副本文件夹**，不要直接挂载整个正式曲库。
5. 按第 2 节在群晖界面自查本地账号 UID/主组 GID，再按第 3 节配置 `.env`。**不要猜测 UID/GID、不要使用 root、不要放宽为所有人可读写**。

## 2. 用临时项目自查本地账号 UID/主组 GID

1. 在 File Station 新建一个独立空目录（如 `/volume1/docker/tagnest-id`），不要放进 `tagnest` 项目目录，目录内先不放任何文件。
2. 打开 Container Manager →「项目」→「新增」，项目名称填 `tagnest-id`，路径选择上面的空目录。在项目编辑器中粘贴下面完整 YAML，**只把 `command` 中的 `tagnest` 改成你的本地账号用户名**，其余内容（包括缩进）保持不变：

```yaml
services:
  tagnest-id:
    image: busybox:1.37
    container_name: tagnest-id
    entrypoint: ["id"]
    command: ["tagnest"]
    user: "65534:65534"
    network_mode: "none"
    cap_drop: [ALL]
    read_only: true
    restart: "no"
    volumes:
      - type: bind
        source: /etc/passwd
        target: /etc/passwd
        read_only: true
        bind:
          create_host_path: false
```

包内 `tagnest/uid-check/compose-example.yaml` 与本段 YAML 内容一致，可对照。用户名必须是普通本地账号用户名，**不能以连字符 `-` 开头**，也不要填写域名账号格式。
3. 按向导完成创建；若项目页提供「构建」则先「构建」，再「操作」→「启动」。首次需联网拉取官方 `busybox:1.37` 镜像。
4. 容器只运行一次 `id` 后正常退出，项目显示已停止属预期行为（`restart: "no"` 不会自动重启）。
5. 打开 Container Manager →「容器」→ `tagnest-id` →「日志」（也可从项目日志查看），找到形如 `uid=...(...) gid=... groups=...` 的一行：
   - 只取前两个数字：`uid=` 后的数字填入 `.env` 的 `PUID`，`gid=` 后的数字填入 `PGID`；忽略组名和 `groups=` 之后的内容。
   - 由于只挂载了 `/etc/passwd`，组名可能缺失（如 `gid=100`），仍以 `gid=` 后的数字为准。
   - 示例（仅为格式说明，实际以日志为准）：`uid=1026(alice) gid=100(users) groups=100(users)`。

**信任边界**：该临时容器只读挂载本机 `/etc/passwd`（本地账号清单，含用户名、UID、主组 GID 等），**不挂载 `/etc/shadow`，不读取密码哈希**；容器以非 root `65534:65534` 运行，无网络，移除全部 capabilities，根文件系统只读，仅只读挂载 `/etc/passwd`，`bind.create_host_path: false` 不会在宿主机自动创建路径，不挂载任何其他路径。该容器仍可读取上述账号清单，仅用于本次 UID/GID 自查。

**排错**（只针对临时项目 `tagnest-id`，不要修改或删除 `tagnest` 项目）：
- 镜像拉取失败：拉取 `busybox:1.37` 需要联网，检查 DSM 网络/代理/镜像仓库连通性后重试；不要改用未经验证的镜像。
- 日志提示用户不存在或没有 `uid=...` 行：确认 `command` 中是普通本地用户名（区分大小写、不以 `-` 开头、非域名格式）；只修正用户名后重试。
- 项目无法创建/启动，或绑定 `/etc/passwd` 失败/权限不足：**停止，不要放宽权限**；不要把 `user` 改为 root，不要改 `network_mode`、`cap_drop`、`read_only`，也不要增加挂载路径或改为挂载 `/etc`、`/etc/shadow`。
- 如果按上述步骤仍不可用，停止操作，不要继续后续安装。

6. 完成后在 Container Manager →「项目」→ `tagnest-id` →「操作」→「删除」清理该临时项目（如仍在运行先停止）；空目录可在 File Station 删除。仅清理 `tagnest-id` 临时项目。

## 3. 必须配置 `.env`（创建或重建项目前完成）

`env.example` 只是模板：默认使用试用副本目录 `/volume1/docker/tagnest-trial-music`，密码为空（`TAGNEST_PASSWORD=''`）。**必须完成以下配置后才能创建或重建 Container Manager 项目**，否则不要启动。

1. 在 File Station 中右键 `env.example` → 用 DSM 文本编辑器打开。
2. 按实际环境填写：
   - `TAGNEST_PASSWORD=''`：**必填**，把空引号替换为足够长的强密码，用单引号包裹，密码内不要含单引号；登录密码不是 DSM 密码。不要留空。
   - `TAGNEST_HOST_MUSIC=/volume1/docker/tagnest-trial-music`：首次安装必须填第 1 节的专门试用副本文件夹；升级时保留原有音乐目录挂载，不要改成正式曲库或猜测路径。该目录需允许 `PUID`/`PGID` 读写。
   - `PUID`、`PGID`：分别填入第 2 节日志中 `uid=`、`gid=` 后的数字；必须为非 root，且属于有试用目录访问权限的本地账号。不要保留模板中的 `1000` 示例值，也不要填 `0`。
   - `TAGNEST_HTTP_PORT=8080`：确认端口未被占用且未被防火墙拦截。
   - `TAGNEST_THREADS=2`、`TZ=Asia/Shanghai`。
3. 保存后用 File Station 将 `env.example` 重命名为 `.env`（如未显示隐藏文件，可在 File Station 设置中开启显示；`.env` 需与 `docker-compose.yml` 同目录）。
4. 在项目目录用 File Station 新建 `data` 文件夹。
5. **先完成 `.env` 再创建 Container Manager 项目**，否则项目读取不到配置；修改 `.env` 后需停止项目并重新构建/启动使配置生效。

## 4. 首次安装：在 Container Manager 创建项目

1. 打开 Container Manager →「项目」→「新增」。
2. 项目名称填 `tagnest`，路径选择包含 `Dockerfile` 的 `tagnest` 目录。
3. 来源：若界面提供选用现成 `docker-compose.yml` 的选项，直接选用；若界面要求创建或编辑 compose，先在 File Station 备份原 `docker-compose.yml`（如另存为 `docker-compose.yml.bak`），再用 DSM 文本编辑器打开原文件复制全部原文，在项目编辑器中粘贴。确认 YAML 中包含 `build: .` 和 `image: tagnest:0.2.0`（不要使用 `latest`），并保留 `${TAGNEST_PASSWORD}`、`${PUID}`、`${PGID}` 等变量引用、挂载和端口，不要把密码直接写入 YAML。
4. 按向导完成创建，不需要 Web Station。

## 5. 首次安装：构建、启动与验证

1. 进入项目 `tagnest` →「操作」→「构建」，等待完成；首次较慢，可在日志中查看进度。若创建向导已自动构建/启动，仍按下面步骤核对。
2. 构建完成后 →「操作」→「启动」。
3. 在「容器」中确认 `tagnest` 状态为运行中，并核对容器使用的镜像为 `tagnest:0.2.0`，不是 `latest` 或旧版本。
4. **登录**：浏览器打开 `http://NAS_IP:8080`（或所填端口），用 `.env` 中的 `TAGNEST_PASSWORD` 登录；确认网页正常显示，侧边栏版本为 `v0.2.0`。
5. **扫描与验证**：在界面扫描 `/music`（宿主机试用副本），确认只看到副本中的歌曲；若为空，核对 `TAGNEST_HOST_MUSIC` 路径和权限。只在副本文件夹中测试写标签/歌词，确认仅副本内歌曲变化、原曲库不受影响。标签和歌词会写回挂载目录。
6. **日志**：Container Manager →「项目」或「容器」→ `tagnest` →「日志」，查看构建与运行信息。

## 6. 从旧版（0.1.0）升级到 0.2.0（保留数据与配置）

升级全程使用 DSM 图形界面，不需要 SSH。以下备份在确认新版成功前不要删除。

1. **停止旧项目**：Container Manager →「项目」→ `tagnest` →「操作」→「停止」，确认容器已停止，避免写入与备份不一致。
2. **备份**（File Station）：先在项目目录之外新建独立备份目录（如 `/volume1/docker/tagnest-backup-0.2.0`）。开启显示隐藏文件后，**首先将整个旧项目目录（含旧源码及 `.env`、`.dockerignore` 等全部隐藏文件、`data/` 和自定义配置）完整复制到该备份目录**，作为回滚用的完整旧项目副本；不要只备份部分文件。随后核对备份中至少包含：
   - `.env`（登录密码、PUID/PGID、端口、音乐目录、时区等环境配置）；
   - `data/` 整个目录（包含 `config.json` 中的音乐目录、分隔符、歌词/刮削等自定义配置与音乐源接口，`secret.key`，`library.redb`，`covers/` 等）；
   - 自定义的 `docker-compose.yml`，或记录原有挂载、端口、环境变量等自定义配置；
   - 如试用副本中已有需要保留的修改，也一并备份副本目录。`.env` 与 `data/secret.key` 属敏感信息，请妥善保存，不要公开或发给他人。
3. **准备新版源码**：将 `TagNest-0.2.0-Synology.zip` 上传到 File Station 新建的临时目录（如 `/volume1/docker/tagnest-0.2.0-src`），右键解压，确认只有单层 `tagnest/`，并核对其中包含第 1 节所列文件。不要直接解压并覆盖旧项目目录。
4. **更新源码并保留数据**：在 File Station 的原项目目录中，仅删除并替换程序文件：`src/`、`web/`、`docker/`、`Cargo.toml`、`Cargo.lock`、`Dockerfile`、`LICENSE`、`.dockerignore`、`NAS.md`、`env.example`、`uid-check/`；然后从第 3 步解压出的 `tagnest/` 中复制对应文件回原项目目录。**严禁删除、覆盖或清空 `.env`、`data/`，也不要改动挂载的试用副本；自定义的 `docker-compose.yml` 不要直接用新包覆盖**（若原 YAML 没有自定义，可用新包 `docker-compose.yml` 替换，其镜像已为 `tagnest:0.2.0`）。替换前再次确认备份完整。
5. **更新项目 YAML 镜像为 `tagnest:0.2.0`**：打开 Container Manager →「项目」→ `tagnest` →「操作」→「编辑」（或项目 YAML 编辑）：
   - 将 `image:` 改为 `tagnest:0.2.0`（旧版可能是 `tagnest:latest` 或旧标签；不要继续使用 `latest`）；
   - 保留 `build: .` 以使用新源码构建；
   - 逐项核对并保留原有挂载（如 `./data:/data`、`${TAGNEST_HOST_MUSIC}:/music`）、端口（如 `${TAGNEST_HTTP_PORT:-8080}:8080`）、环境变量（`PUID`、`PGID`、`TAGNEST_PASSWORD`、`TZ`、`TAGNEST_THREADS` 等）及自定义配置，不要改变挂载路径，不要把正式曲库挂进来；
   - 保存 YAML。若界面不支持直接编辑项目 YAML，可在 File Station 中仅修改原 `docker-compose.yml` 的 `image:` 行（先保留备份）。
6. **重建并启动**：Container Manager →「项目」→ `tagnest` →「操作」→「构建」，等待构建日志完成 →「操作」→「启动」。只重启而不构建可能继续使用旧镜像，必须执行构建后启动。
7. **核对镜像与网页**：
   - 在 Container Manager 的容器详情/项目信息中核对运行镜像为 `tagnest:0.2.0`，不是 `latest` 或 `0.1.0`；
   - 浏览器打开 `http://NAS_IP:端口`，用 `.env` 中的密码登录，确认网页正常且侧边栏版本为 `v0.2.0`；
   - 确认原挂载与自定义配置仍在：查看「设置 → 音乐目录」「音乐源接口」、分隔符和歌词/刮削设置，扫描 `/music`，确认只看到试用副本且数据仍在；查看日志无异常。
8. 确认无误后再清理临时源码目录；备份建议保留一段时间。若任一项不符合，停止项目，不要继续扫描或写入，按备份恢复并查看排错。如需回滚，停止项目后从第 2 步的完整备份恢复旧项目目录（含旧源码、`.env`、`data/` 与自定义 YAML），再构建并启动旧版本。

## 7. 排错

- **构建失败**：确认项目目录中的 `Dockerfile` 来自本包（兼容版，不依赖 BuildKit），不要替换为仓库根目录的 BuildKit 版本；确认源码文件完整（`Cargo.toml`、`Cargo.lock`、`src/`、`web/`、`docker/entrypoint.sh` 等）；检查网络连通性、Docker Hub 与 crates 下载是否正常，并查看构建日志。若日志仍提示 BuildKit 或 cache mount 相关错误，核对 `Dockerfile` 没有残留 `# syntax=docker/dockerfile:1` 或 `RUN --mount=type=cache`。
- **升级后仍是旧版本/旧镜像**：核对项目 YAML 的 `image` 是否为 `tagnest:0.2.0`、是否保留 `build: .`、项目路径是否指向刚更新的源码目录；确认已执行「构建」后再「启动」，并在容器详情核对运行镜像和网页侧边栏版本 `v0.2.0`。
- **无法登录**：检查 `.env` 中 `TAGNEST_PASSWORD` 是否已填写且不为空、单引号是否成对、是否有多余空格；密码内不要含单引号。修改 `.env` 后停止项目并重新构建/启动。不要用 DSM 密码代替。
- **写入或数据目录权限错误**：确认 `PUID`/`PGID` 为非 root、与第 2 节自查数字一致，且与目录权限/ACL 匹配；可在 DSM 控制面板的「共享文件夹」中为该账号/组授予试用副本所需读写权限。不要使用 root 或放宽为所有人可读写，权限不足时不要继续写入。
- **扫描为空或端口打不开**：核对 `.env` 的 `TAGNEST_HOST_MUSIC` 是否为试用副本的完整路径、项目挂载是否仍为 `/music`、端口是否被占用或被 DSM 防火墙拦截，并查看容器日志。
- **UID 自查临时项目异常**：只针对 `tagnest-id` 按第 2 节排错，不要修改或删除 `tagnest` 项目，也不要放宽临时容器的权限、网络或挂载。
- **升级后配置或数据异常**：立即停止项目，不要继续扫描或写入；确认 `.env`、`data/` 和原 YAML 挂载没有被覆盖，必要时从备份恢复后再构建/启动。
