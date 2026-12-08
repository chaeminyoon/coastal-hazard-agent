import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import App from "../src/App";
import { api } from "../src/api";

const demoRegions = [
  { name: "Bayview", districts: ["Harbor District", "Lighthouse District"] },
];

function jsonResponse(body: unknown) {
  return Promise.resolve({ ok: true, json: async () => body });
}

afterEach(() => {
  cleanup();
  api.clearAuthState();
  api.setLocale("ko");
  document.documentElement.lang = "";
  localStorage.clear();
  vi.unstubAllGlobals();
});

describe("synthetic demo mode UX", () => {
  it("renders 100% English UI with Bayview starters and zero Korean text when demo_mode is true", async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url === "/health/ready") {
        return jsonResponse({
          status: "ok",
          locale: "en",
          checks: { agent_root: true, artifact_root: true, demo_mode: true },
        });
      }
      if (url === "/api/regions") {
        return jsonResponse(demoRegions);
      }
      if (url === "/api/queries") {
        return jsonResponse({
          question: "Show unassessed Sea Level Rise grid cells in Bayview Harbor District",
          region: "Bayview Harbor District",
          answer: "Across 48 grid cells in Bayview Harbor District, 29 cells are unassessed (NULL) for Sea Level Rise.",
          queries: ['SELECT "ADM_NM" FROM grid WHERE sea_level_rise_grade IS NULL'],
          results: [{ columns: ["region", "missing_count"], rows: [["Harborview", 8]] }],
          grounded: true,
        });
      }
      if (url === "/api/spatial/scenarios") {
        return jsonResponse([]);
      }
      if (url.startsWith("/api/spatial/layer?")) {
        return jsonResponse({
          id: "risk_grid",
          name: "Coastal Hazard Risk Grid",
          feature_count: 48,
          geometry_type: "Polygon",
          source_crs: "EPSG:5179",
          grade_counts: { "4": 12, "5": 8, "": 4 },
          metrics: [{
            id: "overall",
            label: "Overall Risk",
            group: "Overall",
            grade_column: "risk_index_grade",
            grade_counts: { "4": 12, "5": 8, "": 4 },
          }],
        });
      }
      if (url.startsWith("/api/spatial/features?")) {
        return jsonResponse({
          type: "FeatureCollection",
          features: [],
          metadata: { count: 0, truncated: false },
        });
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    expect(
      await screen.findByText("Synthetic Demo Mode · Bayview Harbor District & Lighthouse District"),
    ).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("en");
    expect(document.title).toBe("Coastal Hazard Intelligence Studio");
    expect(document.body.textContent || "").not.toMatch(/[가-힣]/);

    const seaLevelBtn = screen.getByRole("button", {
      name: "Show unassessed Sea Level Rise grid cells in Bayview Harbor District",
    });
    const rankingBtn = screen.getByRole("button", {
      name: "Compare high-risk neighborhoods in Bayview Harbor District",
    });
    const reportBtn = screen.getByRole("button", {
      name: "Generate a comprehensive coastal risk report for Bayview Harbor District",
    });
    expect(seaLevelBtn).toBeInTheDocument();
    expect(rankingBtn).toBeInTheDocument();
    expect(reportBtn).toBeInTheDocument();

    // Starter #1 submits query
    fireEvent.click(seaLevelBtn);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/queries",
      expect.objectContaining({ method: "POST" }),
    ));
    expect(
      await screen.findByText(/29 cells are unassessed \(NULL\) for Sea Level Rise/),
    ).toBeInTheDocument();

    // Starter #3 opens Report Composer with Bayview Harbor District and NO HWPX checkbox
    fireEvent.click(reportBtn);
    const reportDialog = await screen.findByRole("dialog", { name: "Report Composer Settings" });
    expect(within(reportDialog).getByText(/Bayview Harbor District/)).toBeInTheDocument();
    expect(within(reportDialog).queryByLabelText(/HWPX/i)).not.toBeInTheDocument();
    fireEvent.click(within(reportDialog).getByRole("button", { name: "Close report composer" }));

    // Open Spatial Studio and verify English UI + demo_risk_en.gpkg footer + zero Korean
    fireEvent.click(screen.getByRole("button", { name: "Open Spatial Studio" }));
    expect(await screen.findByRole("heading", { name: "Spatial Studio" })).toBeInTheDocument();
    expect(await screen.findByText("demo_risk_en.gpkg")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Standard Map basemap" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Satellite basemap" })).toBeInTheDocument();
    expect(document.body.textContent || "").not.toMatch(/[가-힣]/);

    // Open User Guide and verify English manual with zero Korean screenshots or text
    fireEvent.click(screen.getByRole("button", { name: "Open user guide" }));
    const guide = await screen.findByRole("dialog", { name: "Coastal Hazard Agent User Guide" });
    expect(within(guide).getByText("From Question to Grounded Report: 8-Step User Guide")).toBeInTheDocument();
    expect(within(guide).queryAllByRole("img")).toHaveLength(0);
    expect(document.body.textContent || "").not.toMatch(/[가-힣]/);
  });

  it("hides the demo banner and renders Korean when demo_mode is absent or false", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => {
      if (url === "/health/ready") {
        return jsonResponse({ status: "ok", locale: "ko", checks: { agent_root: true, artifact_root: true } });
      }
      if (url === "/api/regions") {
        return jsonResponse([{ name: "부산광역시", districts: ["수영구"] }]);
      }
      throw new Error(`unexpected request: ${url}`);
    }));

    render(<App />);

    await screen.findAllByText("부산광역시 수영구");
    await waitFor(() => expect(document.documentElement.lang).toBe("ko"));
    expect(
      screen.queryByText(/Synthetic Demo Mode/),
    ).not.toBeInTheDocument();
  });
});
