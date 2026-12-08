# 原生评审工具调用

XGS 为 Claude 和 Codex 提供同一个 `xgs_review` 工具，可能带 MCP 服务名前缀。参数是内部协议，不向用户展示 JSON。

## 操作

| action | 用途与必要参数 |
| --- | --- |
| list | 当前项目候选摘要及当前身份 |
| pending_comments | `id`，只读该候选所有版本的待定评论和回复，包含评论编号、所属版本和全文 |
| get_version | `id` 和可选 `version`，读取一版的读本和技术原文。省略时读最新版。使用评论或版本目录中的内容版本标识，数字修订号用于写入时的并发校验 |
| get | `id`，查看权限、评论、版本目录，以及所选版本的正文。可传 `version` 指定历史版本 |
| submit | `operationId`、`kind`、`title`、`reader`、`source`，以及已确定的 `formalPath`；可用 `readerFile`/`sourceFile` 代替正文 |
| revise | `id`、`operationId`、最新 `revision`/`version`、`title`、读本和原文；以 `get` 返回的 `item.capabilities.canRevise` 为准 |
| resolve | `id`、`commentId`、`operationId`、`status`、`expectedStatus`；任意项目成员明确处理评论，三状态为pending/merged/cancelled |
| comment | `id`、`operationId`、评论所对应 `version`、`body`；回复另传 `replyTo` |
| targets | `id`，列出已有正式文件，可核对原路径和同名目标 |
| setTarget | `id`、`target`、最新 `revision`/`version`、`operationId`。登记或更换开放候选的正式路径，保留正文版本 |
| preview | `id`、正式 `target`，读取正式文件、候选版本及对应的基线哈希 |
| adopt | `id`、`operationId`、`reason`，以及本次预览的 `target`、`revision`、`version`、`expectedFormalHash`、`expectedDigestHash` |
| withdraw | `id`、`operationId`、最新 `revision`/`version`、`reason` |

`kind` 为 gdd、systems 或 sprint。每次写操作生成一个 UUID 作为 `operationId`，网络失败重试时沿用。服务端根据当前项目和登录人记录操作身份。

## 图示

读本含相对 HTML/SVG 链接时，优先传 readerFile，让工具按该 Markdown 所在目录读取并嵌入图内容；直接传 reader 字符串时，链接必须是完整的项目相对路径。新增和修订后用 get 确认图内容已保存在读本中，不能只核对链接文字。不要留下依赖原设备或原草稿目录的裸文件名链接；技术原文中的图链接也应使用项目相对路径，并确保评审读本包含对应图示。

读本内直接使用 svg 代码围栏。完整 HTML 文档使用 html 围栏。现有 archify 文件通过 `diagrams` 附加，每项包含 `path` 和可选 `caption`，工具会将完整内容嵌入读本并随候选同步；最多4项，每个文件不超过1MB，合并读本不超过1000000个UTF-16码元。路径必须在当前项目内，不能指向隐藏配置、凭据或项目外文件。

优先将图放在解释对应机制的小节。若通过 diagrams 追加在文末，在正文明确图注与所解释内容的关系。不要仅交本机绝对路径，也不要让其他评审人自行找图。HTML 安全预览保留文档和内联SVG，不运行脚本或访问外网；需要动态图内操作时如实说明限制。

## 提交与失败

新增：submit → 用回执 id 调用 get → 核对标题、读本、原文及版本。修订：get 旧案 → 使用同一 id 和最新 revision/version 调用 revise → 再 get 核对。用户选择修订旧案后继续执行整个流程；不能以保存本地 Markdown/JSON 代替修订，也不能创建同名案绕过权限。任何一步失败都明确尚未提交或尚未确认，不要求开发者手动导入、粘贴正文或点击发布。

先核对项目、分类、标题、读本与原文一致，再调用。成功回复中的编号、版本及位置才是提交依据。冲突先重新 get 并整理最新意见，不覆盖别人更新。工具缺失时提醒更新 XGS/Harness 并新开服务器模式对话，保留 Markdown 草稿，不生成用户必须操作的 JSON，不用 Computer Use 绕过。

## 正式采纳与撤回

用 `get` 读取候选的 `formalPath`。新建和修订可传该字段，普通修订省略时沿用原值。按[正式文档路径](../../../docs/design-delivery.md#确定正式文档路径)为旧候选补选目标；已有正式文件须按原路径更新。当前成员有修订或采纳权限且目标明确后，用 `setTarget` 保存路径，再 `get` 取得最新状态供预览。实际变更只增加记录修订号，保留原读本、技术原文和评论所绑定的版本。

查看当前会话实际提供的参数和动作。旧工具尚不能保存 `formalPath` 时，在其支持的 `preview`、`adopt` 中显式传入同一正式路径。若当前只能从界面采纳，初次新建系统清单时，在「新建文档 → 文档名称」填 `systems-index`；旧界面的「正式文档路径」填 `design/gdd/systems-index.md`。以正式回执确认发布。

用 `preview` 比较正式内容与候选。用户已明确要求转正时继续调用 `adopt`，原样使用预览返回的版本号和两个哈希，包括表示尚无该文件的 `null`。只要求预览时返回差异。冲突后重新读取和预览；若内容或目标已改变，核对是否仍符合原决定。以服务器的正式发布回执为准。

工作室管理员可在已获准的项目内代为修订、撤回或采纳。分别核对服务器返回的 `canRevise`、`canWithdraw` 和 `canAdopt`。采纳和撤回都要求全部评论及回复已处理，包括旧版意见。用户明确撤回时填写其指定或上下文已明确的原因，调用 `withdraw` 并回读 `withdrawn` 状态。原文、评论、既有版本和撤回记录可在评审台归档区查阅。

## 与任务绑定

按 [设计交付规则](../../../docs/design-delivery.md)，候选负责人在提交/修订回读后，通过看板 task.update 写入 reviewId、reviewVersion；需要正式交付时设 requiresAdoption。项目评审管理员修订他人的已关联候选后，可更新原任务的 `reviewVersion`。绑定不会自动验收。以服务器返回的 capabilities.canAdopt 判定当前身份的采纳权限；旧服务无该能力时按实际回执说明升级需求。
