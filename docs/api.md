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

## 第二阶段 API

| 请求 | 结果 |
| --- | --- |
| `POST /api/v1/claims/extract` | 接收 `text` 与可选的 `document_ids`。返回 201，包含提取批次 ID、模型、主张及每条主张的 BM25 候选证据。 |
| `GET /api/v1/claims/{claim_id}` | 查询已保存的原子主张。 |
| `GET /api/v1/claims/{claim_id}/relations` | 查询已记录的来源关系及目标证据的原文、材料版本和定位信息。 |

未选材料时不检索材料库。每条主张最多返回五条候选。分类依据随主张保存，
`needs_human_review` 表示来源待确认，独立的 `verification_status` 初始值为 `pending`。
候选检索结果与已记录的来源关系分别从提取和关系接口返回。

不存在的材料或主张返回 404。模型响应无效或调用失败返回 502，密钥缺失或服务配置无效返回 503，
请求超时返回 504。提取及分类全部成功后才写入提取批次、主张和来源关系。

## 第三阶段 API

| 请求 | 参数及行为 |
| --- | --- |
| `POST /api/v1/generations` | JSON `instruction`（最多 4,000 字符）、`document_ids`（至少 1 个，最多 50 个）。返回 201、任务 ID 和报告。 |
| `GET /api/v1/generations/{generation_id}` | 返回生成任务及已保存报告。 |
| `POST /api/v1/audits` | JSON `text`（最多 80,000 字符）及可选 `document_ids`。返回 201、任务 ID 和报告。 |
| `POST /api/v1/audits/import` | multipart `file`（TXT、DOCX 或 PDF，默认最多 20 MiB，提取后最多 80,000 字符）与可重复的 `document_ids`。返回 201、任务 ID 和报告。 |
| `GET /api/v1/audits/{audit_id}` | 返回外部审查任务及已保存报告。 |
| `GET /api/v1/reports/{report_id}` | 按报告 ID 查询正文、主张、来源关系和材料版本。 |

生成会最多提供 24 段证据节选，每段最多 1,200 字符。与任务关键词匹配的片段优先，
空余位置按材料及证据顺序补充。生成主张的来源关联仅使用这些节选。外部审查只在选中的参考材料中检索。
生成和审查共用第二阶段的模型错误码。导入超限返回 413，格式错误返回 415，解析或请求校验失败返回 422。

## 第四阶段 API

- `POST /api/v1/claims/{claim_id}/verification` 核验主张，返回 201 和一条新的历史记录，更新主张的最新核验状态。
- `GET /api/v1/claims/{claim_id}/verification` 按时间倒序返回核验历史。

报告使用保存的材料版本。单独提取的主张会在当时选定的材料范围内使用当前版本。
结果包含引用原文和位置、确定性比对、语义结论和综合理由。缺少候选时直接记为证据不足。
语义调用失败时保留已有核验记录，错误码沿用模型接口规范。

## 第五阶段 API

| 请求 | 行为 |
| --- | --- |
| `GET /api/v1/documents/{id}/versions` | 返回版本、哈希、时间和变更说明。 |
| `GET /api/v1/documents/{id}/versions/{number}` | 返回本版本相对上一版的证据变化和影响记录。 |
| `POST /api/v1/documents/{id}/check-changes` | multipart `file`，预览变化和可能受影响主张。预览中的新版本与片段 ID 仅用于本次返回。 |
| `POST /api/v1/documents/{id}/versions` | multipart `file`、可选 `change_summary`。保存时以当前版本重新比较，生成版本返回 201，原字节未变返回 200。 |
| `GET /api/v1/documents/{id}/affected-claims` | 版本影响记录，包括证据、上游原因和主张当前状态。 |
| `GET /api/v1/claims/{id}/lineage` | 返回主张所在图的节点和有向边。 |
| `POST /api/v1/claims/{id}/dependencies` | JSON `upstream_id` 和 `rationale`，登记现有主张间的推导。 |

新版本必须沿用既有格式。更新重复为另一材料的当前内容、依赖形成循环，或处理期间材料变化，返回 409。
重新核验沿用原材料选择范围，使用受影响主张所选材料的当前版本。

第五阶段开始，新建报告可能自带自动核验记录。精确一致的完整片段经过保守筛选后
写入「支持」，附原文与位置。检索到其他相关表述时保留「待核验」。自动核验记录的
`model` 和 `model_result` 均为空，使用同一核验历史接口查询。

## 第六阶段 API

- `GET /api/v1/dashboard` 返回材料和外部审查计数、主张状态汇总及最近十二份写作或审查报告。待核实计数包括待核验、待重新核验和无法验证。
- 材料响应增加 `size_bytes` 和 `parse_status`。本地原件无法读取大小时返回 `null`。
- `GET /api/v1/reports/{report_id}/export?format=json` 下载完整报告及逐主张核验历史。
- `GET /api/v1/reports/{report_id}/export?format=csv` 下载带 UTF-8 BOM 的表格。每次核验一行，尚未核验的主张也有一行。列包括当前状态、历史结论、引用版本及位置、理由和确定性比对。公式样式的文本以文本形式输出。

报告创建成功后，`GET /api/v1/reports/{report_id}/verification-progress` 返回各主张的核验状态和后台任务状态。
对同一路径发起 POST，可将失败、旧报告未核验和待重新核验的主张加入队列。成功创建报告的
`Server-Timing` 响应头提供材料、生成、主张处理和保存阶段用时。
