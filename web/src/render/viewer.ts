// Ties the sampler pool, the GPU buffers, the camera and the frame loop together. React
// tells it what to show (setScene); it reports what happened (onStatus) a few times a second,
// never per frame.

import { energyGap } from "../physics/dynamics";
import { overlapIntegral } from "../physics/molecule";
import { type QuantumState, radialExtent, realSphericalHarmonic, wavefunctionFactors } from "../physics/orbital";
import { acceptance, type CloudSpec } from "../physics/sampler";
import { SamplerPool } from "../sampling/pool";
import type { BatchResult } from "../sampling/protocol";
import { focalLength, MAX_ZOOM, MIN_ZOOM, OrbitCamera, START_PITCH, START_YAW, START_ZOOM } from "./camera";
import { type Inset, InsetRenderer, type Rect, type StateUniforms } from "./insets";
import { type CloudDraw, type CloudLook, OrbitalRenderer, RendererUnavailable } from "./renderer";

export interface InsetElements {
  /** One glyph per state of the current cloud, in order. */
  glyphs: (HTMLElement | null)[];
  slice: HTMLElement | null;
  /** Transparent full-viewport canvas above the panels that the insets are drawn on. */
  layer: HTMLCanvasElement | null;
}

const glyphCache = new Map<string, { uniforms: StateUniforms; maxY: number }>();

function glyphData(state: QuantumState, z: number) {
  const key = `${state.n},${state.l},${state.m},${z}`;
  let data = glyphCache.get(key);
  if (!data) {
    let maxY = 0;
    for (let i = 0; i <= 64; i++) {
      const cosTheta = Math.cos((Math.PI * i) / 64);
      for (let j = 0; j < 128; j++) {
        maxY = Math.max(maxY, Math.abs(realSphericalHarmonic(state.l, state.m, cosTheta, (2 * Math.PI * j) / 128)));
      }
    }
    data = { uniforms: stateUniforms(state, z), maxY };
    glyphCache.set(key, data);
  }
  return data;
}

function stateUniforms(state: QuantumState, z: number): StateUniforms {
  const f = wavefunctionFactors(state.n, state.l, state.m, z);
  return { radialNorm: f.radialNorm, angularNorm: f.angularNorm, rhoPerR: f.rhoPerR, l: state.l, m: state.m, k: f.k };
}

export type CutMode = "off" | "facing" | "xy" | "xz" | "yz";

export interface Scene {
  spec: CloudSpec;
  /** Shown weight |a|^2 of the first state in a superposition (ignored for one state). */
  weight: number;
  seed: number;
  points: number;
  cut: CutMode;
  playing: boolean;
  autoRotate: boolean;
  reducedMotion: boolean;
  exposure: number;
  /** Sprite size relative to the default. */
  pointSize: number;
  /** H2+: draw the (1s) cloud as sigma or sigma* around two protons this far apart (a0). */
  molecule: { bond: number; bonding: 1 | -1 } | null;
  /** Changes on every tour step, so a photon emitted in one step does not carry into the next. */
  step: string;
  /** Story mode: show only this many points, growing from the count shown before. */
  reveal: number | null;
}

export interface Measurement {
  /** Where the canvas shows the sampled point, in CSS pixels from its top left. */
  x: number;
  y: number;
  /** Distance from the nucleus in a0. */
  rA0: number;
  phase: "collapse" | "hold" | "spread";
}

export interface SamplingStatus {
  key: string;
  filled: number;
  total: number;
  milliseconds: number | null;
  workers: number;
  /** Set when the job failed; the scene can be asked for again. */
  error?: string;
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
  /** Shown weight of the first state; differs from the scene's while a photon is emitted. */
  weight: number;
  emitting: boolean;
  measurement: Measurement | null;
}

// A molecule appears with its protons this far apart (a0) and pulls them in.
const MOLECULE_ENTRY_BOND = 9;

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
  /** A copy of the first points, to draw a measurement from. */
  sample: Float32Array | null;
}

