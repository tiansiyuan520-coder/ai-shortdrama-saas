import { describe, expect, it } from "vitest";

import { buildProductNavigation, isProductNavigationItemActive } from "./productNavigation";

describe("product navigation", () => {
  it("shows only the global project library, disabled task center and account", () => {
    const navigation = buildProductNavigation(null);
    expect(navigation.main.map((item) => item.key)).toEqual(["projects", "tasks"]);
    expect(navigation.main).toHaveLength(2);
    expect(navigation.account.key).toBe("account");
  });

  it("adds project workspace shortcuts when a project is open", () => {
    const navigation = buildProductNavigation("project-1");
    expect(navigation.main.map((item) => item.key)).toEqual([
      "projects",
      "overview",
      "director",
      "workbench",
      "canvas",
      "assets",
      "tasks",
    ]);
    expect(navigation.main.find((item) => item.key === "canvas")).toMatchObject({
      routeName: "project-workflows",
      label: "画布",
    });
    expect(navigation.main.find((item) => item.key === "assets")).toMatchObject({
      routeName: "project-characters",
      label: "资产",
    });
  });

  it("keeps the global task center disabled but exposes real project tasks", () => {
    expect(buildProductNavigation(null).main.find((item) => item.key === "tasks")).toMatchObject({
      disabled: true,
      hint: "未开放",
    });
    const navigation = buildProductNavigation("project-1");
    expect(navigation.main.find((item) => item.key === "tasks")).toMatchObject({
      disabled: false,
      routeName: "project-production-tasks",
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

  it("activates one current workspace shortcut for every project route", () => {
    const navigation = buildProductNavigation("project-1");
    const project = navigation.main.find((item) => item.key === "projects")!;
    const assets = navigation.main.find((item) => item.key === "assets")!;
    const canvas = navigation.main.find((item) => item.key === "canvas")!;
    const workbench = navigation.main.find((item) => item.key === "workbench")!;
    expect(isProductNavigationItemActive(project, "projects")).toBe(true);
    expect(isProductNavigationItemActive(project, "project-scenes")).toBe(false);
    expect(isProductNavigationItemActive(assets, "project-scenes")).toBe(true);
    expect(isProductNavigationItemActive(canvas, "project-workflow-editor")).toBe(true);
    expect(isProductNavigationItemActive(workbench, "project-agent-admin")).toBe(true);
    expect(isProductNavigationItemActive(project, "canvas-lab")).toBe(false);
  });
});
