# ClaimLens

ClaimLens 是本地材料与证据工作台。第一阶段提供 PDF、DOCX、CSV、TXT 导入、原件保存、SHA-256 去重和证据定位查询。

## Windows 安装与启动

安装 Python 3.11 或更新版本、Node.js 22.12 或更新的 LTS 版本（含 npm）及 Git。打开 PowerShell，进入 ClaimLens 仓库根目录，确认工具可用。

```powershell
py --version
node --version
npm.cmd --version
git --version
```

在第一个 PowerShell 窗口安装并启动后端。使用虚拟环境中的 Python 可直接运行，无需修改 PowerShell 执行策略。

```powershell
Set-Location backend
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

已有 `.env` 时跳过复制步骤，以保留原有配置。默认将数据写入 `backend/storage`，单文件上限为 20 MiB。相对数据路径以 `backend/` 为基准，首次启动会创建 SQLite 数据库和原件目录。此阶段无需 API Key。

在第二个 PowerShell 窗口从仓库根目录执行以下命令。

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

打开浏览器访问 `http://127.0.0.1:5173`。选取材料上传，点击材料名称即可查看证据和来源位置。FastAPI 文档位于 `http://127.0.0.1:8000/docs`。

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
