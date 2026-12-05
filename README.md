# ClaimLens

ClaimLens 是本地材料与证据工作台，支持 PDF、DOCX、CSV、TXT 导入、原件保存、SHA-256 去重、证据定位、主张提取、AI 写作和外部文本审查。

## Windows 安装与启动

安装 Python 3.11 或更新版本、Node.js 22.12 或更新的 LTS 版本（含 npm）及 Git。打开 PowerShell，进入 ClaimLens 仓库根目录，确认工具可用。

```powershell
py --version
node --version
npm.cmd --version
git --version
```

先从仓库根目录构建前端，然后切换到后端安装依赖并启动。

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run build
Set-Location ../backend
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

已有虚拟环境时可以跳过创建命令。保留现有的 `backend/.env`、`backend/storage/`。
默认数据目录为 `backend/storage`，单文件上限为 20 MiB。相对数据路径以 `backend/` 为基准。

打开 `http://127.0.0.1:8001`。FastAPI 同时提供前端页面和 API，接口文档在
`http://127.0.0.1:8001/docs`。修改前端后重新执行构建。开发时也可在独立终端运行
`npm.cmd run dev`，由 Vite 将 API 请求代理到后端的 `8001`。

## 第二阶段本地验收

在 `backend/.env` 填写 `DEEPSEEK_API_KEY`。默认使用 `https://api.deepseek.com` 与
`deepseek-chat`，可通过 `DEEPSEEK_BASE_URL` 和 `DEEPSEEK_MODEL` 调整。
修改后重启后端。已有第一阶段的数据库会在启动时添加所需表。

1. 导入 UTF-8 的 TXT 材料，正文写「本月处理了 42 份申请。」
2. 打开「主张提取」，选择该材料，输入「本月处理了 42 份申请。」并提交。
3. 检查结果是否保留原文摘录、数值 `42`、单位 `份` 和条件「本月」。展开检索候选，确认指向 TXT 第 1 行。
4. 取消材料选择并重新提交，确认材料库中的文件没有出现在候选中。来源分类应和「待核验」状态分别显示。

提交会将输入文本及所选材料中命中的证据节选发送到配置的模型服务。
完整来源关系可通过 [API](docs/api.md) 查询。自动化测试使用测试替身和模拟 HTTP 响应，
运行测试无需密钥。

## 第三阶段本地验收

沿用本地 `backend/.env` 和 `backend/storage/`。继续使用原后端端口，并确认
`frontend/vite.config.ts` 的代理目标端口一致。配置好 `DEEPSEEK_API_KEY`，构建前端并重启应用。
已有数据库在后端启动时添加报告任务表。

1. 在材料库导入 UTF-8 TXT，正文为「本月处理了 42 份申请。」。
2. 打开「AI 写作」，勾选该材料，输入「用一句话总结本月处理的申请数量」。提交后查看报告正文、材料版本和提交给模型的证据。检查相关主张能定位回这份材料。
3. 打开「外部审查」，勾选同一材料，粘贴「本月处理了 42 份申请，其中 12 份需要补充材料。」。检查两条主张和「待核验」状态。只有第一条应直接关联到资料。
4. 改用同内容的 UTF-8 TXT 或 DOCX 文件提交外部审查，确认报告显示文件名和提取的正文。审查文件不会加入材料库。
5. 复制报告页面地址，重启后端并打开原地址，确认正文、材料版本和来源仍可读取。

报告中的来源记录供人工追溯。数值、单位、语义支持及矛盾判定在后续核验阶段进行。

## 第四阶段本地验收

材料库导入一份 TXT，写入「本月处理了 42 份申请。」。打开「外部审查」，
勾选该材料，分别提交以下文本。打开报告后选中目标主张，点击「核验此主张」。

| 待审查文本 | 预期 |
| --- | --- |
| 本月处理了 42 份申请。 | 支持，引用 TXT 第 1 行，数值和单位一致。 |
| 本月处理了 24 份申请。 | 矛盾，引用原文，确定性比对指出 24 与 42 的差异。 |
| 本月处理了 42 份申请，其中 12 份需要补充材料。 | 对 12 份单独核验，应显示证据不足或无法验证，保留理由。 |

同时检查「导入 TXT / DOCX」按钮、文件移除和材料勾选。对同一主张点击「重新核验」，
刷新报告后确认仍可切换历史结果。语义判定需要 DeepSeek，自动化测试使用测试替身。

## 测试与构建

在后端和前端窗口分别从对应目录运行。

```powershell
# backend
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

```powershell
# frontend
npm.cmd test
npm.cmd run build
```

Linux/macOS 可将后端命令中的 `py -3` 换成 `python3`，将 Python 路径换成 `.venv/bin/python`，并使用 `npm`。

## 第一阶段的文件行为

- TXT 和 CSV 使用 UTF-8，可包含 BOM。CSV 使用逗号分隔并要求表头。文本 PDF 可提取证据，扫描件需要先转换成带文字层的 PDF。
- 同格式、同 SHA-256 的材料返回已有记录。同名但不同内容的上传会创建新的材料记录。每次新导入建立版本 1。
- 测试材料由 Pytest 生成，测试使用临时 SQLite 和原件目录。

进一步信息见 [架构](docs/architecture.md)、[数据模型](docs/database.md)、[API](docs/api.md) 和 [阶段验收](docs/development-plan.md)。
