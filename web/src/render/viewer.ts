// Ties the sampler pool, the GPU buffers, the camera and the frame loop together. React
// tells it what to show (setScene); it reports what happened (onStatus) a few times a second,
// never per frame.

import { energyGap } from "../physics/dynamics";
import { radialExtent } from "../physics/orbital";
import type { CloudSpec } from "../physics/sampler";
import { SamplerPool } from "../sampling/pool";
import type { BatchResult } from "../sampling/protocol";
import { FIELD_OF_VIEW, OrbitCamera, START_PITCH, START_YAW, START_ZOOM } from "./camera";
import { type CloudLook, OrbitalRenderer } from "./renderer";

export type CutMode = "off" | "facing" | "xy" | "xz" | "yz";

export interface Scene {
  spec: CloudSpec;
  seed: number;
  points: number;
  cut: CutMode;
  playing: boolean;
  autoRotate: boolean;
  reducedMotion: boolean;
  exposure: number;
}

export interface SamplingStatus {
  key: string;
  filled: number;
  total: number;
  milliseconds: number | null;
  workers: number;
}

export interface ViewerStatus {
  sampling: SamplingStatus | null;
  fps: number | null;
  gpuMilliseconds: number | null;
  renderer: { gpu: string; hdr: boolean };
  /** Relative phase dE t in radians, and the physical time it stands for. */
  phase: number;
  femtoseconds: number | null;
  /** Screen pixels per a0 at the nucleus, for the scale bar. */
  pixelsPerA0: number;
  histogram: { counts: Float64Array; max: number; total: number; key: string } | null;
  /** Camera rotation (column-major 4x4) for the views that follow it. */
  rotation: Float32Array;
}

interface Cloud {
  key: string;
  spec: CloudSpec;
  buffer: WebGLBuffer;
  capacity: number;
  /** Points uploaded without gaps from index 0. */
  filled: number;
  arrived: Map<number, number>;
  reference: number;
  peakPerPoint: number;
  scale: number;
  gap: number;
  histogram: Float64Array;
  histogramMax: number;
  done: boolean;
}

// Sprite size in CSS pixels at unit depth, for 120k points (the desktop app's default).
const BASE_POINT_SCALE = 7;
const BASE_POINT_COUNT = 120_000;
// Summed light aimed for in the densest part of the cloud.
const PEAK_EXPOSURE = 1.3;
// Integral of the sprite falloff over its square.
const SPRITE_COVERAGE = 0.4;
const HISTOGRAM_BINS = 120;
// One beat of a superposition takes this long on screen at normal speed.
const BEAT_SECONDS = 5;
const MORPH_MS = 900;
const FADE_MS = 450;
const AUTO_ROTATE_SPEED = (34 * 1.25 * Math.PI) / 180;

export function sceneKey(scene: Pick<Scene, "spec" | "seed" | "points">): string {
  return JSON.stringify([scene.spec, scene.seed, scene.points]);
}

function pointScaleFor(count: number): number {
  return Math.max(1.4, BASE_POINT_SCALE * Math.sqrt(BASE_POINT_COUNT / count));
}

// Exponential ease-out for the morph: fast start, long settle, like a physical spring with
// heavy damping. Starts with non-zero velocity so the move reads as a response to the click.
const easeOutExpo = (t: number) => (t >= 1 ? 1 : 1 - 2 ** (-10 * t));
const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);

export class Viewer {
  readonly camera = new OrbitCamera();
  readonly renderer: OrbitalRenderer;
  private readonly pool: SamplerPool;
  private readonly canvas: HTMLCanvasElement;
  private readonly onStatus: (status: ViewerStatus) => void;
  private scene: Scene | null = null;
  private current: Cloud | null = null;
  private previous: Cloud | null = null;
  private incoming: Cloud | null = null;
  private transition: { kind: "morph" | "fade"; started: number } | null = null;
  private sampling: SamplingStatus | null = null;
  private phase = 0;
  private frameRequest = 0;
  private lastFrame = 0;
  private frameTimes: number[] = [];
  private lastStatus = 0;
  private cssWidth = 1;
  private cssHeight = 1;
  private dpr = 1;
  private velocity = { yaw: 0, pitch: 0 };
  private dragging = false;
  private cameraTween: { from: number[]; started: number } | null = null;
  private disposed = false;
  private readonly resizeObserver: ResizeObserver;
  private readonly detach: () => void;

