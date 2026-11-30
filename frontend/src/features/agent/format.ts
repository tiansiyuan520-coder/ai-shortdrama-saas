import type { AgentRunStatus, AgentStepStatus } from "./types";

export function runStatusLabel(status: AgentRunStatus): string {
  return {
    queued: "已排队",
    planning: "规划中",
    running: "执行中",
    waiting_approval: "等待确认",
    waiting_user: "等待补充",
    completed: "已完成",
    failed: "失败",
    cancelled: "已取消",
  }[status];
}

export function stepStatusLabel(status: AgentStepStatus): string {
  return {
    pending: "待执行",
    running: "执行中",
    succeeded: "成功",
    failed: "失败",
    skipped: "已跳过",
    cancelled: "已取消",
  }[status];
}

export function runStatusTone(
  status: AgentRunStatus,
): "neutral" | "success" | "warning" | "danger" | "info" {
  if (status === "completed") return "success";
  if (status === "failed" || status === "cancelled") return "danger";
  if (status === "waiting_approval" || status === "waiting_user") return "warning";
  if (status === "running" || status === "planning") return "info";
  return "neutral";
}

const TOOL_BUSINESS_LABELS: Record<string, string> = {
  "project.get_context": "读取项目上下文",
  "script.list": "读取剧本列表",
  "episode.list": "读取分集列表",
  "asset.list": "读取资产列表",
  "workflow.get_state": "检查工作流状态",
  "script.create_draft": "创建剧本草稿",
  "episode.create_draft": "创建分集草稿",
  "asset.create_character": "创建角色资产",
  "canvas.create_reference_node": "创建画布引用节点",
  "mcp.local.echo_project": "调用本地项目回显",
  "production.get_context": "读取生产上下文",
  "production.create_storyboard_bundle": "创建场景事件镜头分镜",
  "anime.create_character_design": "创建 2D 角色设计与三视图",
  "motion_comic.create_panel": "创建动态漫 Panel",
  "prompt.create_version": "创建 Prompt 新版本",
  "review.approve_and_lock": "提交审核并锁定版本",
  "artifact.record_version": "创建 Artifact 与 Basis",
  "production.schedule_checks": "调度单集生产校验",
  "production.get_task_status": "读取生产任务状态",
};

export function toolBusinessLabel(toolId: string): string {
  return TOOL_BUSINESS_LABELS[toolId] ?? "未识别的操作";
}

export function riskLevelLabel(riskLevel: string): string {
  return (
    {
      low: "低风险",
      medium: "中风险",
      high: "高风险",
      critical: "严重风险",
    }[riskLevel] ?? "未知风险"
  );
}

export function stepTypeLabel(stepType: string): string {
  return (
    {
      model_call: "模型执行",
      tool_call: "操作",
      approval: "人工确认",
      state: "状态变化",
      handoff: "交接",
    }[stepType] ?? "其他步骤"
  );
}

export function skillBusinessLabel(skillId: string): string {
  return (
    {
      "short-drama-script-development": "短剧剧本开发",
      "episode-planning": "分集规划",
      "character-extraction": "角色提取",
    }[skillId] ?? "未识别的创作技能"
  );
}

export function formatRunDuration(startedAt: string | null, finishedAt: string | null): string {
  if (!startedAt || !finishedAt) return "进行中";
  const durationMs = Math.max(0, new Date(finishedAt).getTime() - new Date(startedAt).getTime());
  if (durationMs < 1000) return `${durationMs} ms`;
  const seconds = Math.round(durationMs / 1000);
  if (seconds < 60) return `${seconds} 秒`;
  const minutes = Math.floor(seconds / 60);
  const remainingSeconds = seconds % 60;
  return remainingSeconds ? `${minutes} 分 ${remainingSeconds} 秒` : `${minutes} 分钟`;
}

export function stringifySummary(value: Record<string, unknown>, maxLength = 1800): string {
  const text = JSON.stringify(value, null, 2);
  return text.length > maxLength ? `${text.slice(0, maxLength)}\n…` : text;
}
