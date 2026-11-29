import { describe, expect, it } from "vitest";

import { buildProductNavigation, isProductNavigationItemActive } from "./productNavigation";

describe("product navigation", () => {
  it("shows only safe product roots without a project", () => {
    const navigation = buildProductNavigation(null);
    expect(navigation.main.map((item) => item.key)).toEqual(["projects", "tasks", "ai"]);
    expect(navigation.main.some((item) => item.key === "assets")).toBe(false);
    expect(navigation.main.some((item) => item.key === "workflows")).toBe(false);
  });

  it("adds real project asset, workflow, and agent routes when a project is open", () => {
    const navigation = buildProductNavigation("project-1");
    const assets = navigation.main.find((item) => item.key === "assets");
    const workflows = navigation.main.find((item) => item.key === "workflows");
    const ai = navigation.main.find((item) => item.key === "ai");

    expect(assets).toMatchObject({
      routeName: "project-characters",
      requiresProject: true,
      disabled: false,
    });
    expect(workflows).toMatchObject({
      routeName: "project-workflows",
      requiresProject: true,
      disabled: false,
    });
    expect(ai).toMatchObject({
      routeName: "project-agent",
      requiresProject: true,
      disabled: false,
    });
  });

  it("keeps unfinished product areas visibly disabled", () => {
    const navigation = buildProductNavigation("project-1");
    expect(navigation.main.find((item) => item.key === "tasks")).toMatchObject({
      disabled: true,
      hint: "即将开放",
    });
    expect(buildProductNavigation(null).main.find((item) => item.key === "ai")).toMatchObject({
      disabled: true,
      hint: "先选择项目",
    });
    expect(navigation.account).toMatchObject({ disabled: true, hint: "未开放" });
  });

  it("never places development pages in product navigation", () => {
    const routeNames = [
      ...buildProductNavigation(null).main,
      buildProductNavigation(null).account,
      ...buildProductNavigation("project-1").main,
      buildProductNavigation("project-1").account,
    ].flatMap((item) => (item.routeName ? [item.routeName] : []));

    expect(routeNames).not.toContain("status");
    expect(routeNames).not.toContain("foundation");
    expect(routeNames).not.toContain("canvas-lab");
    expect(routeNames).not.toContain("design-system");
  });

  it("derives active state from the real route family", () => {
    const navigation = buildProductNavigation("project-1");
    const assets = navigation.main.find((item) => item.key === "assets")!;
    const workflows = navigation.main.find((item) => item.key === "workflows")!;
    const ai = navigation.main.find((item) => item.key === "ai")!;
    expect(isProductNavigationItemActive(assets, "project-scenes")).toBe(true);
    expect(isProductNavigationItemActive(workflows, "project-workflow-editor")).toBe(true);
    expect(isProductNavigationItemActive(ai, "project-agent-admin")).toBe(true);
    expect(isProductNavigationItemActive(workflows, "canvas-lab")).toBe(false);
  });
});
