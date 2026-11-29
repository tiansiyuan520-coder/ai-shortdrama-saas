import type { AgentRunStatus, AgentStepStatus } from "./types";

export function runStatusLabel(status: AgentRunStatus): string {
  return {
    queued: "已排队",
    planning: "规划中",
    running: "执行中",
    waiting_approval: "等待审批",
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

export function stringifySummary(value: Record<string, unknown>, maxLength = 1800): string {
  const text = JSON.stringify(value, null, 2);
  return text.length > maxLength ? `${text.slice(0, maxLength)}\n…` : text;
}