  constructor(canvas: HTMLCanvasElement, onStatus: (status: ViewerStatus) => void) {
    this.canvas = canvas;
    this.onStatus = onStatus;
    this.renderer = new OrbitalRenderer(canvas);
    this.pool = new SamplerPool();
    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(canvas);
    this.resize();
    this.detach = this.attachInput();
  }

  get workers(): number {
    return this.pool.size;
  }

  setScene(scene: Scene): void {
    const before = this.scene;
    this.scene = scene;
    const key = sceneKey(scene);
    const pending = this.incoming?.key ?? this.current?.key;
    if (key !== pending) this.sample(scene, key);
    if (before && before.reducedMotion !== scene.reducedMotion && scene.reducedMotion) this.velocity = { yaw: 0, pitch: 0 };
    this.requestFrame();
  }

  resetView(): void {
    const c = this.camera;
    if (this.scene?.reducedMotion) {
      c.reset();
    } else {
      this.cameraTween = { from: [c.yaw, c.pitch, c.panX, c.panY, c.zoom], started: performance.now() };
    }
    this.velocity = { yaw: 0, pitch: 0 };
    this.requestFrame();
  }

  /** Nudge the camera from the keyboard. */
  nudge(yaw: number, pitch: number, zoomSteps = 0, panX = 0, panY = 0): void {
    this.cameraTween = null;
    this.camera.orbitBy(yaw, pitch);
    if (zoomSteps) this.camera.zoomBy(zoomSteps);
    if (panX || panY) this.camera.panBy(panX, panY);
    this.requestFrame();
  }

  dispose(): void {
    this.disposed = true;
    cancelAnimationFrame(this.frameRequest);
    this.resizeObserver.disconnect();
    this.detach();
    this.pool.dispose();
    for (const cloud of [this.current, this.previous, this.incoming]) if (cloud) this.renderer.deleteBuffer(cloud.buffer);
  }

  private sample(scene: Scene, key: string): void {
    if (this.incoming && this.incoming !== this.current) this.renderer.deleteBuffer(this.incoming.buffer);
    const { spec } = scene;
    const histogramMax = Math.max(...spec.states.map((s) => radialExtent(s.n, s.l, spec.z))) * 1.12;
    const cloud: Cloud = {
      key,
      spec,
      buffer: this.renderer.createCloudBuffer(scene.points),
      capacity: scene.points,
      filled: 0,
      arrived: new Map(),
      reference: 1,
      peakPerPoint: 1,
      scale: 1,
      gap: spec.states.length === 2 ? energyGap(spec.states[0].n, spec.states[1].n, spec.z) : 0,
      histogram: new Float64Array(HISTOGRAM_BINS),
      histogramMax,
      done: false,
    };
    this.incoming = cloud;
    this.sampling = { key, filled: 0, total: scene.points, milliseconds: null, workers: this.pool.size };
    this.pool.run(spec, scene.seed, scene.points, { bins: HISTOGRAM_BINS, max: histogramMax }, {
      onBatch: (result, _info, filled) => this.receive(cloud, result, filled),
      onDone: (_info, milliseconds) => this.finish(cloud, milliseconds),
      onError: (message) => {
        console.error(message);
        this.sampling = null;
        this.emitStatus(true);
      },
    });
    this.emitStatus(true);
  }

  private receive(cloud: Cloud, result: BatchResult, filled: number): void {
    if (this.disposed || cloud !== this.incoming) return;
    this.renderer.upload(cloud.buffer, result.offset, result.points);
    if (result.offset === 0) {
      cloud.reference = result.reference;
      cloud.scale = result.scale;
      cloud.peakPerPoint = result.peakPerPoint ?? 1;
    }
    cloud.arrived.set(result.offset, result.count);
    while (cloud.arrived.has(cloud.filled)) cloud.filled += cloud.arrived.get(cloud.filled)!;
    for (let i = 0; i < cloud.histogram.length; i++) cloud.histogram[i] += result.histogram[i];
    if (this.sampling) this.sampling = { ...this.sampling, filled };
    // The very first cloud fills in as it arrives; later ones wait and then morph.
    if (!this.current) this.current = cloud;
    this.emitStatus(result.offset === 0);
    this.requestFrame();
  }

