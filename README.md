<p align="center">
  <img src="assets/pine-icon-macos.png" width="112" alt="松页 Pine Logo" />
</p>

# 松页 Pine · 极简 Markdown 编辑器 (Novel Markdown Editor)

一个**纯本地、零冗余、豆绿护眼**的轻量 Markdown 多文档编辑器。专为需要同时管理几十上百个 `.md` 文档、讨厌复杂配置、只想专注阅读与写作的人打造。

A **local-first, distraction-free, eye-care green** Markdown editor built for managing dozens of `.md` files effortlessly—no bloat, no cloud lock-in, no steep learning curve.

## 核心特性 / Features

- **左侧文件夹目录**：打开任意文件夹即可在左侧列出全部 `.md` 文档，点击秒切，支持关键词快速筛选、侧边栏宽窄自由拖拽。
- **所见即所得排版**：自动隐藏 `#` / `##` / `###` 等标题符号，标题大小层次分明；Markdown 表格（`| a | b |`）直接渲染为带边框的表格并可在格内编辑，保存时原样写回；支持实时输入 `# ` 转标题、字数与行数实时统计、停顿 0.5 秒自动保存、`Cmd+Z` / `Ctrl+Z` 撤销重做。
- **豆绿护眼 + 自适应全宽**：默认采用柔和豆绿护眼底色（可切换米黄 / 纯白 / 夜间），去掉多余外框，窗口拉多宽正文就铺多宽。
- **批量清理与查找替换**：支持**一键去多余空行**、清除行尾空格、跨文件批量查找替换（支持正则，**先预览改动再执行**）。
- **轻量历史快照（零发热）**：纯文本增量快照，有改动时每 3 分钟自动备份、批量操作前自动备份，随时预览并一键回退，不渲染多窗口、绝不让老电脑发烫。
- **双击即开**：macOS 设为 `.md` 默认打开方式后，双击任意 `.md` 文件即可自动加载所在目录并定位到该文档。

## 下载安装 / Download

前往 [Releases](https://github.com/clya0314/novel-markdown-editor/releases) 下载对应系统的安装包：
- **macOS**：下载 `NovelMarkdownEditor-macOS.zip`，解压后把 `小说Markdown编辑器.app` 拖入「应用程序」（首次打开若提示未公证，右键点「打开」即可）。
- **Windows**：下载 `NovelMarkdownEditor-Windows.exe`，双击直接运行。

## 本地源码运行 / Run from Source

```bash
python3 server.py
```
