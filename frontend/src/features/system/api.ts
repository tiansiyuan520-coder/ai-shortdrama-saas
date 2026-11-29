import { request } from "../../shared/api/client";

export type DependencyState = {
  status: "up" | "down";
  latency_ms: number | null;
};

export type SystemHealth = {
  status: "healthy" | "degraded";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  dependencies: Record<string, DependencyState>;
};

export function getSystemHealth(): Promise<SystemHealth> {
  return request<SystemHealth>("/health/ready", {
    acceptedStatuses: [200, 503],
  });
}