  private finish(cloud: Cloud, milliseconds: number): void {
    if (this.disposed || cloud !== this.incoming) return;
    cloud.done = true;
    this.incoming = null;
    if (this.sampling) this.sampling = { ...this.sampling, filled: cloud.capacity, milliseconds };
    if (this.current && this.current !== cloud) {
      if (this.previous) this.renderer.deleteBuffer(this.previous.buffer);
      this.previous = this.current;
      this.current = cloud;
      const reduced = this.scene?.reducedMotion ?? false;
      if (reduced) {
        this.renderer.deleteBuffer(this.previous.buffer);
        this.previous = null;
        this.transition = null;
      } else {
        const kind = this.previous.capacity === cloud.capacity ? "morph" : "fade";
        this.transition = { kind, started: performance.now() };
      }
    } else {
      this.current = cloud;
    }
    this.emitStatus(true);
    this.requestFrame();
  }

  private resize(): void {
    const rect = this.canvas.getBoundingClientRect();
    this.cssWidth = Math.max(1, rect.width);
    this.cssHeight = Math.max(1, rect.height);
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.round(this.cssWidth * this.dpr);
    const height = Math.round(this.cssHeight * this.dpr);
    if (this.canvas.width !== width || this.canvas.height !== height) {
      this.canvas.width = width;
      this.canvas.height = height;
    }
    this.renderer.resize(width, height);
    this.requestFrame();
  }

  private requestFrame(): void {
    if (this.frameRequest || this.disposed) return;
    this.frameRequest = requestAnimationFrame((now) => this.frame(now));
  }

  private animating(): boolean {
    const scene = this.scene;
    if (!scene) return false;
    const evolving = scene.playing && this.current !== null && this.current.gap > 0;
    const coasting = Math.abs(this.velocity.yaw) + Math.abs(this.velocity.pitch) > 1e-4;
    return (
      (scene.autoRotate && !this.dragging) || evolving || coasting || this.transition !== null || this.cameraTween !== null
    );
  }

  private frame(now: number): void {
    this.frameRequest = 0;
    const dt = this.lastFrame ? Math.min((now - this.lastFrame) / 1000, 0.05) : 0;
    const continuous = this.lastFrame !== 0;
    this.lastFrame = now;
    const scene = this.scene;
    if (!scene || !this.current) {
      this.lastFrame = 0;
      return;
    }

    this.advance(scene, now, dt);
    this.draw(scene, now);

    if (continuous) {
      this.frameTimes.push(now);
      while (this.frameTimes.length > 0 && now - this.frameTimes[0] > 1000) this.frameTimes.shift();
    }
    this.emitStatus(false);
    if (this.animating()) {
      this.requestFrame();
    } else {
      this.lastFrame = 0;
      this.frameTimes = [];
    }
  }

  private advance(scene: Scene, now: number, dt: number): void {
    const camera = this.camera;
    if (this.cameraTween) {
      const t = Math.min((now - this.cameraTween.started) / 650, 1);
      const e = easeInOut(t);
      const [yaw, pitch, panX, panY, zoom] = this.cameraTween.from;
      // Return the long way round is never wanted: unwind yaw to the nearest turn first.
      const target = START_YAW + 2 * Math.PI * Math.round((yaw - START_YAW) / (2 * Math.PI));
      camera.yaw = yaw + (target - yaw) * e;
      camera.pitch = pitch + (START_PITCH - pitch) * e;
      camera.panX = panX * (1 - e);
      camera.panY = panY * (1 - e);
      camera.zoom = zoom + (START_ZOOM - zoom) * e;
      if (t >= 1) {
        this.cameraTween = null;
        camera.reset();
      }
    } else if (!this.dragging) {
      if (scene.autoRotate) camera.yaw += AUTO_ROTATE_SPEED * dt;
      // Flick inertia: velocity decays with a 0.3 s time constant.
      camera.yaw += this.velocity.yaw * dt;
      camera.orbitBy(0, (this.velocity.pitch * dt) / 0.008);
      const decay = Math.exp(-dt / 0.3);
      this.velocity.yaw *= decay;
      this.velocity.pitch *= decay;
    }
    if (scene.playing && this.current && this.current.gap > 0) this.phase += ((2 * Math.PI) / BEAT_SECONDS) * dt;

    if (this.transition) {
      const length = this.transition.kind === "morph" ? MORPH_MS : FADE_MS;
      if (now - this.transition.started >= length) {
        this.transition = null;
        if (this.previous) this.renderer.deleteBuffer(this.previous.buffer);
        this.previous = null;
      }
    }
  }

