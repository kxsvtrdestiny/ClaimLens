# 第一阶段验收

1. 按 README 启动 FastAPI 与 Vite。
2. 分别导入 PDF、DOCX、CSV 和 TXT，检查材料标识、原件哈希和来源位置。
3. 重复导入相同内容，检查返回已有材料。导入损坏文件，检查界面错误及材料列表。
4. 重启后端，确认材料和证据仍可查询。
5. 运行 Pytest、Ruff、Vitest 和 TypeScript/Vite 构建。
6. 等待人工验收后进入第二阶段。
