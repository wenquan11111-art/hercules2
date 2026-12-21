# Hercules：Linux 纯 Docker 安装

适用环境：x86-64 Linux、Docker Engine 28.0 或更新版本，以及 Bash。安装、启停和扩缩容不需要 Docker Compose，也不需要源码或重新构建镜像。以下命令在可以调用 Docker 的同一个 Bash 会话中运行。

## 1. 校验并导入三个镜像

把下表中的三个归档和 `hercules-linux-amd64.SHA256SUMS` 复制到 Linux 主机上的同一目录。若要运行自动验收，同时复制 `smoke.py` 和 `daemon_smoke.py`。

| 归档 | 导入后的镜像 | 用途 |
| --- | --- | --- |
| `hercules-app-linux-amd64.tar.gz` | `hercules-app:local-amd64` | CLI、API、UI 和运行调度 |
| `hercules-browser-broker-linux-amd64.tar.gz` | `hercules-browser-broker:local-amd64` | 发现 Chrome 执行器并分配会话 |
| `hercules-chrome-linux-amd64.tar.gz` | `hercules-chrome:local-amd64` | 独立 Chromium 执行器 |

```bash
docker version --format '{{.Server.Os}}/{{.Server.Arch}}'  # 期望 linux/amd64
sha256sum -c hercules-linux-amd64.SHA256SUMS

for component in app browser-broker chrome; do
  docker image load --input "hercules-${component}-linux-amd64.tar.gz" || break
done

docker image inspect --format '{{.Os}}/{{.Architecture}} {{index .RepoTags 0}}' \
  hercules-app:local-amd64 \
  hercules-browser-broker:local-amd64 \
  hercules-chrome:local-amd64
```

只有三个校验和都显示 `OK`，三个镜像也都显示 `linux/amd64` 后再继续。三个归档可以单独导入，但完整部署需要三者。`.tar.gz` 大小是传输体积，不是 Docker 解包之后的磁盘占用。

## 2. 创建隔离网络和持久卷

下面的命令面向全新安装。若使用已有部署前缀，先检查同名资源，不要重复创建。SQLite、用例、运行和证据在项目卷中，用户设置在 home 卷中。

<!-- bootstrap-start -->
```bash
P=${P:-hercules}
UI_PORT=${UI_PORT:-7373}

docker network create --internal "${P}-browser-client"
docker network create --internal "${P}-browser-workers"
docker network create "${P}-app-egress"
docker network create "${P}-chrome-egress"

docker volume create "${P}-project"
docker volume create "${P}-home"
```
<!-- bootstrap-end -->

应用和调度器共享 `browser-client`。调度器和 Chrome 共享 `browser-workers`。应用和 Chrome 分别通过自己的网络访问测试目标或模型服务，Chrome 不挂载项目或应用凭据。不向宿主机发布任何 CDP 端口。

## 3. 启动 Chrome、调度器和应用

先定义以下函数。初次安装默认启动一个执行器，之后可以复用 `start_chrome` 新增副本。`start_app` 的参数是 Hercules 并发数，范围为 1–8，不应高于 Chrome 副本数。

<!-- functions-start -->
```bash
wait_healthy() {
  local status attempt
  for ((attempt = 0; attempt < 60; attempt++)); do
    status=$(docker inspect --format '{{.State.Health.Status}}' "$1") || return 1
    case "$status" in
      healthy) return 0 ;;
      unhealthy) break ;;
    esac
    sleep 2
  done
  printf '健康检查失败：%s\n' "$1" >&2
  return 1
}

start_chrome() {
  local container="${P}-chrome-$1"
  local vnc_port=$(( ${NOVNC_PORT_BASE:-6080} + $1 - 1 ))
  local -a vnc_env=(-e "VNC_RESOLUTION=${VNC_RESOLUTION:-1440x900x24}")
  if [[ -n ${VNC_PASSWORD:-} ]]; then
    vnc_env+=(-e "VNC_PASSWORD=${VNC_PASSWORD}")
  fi
  docker create --pull=never --platform linux/amd64 \
    --name "$container" --restart unless-stopped --init \
    --network "${P}-chrome-egress" --read-only \
    -p "127.0.0.1:${vnc_port}:6080" \
    --security-opt no-new-privileges --cap-drop ALL \
    --cpus "${CHROME_CPUS:-1.5}" --memory "${CHROME_MEMORY:-2048m}" \
    --shm-size "${CHROME_SHM:-1g}" --pids-limit 1024 \
    --tmpfs "/tmp:size=${CHROME_TMP_SIZE:-512m},mode=1777" \
    "${vnc_env[@]}" \
    hercules-chrome:local-amd64 &&
  docker network connect --alias chrome "${P}-browser-workers" "$container" &&
  docker start "$container" &&
  wait_healthy "$container"
}

start_app() {
  local container="${P}-app"
  local -a runtime_env=(-e HERCULES_CDP_ENDPOINT=ws://browser-broker:9222/cdp)
  if [[ -n ${HERCULES_ENV_FILE:-} ]]; then
    runtime_env=(--env-file "$HERCULES_ENV_FILE" "${runtime_env[@]}")
  fi
  docker create --pull=never --platform linux/amd64 \
    --name "$container" --restart unless-stopped \
    --network "${P}-app-egress" \
    -p "127.0.0.1:${UI_PORT}:7373" \
    --mount "type=volume,source=${P}-project,target=/work" \
    --mount "type=volume,source=${P}-home,target=/home/hercules/.hercules" \
    "${runtime_env[@]}" \
    hercules-app:local-amd64 \
    serve --project /work --host 0.0.0.0 --port 7373 --allow-remote --parallel "$1" &&
  docker network connect "${P}-browser-client" "$container" &&
  docker start "$container" &&
  wait_healthy "$container"
}
```
<!-- functions-end -->

