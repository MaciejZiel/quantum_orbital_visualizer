// Energies, photons and dipole matrix elements for the superposition and transition views.
//
// Atomic units throughout (hbar = m_e = e = a0 = 1). Energies are the Bohr levels with an
// infinitely heavy nucleus, the same model as R_nl in orbital.ts; with the proton's real
// mass every hydrogen line moves 0.054% to the red (H-alpha: 656.1 -> 656.5 nm in vacuum).

import { type QuantumState, radialWavefunction, realSphericalHarmonic } from "./orbital";

export const HARTREE_EV = 27.211386245988;
export const HC_EV_NM = 1239.8419843320026;
/** One atomic unit of time in femtoseconds. */
export const AU_TIME_FS = 0.02418884326585747;

const SERIES = ["Lyman", "Balmer", "Paschen", "Brackett", "Pfund", "Humphreys"];

export function energyHartree(n: number, z: number): number {
  return -(z * z) / (2 * n * n);
}

/** |E_a - E_b| in hartree. */
export function energyGap(na: number, nb: number, z: number): number {
  return Math.abs(energyHartree(na, z) - energyHartree(nb, z));
}

/** Vacuum wavelength of the photon between levels na and nb, Infinity when they coincide. */
export function transitionWavelengthNm(na: number, nb: number, z: number): number {
  const gap = energyGap(na, nb, z);
  return gap === 0 ? Infinity : HC_EV_NM / (gap * HARTREE_EV);
}

/** Period of |psi(t)|^2 for a superposition of levels na and nb: 2 pi hbar / dE. */
export function beatPeriodFs(na: number, nb: number, z: number): number {
  const gap = energyGap(na, nb, z);
  return gap === 0 ? Infinity : ((2 * Math.PI) / gap) * AU_TIME_FS;
}

export function seriesName(lower: number): string {
  return SERIES[lower - 1] ?? `n = ${lower}`;
}

// CIE 1931 2-degree colour matching functions, multi-lobe Gaussian fit by Wyman, Sloan and
// Shirley (JCGT 2013).
function lobe(x: number, mu: number, below: number, above: number): number {
  const t = (x - mu) / (x < mu ? below : above);
  return Math.exp(-0.5 * t * t);
}

function cieXyz(nm: number): [number, number, number] {
  const x = 1.056 * lobe(nm, 599.8, 37.9, 31.0) + 0.362 * lobe(nm, 442.0, 16.0, 26.7) - 0.065 * lobe(nm, 501.1, 20.4, 26.2);
  const y = 0.821 * lobe(nm, 568.8, 46.9, 40.5) + 0.286 * lobe(nm, 530.9, 16.3, 31.1);
  const z = 1.217 * lobe(nm, 437.0, 11.8, 36.0) + 0.681 * lobe(nm, 459.0, 26.0, 13.8);
  return [x, y, z];
}

const encodeSrgb = (v: number) => (v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055);

/**
 * Display colour (gamma-encoded sRGB, brightest channel 1) of monochromatic light, or null
 * outside 380-750 nm. Spectral colours lie outside sRGB, so white is added until no channel
 * is negative: the hue is right, the saturation is the most a screen can show.
 */
export function wavelengthToRgb(nm: number): [number, number, number] | null {
  if (!(nm >= 380 && nm <= 750)) return null;
  const [x, y, z] = cieXyz(nm);
  let r = 3.2406 * x - 1.5372 * y - 0.4986 * z;
  let g = -0.9689 * x + 1.8758 * y + 0.0415 * z;
  let b = 0.0557 * x - 0.204 * y + 1.057 * z;
  const lowest = Math.min(r, g, b, 0);
  r -= lowest;
  g -= lowest;
  b -= lowest;
  const peak = Math.max(r, g, b);
  return [encodeSrgb(r / peak), encodeSrgb(g / peak), encodeSrgb(b / peak)];
}

