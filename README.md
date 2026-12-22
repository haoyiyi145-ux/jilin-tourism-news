# 吉林文旅资讯 H5

一个**免费、无登录、微信可直接打开**的每日资讯页。

## 一、免费方案

- **托管**：GitHub Pages（免费）
- **自动更新**：GitHub Actions（免费）
- **数据**：`data/items.json`（静态文件，不需要数据库、不需要服务器）
- **页面**：纯 HTML/CSS/JS，不依赖任何付费服务
- **成本**：0 元。只需要一个免费的 GitHub 账号，不需要买服务器、域名、API。

> 默认使用 `https://你的用户名.github.io/仓库名/`，可以发到微信群直接打开。
> 如果微信打开慢，可以把这个仓库免费接到 Cloudflare Pages，代码不用改。

## 二、上线步骤

1. 注册/登录 GitHub，新建一个**公开仓库**（例如 `jilin-tourism-news`）。
2. 把这个文件夹里的全部内容上传到仓库根目录（包括隐藏的 `.github` 文件夹）。
3. 进入仓库 `Settings` → `Pages` → `Build and deployment`：
   - Source 选 `Deploy from a branch`
   - Branch 选 `main`，目录选 `/ (root)`
   - 保存
4. 进入 `Actions` 页面，确认 `Daily update` 已启用，可点一次 `Run workflow` 手动测试。
5. 等待 1—2 分钟，访问 `https://你的用户名.github.io/仓库名/`。

## 三、每天怎么更新

`Daily update` 会在北京时间 **07:30 和 17:30** 自动运行：

1. 抓取 7 个公开来源的列表页；
2. 只保留最近 45 天，按来源限量；
3. 合并历史数据，生成 `data/items.json`；
4. 自动提交到仓库，GitHub Pages 自动更新。

GitHub Actions 的定时任务偶尔会延迟几分钟，这是正常的。

## 四、7 个来源的甄别结果

| 页面名称 | 性质 | 自动更新使用的官网栏目 |
|---|---|---|
| 吉林发布 | 微信公众号 | 吉林省人民政府网“吉林要闻” |
| 吉林省政府网 | 政府网站 | 吉林省人民政府网“政务联播” |
| 悠游吉林 | 微信公众号 | 吉林省文化和旅游厅“文旅动态” |
| 吉林省文旅 | 政府网站 | 吉林省文化和旅游厅“通知公告” |
| 长春文旅 | 微信公众号 | 长春市文化广播电视和旅游局“图片新闻/部门动态” |
| 南关发布 | 微信公众号 | 长春市南关区人民政府“政务动态/部门动态/街乡动态/媒体报道” |
| 动燃二道 | 微信公众号 | 长春市二道区人民政府“工作动态” |

说明：微信公众号没有公开的 RSS/API，完全自动抓取公众号文章不稳定。当前方案是**用对应政府官网栏目同步**，这是免费、稳定、合规的做法。公众号独有的、官网没有同步的内容，可以在 `data/manual.json` 手动补录，页面会自动标记“补录”。

## 五、手动补录

编辑 `data/manual.json`，格式如下：

```json
[
  {
    "source": "youyou",
    "title": "标题",
    "url": "https://mp.weixin.qq.com/s/xxxx",
    "date": "2026-12-22",
    "tags": ["文旅", "冰雪"]
  }
]
```

`source` 可选：`jlfabu`、`jlgov`、`youyou`、`jlwh`、`ccwh`、`nanguan`、`erdao`。

## 六、本地预览

```bash
cd jilin-tourism-h5
python3 -m http.server 8000
```

浏览器打开 `http://localhost:8000/`。

## 七、修改来源

编辑 `sources.json`：

- `list_urls`：列表页地址
- `home`：点击来源时跳转的主页
- `include`：只抓这些路径
- `keywords`：标题必须包含的关键词
- `exclude_keywords`：标题包含则跳过

## 八、免费边界

- GitHub Pages 免费额度对内部小范围使用足够，但它不是“无限”；公开仓库、免费账号即可用。
- 不买服务器、不买数据库、不买第三方采集服务。
- 页面只整理**标题、日期、来源和原文链接**，不转载全文。
- 如内容只限内部，不要把链接公开发布；公开链接本身无法做到“只有内部能看”。

## 文件结构

```
index.html                 前台页面
assets/style.css           样式
assets/app.js              交互逻辑
data/items.json            自动生成的数据
data/manual.json           手动补录
sources.json               来源配置
collector.py               采集脚本
requirements.txt           Python 依赖
.github/workflows/daily.yml 每日定时任务
```
