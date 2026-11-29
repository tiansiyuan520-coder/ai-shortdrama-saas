import { describe, expect, it } from "vitest";

import { buildProjectOverviewAction, selectCurrentEpisode } from "./projectOverview";
import type { Episode, Script } from "./types";

function episode(
  id: string,
  order: number,
  status: Episode["status"],
  updatedAt: string,
  content = "",
): Episode {
  return {
    id,
    project_id: "project-1",
    script_id: "script-1",
    episode_no: order + 1,
    order_index: order,
    title: `第 ${order + 1} 集`,
    summary: "",
    content,
    duration_seconds: 90,
    status,
    created_at: "2026-11-29T00:00:00Z",
    updated_at: updatedAt,
  };
}

function script(content = "正文"): Script {
  return {
    id: "script-1",
    project_id: "project-1",
    title: "测试剧本",
    description: "",
    content,
    status: "final",
    current_revision: 1,
    created_at: "2026-11-29T00:00:00Z",
    updated_at: "2026-11-29T00:00:00Z",
  };
}

describe("project overview", () => {
  it("prefers a valid episodeId query", () => {
    const selected = selectCurrentEpisode(
      [
        episode("episode-1", 0, "draft", "2026-11-29T01:00:00Z"),
        episode("episode-2", 1, "ready", "2026-11-29T02:00:00Z"),
      ],
      "episode-2",
    );

    expect(selected?.id).toBe("episode-2");
  });

  it("selects the first unfinished episode, then the most recently updated episode", () => {
    const episodes = [
      episode("episode-2", 2, "final", "2026-11-29T04:00:00Z"),
      episode("episode-1", 1, "ready", "2026-11-29T01:00:00Z"),
      episode("episode-0", 0, "final", "2026-11-29T02:00:00Z"),
    ];

    expect(selectCurrentEpisode(episodes, "missing")?.id).toBe("episode-1");
    expect(
      selectCurrentEpisode(
        [
          episode("episode-0", 0, "final", "2026-11-29T02:00:00Z"),
          episode("episode-1", 1, "final", "2026-11-29T05:00:00Z"),
        ],
        null,
      )?.id,
    ).toBe("episode-1");
  });

  it("builds the next safe action from real project data", () => {
    expect(buildProjectOverviewAction([], [], null)).toMatchObject({
      kind: "script",
      routeName: "project-scripts",
    });

    expect(buildProjectOverviewAction([script()], [], null)).toMatchObject({
      kind: "create-episode",
      query: { create: "1" },
    });

    const emptyEpisode = episode("episode-1", 0, "draft", "2026-11-29T01:00:00Z");
    expect(buildProjectOverviewAction([script()], [emptyEpisode], emptyEpisode)).toMatchObject({
      kind: "edit-episode",
      query: { episodeId: "episode-1", edit: "1" },
    });

    const writtenEpisode = episode("episode-2", 1, "ready", "2026-11-29T02:00:00Z", "已有正文");
    expect(buildProjectOverviewAction([script()], [writtenEpisode], writtenEpisode)).toMatchObject({
      kind: "inspect-episode",
      query: { episodeId: "episode-2", edit: "1" },
    });
  });
});
