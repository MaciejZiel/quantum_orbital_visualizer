// WebGL2 drawing: additive point sprites into a half-float target, a small bloom chain and a
// tone-mapping composite. Falls back to drawing straight to the screen when the GPU cannot
// render to float textures.

import {
  BLUR_FRAGMENT,
  COMPOSITE_FRAGMENT,
  DOWNSAMPLE_FRAGMENT,
  FULLSCREEN_VERTEX,
  POINTS_FRAGMENT,
  POINTS_VERTEX,
} from "./shaders";

export class RendererUnavailable extends Error {}

export const BYTES_PER_POINT = 20;

/** What the shader needs to colour and thin one cloud. */
export interface CloudLook {
  /** Shown amplitudes a, b. */
  amplitudes: [number, number];
  /** Amplitudes the cloud was sampled with; b = 0 for a single state. */
  sampled: [number, number];
  reference: number;
  /** Relative phase dE * t. */
  phase: number;
  /** Per-sprite brightness that puts the densest part of the cloud near white. */
  gain: number;
}

export interface CloudDraw {
  buffer: WebGLBuffer;
  count: number;
  look: CloudLook;
  /** Morph source; must hold at least `count` points. */
  previous?: { buffer: WebGLBuffer; look: CloudLook };
  /** 0 = previous, 1 = current. */
  morph: number;
  /** Sprite diameter for this draw, if it differs from the frame's (a cloud fading out). */
  pointScale?: number;
  /** First point to draw (one orbital of an atom). */
  first?: number;
  /** 0 = in place, 1 = scattered as dust (the intro and an orbital filling in). */
  scatter?: number;
  /** Measurement: pull every point towards `to` by `amount`. */
  collapse?: { to: [number, number, number]; amount: number };
  /** H2+: half bond (scene units), sign, normalisation, scene units per a0. */
  molecule?: [number, number, number, number];
  /** Linear RGB: colour by this instead of the phase of psi (atom subshells). */
  tint?: [number, number, number];
  /** Draw bright markers (protons, a measured position) instead of the cloud. */
  markers?: { positions: [number, number, number][]; color: [number, number, number]; size: number };
}

export interface Frame {
  modelView: Float32Array;
  projection: Float32Array;
  distance: number;
  /** Sprite diameter in device pixels at unit depth. */
  pointScale: number;
  depthCue: number;
  cutMode: 0 | 1 | 2;
  cut: [number, number, number, number];
  slab: number;
  exposure: number;
  bloom: number;
  draws: CloudDraw[];
}

/** Desktop clear colour #0b0c0e, linear for the composite's screen blend. */
const BACKGROUND = [0.043, 0.047, 0.055];

export function compile(gl: WebGL2RenderingContext, vertex: string, fragment: string): WebGLProgram {
  const program = gl.createProgram()!;
  for (const [type, source] of [
    [gl.VERTEX_SHADER, vertex],
    [gl.FRAGMENT_SHADER, fragment],
  ] as const) {
    const shader = gl.createShader(type)!;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      throw new RendererUnavailable(`shader did not compile: ${gl.getShaderInfoLog(shader)}`);
    }
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    throw new RendererUnavailable(`shader did not link: ${gl.getProgramInfoLog(program)}`);
  }
  return program;
}

interface Target {
  texture: WebGLTexture;
  framebuffer: WebGLFramebuffer;
  width: number;
  height: number;
}

export type Uniforms = Record<string, WebGLUniformLocation | null>;

export function locations(gl: WebGL2RenderingContext, program: WebGLProgram, names: string[]): Uniforms {
  return Object.fromEntries(names.map((name) => [name, gl.getUniformLocation(program, name)]));
}

