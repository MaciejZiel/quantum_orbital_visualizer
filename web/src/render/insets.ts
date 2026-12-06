// The small linked views (angular glyphs and the slice plane) on a transparent canvas of their
// own, layered above the page's panels so the panels' backgrounds and scrims never dim them.

import { compile, locations, RendererUnavailable, type Uniforms } from "./renderer";
import { FULLSCREEN_VERTEX, GLYPH_FRAGMENT, GLYPH_VERTEX, SLICE_FRAGMENT } from "./shaders";

/** Constant factors of one state for the GLSL psi(); see wavefunctionFactors(). */
export interface StateUniforms {
  radialNorm: number;
  angularNorm: number;
  rhoPerR: number;
  l: number;
  m: number;
  k: number;
}

/** Rectangle in device pixels, origin at the bottom left (GL convention). */
export type Rect = [number, number, number, number];

export interface GlyphInset {
  kind: "glyph";
  rect: Rect;
  /** Visible part of rect; drawing is scissored to it. */
  clip: Rect;
  state: StateUniforms;
  maxY: number;
  rotation: Float32Array;
}

export interface SliceInset {
  kind: "slice";
  rect: Rect;
  clip: Rect;
  states: StateUniforms[];
  amplitudes: [number, number];
  phase: number;
  reference: number;
  /** Plane axes in a0, physics coordinates: the inset spans -u..u and -v..v. */
  u: [number, number, number];
  v: [number, number, number];
}

export type Inset = GlyphInset | SliceInset;

const INSET_BACKGROUND = [0.059, 0.065, 0.075];
const STATE_FIELDS = ["radialNorm", "angularNorm", "rhoPerR", "l", "m", "k"] as const;

export class InsetRenderer {
  private readonly canvas: HTMLCanvasElement;
  private readonly gl: WebGL2RenderingContext;
  private readonly glyph: WebGLProgram;
  private readonly glyphUniforms: Uniforms;
  private readonly glyphVao: WebGLVertexArrayObject;
  private readonly glyphIndexCount: number;
  private readonly slice: WebGLProgram;
  private readonly sliceUniforms: Uniforms;
  private readonly emptyVao: WebGLVertexArrayObject;

