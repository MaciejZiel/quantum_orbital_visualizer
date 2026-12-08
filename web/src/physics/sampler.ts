// Inverse-transform sampling of |psi|^2 into a point buffer for the GPU, ported from
// sample_positions() and sample_orbital_cloud() in orbital_sampler.py and extended to
// superpositions of two states.
//
// Each point is five floats: x, y, z in scene units, then psi_1 and psi_2 at that point
// (psi_2 = 0 for a single state). Colour and, for superpositions, visibility are computed
// from those two numbers every frame, in the shader and in pointColor()/acceptance() here.
//
// Superpositions: psi(t) = a psi_1 + b psi_2 e^{-i dE t} (up to a global phase). Points are
// drawn from the mixture a^2 |psi_1|^2 + b^2 |psi_2|^2, and since
// |psi(t)|^2 <= 2 (a^2 |psi_1|^2 + b^2 |psi_2|^2) for every t, keeping each point with
// probability |psi(t)|^2 / (2 (a^2 psi_1^2 + b^2 psi_2^2)) is exact rejection sampling of
// |psi(t)|^2. The shader does that test per frame with a fixed random number per point, so
// the same points stay visible from one frame to the next unless the density moves away.

import { percentile } from "./exposure";
import {
  type InverseCdfTable,
  type QuantumState,
  NEGATIVE_COLORS,
  POSITIVE_COLORS,
  associatedLaguerre,
  associatedLegendre,
  azimuthTable,
  displayScale,
  polarTable,
  radialExtent,
  radialTable,
  validateQuantumNumbers,
  wavefunctionFactors,
} from "./orbital";

export interface CloudSpec {
  z: number;
  states: [QuantumState] | [QuantumState, QuantumState];
  /** Real amplitudes a, b with a^2 + b^2 = 1; b = 0 for a single state. */
  amplitudes: [number, number];
  /** Scene units per a0, when the drawing needs a fixed scale (H2+ keeps both protons in view). */
  scale?: number;
}

/** One uniform in [0, 1) per point for each coordinate, plus one to pick the component. */
export interface CloudUniforms {
  r: ArrayLike<number>;
  cosTheta: ArrayLike<number>;
  phi: ArrayLike<number>;
  choose?: ArrayLike<number>;
}

export interface SampledCloud {
  points: Float32Array;
  /** 90th percentile of a^2 psi_1^2 + b^2 psi_2^2, the lightness reference for all batches. */
  densityReference: number;
  /** Scene units per a0. */
  scale: number;
}

export const FLOATS_PER_POINT = 5;

export function single(state: QuantumState, z: number): CloudSpec {
  return { z, states: [state], amplitudes: [1, 0] };
}

/** a^2 = weight on the first state, b^2 = 1 - weight on the second. */
export function superposition(first: QuantumState, second: QuantumState, weight: number, z: number): CloudSpec {
  if (first.n === second.n && first.l === second.l && first.m === second.m) {
    throw new RangeError("a superposition needs two different states");
  }
  if (!(weight >= 0 && weight <= 1)) throw new RangeError(`weight must be in [0, 1], got ${weight}`);
  return { z, states: [first, second], amplitudes: [Math.sqrt(weight), Math.sqrt(1 - weight)] };
}

/** Scene units per a0 for a spec: the larger state sets the scale, so both fit. */
export function specScale(spec: CloudSpec): number {
  if (spec.scale !== undefined) return spec.scale;
  let largest = spec.states[0];
  for (const state of spec.states) {
    if (radialExtent(state.n, state.l, spec.z) > radialExtent(largest.n, largest.l, spec.z)) largest = state;
  }
  return displayScale(largest.n, largest.l, spec.z);
}

/** Radical inverse of `index` in `base`; the fixture script uses the same operations. */
export function halton(index: number, base: number): number {
  let f = 1;
  let r = 0;
  while (index > 0) {
    f /= base;
    r += f * (index % base);
    index = Math.floor(index / base);
  }
  return r;
}

function lowbias32(x: number): number {
  x ^= x >>> 16;
  x = Math.imul(x, 0x7feb352d);
  x ^= x >>> 15;
  x = Math.imul(x, 0x846ca68b);
  x ^= x >>> 16;
  return x >>> 0;
}

/**
 * Counter-based uniforms: point i of a seed always gets the same numbers, so a cloud
 * sampled in batches on several workers equals the same cloud sampled at once, and point i
 * of two different states shares its quantiles (which is what makes the morph smooth).
 */
export function randomUniforms(seed: number, offset: number, count: number) {
  const salts = [0x243f6a88, 0x85a308d3, 0x13198a2e, 0x03707344];
  const [r, cosTheta, phi, choose] = salts.map((salt) => {
    const key = lowbias32((seed ^ salt) >>> 0);
    const out = new Float64Array(count);
    for (let i = 0; i < count; i++) {
      out[i] = (lowbias32((lowbias32((offset + i) ^ key) + key) >>> 0) + 0.5) / 4294967296;
    }
    return out;
  });
  return { r, cosTheta, phi, choose } satisfies CloudUniforms;
}