export class OrbitalRenderer {
  readonly gl: WebGL2RenderingContext;
  readonly hdr: boolean;
  readonly gpuName: string;
  private readonly points: WebGLProgram;
  private readonly pointUniforms: Uniforms;
  private readonly composite: WebGLProgram;
  private readonly compositeUniforms: Uniforms;
  private readonly downsample: WebGLProgram;
  private readonly downsampleUniforms: Uniforms;
  private readonly blur: WebGLProgram;
  private readonly blurUniforms: Uniforms;
  private readonly vao: WebGLVertexArrayObject;
  private readonly emptyVao: WebGLVertexArrayObject;
  private light: Target | null = null;
  private half: Target | null = null;
  private bloomA: Target | null = null;
  private bloomB: Target | null = null;
  private width = 0;
  private height = 0;
  private readonly timer: { ext: { TIME_ELAPSED_EXT: number; GPU_DISJOINT_EXT: number } | null; pending: WebGLQuery[] };
  /** Last GPU time of a frame in ms, when the browser exposes timer queries. */
  gpuMilliseconds: number | null = null;

  constructor(canvas: HTMLCanvasElement) {
    const gl = canvas.getContext("webgl2", {
      antialias: false,
      alpha: false,
      depth: false,
      stencil: false,
      premultipliedAlpha: false,
      powerPreference: "high-performance",
    });
    if (!gl) throw new RendererUnavailable("This browser did not give the page a WebGL2 context.");
    this.gl = gl;
    this.hdr = gl.getExtension("EXT_color_buffer_float") !== null;
    const debug = gl.getExtension("WEBGL_debug_renderer_info");
    this.gpuName = String(debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER));
    this.timer = { ext: gl.getExtension("EXT_disjoint_timer_query_webgl2"), pending: [] };