  constructor(canvas: HTMLCanvasElement) {
    const gl = canvas.getContext("webgl2", { antialias: true, alpha: true, depth: true, stencil: false, premultipliedAlpha: true });
    if (!gl) throw new RendererUnavailable("This browser did not give the insets a WebGL2 context.");
    this.canvas = canvas;
    this.gl = gl;
    this.emptyVao = gl.createVertexArray()!;
    const stateNames = [0, 1].flatMap((i) => STATE_FIELDS.map((field) => `uState[${i}].${field}`));
    this.glyph = compile(gl, GLYPH_VERTEX, GLYPH_FRAGMENT);
    this.glyphUniforms = locations(gl, this.glyph, ["uRotation", "uMaxY", "uAspect", ...stateNames]);
    this.slice = compile(gl, FULLSCREEN_VERTEX, SLICE_FRAGMENT);
    this.sliceUniforms = locations(gl, this.slice, [
      "uStates",
      "uAmp",
      "uPhase",
      "uRef",
      "uAxisU",
      "uAxisV",
      "uOrigin",
      "uSize",
      ...stateNames,
    ]);
    const mesh = sphereMesh(64, 128);
    this.glyphIndexCount = mesh.indices.length;
    this.glyphVao = gl.createVertexArray()!;
    gl.bindVertexArray(this.glyphVao);
    const vertices = gl.createBuffer()!;
    gl.bindBuffer(gl.ARRAY_BUFFER, vertices);
    gl.bufferData(gl.ARRAY_BUFFER, mesh.positions, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 12, 0);
    const indices = gl.createBuffer()!;
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indices);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.indices, gl.STATIC_DRAW);
    gl.bindVertexArray(null);
  }


  /** Match the drawing buffer to the canvas's CSS size. */
  resize(width: number, height: number): void {
    if (this.canvas.width === width && this.canvas.height === height) return;
    this.canvas.width = width;
    this.canvas.height = height;
  }

  /** Clear the layer and draw each inset into its box, scissored to the visible part. */
  render(insets: Inset[]): void {
    const gl = this.gl;
    gl.disable(gl.SCISSOR_TEST);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.SCISSOR_TEST);
    for (const inset of insets) {
      const [x, y, w, h] = inset.rect.map(Math.round);
      const [cx, cy, cw, ch] = inset.clip.map(Math.round);
      if (w <= 0 || h <= 0 || cw <= 0 || ch <= 0) continue;
      gl.viewport(x, y, w, h);
      gl.scissor(cx, cy, cw, ch);
      gl.clearColor(INSET_BACKGROUND[0], INSET_BACKGROUND[1], INSET_BACKGROUND[2], 1);
      gl.clearDepth(1);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      if (inset.kind === "glyph") {
        const u = this.glyphUniforms;
        gl.enable(gl.DEPTH_TEST);
        gl.useProgram(this.glyph);
        this.setState(u, 0, inset.state);
        gl.uniformMatrix4fv(u.uRotation, false, inset.rotation);
        gl.uniform1f(u.uMaxY, inset.maxY);
        gl.uniform1f(u.uAspect, w / h);
        gl.bindVertexArray(this.glyphVao);
        gl.drawElements(gl.TRIANGLES, this.glyphIndexCount, gl.UNSIGNED_INT, 0);
        gl.disable(gl.DEPTH_TEST);
      } else {
        const u = this.sliceUniforms;
        gl.useProgram(this.slice);
        inset.states.forEach((state, i) => this.setState(u, i, state));
        gl.uniform1i(u.uStates, inset.states.length);
        gl.uniform2fv(u.uAmp, inset.amplitudes);
        gl.uniform1f(u.uPhase, inset.phase);
        gl.uniform1f(u.uRef, inset.reference);
        gl.uniform3fv(u.uAxisU, inset.u);
        gl.uniform3fv(u.uAxisV, inset.v);
        gl.uniform2f(u.uOrigin, x, y);
        gl.uniform2f(u.uSize, w, h);
        gl.bindVertexArray(this.emptyVao);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      }
    }
    gl.bindVertexArray(null);
    gl.disable(gl.SCISSOR_TEST);
  }

  dispose(): void {
    this.gl.getExtension("WEBGL_lose_context")?.loseContext();
  }

  private setState(u: Uniforms, index: number, state: StateUniforms): void {
    const gl = this.gl;
    gl.uniform1f(u[`uState[${index}].radialNorm`], state.radialNorm);
    gl.uniform1f(u[`uState[${index}].angularNorm`], state.angularNorm);
    gl.uniform1f(u[`uState[${index}].rhoPerR`], state.rhoPerR);
    gl.uniform1i(u[`uState[${index}].l`], state.l);
    gl.uniform1i(u[`uState[${index}].m`], state.m);
    gl.uniform1i(u[`uState[${index}].k`], state.k);
  }
}

/** Unit sphere as a latitude-longitude grid. */
function sphereMesh(rows: number, columns: number): { positions: Float32Array; indices: Uint32Array } {
  const positions = new Float32Array((rows + 1) * (columns + 1) * 3);
  let p = 0;
  for (let i = 0; i <= rows; i++) {
    const theta = (Math.PI * i) / rows;
    for (let j = 0; j <= columns; j++) {
      const phi = (2 * Math.PI * j) / columns;
      positions[p++] = Math.sin(theta) * Math.cos(phi);
      positions[p++] = Math.sin(theta) * Math.sin(phi);
      positions[p++] = Math.cos(theta);
    }
  }
  const indices = new Uint32Array(rows * columns * 6);
  let k = 0;
  for (let i = 0; i < rows; i++) {
    for (let j = 0; j < columns; j++) {
      const a = i * (columns + 1) + j;
      const b = a + columns + 1;
      indices.set([a, b, a + 1, a + 1, b, b + 1], k);
      k += 6;
    }
  }
  return { positions, indices };
}
