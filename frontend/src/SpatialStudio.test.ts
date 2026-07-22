import { describe, expect, it, vi } from "vitest";

import { boundsGeometry, buildSelectionGeometry, selectionPositions, watchMapResize } from "./SpatialStudio";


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

describe("custom area drawing", () => {
  it("serializes the current map bounds for partial-image export", () => {
    expect(boundsGeometry({ south: 35.1, west: 129.1, north: 35.2, east: 129.3 })).toEqual({
      type: "Polygon",
      coordinates: [[[129.1, 35.1], [129.3, 35.1], [129.3, 35.2], [129.1, 35.2], [129.1, 35.1]]],
    });
  });

  it("closes clicked map points as a GeoJSON polygon", () => {
    const geometry = buildSelectionGeometry([
      [35.10, 129.10],
      [35.10, 129.20],
      [35.20, 129.20],
    ]);

    expect(geometry).toEqual({
      type: "Polygon",
      coordinates: [[
        [129.10, 35.10],
        [129.20, 35.10],
        [129.20, 35.20],
        [129.10, 35.10],
      ]],
    });
  });

  it("restores saved scenario geometry as Leaflet positions", () => {
    expect(selectionPositions({
      type: "Polygon",
      coordinates: [[[129.10, 35.10], [129.20, 35.10], [129.10, 35.10]]],
    })).toEqual([[35.10, 129.10], [35.10, 129.20]]);
  });
});
