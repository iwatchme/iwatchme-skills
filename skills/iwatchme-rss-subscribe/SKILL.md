---
name: iwatchme-rss-subscribe
description: 查找和验证网站、RSS/Atom、YouTube 或 RSSHub 路由的订阅源，按需复制地址或添加到 NetNewsWire。也用于排查订阅只显示摘要、图片缺失和自建 RSSHub 故障。
---

# RSS 订阅

在本目录按用户要求选一条命令。`目标` 可以是网址、YouTube 的 `@用户名`、频道 ID、播放列表 ID 或 RSSHub 路由（如 `/hackernews/best`）。

```bash
python3 scripts/subscribe.py '目标'          # 只预览
python3 scripts/subscribe.py '目标' --copy   # 复制完整地址
python3 scripts/subscribe.py '目标' --add    # 查重后添加到 NetNewsWire
```

脚本只复制或添加返回 HTTP 200 且有条目的源。预览中的 `key=***` 是占位符，不要在回复中展示密钥。

报告源名称、条目数和操作结果。添加时以 `netnewswire` 返回的账户和状态为准。若已提交但尚未确认，先检查同步，避免重复添加。

## 如何选源

| 输入 | 默认处理 |
|---|---|
| 网站、RSS 或 Atom | 优先用原生源。前 3 篇正文平均不足 1500 字符时尝试提取全文。 |
| RSSHub 路由 | 前 3 篇正文平均不足 1200 字符时尝试提取全文。 |
| YouTube | 视频链接订阅所属频道，播放列表单独订阅。均不提取全文。 |

用 `--no-fulltext` 或 `--force-fulltext` 控制全文提取。RSSHub 默认最多返回 20 条并过滤推广标题，YouTube 除外。用 `--limit 10` 改条数，`--filterout '广告|推广'` 自定义过滤，`--no-filter` 关闭过滤。

- 未找到原生源时，根据 `rsshub_namespace_candidates` 查阅 [RSSHub 路由文档](https://docs.rsshub.app/)，用具体路由重新验证。
- 返回 `fallback_tip` 时，提示用户在 NetNewsWire 选中订阅，按 ⌘I，勾选 **Always Show Reader View**。

## 配置与排查

原生源可直接使用。需要 RSSHub 时，按 [配置示例](config.env.example) 填写 `~/.config/iwatchme-rss-subscribe/config.env`，权限设为 `600`。没有新文件时仍读取 `~/.config/rss-subscribe/config.env`。同名环境变量优先。NetNewsWire 默认账户为 iCloud。

- 图片缺失时，对照源 XML 和阅读器显示，检查 `rsshub-public-fixer` 是否补全相对路径。不要自动删除旧订阅。
- 仅在用户要求维护时，通过 `VPS_SSH` 登录并进入 `VPS_RSSHUB_DIR`。检查 `/healthz` 是否返回 `ok`，用 `docker compose logs --tail=50 rsshub` 查看日志。YouTube 故障时检查服务端 `YOUTUBE_KEY`。更新用 `docker compose pull rsshub && docker compose up -d`。