    this.points = compile(gl, POINTS_VERTEX, POINTS_FRAGMENT);
    this.pointUniforms = locations(gl, this.points, [
      "uModelView",
      "uProjection",
      "uMorph",
      "uPointScale",
      "uDepthCue",
      "uDistance",
      "uCutMode",
      "uCut",
      "uSlab",
      "uAmp",
      "uRef",
      "uSample",
      "uPhase",
      "uGain",
      "uScatter",
      "uScatterRadius",
      "uCollapse",
      "uCollapseTo",
      "uMolecule",
      "uTint",
      "uMarker",
      "uMarkerPos",
      "uMarkerColor",
      "uMarkerSize",
    ]);
    this.composite = compile(gl, FULLSCREEN_VERTEX, COMPOSITE_FRAGMENT);
    this.compositeUniforms = locations(gl, this.composite, ["uLight", "uBloom", "uBloomStrength", "uExposure", "uBackground"]);
    this.downsample = compile(gl, FULLSCREEN_VERTEX, DOWNSAMPLE_FRAGMENT);
    this.downsampleUniforms = locations(gl, this.downsample, ["uSource", "uTexel"]);
    this.blur = compile(gl, FULLSCREEN_VERTEX, BLUR_FRAGMENT);
    this.blurUniforms = locations(gl, this.blur, ["uSource", "uStep"]);
    this.vao = gl.createVertexArray()!;
    this.emptyVao = gl.createVertexArray()!;

  }

  createCloudBuffer(capacity: number): WebGLBuffer {
    const gl = this.gl;
    const buffer = gl.createBuffer()!;
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, capacity * BYTES_PER_POINT, gl.STATIC_DRAW);
    return buffer;
  }

  upload(buffer: WebGLBuffer, offsetPoints: number, points: Float32Array): void {
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferSubData(gl.ARRAY_BUFFER, offsetPoints * BYTES_PER_POINT, points);
  }

  deleteBuffer(buffer: WebGLBuffer): void {
    this.gl.deleteBuffer(buffer);
  }

  resize(width: number, height: number): void {
    if (width === this.width && height === this.height) return;
    this.width = width;
    this.height = height;
    if (!this.hdr) return;
    for (const target of [this.light, this.half, this.bloomA, this.bloomB]) this.releaseTarget(target);
    this.light = this.createTarget(width, height);
    this.half = this.createTarget(Math.max(1, width >> 1), Math.max(1, height >> 1));
    this.bloomA = this.createTarget(Math.max(1, width >> 2), Math.max(1, height >> 2));
    this.bloomB = this.createTarget(Math.max(1, width >> 2), Math.max(1, height >> 2));
  }

  render(frame: Frame): void {
    const gl = this.gl;
    this.beginTimer();
    if (this.hdr && this.light) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.light.framebuffer);
      gl.viewport(0, 0, this.width, this.height);
      gl.clearColor(0, 0, 0, 1);
      gl.clear(gl.COLOR_BUFFER_BIT);
      this.drawPoints(frame);
      this.bloomPass();
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, this.width, this.height);
      gl.disable(gl.BLEND);
      gl.useProgram(this.composite);
      const u = this.compositeUniforms;
      this.bindTexture(0, this.light.texture, u.uLight);
      this.bindTexture(1, this.bloomA!.texture, u.uBloom);
      gl.uniform1f(u.uBloomStrength, frame.bloom);
      gl.uniform1f(u.uExposure, frame.exposure);
      gl.uniform3fv(u.uBackground, BACKGROUND);
      gl.bindVertexArray(this.emptyVao);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    } else {
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, this.width, this.height);
      gl.clearColor(BACKGROUND[0], BACKGROUND[1], BACKGROUND[2], 1);
      gl.clear(gl.COLOR_BUFFER_BIT);
      this.drawPoints(frame);
    }
    this.endTimer();
  }

  private drawPoints(frame: Frame): void {
    const gl = this.gl;
    const u = this.pointUniforms;
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE);
    gl.useProgram(this.points);
    gl.uniformMatrix4fv(u.uModelView, false, frame.modelView);
    gl.uniformMatrix4fv(u.uProjection, false, frame.projection);
    gl.uniform1f(u.uPointScale, frame.pointScale);
    gl.uniform1f(u.uDepthCue, frame.depthCue);
    gl.uniform1f(u.uDistance, frame.distance);
    gl.uniform1i(u.uCutMode, frame.cutMode);
    gl.uniform4fv(u.uCut, frame.cut);
    gl.uniform1f(u.uSlab, frame.slab);
    gl.bindVertexArray(this.vao);
    for (const draw of frame.draws) {
      gl.uniform1f(u.uPointScale, draw.pointScale ?? frame.pointScale);
      if (draw.markers) {
        const { positions, color, size } = draw.markers;
        gl.uniform1i(u.uMarker, 1);
        gl.uniform3fv(u.uMarkerPos, [...positions[0], ...(positions[1] ?? positions[0])]);
        gl.uniform3fv(u.uMarkerColor, color);
        gl.uniform1f(u.uMarkerSize, size);
        this.pointAttributes(draw.buffer, 0);
        this.pointAttributes(draw.buffer, 2);
        gl.drawArrays(gl.POINTS, 0, positions.length);
        gl.uniform1i(u.uMarker, 0);
        continue;
      }
      if (draw.count <= 0) continue;
      gl.uniform1f(u.uScatter, draw.scatter ?? 0);
      gl.uniform1f(u.uScatterRadius, 2.6);
      gl.uniform1f(u.uCollapse, draw.collapse?.amount ?? 0);
      gl.uniform3fv(u.uCollapseTo, draw.collapse?.to ?? [0, 0, 0]);
      gl.uniform4fv(u.uMolecule, draw.molecule ?? [0, 1, 1, 1]);
      gl.uniform4fv(u.uTint, draw.tint ? [...draw.tint, 1] : [0, 0, 0, 0]);
      const previous = draw.previous ?? { buffer: draw.buffer, look: draw.look };
      const looks = [previous.look, draw.look];
      gl.uniform2fv(u.uAmp, looks.flatMap((look) => look.amplitudes));
      gl.uniform1fv(u.uRef, looks.map((look) => look.reference));
      gl.uniform2fv(u.uSample, looks.flatMap((look) => look.sampled));
      gl.uniform1fv(u.uPhase, looks.map((look) => look.phase));
      gl.uniform1fv(u.uGain, looks.map((look) => look.gain));
      gl.uniform1f(u.uMorph, draw.previous ? draw.morph : 1);
      this.pointAttributes(draw.buffer, 0);
      this.pointAttributes(previous.buffer, 2);
      gl.drawArrays(gl.POINTS, draw.first ?? 0, draw.count);
    }
    gl.bindVertexArray(null);
  }

  private pointAttributes(buffer: WebGLBuffer, first: number): void {
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.enableVertexAttribArray(first);
    gl.vertexAttribPointer(first, 3, gl.FLOAT, false, BYTES_PER_POINT, 0);
    gl.enableVertexAttribArray(first + 1);
    gl.vertexAttribPointer(first + 1, 2, gl.FLOAT, false, BYTES_PER_POINT, 12);
  }

  private bloomPass(): void {
    const gl = this.gl;
    gl.disable(gl.BLEND);
    gl.bindVertexArray(this.emptyVao);
    const pass = (program: WebGLProgram, target: Target, source: Target, set: () => void) => {
      gl.bindFramebuffer(gl.FRAMEBUFFER, target.framebuffer);
      gl.viewport(0, 0, target.width, target.height);
      gl.useProgram(program);
      set();
      this.bindTexture(0, source.texture, program === this.blur ? this.blurUniforms.uSource : this.downsampleUniforms.uSource);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    };
    const light = this.light!;
    const half = this.half!;
    const a = this.bloomA!;
    const b = this.bloomB!;
    pass(this.downsample, half, light, () => gl.uniform2f(this.downsampleUniforms.uTexel, 1 / light.width, 1 / light.height));
    pass(this.downsample, a, half, () => gl.uniform2f(this.downsampleUniforms.uTexel, 1 / half.width, 1 / half.height));
    pass(this.blur, b, a, () => gl.uniform2f(this.blurUniforms.uStep, 1 / a.width, 0));
    pass(this.blur, a, b, () => gl.uniform2f(this.blurUniforms.uStep, 0, 1 / b.height));
  }

  private bindTexture(unit: number, texture: WebGLTexture, location: WebGLUniformLocation | null): void {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.uniform1i(location, unit);
  }

  private createTarget(width: number, height: number): Target {
    const gl = this.gl;
    const texture = gl.createTexture()!;
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, width, height, 0, gl.RGBA, gl.HALF_FLOAT, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    const framebuffer = gl.createFramebuffer()!;
    gl.bindFramebuffer(gl.FRAMEBUFFER, framebuffer);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return { texture, framebuffer, width, height };
  }

  private releaseTarget(target: Target | null): void {
    if (!target) return;
    this.gl.deleteTexture(target.texture);
    this.gl.deleteFramebuffer(target.framebuffer);
  }

  private beginTimer(): void {
    const ext = this.timer.ext;
    if (!ext) return;
    const gl = this.gl;
    // Collect finished queries; at most a few frames in flight.
    while (this.timer.pending.length > 0) {
      const query = this.timer.pending[0];
      if (!gl.getQueryParameter(query, gl.QUERY_RESULT_AVAILABLE)) break;
      const disjoint = gl.getParameter(ext.GPU_DISJOINT_EXT);
      if (!disjoint) this.gpuMilliseconds = gl.getQueryParameter(query, gl.QUERY_RESULT) / 1e6;
      gl.deleteQuery(query);
      this.timer.pending.shift();
    }
    if (this.timer.pending.length > 3) return;
    const query = gl.createQuery()!;
    gl.beginQuery(ext.TIME_ELAPSED_EXT, query);
    this.timer.pending.push(query);
  }

  private endTimer(): void {
    const ext = this.timer.ext;
    if (!ext || this.timer.pending.length === 0) return;
    // endQuery only if this frame started one (the last pending query is still active).
    const active = this.gl.getQuery(ext.TIME_ELAPSED_EXT, this.gl.CURRENT_QUERY);
    if (active) this.gl.endQuery(ext.TIME_ELAPSED_EXT);
  }
}
