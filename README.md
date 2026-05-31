# AIGC-Polish-Assistant

基于 PaperPass AIGC 检测报告的中文论文降 AI 痕迹与精准改写助手。

> 本项目是基于 [chi111i/BypassAIGC](https://github.com/chi111i/BypassAIGC) 的二次开发版本，遵循原项目的 CC BY-NC-SA 4.0 许可证。请勿用于商业用途，使用时需保留原作者署名和许可证信息。

## 功能亮点

- **报告驱动精准改写**：上传原文 DOCX 与 PaperPass AIGC 检测报告 PDF，自动定位高风险片段，只改命中的段落。
- **降 AI 非口语化策略**：新增固定策略 `de_aigc_non_colloquial`，先进行情感润色，再进行最小幅度科研化润色，减少机器腔和口语化表达。
- **多模式处理**：支持轻度、均衡、强改、情感润色、自定义阶段等处理策略。
- **DOCX 原位写回**：保留原文档结构，将处理过的段落写回并高亮标记，便于人工复核。
- **本地运行**：前后端打包为本地 Web 应用，API key 和数据库默认保存在本机运行目录。

## 截图

截图使用脱敏演示数据生成，不包含真实论文、检测报告、API key 或个人路径。

<!-- screenshots:start -->
![工作台文本优化模式](docs/images/workspace-text.png)

![报告驱动处理模式](docs/images/report-mode.png)

![降aigc非口语化策略](docs/images/de-aigc-strategy.png)
<!-- screenshots:end -->

## 快速开始

### 1. 安装依赖

后端：

```bash
cd package
python -m pip install -r requirements.txt
```

前端：

```bash
cd package/frontend
npm install
```

### 2. 配置环境变量

复制示例配置：

```bash
copy package\.env.example package\.env
```

按需填写：

```env
OPENAI_API_KEY=replace-with-your-api-key
OPENAI_BASE_URL=https://api.example.com/v1
POLISH_MODEL=gpt-5
ENHANCE_MODEL=gpt-5
```

不要把 `.env`、数据库、真实论文或检测报告提交到 GitHub。

### 3. 启动开发环境

后端：

```bash
cd package/backend
python -m app.main
```

前端：

```bash
cd package/frontend
npm run dev
```

默认访问地址：

- 用户界面：`http://localhost:5173`
- 后端 API：`http://localhost:9800`

### 4. 打包可执行文件

Windows：

```powershell
cd package
.\build.ps1
```

Linux / macOS：

```bash
cd package
chmod +x build.sh
./build.sh
```

## 使用流程

1. 打开工作台，选择“报告驱动处理”。
2. 上传论文原文 `.docx`。
3. 上传 PaperPass AIGC 检测报告 `.pdf`。
4. 设置 AIGC 阈值和最大处理段数。
5. 在“模式策略”中选择：
   - `auto`：按检测分数自动选择处理强度；
   - `emotion_polish`：情感润色；
   - `降aigc非口语化`：新增固定策略，适合降低机器腔和口语化表达；
   - `自定义`：自行配置多阶段处理链。
6. 下载处理后的 DOCX，人工复核高亮段落。

## 隐私与安全

本仓库已排除以下本地数据：

- `.env` / `.env.local`
- `ai_polish.db` / `*.sqlite`
- `auth.json` / `config.toml`
- 真实论文、真实检测报告
- API key、卡密、token
- `node_modules/`、虚拟环境、缓存、构建产物、临时截图

发布前仍建议运行：

```bash
git status --short
git diff --cached
```

并搜索 `sk-`、`.env`、真实姓名、学校名、论文题目、报告编号等敏感信息。

## 与原项目的关系

原项目：[chi111i/BypassAIGC](https://github.com/chi111i/BypassAIGC)

本项目在原项目基础上进行了二次开发，主要变化包括：

- 增加报告驱动处理中的“降aigc非口语化”固定策略；
- 将固定策略设计为 `emotion_polish -> custom prompt` 的两阶段链路；
- 强化 PaperPass AIGC 报告片段定位与 DOCX 原位改写流程；
- 整理为更适合公开发布的项目说明与隐私排除规则。

## License

本项目遵循 **Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)**。

你可以在非商业用途下分享和修改本项目，但必须：

- 保留原作者和本项目的署名；
- 标明修改内容；
- 使用相同协议继续分发；
- 不得暗示原作者认可你的修改版本。

详见 [LICENSE](LICENSE)。
