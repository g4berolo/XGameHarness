# 原生评审工具调用

XGS 为 Claude 和 Codex 提供同一个 `xgs_review` 工具，可能带 MCP 服务名前缀。参数是内部协议，不向用户展示 JSON。

## 操作

| action | 用途与必要参数 |
| --- | --- |
| list | 当前项目候选摘要及当前身份 |
| get | `id`，读取该候选全部版本、读本和评论 |
| submit | `operationId`、`kind`、`title`、`reader`、`source`；可用 `readerFile`/`sourceFile` 代替正文 |
| revise | `id`、`operationId`、最新 `revision`/`version`、`title`、读本和原文；只有负责人可改 |
| resolve | `id`、`commentId`、`operationId`、`status`、`expectedStatus`；任意项目成员明确处理评论，三状态为pending/merged/cancelled |
| comment | `id`、`operationId`、评论所对应 `version`、`body`；回复另传 `replyTo` |
| preview | `id`、`target`，只读预览采纳，返回本次 `previewId` 和对应版本 |
| adopt | `id`、`target`、`previewId`、`operationId`、`reason`，在当前对话请求负责人确认并发布 |

`kind` 为 gdd、systems 或 sprint。每次写入用新的 UUID 作为 `operationId`，同一次写入的重试复用原编号。服务端从登录身份确定作者与负责人权限。

## 图示

读本含相对 HTML/SVG 链接时，优先传 readerFile，让工具按该 Markdown 所在目录读取并嵌入图内容；直接传 reader 字符串时，链接必须是完整的项目相对路径。新增和修订后用 get 确认图内容已保存在读本中，不能只核对链接文字。不要留下依赖原设备或原草稿目录的裸文件名链接；技术原文中的图链接也应使用项目相对路径，并确保评审读本包含对应图示。

读本内直接使用 svg 代码围栏。完整 HTML 文档使用 html 围栏。现有 archify 文件通过 `diagrams` 附加，每项包含 `path` 和可选 `caption`，工具会将完整内容嵌入读本并随候选同步；最多4项，每个文件不超过1MB，合并读本不超过1000000个UTF-16码元。路径必须在当前项目内，不能指向隐藏配置、凭据或项目外文件。

优先将图放在解释对应机制的小节。若通过 diagrams 追加在文末，在正文明确图注与所解释内容的关系。不要仅交本机绝对路径，也不要让其他评审人自行找图。HTML 安全预览保留文档和内联SVG，不运行脚本或访问外网；需要动态图内操作时如实说明限制。

## 提交与失败

新增：submit → 用回执 id 调用 get → 核对标题、读本、原文及版本。修订：get 旧案 → 使用同一 id 和最新 revision/version 调用 revise → 再 get 核对。用户选择修订旧案后继续执行整个流程；不能以保存本地 Markdown/JSON 代替修订，也不能创建同名案绕过权限。任何一步失败都明确尚未提交或尚未确认，不要求开发者手动导入、粘贴正文或点击发布。

先核对项目、分类、标题、读本与原文一致，再调用。成功回复中的编号、版本及位置才是提交依据。冲突先重新 get 并整理最新意见，不覆盖别人更新。工具缺失时提醒更新 XGS/Harness 并新开服务器模式对话，保留 Markdown 草稿，不生成用户必须操作的 JSON，不用 Computer Use 绕过。

## 采纳已有候选

1. 以 `get` 核对候选编号、负责人、当前版本和评论。仍有待定的旧版意见或回复时，先列出待处理项。非负责人可查阅或评论。
2. 用候选编号和正式文件相对路径调用 `preview`。GDD 和系统设计使用 `design/gdd/` 下的 Markdown 文件，并写入 `design/digest/` 下的同名读本。Sprint 使用 `plan/sprints/` 下的 Markdown 文件。采纳会把候选原文整体写入目标；如果只想给已有 Sprint 补一项，先核对原有任务和完成记录是否完整地保留在候选里。发现意外覆盖时，先向负责人说明。
3. 用户明确要求采纳后，用同一 `id`、`target` 和返回的 `previewId` 调用 `adopt`，提供可追溯的采纳说明。负责人在当前 XGS 对话的确认卡核对本次写入。取消后结束；若预览已失效，重新读取候选、比较差异并预览，再就新版本发起确认。
4. 核对回执中的正式目标、采用版本、归档状态和 Git 提交号。响应丢失时先 `get` 核对归档状态与采用路径；同笔操作仍需重试时复用原编号。发布结果尚未确认时如实报告，避免重复创建候选或写入正式文档。