// Sprite size in CSS pixels at unit depth, for 120k points (the desktop app's default).
const BASE_POINT_SCALE = 9;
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
// Idle orbit: starts after a few seconds without input and eases in, slow enough to read.
const IDLE_ROTATE_SPEED = (9 * Math.PI) / 180;
const IDLE_AFTER_MS = 2500;
const IDLE_RAMP_MS = 2500;
// First load: the camera flies in from far off while the cloud condenses out of dust.
const INTRO_CAMERA_MS = 2800;
const INTRO_CONDENSE_MS = 2400;
// Measurement: the cloud falls into one sampled point, holds, then spreads out again.
const COLLAPSE_MS = 380;
const HOLD_MS = 1400;
const SPREAD_MS = 1100;
const MEASURE_SAMPLE = 4096;
// Story mode: sprites stay readable when only a few points are shown.
const REVEAL_MAX_SPRITE = 15;
// Decay time of an emission on screen, and when to call it done (e^-5 = 0.7% left).
const EMISSION_TAU_SECONDS = 2.2;
const EMISSION_SECONDS = EMISSION_TAU_SECONDS * 5;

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
const easeOutCubic = (t: number) => 1 - (1 - Math.min(t, 1)) ** 3;
const smoothstep = (t: number) => {
  const x = Math.min(Math.max(t, 0), 1);
  return x * x * (3 - 2 * x);
};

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
  private weight = 1;
  private emission: { from: number; to: number; started: number } | null = null;
  /** Called when an emission finishes, with the weight it ended on. */
  onEmissionEnd: ((weight: number) => void) | null = null;
  private frameRequest = 0;
  private lastFrame = 0;
  private frameTimes: number[] = [];
  private lastStatus = 0;
  private cssWidth = 1;
  private cssHeight = 1;
  private dpr = 1;
  private velocity = { yaw: 0, pitch: 0 };
  private dragging = false;
  private cameraTween: { from: number[]; started: number; ms: number; ease: (t: number) => number } | null = null;
  /** Start of the condense, once the first points are in; null when done or skipped. */
  private intro: { started: number | null } | null = null;
  private introPending = true;
  private lastInput = 0;
  /** Wheel zoom eases towards this, keeping the point under the cursor in place. */
  private zoomTarget: { zoom: number; x: number; y: number } | null = null;
  /** Shown proton distance (a0); eases towards the scene's. */
  private bond = MOLECULE_ENTRY_BOND;
  private bonding: 1 | -1 = 1;
  private reveal: { from: number; to: number; started: number; ms: number } | null = null;
  private measurement: { at: [number, number, number]; rA0: number; started: number; reduced: boolean } | null = null;
  private disposed = false;
  private readonly resizeObserver: ResizeObserver;
  private insets: InsetElements = { glyphs: [], slice: null, layer: null };
  private insetRenderer: InsetRenderer | null = null;
  private readonly insetObserver = new ResizeObserver(() => this.requestFrame());
  private readonly detach: () => void;
  /** Insets follow their DOM boxes while panels scroll or slide. */
  private layoutUntil = 0;
  private readonly onLayoutMotion = (event: Event) => {
    this.layoutUntil = performance.now() + (event.type === "scroll" ? 0 : 700);
    this.requestFrame();
  };

  constructor(canvas: HTMLCanvasElement, onStatus: (status: ViewerStatus) => void) {
    this.canvas = canvas;
    this.onStatus = onStatus;
    this.renderer = new OrbitalRenderer(canvas);
    this.pool = new SamplerPool();
    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(canvas);
    this.resize();
    this.detach = this.attachInput();
    for (const type of ["scroll", "transitionrun"]) {
      document.addEventListener(type, this.onLayoutMotion, { capture: true, passive: true });
    }
  }

  get workers(): number {
    return this.pool.size;
  }

  /** Proton distance on screen (a0), read by the energy curve every frame. */
  get shownBond(): number {
    return this.scene?.molecule ? this.bond : Number.NaN;
  }

  /** Relative phase dE t of the superposition, read by the radial plot every frame. */
  get relativePhase(): number {
    return this.phase;
  }

  get shownWeight(): number {
    return this.weight;
  }

  setInsets(elements: InsetElements): void {
    this.insetObserver.disconnect();
    if (elements.layer !== this.insets.layer) {
      this.insetRenderer?.dispose();
      this.insetRenderer = null;
      if (elements.layer) {
        try {
          this.insetRenderer = new InsetRenderer(elements.layer);
        } catch (error) {
          // The figures are a bonus; the cloud still draws without them.
          if (!(error instanceof RendererUnavailable)) throw error;
        }
      }
    }
    this.insets = elements;
    for (const element of [...elements.glyphs, elements.slice]) if (element) this.insetObserver.observe(element);
    this.requestFrame();
  }

  setScene(scene: Scene): void {
    const before = this.scene;
    this.scene = scene;
    const key = sceneKey(scene);
    const pending = this.incoming?.key ?? this.current?.key;
    if (key !== pending) this.sample(scene, key);
    if (!before || before.weight !== scene.weight || before.spec !== scene.spec || before.step !== scene.step) {
      this.emission = null;
      this.weight = scene.weight;
    }
    if (before && before.reducedMotion !== scene.reducedMotion && scene.reducedMotion) this.velocity = { yaw: 0, pitch: 0 };
    if (scene.reveal !== (before?.reveal ?? null)) this.setReveal(scene, before);
    if (scene.molecule) this.bonding = scene.molecule.bonding;
    this.requestFrame();
  }

  private setReveal(scene: Scene, before: Scene | null): void {
    const now = performance.now();
    if (scene.reveal === null) {
      this.reveal = null;
      return;
    }
    const from = before?.reveal === null || !before ? scene.reveal : this.shownCount(now);
    const to = scene.reveal;
    // Longer for bigger jumps, measured in doublings.
    const ms = scene.reducedMotion ? 0 : Math.min(4500, Math.max(1200, 520 * Math.abs(Math.log2(Math.max(to, 1) / Math.max(from, 1)))));
    this.reveal = { from: Math.max(from, 1), to: Math.max(to, 1), started: now, ms };
  }

  /** Points drawn now in story mode (continuous; drawn as its floor). */
  private shownCount(now: number): number {
    const r = this.reveal;
    if (!r) return Infinity;
    const t = r.ms > 0 ? easeInOut(Math.min((now - r.started) / r.ms, 1)) : 1;
    return Math.exp(Math.log(r.from) + (Math.log(r.to) - Math.log(r.from)) * t);
  }

  /**
   * Draw one position from |psi|^2 (a point of the sampled cloud, kept with the same
   * acceptance test the shader uses for a superposition) and play the collapse.
   */
  measure(): boolean {
    const cloud = this.current;
    const scene = this.scene;
    if (!cloud?.sample || !scene || this.transition || isMolecular(cloud)) return false;
    const look = this.look(cloud, cloud.filled, this.spriteScale(scene, cloud.capacity));
    const count = cloud.sample.length / 5;
    for (let tries = 0; tries < 500; tries++) {
      const i = Math.floor(Math.random() * count) * 5;
      const s = cloud.sample;
      if (look.sampled[1] > 0 && Math.random() >= acceptance(s[i + 3], s[i + 4], look.amplitudes, this.phase, look.sampled)) continue;
      const at: [number, number, number] = [s[i], s[i + 1], s[i + 2]];
      this.measurement = { at, rA0: Math.hypot(...at) / cloud.scale, started: performance.now(), reduced: scene.reducedMotion };
      this.velocity = { yaw: 0, pitch: 0 };
      this.emitStatus(true);
      this.requestFrame();
      return true;
    }
    return false;
  }

  private measurePhase(now: number): { phase: Measurement["phase"]; t: number } | null {
    const m = this.measurement;
    if (!m) return null;
    const collapse = m.reduced ? 0 : COLLAPSE_MS;
    const spread = m.reduced ? 0 : SPREAD_MS;
    const elapsed = now - m.started;
    if (elapsed < collapse) return { phase: "collapse", t: elapsed / collapse };
    if (elapsed < collapse + HOLD_MS) return { phase: "hold", t: (elapsed - collapse) / HOLD_MS };
    if (elapsed < collapse + HOLD_MS + spread) return { phase: "spread", t: (elapsed - collapse - HOLD_MS) / spread };
    return null;
  }

  resetView(): void {
    const c = this.camera;
    this.zoomTarget = null;
    if (this.scene?.reducedMotion) {
      c.reset();
    } else {
      this.cameraTween = { from: [c.yaw, c.pitch, c.panX, c.panY, c.zoom], started: performance.now(), ms: 650, ease: easeInOut };
    }
    this.velocity = { yaw: 0, pitch: 0 };
    this.requestFrame();
  }

  /**
   * Spontaneous emission, shortened: the upper state's weight decays as e^(-t / tau) while
   * the superposition beats, so the cloud sloshes at the photon's frequency and settles in
   * the lower state. `upperFirst` says whether the first state is the upper one.
   */
  emit(upperFirst: boolean): void {
    const to = upperFirst ? 0 : 1;
    this.emission = { from: upperFirst ? 1 : 0, to, started: performance.now() };
    this.weight = this.emission.from;
    this.requestFrame();
  }

  /** Nudge the camera from the keyboard. */
  nudge(yaw: number, pitch: number, zoomSteps = 0, panX = 0, panY = 0): void {
    this.cameraTween = null;
    if (zoomSteps) this.zoomTarget = null;
    this.lastInput = performance.now();
    this.camera.orbitBy(yaw, pitch);
    if (zoomSteps) this.camera.zoomBy(zoomSteps);
    if (panX || panY) this.camera.panBy(panX, panY);
    this.requestFrame();
  }

  dispose(): void {
    this.disposed = true;
    cancelAnimationFrame(this.frameRequest);
    this.resizeObserver.disconnect();
    this.insetObserver.disconnect();
    this.insetRenderer?.dispose();
    for (const type of ["scroll", "transitionrun"]) document.removeEventListener(type, this.onLayoutMotion, { capture: true });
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
      sample: null,
    };
    this.incoming = cloud;
    this.sampling = { key, filled: 0, total: scene.points, milliseconds: null, workers: this.pool.size };
    this.pool.run(spec, scene.seed, scene.points, { bins: HISTOGRAM_BINS, max: histogramMax }, {
      onBatch: (result, _info, filled) => this.receive(cloud, result, filled),
      onDone: (_info, milliseconds) => this.finish(cloud, milliseconds),
      onError: (message) => {
        if (this.disposed || cloud !== this.incoming) return;
        console.error(message);
        if (cloud !== this.current) this.renderer.deleteBuffer(cloud.buffer);
        this.incoming = null;
        if (this.sampling) this.sampling = { ...this.sampling, error: message };
        this.emitStatus(true);
      },
    });
    this.emitStatus(true);
  }

  private receive(cloud: Cloud, result: BatchResult, filled: number): void {
    if (this.disposed || cloud !== this.incoming) return;
    this.renderer.upload(cloud.buffer, result.offset, result.points);
    if (result.offset === 0) {
      cloud.sample = result.points.slice(0, Math.min(result.count, MEASURE_SAMPLE) * 5);
      cloud.reference = result.reference;
      cloud.scale = result.scale;
      cloud.peakPerPoint = result.peakPerPoint ?? 1;
    }
    cloud.arrived.set(result.offset, result.count);
    while (cloud.arrived.has(cloud.filled)) cloud.filled += cloud.arrived.get(cloud.filled)!;
    for (let i = 0; i < cloud.histogram.length; i++) cloud.histogram[i] += result.histogram[i];
    if (this.sampling) this.sampling = { ...this.sampling, filled };
    // The very first cloud fills in as it arrives; later ones wait and then morph.
    if (!this.current) {
      this.current = cloud;
      this.enterMolecule(null, cloud);
      this.startIntro();
    }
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
      this.enterMolecule(this.previous, cloud);
      const reduced = this.scene?.reducedMotion ?? false;
      if (reduced) {
        this.renderer.deleteBuffer(this.previous.buffer);
        this.previous = null;
        this.transition = null;
      } else {
        // A morph pairs point i of both clouds, so the old one must hold every point.
        // H2+ moves its points off the centre in the shader, which a morph would undo.
        const pairs = this.previous.capacity === cloud.capacity && this.previous.filled >= cloud.capacity;
        const molecular = this.scene?.molecule || this.previous.spec.scale !== undefined;
        const kind = pairs && !molecular ? "morph" : "fade";
        this.transition = { kind, started: performance.now() };
      }
    } else {
      this.current = cloud;
    }
    this.emitStatus(true);
    this.requestFrame();
  }

  /** The protons fly in from far apart when the H2+ cloud first appears. */
  private enterMolecule(before: Cloud | null, cloud: Cloud): void {
    const target = this.scene?.molecule?.bond;
    if (!isMolecular(cloud) || target === undefined || (before && isMolecular(before))) return;
    this.bond = this.scene?.reducedMotion ? target : MOLECULE_ENTRY_BOND;
  }

  private startIntro(): void {
    if (!this.introPending) return;
    this.introPending = false;
    const now = performance.now();
    this.lastInput = now;
    if (this.scene?.reducedMotion) return;
    // Fly in from far away and a little to the side, ending at the start view.
    this.cameraTween = {
      from: [START_YAW - 1.1, START_PITCH + 0.32, 0, 0, START_ZOOM * 0.28],
      started: now,
      ms: INTRO_CAMERA_MS,
      ease: easeOutCubic,
    };
    this.intro = { started: now };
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
    const now = performance.now();
    const revealing = this.reveal !== null && now - this.reveal.started < this.reveal.ms;
    const bonding = scene.molecule !== null && this.current !== null && isMolecular(this.current) && Math.abs(this.bond - scene.molecule.bond) > 1e-3;
    return (
      (scene.autoRotate && !this.dragging) ||
      evolving ||
      coasting ||
      this.transition !== null ||
      this.cameraTween !== null ||
      this.zoomTarget !== null ||
      this.emission !== null ||
      this.intro !== null ||
      this.measurement !== null ||
      revealing ||
      bonding ||
      now < this.layoutUntil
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
    // The measurement label follows the marker, so it gets every frame.
    this.emitStatus(this.measurement !== null);
    if (this.animating()) {
      this.requestFrame();
    } else {
      this.lastFrame = 0;
      this.frameTimes = [];
      this.emitStatus(true);
    }
  }

  private advance(scene: Scene, now: number, dt: number): void {
    const camera = this.camera;
    if (this.cameraTween) {
      const t = Math.min((now - this.cameraTween.started) / this.cameraTween.ms, 1);
      const e = this.cameraTween.ease(t);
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
      if (this.zoomTarget) this.easeZoom(dt);
      if (scene.autoRotate && !this.measurement) {
        camera.yaw += IDLE_ROTATE_SPEED * smoothstep((now - this.lastInput - IDLE_AFTER_MS) / IDLE_RAMP_MS) * dt;
      }
      // Flick inertia: velocity decays with a 0.3 s time constant.
      camera.yaw += this.velocity.yaw * dt;
      camera.orbitBy(0, (this.velocity.pitch * dt) / 0.008);
      const decay = Math.exp(-dt / 0.3);
      this.velocity.yaw *= decay;
      this.velocity.pitch *= decay;
    }
    if (scene.molecule && this.current && isMolecular(this.current)) {
      // Slow on entry so the protons are seen approaching, quick to follow the slider after.
      const gap = scene.molecule.bond - this.bond;
      const tau = Math.abs(gap) > 1.5 ? 0.55 : 0.12;
      this.bond = scene.reducedMotion || Math.abs(gap) < 1e-3 ? scene.molecule.bond : this.bond + gap * (1 - Math.exp(-dt / tau));
    }
    const beating = this.current !== null && this.current.gap > 0;
    if (beating && (scene.playing || this.emission)) this.phase += ((2 * Math.PI) / BEAT_SECONDS) * dt;
    if (this.emission) {
      const seconds = (now - this.emission.started) / 1000;
      const upper = Math.exp(-seconds / EMISSION_TAU_SECONDS);
      const { from, to } = this.emission;
      this.weight = to + (from - to) * upper;
      if (seconds >= EMISSION_SECONDS) {
        this.weight = to;
        this.emission = null;
        this.onEmissionEnd?.(to);
        this.emitStatus(true);
      }
    }

    if (this.intro && this.intro.started !== null && now - this.intro.started >= Math.max(INTRO_CONDENSE_MS, INTRO_CAMERA_MS)) {
      this.intro = null;
    }
    if (this.measurement && !this.measurePhase(now)) {
      this.measurement = null;
      this.emitStatus(true);
    }

    if (this.transition) {
      const length = this.transition.kind === "morph" ? MORPH_MS : FADE_MS;
      if (now - this.transition.started >= length) {
        this.transition = null;
        if (this.previous) this.renderer.deleteBuffer(this.previous.buffer);
        this.previous = null;
      }
    }
  }

  /** One frame of wheel zoom: close a share of the gap in log space, anchored at the cursor. */
  private easeZoom(dt: number): void {
    const target = this.zoomTarget!;
    const camera = this.camera;
    const before = camera.distance;
    const gap = Math.log(target.zoom / camera.zoom);
    const instant = Math.abs(gap) < 1e-3 || this.scene?.reducedMotion;
    // The first frame after the loop was idle has no dt; take a nominal one instead of jumping.
    const step = instant ? gap : gap * (1 - Math.exp(-(dt || 1 / 60) / 0.09));
    camera.setZoom(camera.zoom * Math.exp(step));
    if (step === gap) this.zoomTarget = null;
    // The cursor's ray meets the plane through the cloud's centre at x d aspect / f; keep that point fixed.
    const f = focalLength(this.cssWidth, this.cssHeight);
    const aspect = this.cssWidth / this.cssHeight;
    const change = camera.distance - before;
    camera.panX += ((target.x * aspect) / f) * change;
    camera.panY += (target.y / f) * change;
  }

  /** Sprites grow a little faster than the cloud when zooming in, so a close view stays dense. */
  private spriteScale(scene: Scene, count: number): number {
    // Capped: big sprites cost fill rate, and close up the frame is all cloud.
    const zoomGrowth = (this.camera.zoom / START_ZOOM) ** 0.25;
    return pointScaleFor(count) * scene.pointSize * Math.min(Math.max(zoomGrowth, 0.75), 1.8);
  }

  private look(cloud: Cloud, visibleCount: number, pointScale: number): CloudLook {
    const sampled = cloud.spec.amplitudes;
    const mixed = sampled[1] > 0;
    const shown: [number, number] = mixed ? [Math.sqrt(this.weight), Math.sqrt(1 - this.weight)] : [1, 0];
    // About half the sampled points of a superposition are shown at any time; of H2+, (1 +- S) / 2.
    const proposal = isMolecular(cloud) ? 2 / (1 + this.bonding * overlapIntegral(this.bond)) : mixed ? 2 : 1;
    // Same exposure rule as the desktop renderer: a scene unit spans (height / 2) * f / d
    // pixels and a sprite pointScale / d, so depth cancels.
    const focal = focalLength(this.cssWidth, this.cssHeight);
    const spriteArea = (pointScale / ((this.cssHeight / 2) * focal)) ** 2 * SPRITE_COVERAGE;
    const peak = cloud.peakPerPoint * Math.max(visibleCount / proposal, 1);
    return {
      amplitudes: shown,
      sampled: [sampled[0], sampled[1]],
      reference: cloud.reference,
      phase: this.phase,
      // A few story-mode points may be brighter than one in a full cloud.
      gain: Math.min(this.reveal ? 2.5 : 1, PEAK_EXPOSURE / (peak * spriteArea)),
    };
  }

  private draw(scene: Scene, now: number): void {
    const current = this.current!;
    const camera = this.camera;
    const shown = Math.min(current.filled, Math.floor(this.shownCount(now)));
    const pointScale = this.reveal ? Math.min(REVEAL_MAX_SPRITE, pointScaleFor(Math.max(shown, 1))) : this.spriteScale(scene, current.capacity);
    const draws: CloudDraw[] = [];
    const lookCurrent = this.look(current, shown, pointScale);
    if (this.transition && this.previous) {
      const previous = this.previous;
      const lookPrevious = this.look(previous, previous.filled, pointScale);
      if (this.transition.kind === "morph") {
        const t = easeOutExpo(Math.min((now - this.transition.started) / MORPH_MS, 1));
        draws.push({ buffer: current.buffer, count: shown, look: lookCurrent, previous: { buffer: previous.buffer, look: lookPrevious }, morph: t });
      } else {
        const t = Math.min((now - this.transition.started) / FADE_MS, 1);
        const previousScale = this.spriteScale(scene, previous.capacity);
        const fadedPrevious = this.look(previous, previous.filled, previousScale);
        draws.push({
          buffer: previous.buffer,
          count: previous.filled,
          look: { ...fadedPrevious, gain: fadedPrevious.gain * (1 - t) },
          morph: 1,
          pointScale: previousScale * this.dpr,
        });
        draws.push({ buffer: current.buffer, count: shown, look: { ...lookCurrent, gain: lookCurrent.gain * t }, morph: 1 });
      }
    } else {
      draws.push({ buffer: current.buffer, count: shown, look: lookCurrent, morph: 1 });
    }
    // Only the H2+ cloud itself goes through the molecule shader: not an orbital still on
    // screen while the 1s cloud samples, nor the other way round.
    const S = overlapIntegral(this.bond);
    for (const d of draws) {
      const cloud = d.buffer === current.buffer ? current : this.previous;
      if (cloud && isMolecular(cloud)) {
        d.molecule = [(this.bond / 2) * cloud.scale, this.bonding, 1 / Math.sqrt(2 * (1 + this.bonding * S)), cloud.scale];
      }
    }
    if (scene.molecule && isMolecular(current)) {
      const h = (this.bond / 2) * current.scale;
      draws.push({
        buffer: current.buffer,
        count: 2,
        look: lookCurrent,
        morph: 1,
        markers: { positions: [[0, 0, h], [0, 0, -h]], color: [2.4, 1.9, 1.5], size: 7 * this.dpr },
      });
    }
    if (this.intro) {
      if (this.intro.started === null) this.intro.started = now;
      const scatter = 1 - easeOutCubic((now - this.intro.started) / INTRO_CONDENSE_MS);
      for (const d of draws) d.scatter = scatter;
    }
    const measured = this.measurePhase(now);
    if (measured && this.measurement) {
      const at = this.measurement.at;
      const pull = measured.phase === "collapse" ? measured.t * measured.t : measured.phase === "hold" ? 1 : 1 - easeOutExpo(measured.t);
      if (measured.phase === "hold") draws.length = 0;
      else for (const d of draws) d.collapse = { to: at, amount: pull };
      // The flash: a big bright spot that shrinks to a steady marker.
      const flash = measured.phase === "hold" ? Math.exp(-measured.t * 9) : measured.phase === "collapse" ? measured.t ** 4 : 0;
      const fade = measured.phase === "spread" ? 1 - measured.t : 1;
      const size = (10 + 70 * flash) * this.dpr;
      draws.push({
        buffer: current.buffer,
        count: 1,
        look: lookCurrent,
        morph: 1,
        markers: { positions: [at], color: [(2 + 30 * flash) * fade, (2.2 + 30 * flash) * fade, (2.6 + 30 * flash) * fade], size },
      });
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
    const layer = this.insets.layer;
    if (this.insetRenderer && layer) {
      this.insetRenderer.resize(Math.round(layer.clientWidth * this.dpr), Math.round(layer.clientHeight * this.dpr));
      this.insetRenderer.render(this.insetList(scene, rotation, lookCurrent, layer));
    }
  }

  /** The element's box in drawing-buffer pixels, and the part of it its scroll container shows. */
  private rectOf(element: HTMLElement | null, layer: HTMLCanvasElement): { rect: Rect; clip: Rect } | null {
    if (!element) return null;
    // Inside the border, which the page draws.
    const outer = element.getBoundingClientRect();
    const scale = element.offsetWidth > 0 ? outer.width / element.offsetWidth : 1;
    const left = outer.left + element.clientLeft * scale;
    const top0 = outer.top + element.clientTop * scale;
    const box = { left, top: top0, width: element.clientWidth * scale, height: element.clientHeight * scale, bottom: top0 + element.clientHeight * scale };
    if (box.width < 4 || box.height < 4) return null;
    const scroller = element.closest<HTMLElement>("[data-inset-clip]")?.getBoundingClientRect();
    const top = Math.max(box.top, scroller?.top ?? 0, 0);
    const bottom = Math.min(box.bottom, scroller?.bottom ?? Infinity, this.cssHeight);
    if (bottom - top < 1) return null;
    const canvasBox = layer.getBoundingClientRect();
    const toBuffer = (left: number, b: number, width: number, height: number): Rect => [
      (left - canvasBox.left) * this.dpr,
      (canvasBox.bottom - b) * this.dpr,
      width * this.dpr,
      height * this.dpr,
    ];
    return {
      rect: toBuffer(box.left, box.bottom, box.width, box.height),
      clip: toBuffer(box.left, bottom, box.width, bottom - top),
    };
  }

  private insetList(scene: Scene, rotation: Float32Array, look: CloudLook, layer: HTMLCanvasElement): Inset[] {
    const cloud = this.current!;
    const { states, z } = cloud.spec;
    const insets: Inset[] = [];
    states.forEach((state, i) => {
      const box = this.rectOf(this.insets.glyphs[i] ?? null, layer);
      if (!box) return;
      const data = glyphData(state, z);
      insets.push({ kind: "glyph", ...box, state: data.uniforms, maxY: data.maxY, rotation });
    });
    const sliceBox = this.rectOf(this.insets.slice, layer);
    if (sliceBox) {
      const sliceRect = sliceBox.rect;
      const extent = Math.max(...states.map((s) => radialExtent(s.n, s.l, z))) * 1.05;
      const aspect = sliceRect[2] / sliceRect[3];
      let u: [number, number, number] = [1, 0, 0];
      let v: [number, number, number] = [0, 0, 1];
      if (scene.cut === "xy") v = [0, 1, 0];
      else if (scene.cut === "yz") u = [0, 1, 0];
      else if (scene.cut === "facing") {
        u = [rotation[0], rotation[4], rotation[8]];
        v = [rotation[1], rotation[5], rotation[9]];
      }
      const su = extent * Math.max(aspect, 1);
      const sv = extent * Math.max(1 / aspect, 1);
      insets.push({
        kind: "slice",
        ...sliceBox,
        states: states.map((state) => stateUniforms(state, z)),
        amplitudes: look.amplitudes,
        phase: this.phase,
        reference: cloud.reference,
        u: [u[0] * su, u[1] * su, u[2] * su],
        v: [v[0] * sv, v[1] * sv, v[2] * sv],
      });
    }
    return insets;
  }

  private emitStatus(force: boolean): void {
    const now = performance.now();
    if (!force && now - this.lastStatus < 250) return;
    this.lastStatus = now;
    const times = this.frameTimes;
    const fps = times.length > 10 ? ((times.length - 1) * 1000) / (times[times.length - 1] - times[0]) : null;
    const cloud = this.current;
    const focal = focalLength(this.cssWidth, this.cssHeight);
    const pixelsPerUnit = ((this.cssHeight / 2) * focal) / this.camera.distance;
    // Only the cloud of the current scene, so Fig. 2 never pairs old bars with a new curve.
    const wanted = this.scene ? sceneKey(this.scene) : null;
    const shown = [this.incoming, cloud].find((c) => c !== null && c.key === wanted) ?? null;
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
      weight: this.weight,
      emitting: this.emission !== null,
      measurement: this.measurementStatus(now),
    });
  }

  private measurementStatus(now: number): Measurement | null {
    const m = this.measurement;
    const phase = this.measurePhase(now);
    if (!m || !phase) return null;
    const clip = multiplyPoint(
      multiply(OrbitCamera.projectionMatrix(this.cssWidth, this.cssHeight), multiply(this.camera.viewMatrix(), this.camera.modelMatrix())),
      m.at,
    );
    return {
      x: ((clip[0] / clip[3] + 1) / 2) * this.cssWidth,
      y: ((1 - clip[1] / clip[3]) / 2) * this.cssHeight,
      rA0: m.rA0,
      phase: phase.phase,
    };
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
      this.lastInput = performance.now();
      pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      this.cameraTween = null;
      this.zoomTarget = null;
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
      this.lastInput = now;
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
      this.lastInput = performance.now();
      const rect = canvas.getBoundingClientRect();
      const from = this.zoomTarget?.zoom ?? this.camera.zoom;
      this.zoomTarget = {
        zoom: Math.min(Math.max(from * Math.exp((-pixels / 120) * 0.12), MIN_ZOOM), MAX_ZOOM),
        x: ((event.clientX - rect.left) / rect.width) * 2 - 1,
        y: 1 - ((event.clientY - rect.top) / rect.height) * 2,
      };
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

function multiplyPoint(m: Float32Array, p: [number, number, number]): [number, number, number, number] {
  const out: [number, number, number, number] = [0, 0, 0, 0];
  for (let row = 0; row < 4; row++) out[row] = m[row] * p[0] + m[4 + row] * p[1] + m[8 + row] * p[2] + m[12 + row];
  return out;
}

/** The H2+ cloud is the only one sampled at a fixed scale. */
function isMolecular(cloud: Cloud): boolean {
  return cloud.spec.scale !== undefined;
}
