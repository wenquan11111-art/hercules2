# Hercules 2.2.0 Linux AMD64 分离式 Docker 镜像（有头 Chrome + noVNC 版）

本仓库通过 [GitHub Releases](https://github.com/wenquan11111-art/hercules2/releases/tag/v2.2.0-split-vnc-linux-amd64) 托管 Hercules `2.2.0` 的 3 个 Linux `amd64` 分离式 Docker 镜像离线归档包及部署脚本。

## 特性说明（`v2.2.0-split-vnc-linux-amd64`）
- `hercules-chrome:local-amd64` 按 `compose.vnc.yaml` / `Dockerfile.vnc` 方式构建：内置完整有头 `chromium` + `Xvfb` + `fluxbox` + `x11vnc` + `noVNC`（默认映射 `127.0.0.1:6080`）+ 中文字体，支持实时观察自动化执行与交互式登录流程录制。
- `hercules-app:local-amd64` 已打通内网受信任 CDP（`egress.local_hosts` / `browser-broker`）的交互式登录流程录制，同时保持对外部远程 CDP 端点的 503 隔离限制。

## 包含的 3 个分离式镜像

| 归档文件 | 导入后镜像名 | 用途 |
| --- | --- | --- |
| `hercules-app-linux-amd64.tar.gz` | `hercules-app:local-amd64` | CLI、API、UI、运行调度与内网 CDP 登录录制 |
| `hercules-browser-broker-linux-amd64.tar.gz` | `hercules-browser-broker:local-amd64` | 发现 Chrome 执行器并分配隔离会话 |
| `hercules-chrome-linux-amd64.tar.gz` | `hercules-chrome:local-amd64` | 独立有头 Chromium + noVNC 虚拟桌面执行器 |

## 快速下载与校验（Linux x86-64）

```bash
BASE="https://github.com/wenquan11111-art/hercules2/releases/download/v2.2.0-split-vnc-linux-amd64"
for f in \
  hercules-app-linux-amd64.tar.gz \
  hercules-browser-broker-linux-amd64.tar.gz \
  hercules-chrome-linux-amd64.tar.gz \
  hercules-linux-amd64.SHA256SUMS \
  compose.yaml \
  LINUX-DOCKER.md \
  smoke.py \
  daemon_smoke.py; do
  curl -fL -O "$BASE/$f"
done

sha256sum -c hercules-linux-amd64.SHA256SUMS
for component in app browser-broker chrome; do
  docker image load --input "hercules-${component}-linux-amd64.tar.gz" || break
done
```

后续启动、noVNC 访问（`http://127.0.0.1:6080/vnc.html?autoconnect=true&resize=scale`）、验收与扩缩容步骤见 [`LINUX-DOCKER.md`](./LINUX-DOCKER.md) 或直接使用 [`compose.yaml`](./compose.yaml)。
