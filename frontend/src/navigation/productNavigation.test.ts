import { describe, expect, it } from "vitest";

import { buildProductNavigation, isProductNavigationItemActive } from "./productNavigation";

describe("product navigation", () => {
  it("shows only the global project library, disabled task center and account", () => {
    const navigation = buildProductNavigation(null);
    expect(navigation.main.map((item) => item.key)).toEqual(["projects", "tasks"]);
    expect(navigation.main).toHaveLength(2);
    expect(navigation.account.key).toBe("account");
  });

  it("does not duplicate project navigation in the global rail when a project is open", () => {
    const navigation = buildProductNavigation("project-1");
    expect(navigation.main.map((item) => item.key)).toEqual(["projects", "tasks"]);
    expect(navigation.main.some((item) => item.routeName === "project-characters")).toBe(false);
    expect(navigation.main.some((item) => item.routeName === "project-workflows")).toBe(false);
    expect(navigation.main.some((item) => item.routeName === "project-agent")).toBe(false);
  });

  it("keeps unfinished product areas visibly disabled", () => {
    const navigation = buildProductNavigation("project-1");
    expect(navigation.main.find((item) => item.key === "tasks")).toMatchObject({
      disabled: true,
      hint: "未开放",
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

  it("keeps the project library active across every existing project route", () => {
    const navigation = buildProductNavigation("project-1");
    const project = navigation.main.find((item) => item.key === "projects")!;
    expect(isProductNavigationItemActive(project, "project-scenes")).toBe(true);
    expect(isProductNavigationItemActive(project, "project-workflow-editor")).toBe(true);
    expect(isProductNavigationItemActive(project, "project-agent-admin")).toBe(true);
    expect(isProductNavigationItemActive(project, "canvas-lab")).toBe(false);
  });
});
