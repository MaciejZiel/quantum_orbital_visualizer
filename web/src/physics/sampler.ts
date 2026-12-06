// Inverse-transform sampling of |psi_nlm|^2 into a point buffer for the GPU, ported from
// sample_positions() and sample_orbital_cloud() in orbital_sampler.py.
//
// Each point is four floats: x, y, z in scene units, then the phase and lightness packed in
// one number: 1 + L where psi >= 0, -(1 + L) where psi < 0, with L = sqrt(|psi|^2 / ref)
// clipped to [0, 1] and ref the 90th percentile of |psi|^2 in the first batch.

import { percentile } from "./exposure";
import {
  type InverseCdfTable,
  NEGATIVE_COLORS,
  POSITIVE_COLORS,
  associatedLaguerre,
  associatedLegendre,
  azimuthTable,
  displayScale,
  polarTable,
  radialTable,
  validateQuantumNumbers,
  wavefunctionFactors,
} from "./orbital";

export interface OrbitalSpec {
  n: number;
  l: number;
  m: number;
  z: number;
}

/** One uniform in [0, 1) per point for each coordinate. */
export interface CloudUniforms {
  r: ArrayLike<number>;
  cosTheta: ArrayLike<number>;
  phi: ArrayLike<number>;
}

export interface SampledCloud {
  points: Float32Array;
  /** 90th percentile of |psi|^2 used for lightness; pass it on to later batches. */
  densityReference: number;
  /** Scene units per a0. */
  scale: number;
}

export const FLOATS_PER_POINT = 4;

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
 * Counter-based uniforms: point i of a seed always gets the same three numbers, so a cloud
 * sampled in batches equals the same cloud sampled at once.
 */
export function randomUniforms(seed: number, offset: number, count: number) {
  const streams = [0x243f6a88, 0x85a308d3, 0x13198a2e].map((salt) => lowbias32((seed ^ salt) >>> 0));
  const [r, cosTheta, phi] = streams.map((key) => {
    const out = new Float64Array(count);
    for (let i = 0; i < count; i++) {
      out[i] = (lowbias32((lowbias32((offset + i) ^ key) + key) >>> 0) + 0.5) / 4294967296;
    }
    return out;
  });
  return { r, cosTheta, phi } satisfies CloudUniforms;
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

export function sampleCloud(
  spec: OrbitalSpec,
  uniforms: CloudUniforms,
  densityReference?: number,
): SampledCloud {
  const { n, l, m, z } = spec;
  validateQuantumNumbers(n, l, m, z);
  const count = uniforms.r.length;
  const radial = fast(radialTable(n, l, z));
  const polar = fast(polarTable(l, Math.abs(m)));
  const azimuth = fast(azimuthTable(m));
  const scale = displayScale(n, l, z);
  const factors = wavefunctionFactors(n, l, m, z);
  const absM = Math.abs(m);

  const points = new Float32Array(count * FLOATS_PER_POINT);
  const psi = new Float64Array(count);
  const density = new Float64Array(count);
  for (let i = 0; i < count; i++) {
    const radius = lookup(uniforms.r[i], radial);
    const cosTheta = lookup(uniforms.cosTheta[i], polar);
    const phi = lookup(uniforms.phi[i], azimuth);
    const sinTheta = Math.sqrt(Math.min(Math.max(1 - cosTheta * cosTheta, 0), 1));
    const cosPhi = Math.cos(phi);
    const sinPhi = Math.sin(phi);
    const x = radius * sinTheta * cosPhi;
    const y = radius * sinTheta * sinPhi;
    const zc = radius * cosTheta;

    // psi from the sampled r, cos(theta) and phi. The Python code recomputes them from x, y, z
    // first; the two agree to rounding.
    const rho = factors.rhoPerR * radius;
    let rhoPowL = 1;
    for (let k = 0; k < l; k++) rhoPowL *= rho;
    let value =
      factors.radialNorm * Math.exp(-rho / 2) * rhoPowL * associatedLaguerre(factors.k, factors.alpha, rho);
    value *= factors.angularNorm * associatedLegendre(l, absM, cosTheta);
    if (m !== 0) {
      // cos(|m| phi) and sin(|m| phi) by angle addition from cos(phi), sin(phi).
      let c = cosPhi;
      let s = sinPhi;
      for (let k = 1; k < absM; k++) {
        const next = c * cosPhi - s * sinPhi;
        s = s * cosPhi + c * sinPhi;
        c = next;
      }
      value *= m > 0 ? c : s;
    }
    psi[i] = value;
    density[i] = value * value;
    points[i * 4] = x * scale;
    points[i * 4 + 1] = y * scale;
    points[i * 4 + 2] = zc * scale;
  }

  // Relative to the 90th percentile rather than the maximum: s states peak sharply at the
  // nucleus, and scaling by that peak would leave the outer shells almost black.
  const reference = densityReference ?? Math.max(percentile(density, 90), 1e-300);
  for (let i = 0; i < count; i++) {
    const lightness = Math.sqrt(Math.min(Math.max(density[i] / reference, 0), 1));
    points[i * 4 + 3] = psi[i] >= 0 ? 1 + lightness : -(1 + lightness);
  }
  return { points, densityReference: reference, scale };
}

/** RGB of an encoded point, the same mix the shader does. */
export function decodeColor(encoded: number): [number, number, number] {
  const [dim, bright] = encoded > 0 ? POSITIVE_COLORS : NEGATIVE_COLORS;
  const t = Math.abs(encoded) - 1;
  return [0, 1, 2].map((c) => dim[c] + (bright[c] - dim[c]) * t) as [number, number, number];
}
