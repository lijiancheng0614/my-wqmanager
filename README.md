# 我的 WQ 数据看板

一个只保存**你自己账号**数据的个人看板，部署在 GitHub Pages 上。GitHub Actions 每天自动拉取最新数据并提交到仓库，所以即使 `wqmanager.icu` 下线，你依然能在这里看到自己账号的历史数据。

## 包含的指标

- ⚖️ Weight 变化趋势（每日）
- 💧 Daily Osmosis Rank 变化趋势（每日）
- 📈 Value Factor 变化趋势（每日快照 + 官方季度重算点）
- 🧬 Combined 变化趋势（Alpha / Power Pool / Selected Alpha / Osmosis，按官方更新期）
- 📋 354 天每日明细表（可切换近 30/90/180 天）

## 目录结构

```
index.html                          看板页面（纯静态）
data/history.json                   原始数据
data/history.js                     给页面直接引用的 JS 版本
scripts/update.py                   每日拉取脚本
.github/workflows/update-data.yml   GitHub Actions 定时任务
```

## 部署步骤（约 5 分钟）

### 1. 创建仓库并推送

在本目录执行（把 `YOUR_REPO` 换成你的仓库名）：

```bash
cd /workspace/wq-my-dashboard
git init
git add .
git commit -m "init: personal WQ dashboard"
git remote add origin https://github.com/YOUR_GITHUB_NAME/YOUR_REPO.git
git branch -M main
git push -u origin main
```

### 2. 开启 GitHub Pages

仓库页面 → **Settings** → **Pages** → Source 选 **Deploy from a branch** → Branch 选 `main`、目录选 `/ (root)` → Save。

几分钟后访问 `https://YOUR_GITHUB_NAME.github.io/YOUR_REPO/` 即可看到看板。

### 3. 配置账号（可选，默认 JL18516）

仓库页面 → **Settings** → **Secrets and variables** → **Actions** → **Variables** 标签 → **New repository variable**：

- Name: `WQ_USER`
- Value: 你的 WQ_ID（如 `JL18516`）

不改也行，脚本默认就是 `JL18516`。

### 4. 确认定时任务

推送后进入 **Actions** 标签，应该能看到 `Daily WQ Data Sync` 工作流。可以点 **Run workflow** 手动跑一次验证。

定时规则：`cron: '30 7 * * *'` = 每天北京时间 15:30（WQ 数据美东 T+1，北京时间下午 2-3 点更新）。

> 注意：GitHub 对长期无活动的仓库会暂停定时任务（连续 60 天无 commit 可能暂停）。本项目每天有数据提交，一般不会触发；若某天数据无变化则不提交，可偶尔手动 Run workflow 保持活跃。

## 数据原理

- 脚本用你的 WQ_ID 登录 `wqmanager.icu` 的 API，拉取你一个人的历史快照和季度重算指标。
- `wqmanager.icu` 的底层是 WQ 官方顾问榜单接口 `api.worldquantbrain.com/consultant/boards/leader`，它每天定时把全量榜单快照存入自己的数据库。
- 本仓库只保存**你自己**的记录，且数据一旦提交就永久留在 Git 历史里，不依赖任何外部站点在线。

## 本地更新

```bash
pip install requests
python3 scripts/update.py JL18516
```

更新后刷新 `index.html` 即可看到新数据。
