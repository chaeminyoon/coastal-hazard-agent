import { describe, expect, it, vi } from "vitest";

import { watchMapResize } from "./SpatialStudio";


describe("spatial map resizing", () => {
  it("invalidates Leaflet when its container changes size", () => {
    const container = document.createElement("div");
    const invalidateSize = vi.fn();
    let resizeCallback: ResizeObserverCallback | null = null;
    const observe = vi.fn();
    const disconnect = vi.fn();
    class TestResizeObserver {
      constructor(callback: ResizeObserverCallback) {
        resizeCallback = callback;
      }
      observe = observe;
      unobserve = vi.fn();
      disconnect = disconnect;
    }

    const cleanup = watchMapResize(
      { getContainer: () => container, invalidateSize },
      TestResizeObserver as unknown as typeof ResizeObserver,
    );

    expect(observe).toHaveBeenCalledWith(container);
    expect(invalidateSize).toHaveBeenCalledTimes(1);
    expect(resizeCallback).not.toBeNull();
    (resizeCallback as unknown as ResizeObserverCallback)([], {} as ResizeObserver);
    expect(invalidateSize).toHaveBeenCalledTimes(2);
    cleanup();
    expect(disconnect).toHaveBeenCalledOnce();
  });
});
