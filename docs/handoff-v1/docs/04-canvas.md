# 无限画布

## 原则
画布是创作/编排界面；业务数据库是事实源。一个业务对象可在多个画布中被引用。

## 实体
Canvas、CanvasNode、CanvasEdge、CanvasRevision、CanvasEvent、NodeDefinition。
Node data只含 `ref: {kind,id}`、view config、轻量状态，不存完整角色/剧本/镜头业务数据。

## 首批节点
story.project、episode、script、character、scene、prop、storyboard、shot；
media.image/video/audio/timeline/export；ai.prompt/agent/generation；comfyui.workflow/execution。

## 边
contains、references、derived_from、precedes、depends_on、produces、uses_workflow。
边类型必须有schema和端口合法性校验。

## 同步
画布命令经后端校验持久化；领域事件刷新节点摘要；布局不修改业务对象；
对象删除时节点进入orphaned或按策略清理；revision做乐观并发控制。
V1先版本冲突检测，后续再评估CRDT/OT。

## Agent Canvas Tools
get_state、list_nodes、get_node、create_node、update_node_view、move_nodes、
connect_nodes、delete_node（审批）、auto_layout、find_business_object。

## 验收
业务对象更新后多个节点引用一致刷新；跨租户读写失败；保存恢复一致；
并发冲突可见，不静默覆盖。