  private look(cloud: Cloud, visibleCount: number, pointScale: number): CloudLook {
    const [a, b] = cloud.spec.amplitudes;
    const proposal = a > 0 && b > 0 ? 2 : 1;
    // Same exposure rule as the desktop renderer: a scene unit spans (height / 2) * f / d
    // pixels and a sprite pointScale / d, so depth cancels.
    const focal = 1 / Math.tan(FIELD_OF_VIEW / 2);
    const spriteArea = (pointScale / ((this.cssHeight / 2) * focal)) ** 2 * SPRITE_COVERAGE;
    const peak = cloud.peakPerPoint * Math.max(visibleCount / proposal, 1);
    return {
      amplitudes: [a, b],
      reference: cloud.reference,
      proposal,
      phase: this.phase,
      gain: Math.min(1, PEAK_EXPOSURE / (peak * spriteArea)),
    };
  }

  private draw(scene: Scene, now: number): void {
    const current = this.current!;
    const camera = this.camera;
    const pointScale = pointScaleFor(current.capacity);
    const draws = [];
    const lookCurrent = this.look(current, current.filled, pointScale);
    if (this.transition && this.previous) {
      const previous = this.previous;
      const lookPrevious = this.look(previous, previous.filled, pointScale);
      if (this.transition.kind === "morph") {
        const t = easeOutExpo(Math.min((now - this.transition.started) / MORPH_MS, 1));
        draws.push({ buffer: current.buffer, count: current.filled, look: lookCurrent, previous: { buffer: previous.buffer, look: lookPrevious }, morph: t });
      } else {
        const t = Math.min((now - this.transition.started) / FADE_MS, 1);
        const previousScale = pointScaleFor(previous.capacity);
        const fadedPrevious = this.look(previous, previous.filled, previousScale);
        draws.push({ buffer: previous.buffer, count: previous.filled, look: { ...fadedPrevious, gain: fadedPrevious.gain * (1 - t) }, morph: 1 });
        draws.push({ buffer: current.buffer, count: current.filled, look: { ...lookCurrent, gain: lookCurrent.gain * t }, morph: 1 });
      }
    } else {
      draws.push({ buffer: current.buffer, count: current.filled, look: lookCurrent, morph: 1 });
    }

    const rotation = camera.rotationMatrix();
    let cutMode: 0 | 1 | 2 = 0;
    let normal: [number, number, number] = [0, 0, 1];
    if (scene.cut === "facing") {
      // The view direction in physics axes: third row of the rotation (its inverse is the transpose).
      normal = [rotation[2], rotation[6], rotation[10]];
      cutMode = 1;
    } else if (scene.cut !== "off") {
      normal = scene.cut === "xy" ? [0, 0, 1] : scene.cut === "xz" ? [0, 1, 0] : [1, 0, 0];
      cutMode = 2;
    }

    this.renderer.render({
      modelView: multiply(camera.viewMatrix(), camera.modelMatrix()),
      projection: OrbitCamera.projectionMatrix(this.cssWidth, this.cssHeight),
      distance: camera.distance,
      pointScale: pointScale * this.dpr,
      depthCue: 0.35,
      cutMode,
      cut: [normal[0], normal[1], normal[2], 0],
      slab: 0.035,
      exposure: scene.exposure,
      bloom: 0.22,
      draws,
    });
  }

  private emitStatus(force: boolean): void {
    const now = performance.now();
    if (!force && now - this.lastStatus < 250) return;
    this.lastStatus = now;
    const times = this.frameTimes;
    const fps = times.length > 10 ? ((times.length - 1) * 1000) / (times[times.length - 1] - times[0]) : null;
    const cloud = this.current;
    const focal = 1 / Math.tan(FIELD_OF_VIEW / 2);
    const pixelsPerUnit = ((this.cssHeight / 2) * focal) / this.camera.distance;
    const shown = this.incoming && !this.current ? this.incoming : cloud;
    this.onStatus({
      sampling: this.sampling,
      fps,
      gpuMilliseconds: this.renderer.gpuMilliseconds,
      renderer: { gpu: this.renderer.gpuName, hdr: this.renderer.hdr },
      phase: this.phase,
      femtoseconds: cloud && cloud.gap > 0 ? (this.phase / cloud.gap) * 0.02418884326585747 : null,
      pixelsPerA0: cloud ? pixelsPerUnit * cloud.scale : 0,
      histogram: shown
        ? { counts: shown.histogram, max: shown.histogramMax, total: shown.filled, key: shown.key }
        : null,
      rotation: this.camera.rotationMatrix(),
    });
  }