/** Inverse CDF with a guide table, so each lookup starts next to its answer. */
interface FastTable {
  grid: Float64Array;
  cdf: Float64Array;
  slope: Float64Array;
  guide: Int32Array;
}

const GUIDE_SIZE = 4096;

function fastTable(table: InverseCdfTable): FastTable {
  const { grid, cdf } = table;
  const last = cdf.length - 1;
  const slope = new Float64Array(last);
  for (let j = 0; j < last; j++) slope[j] = (grid[j + 1] - grid[j]) / (cdf[j + 1] - cdf[j]);
  const guide = new Int32Array(GUIDE_SIZE + 1);
  let j = 0;
  for (let k = 0; k <= GUIDE_SIZE; k++) {
    const u = k / GUIDE_SIZE;
    while (j < last - 1 && cdf[j + 1] <= u) j++;
    guide[k] = j;
  }
  return { grid, cdf, slope, guide };
}

/** Same result as interpolate(u, cdf, grid) for u in [0, 1]. */
function lookup(u: number, t: FastTable): number {
  const last = t.cdf.length - 1;
  if (u >= t.cdf[last]) return t.grid[last];
  let j = t.guide[Math.floor(u * GUIDE_SIZE)];
  while (j < last - 1 && t.cdf[j + 1] <= u) j++;
  if (t.cdf[j] === u) return t.grid[j];
  return t.slope[j] * (u - t.cdf[j]) + t.grid[j];
}

const fastCache = new WeakMap<InverseCdfTable, FastTable>();

function fast(table: InverseCdfTable): FastTable {
  let result = fastCache.get(table);
  if (!result) {
    result = fastTable(table);
    fastCache.set(table, result);
  }
  return result;
}

interface StateKernel {
  l: number;
  m: number;
  absM: number;
  radial: FastTable;
  polar: FastTable;
  azimuth: FastTable;
  factors: ReturnType<typeof wavefunctionFactors>;
}

function kernel(state: QuantumState, z: number): StateKernel {
  const { n, l, m } = state;
  validateQuantumNumbers(n, l, m, z);
  return {
    l,
    m,
    absM: Math.abs(m),
    radial: fast(radialTable(n, l, z)),
    polar: fast(polarTable(l, Math.abs(m))),
    azimuth: fast(azimuthTable(m)),
    factors: wavefunctionFactors(n, l, m, z),
  };
}

/**
 * psi from spherical coordinates. The Python code recomputes r, cos(theta) and phi from
 * x, y, z first; the two agree to rounding.
 */
function psiAt(k: StateKernel, radius: number, cosTheta: number, cosPhi: number, sinPhi: number): number {
  const f = k.factors;
  const rho = f.rhoPerR * radius;
  let rhoPowL = 1;
  for (let i = 0; i < k.l; i++) rhoPowL *= rho;
  let value = f.radialNorm * Math.exp(-rho / 2) * rhoPowL * associatedLaguerre(f.k, f.alpha, rho);
  value *= f.angularNorm * associatedLegendre(k.l, k.absM, cosTheta);
  if (k.m !== 0) {
    // cos(|m| phi) and sin(|m| phi) by angle addition from cos(phi), sin(phi).
    let c = cosPhi;
    let s = sinPhi;
    for (let i = 1; i < k.absM; i++) {
      const next = c * cosPhi - s * sinPhi;
      s = s * cosPhi + c * sinPhi;
      c = next;
    }
    value *= k.m > 0 ? c : s;
  }
  return value;
}

export function sampleCloud(spec: CloudSpec, uniforms: CloudUniforms, densityReference?: number): SampledCloud {
  const kernels = spec.states.map((state) => kernel(state, spec.z));
  const [a, b] = spec.amplitudes;
  const firstWeight = a * a;
  const mixed = kernels.length === 2;
  if (mixed && !uniforms.choose) throw new RangeError("a superposition needs the choose uniforms");
  const count = uniforms.r.length;
  const scale = specScale(spec);

  const points = new Float32Array(count * FLOATS_PER_POINT);
  const density = new Float64Array(count);
  for (let i = 0; i < count; i++) {
    const source = mixed && uniforms.choose![i] >= firstWeight ? kernels[1] : kernels[0];
    const radius = lookup(uniforms.r[i], source.radial);
    const cosTheta = lookup(uniforms.cosTheta[i], source.polar);
    const phi = lookup(uniforms.phi[i], source.azimuth);
    const sinTheta = Math.sqrt(Math.min(Math.max(1 - cosTheta * cosTheta, 0), 1));
    const cosPhi = Math.cos(phi);
    const sinPhi = Math.sin(phi);
    const psi1 = psiAt(kernels[0], radius, cosTheta, cosPhi, sinPhi);
    const psi2 = mixed ? psiAt(kernels[1], radius, cosTheta, cosPhi, sinPhi) : 0;
    const o = i * FLOATS_PER_POINT;
    points[o] = radius * sinTheta * cosPhi * scale;
    points[o + 1] = radius * sinTheta * sinPhi * scale;
    points[o + 2] = radius * cosTheta * scale;
    points[o + 3] = psi1;
    points[o + 4] = psi2;
    density[i] = a * a * psi1 * psi1 + b * b * psi2 * psi2;
  }

  // Relative to the 90th percentile rather than the maximum: s states peak sharply at the
  // nucleus, and scaling by that peak would leave the outer shells almost black.
  const reference = densityReference ?? Math.max(percentile(density, 90), 1e-300);
  return { points, densityReference: reference, scale };
}

