import "@testing-library/jest-dom/vitest";

Element.prototype.scrollIntoView = () => undefined;

// jsdom에는 캔버스 2D 컨텍스트가 없다. 지도가 preferCanvas로 격자를 그리므로
// Leaflet Canvas 렌더러의 어떤 호출도 무해하게 삼키는 Proxy 스텁을 제공한다.
const contextNoop = () => undefined;
(HTMLCanvasElement.prototype as unknown as { getContext: unknown }).getContext = function getContext() {
  const state: Record<PropertyKey, unknown> = { canvas: this };
  return new Proxy(state, {
    get(target, prop) {
      if (prop in target) return target[prop];
      return contextNoop;
    },
    set(target, prop, value) {
      target[prop] = value;
      return true;
    },
  });
};

import { Canvas } from "leaflet";

const originalCanvasRedraw = (Canvas.prototype as unknown as { _redraw?: () => void })._redraw;
if (originalCanvasRedraw) {
  (Canvas.prototype as unknown as { _redraw: () => void })._redraw = function guardedRedraw() {
    const state = this as unknown as { _ctx?: unknown; _map?: unknown; _container?: unknown };
    if (!state._ctx || !state._map || !state._container) {
      return;
    }
    return originalCanvasRedraw.call(this);
  };
}