  private attachInput(): () => void {
    const canvas = this.canvas;
    const pointers = new Map<number, { x: number; y: number }>();
    let mode: "orbit" | "pan" | null = null;
    let lastMove = 0;
    let pinch: { distance: number; mid: { x: number; y: number } } | null = null;

    const pinchState = () => {
      const [a, b] = [...pointers.values()];
      return { distance: Math.hypot(a.x - b.x, a.y - b.y), mid: { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 } };
    };

    const down = (event: PointerEvent) => {
      canvas.setPointerCapture(event.pointerId);
      pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      this.cameraTween = null;
      this.velocity = { yaw: 0, pitch: 0 };
      if (pointers.size === 2) {
        pinch = pinchState();
        mode = null;
      } else if (pointers.size === 1) {
        mode = event.button === 1 || event.button === 2 || event.shiftKey ? "pan" : "orbit";
      }
      this.dragging = true;
      lastMove = performance.now();
      canvas.dataset.dragging = "true";
      this.requestFrame();
    };

    const move = (event: PointerEvent) => {
      const previous = pointers.get(event.pointerId);
      if (!previous) return;
      const point = { x: event.clientX, y: event.clientY };
      pointers.set(event.pointerId, point);
      const now = performance.now();
      if (pointers.size === 2 && pinch) {
        const next = pinchState();
        this.camera.setZoom(this.camera.zoom * (next.distance / Math.max(pinch.distance, 1)) ** 2);
        this.camera.panBy(next.mid.x - pinch.mid.x, next.mid.y - pinch.mid.y);
        pinch = next;
      } else if (mode === "orbit") {
        const dx = point.x - previous.x;
        const dy = point.y - previous.y;
        this.camera.orbitBy(dx, dy);
        const dt = Math.max((now - lastMove) / 1000, 1 / 240);
        // Smoothed release velocity in radians per second.
        this.velocity.yaw = this.velocity.yaw * 0.6 + ((dx * 0.008) / dt) * 0.4;
        this.velocity.pitch = this.velocity.pitch * 0.6 + ((dy * 0.008) / dt) * 0.4;
      } else if (mode === "pan") {
        this.camera.panBy(point.x - previous.x, point.y - previous.y);
      }
      lastMove = now;
      this.requestFrame();
    };

    const up = (event: PointerEvent) => {
      if (!pointers.delete(event.pointerId)) return;
      if (pointers.size === 1) {
        pinch = null;
        mode = "orbit";
        this.velocity = { yaw: 0, pitch: 0 };
        return;
      }
      if (pointers.size > 0) return;
      this.dragging = false;
      mode = null;
      delete canvas.dataset.dragging;
      // A release after holding still should not coast.
      const stillFor = performance.now() - lastMove;
      if (stillFor > 80 || this.scene?.reducedMotion) this.velocity = { yaw: 0, pitch: 0 };
      this.requestFrame();
    };

    const wheel = (event: WheelEvent) => {
      event.preventDefault();
      const pixels = event.deltaMode === 1 ? event.deltaY * 16 : event.deltaMode === 2 ? event.deltaY * 400 : event.deltaY;
      this.cameraTween = null;
      this.camera.zoomBy(-pixels / 120);
      this.requestFrame();
    };

    const contextMenu = (event: Event) => event.preventDefault();
    const doubleClick = () => this.resetView();

    canvas.addEventListener("pointerdown", down);
    canvas.addEventListener("pointermove", move);
    canvas.addEventListener("pointerup", up);
    canvas.addEventListener("pointercancel", up);
    canvas.addEventListener("wheel", wheel, { passive: false });
    canvas.addEventListener("contextmenu", contextMenu);
    canvas.addEventListener("dblclick", doubleClick);
    return () => {
      canvas.removeEventListener("pointerdown", down);
      canvas.removeEventListener("pointermove", move);
      canvas.removeEventListener("pointerup", up);
      canvas.removeEventListener("pointercancel", up);
      canvas.removeEventListener("wheel", wheel);
      canvas.removeEventListener("contextmenu", contextMenu);
      canvas.removeEventListener("dblclick", doubleClick);
    };
  }
}

function multiply(a: Float32Array, b: Float32Array): Float32Array {
  const out = new Float32Array(16);
  for (let col = 0; col < 4; col++) {
    for (let row = 0; row < 4; row++) {
      let sum = 0;
      for (let k = 0; k < 4; k++) sum += a[k * 4 + row] * b[col * 4 + k];
      out[col * 4 + row] = sum;
    }
  }
  return out;
}
