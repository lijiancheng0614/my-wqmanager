#!/usr/bin/env bash
# 在你自己已登录 GitHub 的电脑上执行，一键完成：建仓 -> 推送代码 -> 开启 Pages
set -euo pipefail

REPO="my-wqmanager"
OWNER="lijiancheng0614"
cd "$(dirname "$0")"

echo "==> 1/4 检查 gh CLI"
if ! command -v gh >/dev/null 2>&1; then
  echo "未安装 gh，请先安装: https://cli.github.com/  (macOS: brew install gh)"
  exit 1
fi
if ! gh auth status >/dev/null 2>&1; then
  echo "尚未登录，请先执行: gh auth login"
  echo "  选择 GitHub.com -> HTTPS -> Login with a web browser"
  exit 1
fi

echo "==> 2/4 创建仓库 my-wqmanager（若已存在会自动跳过）"
if gh repo view "$OWNER/$REPO" >/dev/null 2>&1; then
  echo "仓库已存在，复用"
else
  gh repo create "$REPO" --public --description "Personal WorldQuant Brain metrics dashboard"
fi

echo "==> 3/4 推送代码"
if ! git remote get-url origin >/dev/null 2>&1; then
  git remote add origin "https://github.com/$OWNER/$REPO.git"
fi
git add -A
git -c user.name="WQ Dashboard" -c user.email="dashboard@local" commit -q -m "update dashboard" 2>/dev/null || true
git branch -M main
git push -u origin main

echo "==> 4/4 开启 GitHub Pages"
gh api -X POST "repos/$OWNER/$REPO/pages" \
  -f 'source[branch]=main' -f 'source[path]=/' >/dev/null 2>&1 \
  || gh api -X PUT "repos/$OWNER/$REPO/pages" \
       -f 'source[branch]=main' -f 'source[path]=/' >/dev/null 2>&1 \
  || echo "Pages 可能需要手动开启：Settings -> Pages -> Source: main / root"

echo ""
echo "✅ 完成。约 1-2 分钟后访问： https://$OWNER.github.io/$REPO/"
