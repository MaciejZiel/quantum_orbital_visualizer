import { describe, expect, it } from "vitest";
import golden from "../physics/fixtures/golden.json";
import { OrbitCamera, START_ZOOM, MAX_ZOOM, MIN_ZOOM } from "./camera";

describe("orbit camera matches the desktop camera", () => {
  for (const c of golden.cameras) {
    it(`yaw ${c.yaw.toFixed(2)} pitch ${c.pitch.toFixed(2)} zoom ${c.zoom}`, () => {
      const camera = new OrbitCamera();
      Object.assign(camera, { yaw: c.yaw, pitch: c.pitch, panX: c.panX, panY: c.panY, zoom: c.zoom });
      // Python matrices are row-major; ours are column-major for WebGL.
      const rowMajor = (m: Float32Array) =>
        Array.from({ length: 16 }, (_, k) => m[(k % 4) * 4 + Math.floor(k / 4)]);
      rowMajor(camera.modelMatrix()).forEach((v, k) => expect(v).toBeCloseTo(c.model[k], 5));
      rowMajor(camera.viewMatrix()).forEach((v, k) => expect(v).toBeCloseTo(c.view[k], 5));
      rowMajor(OrbitCamera.projectionMatrix(1280, 720)).forEach((v, k) =>
        expect(v).toBeCloseTo(c.projection[k], 5),
      );
      c.points.forEach((p, i) => {
        const projected = camera.project(p as [number, number, number], 1280, 720);
        expect(projected.visible).toBe(c.visible[i]);
        expect(projected.depth).toBeCloseTo(c.depth[i], 4);
        expect(projected.x).toBeCloseTo(c.pixels[i][0], 2);
        expect(projected.y).toBeCloseTo(c.pixels[i][1], 2);
      });
    });
  }

  it("clamps pitch and zoom, and resets to the start view", () => {
    const camera = new OrbitCamera();
    camera.orbitBy(0, 10_000);
    expect(camera.pitch).toBeCloseTo(1.35, 12);
    camera.setZoom(100);
    expect(camera.zoom).toBe(MAX_ZOOM);
    camera.setZoom(0);
    expect(camera.zoom).toBe(MIN_ZOOM);
    camera.reset();
    expect(camera.zoom).toBe(START_ZOOM);
  });

  it("fits the field of view across a portrait screen", () => {
    const landscape = OrbitCamera.projectionMatrix(1280, 720);
    const portrait = OrbitCamera.projectionMatrix(390, 844);
    // Same horizontal reach (x scale) as a square view; vertical reach grows.
    expect(portrait[0]).toBeCloseTo(OrbitCamera.projectionMatrix(800, 800)[0], 6);
    expect(portrait[5]).toBeLessThan(landscape[5]);
  });
});