// Gauss-Legendre nodes and weights on [-1, 1] by Newton's method on P_n.
function gaussLegendre(count: number): { nodes: Float64Array; weights: Float64Array } {
  const nodes = new Float64Array(count);
  const weights = new Float64Array(count);
  for (let i = 0; i < count; i++) {
    let x = Math.cos((Math.PI * (i + 0.75)) / (count + 0.5));
    let derivative = 0;
    for (let iteration = 0; iteration < 100; iteration++) {
      let p0 = 1;
      let p1 = x;
      for (let k = 2; k <= count; k++) {
        const p2 = ((2 * k - 1) * x * p1 - (k - 1) * p0) / k;
        p0 = p1;
        p1 = p2;
      }
      derivative = (count * (x * p1 - p0)) / (x * x - 1);
      const step = p1 / derivative;
      x -= step;
      if (Math.abs(step) < 1e-15) break;
    }
    nodes[i] = x;
    weights[i] = 2 / ((1 - x * x) * derivative * derivative);
  }
  return { nodes, weights };
}

const RADIAL_POINTS = 40_001;
const POLAR = gaussLegendre(64);
const AZIMUTH_POINTS = 256;

/**
 * <a| (x, y, z) |b> in a0, by the same quadrature as the fixture script: trapezoid in r,
 * Gauss-Legendre in cos(theta), uniform in phi (exact for these trigonometric polynomials).
 * A zero vector means the dipole transition is forbidden.
 */
export function dipoleMoment(a: QuantumState, b: QuantumState, z: number): [number, number, number] {
  const rMax = Math.max(16, 8 * Math.max(a.n, b.n) ** 2) / z;
  const step = rMax / (RADIAL_POINTS - 1);
  let radial = 0;
  let previous = 0;
  for (let i = 0; i < RADIAL_POINTS; i++) {
    const r = i === RADIAL_POINTS - 1 ? rMax : i * step;
    const value = radialWavefunction(a.n, a.l, r, z) * radialWavefunction(b.n, b.l, r, z) * r ** 3;
    if (i > 0) radial += (step * (value + previous)) / 2;
    previous = value;
  }

  const sums = [0, 0, 0];
  const dPhi = (2 * Math.PI) / AZIMUTH_POINTS;
  for (let i = 0; i < POLAR.nodes.length; i++) {
    const x = POLAR.nodes[i];
    const sinTheta = Math.sqrt(1 - x * x);
    for (let j = 0; j < AZIMUTH_POINTS; j++) {
      const phi = j * dPhi;
      const w = POLAR.weights[i] * dPhi * realSphericalHarmonic(a.l, a.m, x, phi) * realSphericalHarmonic(b.l, b.m, x, phi);
      sums[0] += w * sinTheta * Math.cos(phi);
      sums[1] += w * sinTheta * Math.sin(phi);
      sums[2] += w * x;
    }
  }
  return [radial * sums[0], radial * sums[1], radial * sums[2]];
}

export const SPEED_OF_LIGHT_AU = 137.035999177;
const AU_TIME_S = 2.4188843265857e-17;

/**
 * Lifetime of `upper` for spontaneous emission into `lower` alone (one channel), from the
 * Einstein coefficient A = 4 w^3 |<lower| r |upper>|^2 / (3 c^3) in atomic units. Infinite
 * when the channel is dipole-forbidden or `upper` is not above `lower`.
 */
export function emissionLifetimeNs(upper: QuantumState, lower: QuantumState, z: number): number {
  const omega = energyHartree(upper.n, z) - energyHartree(lower.n, z);
  if (omega <= 0) return Infinity;
  const d = dipoleMoment(upper, lower, z);
  const squared = d[0] * d[0] + d[1] * d[1] + d[2] * d[2];
  if (squared < 1e-12) return Infinity;
  const rate = (4 * omega ** 3 * squared) / (3 * SPEED_OF_LIGHT_AU ** 3);
  return (AU_TIME_S / rate) * 1e9;
}