/** Real and imaginary part of a psi_1 + b psi_2 e^{-i phase}. */
function combine(psi1: number, psi2: number, amplitudes: readonly number[], phase: number): [number, number] {
  const [a, b] = amplitudes;
  return [a * psi1 + b * psi2 * Math.cos(phase), -b * psi2 * Math.sin(phase)];
}

/**
 * Probability of keeping a point at relative phase dE t, for amplitudes `shown` on a cloud
 * sampled with amplitudes `sampled` (default: the same). With sampling weights p = sampled^2,
 * |psi(t)|^2 <= 2 (a^2 psi_1^2 + b^2 psi_2^2) <= 2 max(a^2 / p_1, b^2 / p_2) (p_1 psi_1^2 +
 * p_2 psi_2^2), so the ratio below never exceeds 1 and the kept points sample |psi(t)|^2
 * exactly. That lets the amplitudes change every frame without resampling.
 */
export function acceptance(
  psi1: number,
  psi2: number,
  shown: readonly number[],
  phase: number,
  sampled: readonly number[] = shown,
): number {
  const p1 = sampled[0] * sampled[0];
  const p2 = sampled[1] * sampled[1];
  if (p2 === 0) return 1;
  const [re, im] = combine(psi1, psi2, shown, phase);
  const bound = 2 * Math.max(p1 > 0 ? (shown[0] * shown[0]) / p1 : 0, (shown[1] * shown[1]) / p2);
  const mixture = p1 * psi1 * psi1 + p2 * psi2 * psi2;
  return mixture > 0 ? (re * re + im * im) / (bound * mixture) : 0;
}

// OKLab (Ottosson), for turning the hue without changing lightness.
const toLinear = (v: number) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
const toGamma = (v: number) => (v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055);

function rgbToOklab([r, g, b]: number[]): number[] {
  const [lr, lg, lb] = [r, g, b].map(toLinear);
  const l = Math.cbrt(0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb);
  const m = Math.cbrt(0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb);
  const s = Math.cbrt(0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb);
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
}

function oklabToRgb([L, A, B]: number[]): [number, number, number] {
  const l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3;
  const m = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3;
  const s = (L - 0.0894841775 * A - 1.291485548 * B) ** 3;
  const linear = [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ];
  return linear.map((v) => Math.min(Math.max(toGamma(Math.max(v, 0)), 0), 1)) as [number, number, number];
}

function lerp3(row: number[][], t: number): number[] {
  return [0, 1, 2].map((c) => row[0][c] + (row[1][c] - row[0][c]) * t);
}

function turn([L, A, B]: number[], angle: number): number[] {
  const c = Math.cos(angle);
  const s = Math.sin(angle);
  return [L, A * c - B * s, A * s + B * c];
}

/**
 * Display colour (gamma sRGB) of one point; the shader does the same arithmetic.
 *
 * Lightness is sqrt(|psi|^2 / reference) clipped to 1, as in the desktop app. Hue is the
 * phase of psi relative to the first state: orange at 0 and blue at pi are exactly the
 * desktop colours, so a single state looks the same as there. In between, the hue turns
 * through OKLab, so the colour wheel has no seams.
 */
export function pointColor(
  psi1: number,
  psi2: number,
  amplitudes: readonly number[],
  phase: number,
  reference: number,
): [number, number, number] {
  const [re, im] = combine(psi1, psi2, amplitudes, phase);
  const lightness = Math.sqrt(Math.min(Math.max((re * re + im * im) / reference, 0), 1));
  const warm = lerp3(POSITIVE_COLORS, lightness);
  const cool = lerp3(NEGATIVE_COLORS, lightness);
  if (im === 0) return (re >= 0 ? warm : cool) as [number, number, number];
  const angle = Math.atan2(im, re);
  const a = turn(rgbToOklab(warm), angle);
  const b = turn(rgbToOklab(cool), angle - Math.PI);
  const t = (1 - Math.cos(angle)) / 2;
  return oklabToRgb([0, 1, 2].map((c) => a[c] + (b[c] - a[c]) * t));
}