如果有自己的模型服务，可在启动应用前设置 `HERCULES_ENV_FILE=/绝对路径/hercules.env`。请勿把密钥写进镜像或 Git；`--env-file` 的内容对有 Docker 管理权限的人可见。用现有项目配置覆盖 `egress.local_hosts` 时，应保留 `browser-broker`。要连接 Docker 宿主机上的模型或测试服务，在相应容器中增加适用的宿主机地址配置；容器内的 `127.0.0.1` 不指向宿主机。

按顺序启动：

<!-- start-start -->
```bash
start_chrome 1 &&
docker create --pull=never --platform linux/amd64 \
  --name "${P}-broker" --restart unless-stopped \
  --network "${P}-browser-client" --network-alias browser-broker \
  --read-only --security-opt no-new-privileges --cap-drop ALL \
  -e CHROME_SERVICE=chrome \
  hercules-browser-broker:local-amd64 &&
docker network connect "${P}-browser-workers" "${P}-broker" &&
docker start "${P}-broker" &&
wait_healthy "${P}-broker" &&
start_app 1
```
<!-- start-end -->

如启动失败，可用 `docker ps -a` 和 `docker logs --tail 30 "${P}-chrome-1"` 检查。应用日志可能含有一次性登录链接，不要将未脱敏的日志发给他人。

## 4. 访问与验收

```bash
docker ps --filter "name=${P}-"
docker exec "${P}-app" hercules version
docker exec "${P}-app" hercules ui --print
docker exec -i "${P}-app" python - 1 < smoke.py
```

在 Linux 主机的浏览器打开一次性链接；需要交互式登录流程录制或实时观察浏览器画面时，同时打开对应 Chrome 副本的 noVNC 桌面（第 1 个副本默认 `http://127.0.0.1:6080/vnc.html?autoconnect=true&resize=scale`，第 2 个副本为 `6081`，以此类推）。若从另外一台机器访问，建立 SSH 转发 `ssh -N -L 127.0.0.1:7373:127.0.0.1:7373 -L 127.0.0.1:6080:127.0.0.1:6080 user@linux-host`，再在客户端浏览器打开。若自定义了 `UI_PORT`，同时调整转发目标端口；若直接访问宿主机上的自定义端口，替换登录链接中的端口，保留路径和查询参数。

持久化验收适合在专用新部署上运行。以下操作会重建应用容器，但保留命名卷；先等在跑的任务结束。

```bash
docker exec -i "${P}-app" python - create < daemon_smoke.py &&
docker stop "${P}-app" &&
docker rm "${P}-app" &&
start_app 1 &&
docker exec -i "${P}-app" python - verify < daemon_smoke.py
```

## 5. 扩容和缩容

每个 Chrome 容器同一时间服务一个会话。所有副本须在 `browser-workers` 网络上使用同一个 `chrome` 别名，不需要为每个副本开放 CDP 端口（noVNC 端口会按 `6080 + 副本号 - 1` 自动递增映射到 `127.0.0.1`）。新增第二个副本：

```bash
start_chrome 2
docker exec -i "${P}-app" python - 2 < smoke.py
```

等当前任务结束，再重建应用以启用两个并发运行。继续使用相同的卷：

```bash
docker stop "${P}-app" &&
docker rm "${P}-app" &&
start_app 2
```

缩回一个副本前同样先等在跑的任务结束。降低并发上限，再移除第二个执行器：

```bash
docker stop "${P}-app" &&
docker rm "${P}-app" &&
start_app 1 &&
docker stop "${P}-chrome-2" &&
docker rm "${P}-chrome-2" &&
docker exec -i "${P}-app" python - 1 < smoke.py
```

每副本的默认上限为 1.5 CPU、2048 MiB 内存、1 GiB 共享内存和 512 MiB `/tmp`。可在创建前设置 `CHROME_CPUS`、`CHROME_MEMORY`、`CHROME_SHM`、`CHROME_TMP_SIZE`、`VNC_RESOLUTION` 和 `VNC_PASSWORD`，并用 `docker stats --no-stream` 查看实际资源使用。按副本数给宿主机和应用预留内存。

## 6. 停机与保留数据

先停止应用，再停止调度器和所有 Chrome 容器。以下是只有一个副本时的命令，扩容过的部署需加上其余副本的名称：

```bash
docker stop "${P}-app" "${P}-broker" "${P}-chrome-1"
docker rm "${P}-app" "${P}-broker" "${P}-chrome-1"
```

网络和两个命名卷均保留；重新部署时跳过已完成的第 2 节。不要删除 `${P}-project` 或 `${P}-home`，除非已备份且确定不再需要其中的数据。拆分版运行基于内网 `browser-broker`（CDP）的 Chromium 执行器（已内置有头 Chromium + noVNC 虚拟桌面，支持自动化执行与交互式登录流程录制），不含内置 Nuclei 扫描器。
