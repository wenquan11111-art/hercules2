# Hercules 2.2.0 Linux AMD64 分离式 Docker 镜像

本仓库通过 [GitHub Releases](https://github.com/wenquan11111-art/hercules2/releases/tag/v2.2.0-split-linux-amd64) 托管 Hercules `2.2.0` 的 3 个 Linux `amd64` 分离式 Docker 镜像离线归档包及部署脚本。

## 包含的 3 个分离式镜像

| 归档文件 | 导入后镜像名 | 用途 |
| --- | --- | --- |
| `hercules-app-linux-amd64.tar.gz` | `hercules-app:local-amd64` | CLI、API、UI 和运行调度 |
| `hercules-browser-broker-linux-amd64.tar.gz` | `hercules-browser-broker:local-amd64` | 发现 Chrome 执行器并分配会话 |
| `hercules-chrome-linux-amd64.tar.gz` | `hercules-chrome:local-amd64` | 独立 Chromium 执行器 |

## 快速下载与校验（Linux x86-64）

```bash
BASE="https://github.com/wenquan11111-art/hercules2/releases/download/v2.2.0-split-linux-amd64"
for f in \
  hercules-app-linux-amd64.tar.gz \
  hercules-browser-broker-linux-amd64.tar.gz \
  hercules-chrome-linux-amd64.tar.gz \
  hercules-linux-amd64.SHA256SUMS \
  smoke.py \
  daemon_smoke.py; do
  curl -fL -O "$BASE/$f"
done

sha256sum -c hercules-linux-amd64.SHA256SUMS
```

后续导入、启动、验收与扩缩容步骤见 [`LINUX-DOCKER.md`](./LINUX-DOCKER.md)。
