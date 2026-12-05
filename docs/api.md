# 第一阶段 API

| 请求 | 结果 |
| --- | --- |
| `GET /api/v1/health` | 进程健康状态。 |
| `POST /api/v1/documents/upload` | multipart 的 `file` 字段。新材料返回 201，重复内容返回 200。返回 `document` 及 `duplicate`。 |
| `GET /api/v1/documents` | 材料列表，按导入时间倒序。 |
| `GET /api/v1/documents/{document_id}` | 指定材料的元数据。 |
| `GET /api/v1/documents/{document_id}/evidence` | 按版本及提取顺序返回证据。 |

不存在的材料返回 404，超限返回 413，扩展名不支持返回 415，文件为空、损坏、不可解析或缺少可提取证据时返回 422。响应 Schema 见 FastAPI 的 `/docs`。

证据包含 `evidence_id`、`document_id`、`document_version`、`content`、`evidence_type`、`locator` 和 `content_hash`。页码、行号、列索引及段落号从 1 开始。字符偏移按 Unicode 字符计数，从 0 开始，终点不包含在内。TXT 偏移相对于去除 BOM 后的原文，PDF 偏移相对于同页文本块按提取顺序拼接的文本。CSV 的 `row` 是记录起始的物理行，`sheet` 为 `null`。PDF 同时提供页面坐标 `bbox`。
