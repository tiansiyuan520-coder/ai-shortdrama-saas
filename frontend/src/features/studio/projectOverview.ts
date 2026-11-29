import type { Episode, Script } from "./types";

export type ProjectOverviewActionKind =
  "script" | "create-episode" | "edit-episode" | "inspect-episode";

export type ProjectOverviewAction = {
  kind: ProjectOverviewActionKind;
  title: string;
  description: string;
  routeName: string;
  query?: Record<string, string>;
  label: string;
};

export function selectCurrentEpisode(
  episodes: Episode[],
  requestedEpisodeId?: string | null,
): Episode | null {
  if (requestedEpisodeId) {
    const requested = episodes.find((episode) => episode.id === requestedEpisodeId);
    if (requested) return requested;
  }

  const ordered = [...episodes].sort((left, right) => left.order_index - right.order_index);
  const firstUnfinished = ordered.find(
    (episode) => episode.status !== "final" && episode.status !== "archived",
  );
  if (firstUnfinished) return firstUnfinished;

  return (
    [...episodes].sort((left, right) => right.updated_at.localeCompare(left.updated_at))[0] ?? null
  );
}

export function buildProjectOverviewAction(
  scripts: Script[],
  episodes: Episode[],
  currentEpisode: Episode | null,
): ProjectOverviewAction {
  if (!scripts.length) {
    return {
      kind: "script",
      title: "先创建或编辑项目剧本",
      description: "分集必须归属于剧本。先建立剧本内容，再开始拆分集。",
      routeName: "project-scripts",
      label: "打开剧本",
    };
  }

  if (!episodes.length) {
    return {
      kind: "create-episode",
      title: "创建第一集",
      description: "剧本已经就绪，下一步可以创建分集并填写本集内容。",
      routeName: "project-episodes",
      query: { create: "1" },
      label: "创建分集",
    };
  }

  if (currentEpisode && !currentEpisode.content.trim()) {
    return {
      kind: "edit-episode",
      title: `编辑 ${currentEpisode.title} 的正文`,
      description: "当前集还没有正文内容，完成本集写作后再检查资产关联。",
      routeName: "project-episodes",
      query: { episodeId: currentEpisode.id, edit: "1" },
      label: "编辑当前集",
    };
  }

  return {
    kind: "inspect-episode",
    title: currentEpisode ? `检查 ${currentEpisode.title} 的资产关联` : "打开分集工作台",
    description: currentEpisode
      ? "当前集已有正文，继续核对角色、场景、道具和素材关联。"
      : "当前项目已有分集，进入分集工作台继续制作。",
    routeName: "project-episodes",
    query: currentEpisode ? { episodeId: currentEpisode.id, edit: "1" } : undefined,
    label: "检查当前集",
  };
}
