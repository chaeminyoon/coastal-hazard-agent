import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import App from "../src/App";
import { api } from "../src/api";

const demoRegions = [
  { name: "가상광역시", districts: ["해안구", "등대구"] },
];

function jsonResponse(body: unknown) {
  return Promise.resolve({ ok: true, json: async () => body });
}

afterEach(() => {
  cleanup();
  api.clearAuthState();
  localStorage.clear();
  vi.unstubAllGlobals();
});

describe("synthetic demo mode UX", () => {
  it("shows the demo banner and submits starter prompts when demo_mode is true", async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url === "/health/ready") {
        return jsonResponse({
          status: "ok",
          checks: { agent_root: true, artifact_root: true, demo_mode: true },
        });
      }
      if (url === "/api/regions") {
        return jsonResponse(demoRegions);
      }
      if (url === "/api/queries") {
        return jsonResponse({
          question: "가상광역시 해안구의 해수면 상승 미평가 격자 현황을 알려줘",
          region: "가상광역시 해안구",
          answer: "가상광역시 해안구 전체 48개 격자 중 해수면 상승 요인은 29개 격자가 미평가(NULL) 상태입니다.",
          queries: ['SELECT "ADM_NM" FROM grid'],
          results: [{ columns: ["region", "missing_count"], rows: [["항구동", 8]] }],
          grounded: true,
        });
      }
      throw new Error(`unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    expect(
      await screen.findByText("Synthetic Demo Mode · 가상광역시 해안구 · 등대구"),
    ).toBeInTheDocument();

    const seaLevelBtn = screen.getByRole("button", {
      name: "가상광역시 해안구의 해수면 상승 미평가 격자 현황을 알려줘",
    });
    const rankingBtn = screen.getByRole("button", {
      name: "가상광역시 해안구 고위험 읍면동 순위를 비교해줘",
    });
    const reportBtn = screen.getByRole("button", {
      name: "가상광역시 해안구 종합 위험성 보고서를 작성해줘",
    });
    expect(seaLevelBtn).toBeInTheDocument();
    expect(rankingBtn).toBeInTheDocument();
    expect(reportBtn).toBeInTheDocument();

    fireEvent.click(seaLevelBtn);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/queries",
      expect.objectContaining({ method: "POST" }),
    ));
    expect(
      await screen.findByText(/29개 격자가 미평가\(NULL\) 상태입니다/),
    ).toBeInTheDocument();
  });

  it("hides the demo banner when demo_mode is absent or false", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => {
      if (url === "/health/ready") {
        return jsonResponse({ status: "ok", checks: { agent_root: true, artifact_root: true } });
      }
      if (url === "/api/regions") {
        return jsonResponse([{ name: "부산광역시", districts: ["수영구"] }]);
      }
      throw new Error(`unexpected request: ${url}`);
    }));

    render(<App />);

    await screen.findAllByText("부산광역시 수영구");
    expect(
      screen.queryByText(/Synthetic Demo Mode/),
    ).not.toBeInTheDocument();
  });
});
