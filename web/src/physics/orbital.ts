// Hydrogen-like orbitals, ported from the desktop app's orbital_sampler.py.
//
// Lengths are in Bohr radii (a0). psi = R_nl(r) * Y_lm(theta, phi) with real (tesseral)
// spherical harmonics: m > 0 uses cos(m phi), m < 0 uses sin(|m| phi). The Condon-Shortley
// phase is cancelled, so p_x is positive along +x and d_xz where x and z are both positive.
// The tests in orbital.test.ts compare every function here with golden values written by
// the Python code (web/scripts/make_fixtures.py).

export const MAX_N = 12;
/** The interface stops at n = 7, like the desktop app; 7s still fits the view. */
export const UI_MAX_N = 7;
export const UI_MAX_Z = 10;

export interface QuantumState {
  n: number;
  l: number;
  m: number;
}

export const PRESET_STATES: readonly QuantumState[] = [
  { n: 1, l: 0, m: 0 },
  { n: 2, l: 0, m: 0 },
  { n: 2, l: 1, m: 0 },
  { n: 3, l: 1, m: 0 },
  { n: 3, l: 2, m: 0 },
  { n: 3, l: 2, m: 1 },
  { n: 3, l: 2, m: -2 },
  { n: 4, l: 3, m: 0 },
  { n: 5, l: 2, m: 0 },
];

// Each row goes from the sparse end to the dense end: [dim RGB, bright RGB].
export const POSITIVE_COLORS = [
  [0.4, 0.16, 0.02],
  [1.0, 0.7, 0.32],
];
export const NEGATIVE_COLORS = [
  [0.04, 0.16, 0.42],
  [0.42, 0.72, 1.0],
];

const SUBSHELL_LETTERS = "spdfghiklmno";
const REAL_ORBITAL_NAMES = new Map<string, string>([
  ["1,0", "z"],
  ["1,1", "x"],
  ["1,-1", "y"],
  ["2,0", "z²"],
  ["2,1", "xz"],
  ["2,-1", "yz"],
  ["2,2", "x²−y²"],
  ["2,-2", "xy"],
  ["3,0", "z³"],
]);

export function validateQuantumNumbers(n: number, l: number, m: number, z = 1): void {
  if (!Number.isInteger(n) || !Number.isInteger(l) || !Number.isInteger(m) || !Number.isInteger(z)) {
    throw new RangeError(`quantum numbers must be integers, got n=${n} l=${l} m=${m} Z=${z}`);
  }
  if (n < 1) throw new RangeError(`n must be at least 1, got ${n}`);
  if (n > MAX_N) throw new RangeError(`n must be at most ${MAX_N}, got ${n}`);
  if (l < 0 || l > n - 1) throw new RangeError(`l must be between 0 and ${n - 1}, got ${l}`);
  if (m < -l || m > l) throw new RangeError(`m must be between ${-l} and ${l}, got ${m}`);
  if (z < 1) throw new RangeError(`Z must be at least 1, got ${z}`);
}

export function orbitalLabel(n: number, l: number, m: number): string {
  const base = `${n}${SUBSHELL_LETTERS[l]}`;
  if (l === 0) return base;
  const name = REAL_ORBITAL_NAMES.get(`${l},${m}`) ?? `m=${m}`.replace("-", "−");
  return `${base} ${name}`;
}

/** Closed-form <r> in a0. */
export function meanRadius(n: number, l: number, z = 1): number {
  return (3 * n * n - l * (l + 1)) / (2 * z);
}

function factorial(k: number): number {
  let result = 1;
  for (let i = 2; i <= k; i++) result *= i;
  return result;
}

export function associatedLaguerre(order: number, alpha: number, x: number): number {
  if (order === 0) return 1;
  let previousPrevious = 1;
  let previous = 1 + alpha - x;
  for (let k = 2; k <= order; k++) {
    const current = ((2 * k - 1 + alpha - x) * previous - (k - 1 + alpha) * previousPrevious) / k;
    previousPrevious = previous;
    previous = current;
  }
  return previous;
}

/** P_l^m(x) including the Condon-Shortley (-1)^m, as in the Python code. */
export function associatedLegendre(l: number, m: number, x: number): number {
  if (m < 0 || m > l) throw new RangeError(`associated Legendre needs 0 <= m <= l, got l=${l}, m=${m}`);
  let pmm = 1;
  if (m > 0) {
    const root = Math.sqrt(Math.min(Math.max(1 - x * x, 0), 1));
    for (let factor = 1; factor <= m; factor++) pmm = pmm * (-(2 * factor - 1) * root);
  }
  if (l === m) return pmm;
  let previousPrevious = pmm;
  let previous = x * (2 * m + 1) * pmm;
  for (let currentL = m + 2; currentL <= l; currentL++) {
    const current =
      ((2 * currentL - 1) * x * previous - (currentL + m - 1) * previousPrevious) / (currentL - m);
    previousPrevious = previous;
    previous = current;
  }
  return previous;
}

function radialNorm(n: number, l: number, z: number): number {
  const k = n - l - 1;
  return Math.sqrt(((2 * z) / n) ** 3 * factorial(k) / (2 * n * factorial(n + l)));
}

/** Normalised R_nl(r): the integral of R^2 r^2 dr is 1. */
export function radialWavefunction(n: number, l: number, r: number, z = 1): number {
  const rho = (2 * z * r) / n;
  return radialNorm(n, l, z) * Math.exp(-rho / 2) * rho ** l * associatedLaguerre(n - l - 1, 2 * l + 1, rho);
}

function harmonicNorm(l: number, absM: number): number {
  const sign = absM % 2 === 0 ? 1 : -1;
  return sign * Math.sqrt(((2 * l + 1) / (4 * Math.PI)) * factorial(l - absM) / factorial(l + absM));
}

function azimuthalFactor(m: number, phi: number): number {
  return m > 0 ? Math.cos(m * phi) : Math.sin(-m * phi);
}

/** Normalised real spherical harmonic Y_lm, chemistry sign convention. */
export function realSphericalHarmonic(l: number, m: number, cosTheta: number, phi: number): number {
  const absM = Math.abs(m);
  const value = harmonicNorm(l, absM) * associatedLegendre(l, absM, cosTheta);
  return m === 0 ? value : Math.SQRT2 * value * azimuthalFactor(m, phi);
}

/**
 * psi(x, y, z) for one state with the constant factors folded in, for the sampler's inner
 * loop. Same arithmetic as radialWavefunction * realSphericalHarmonic.
 */
export function makeWavefunction(n: number, l: number, m: number, z = 1): (x: number, y: number, zc: number) => number {
  const rNorm = radialNorm(n, l, z);
  const absM = Math.abs(m);
  const yNorm = harmonicNorm(l, absM) * (m === 0 ? 1 : Math.SQRT2);
  const k = n - l - 1;
  const alpha = 2 * l + 1;
  const rhoPerR = (2 * z) / n;
  return (x, y, zc) => {
    const r = Math.sqrt(x * x + y * y + zc * zc);
    const rho = rhoPerR * r;
    const radial = rNorm * Math.exp(-rho / 2) * rho ** l * associatedLaguerre(k, alpha, rho);
    const cosTheta = zc / Math.max(r, 1e-12);
    let angular = yNorm * associatedLegendre(l, absM, cosTheta);
    if (m !== 0) angular *= azimuthalFactor(m, Math.atan2(y, x));
    return radial * angular;
  };
}

export interface InverseCdfTable {
  grid: Float64Array;
  cdf: Float64Array;
}

/** numpy.linspace: start + i * step, with the last value set to stop exactly. */
function linspace(start: number, stop: number, count: number): Float64Array {
  const out = new Float64Array(count);
  const step = (stop - start) / (count - 1);
  for (let i = 0; i < count; i++) out[i] = i * step + start;
  out[count - 1] = stop;
  return out;
}

function inverseCdfTable(grid: Float64Array, pdf: Float64Array): InverseCdfTable {
  let peak = -Infinity;
  for (const value of pdf) peak = Math.max(peak, value);
  // A tiny floor keeps the CDF increasing, which interpolate() needs.
  const floored = pdf.map((value) => value / peak + 1e-15);
  const cdf = new Float64Array(grid.length);
  for (let i = 1; i < grid.length; i++) {
    cdf[i] = cdf[i - 1] + (floored[i] + floored[i - 1]) * 0.5 * (grid[i] - grid[i - 1]);
  }
  const total = cdf[cdf.length - 1];
  for (let i = 0; i < cdf.length; i++) cdf[i] /= total;
  return { grid, cdf };
}

/** numpy.interp(x, xp, fp) for increasing xp, including its handling of repeated xp. */
export function interpolate(x: number, xp: ArrayLike<number>, fp: ArrayLike<number>): number {
  const last = xp.length - 1;
  if (x >= xp[last]) return fp[last];
  if (x < xp[0]) return fp[0];
  // Largest j with xp[j] <= x.
  let low = 0;
  let high = last;
  while (high - low > 1) {
    const mid = (low + high) >> 1;
    if (xp[mid] <= x) low = mid;
    else high = mid;
  }
  if (xp[low] === x) return fp[low];
  const slope = (fp[low + 1] - fp[low]) / (xp[low + 1] - xp[low]);
  return slope * (x - xp[low]) + fp[low];
}

const radialCache = new Map<string, InverseCdfTable>();
const polarCache = new Map<string, InverseCdfTable>();
const azimuthCache = new Map<number, InverseCdfTable>();

export function radialTable(n: number, l: number, z = 1): InverseCdfTable {
  const key = `${n},${l},${z}`;
  let table = radialCache.get(key);
  if (!table) {
    const r = linspace(0, Math.max(16, 8 * n * n) / z, 8192);
    const pdf = r.map((value) => (value * radialWavefunction(n, l, value, z)) ** 2);
    table = inverseCdfTable(r, pdf);
    radialCache.set(key, table);
  }
  return table;
}

export function polarTable(l: number, absM: number): InverseCdfTable {
  const key = `${l},${absM}`;
  let table = polarCache.get(key);
  if (!table) {
    const x = linspace(-1, 1, 4096);
    table = inverseCdfTable(x, x.map((value) => associatedLegendre(l, absM, value) ** 2));
    polarCache.set(key, table);
  }
  return table;
}

export function azimuthTable(m: number): InverseCdfTable {
  let table = azimuthCache.get(m);
  if (!table) {
    const phi = linspace(0, 2 * Math.PI, 4096);
    const pdf = m === 0 ? phi.map(() => 1) : phi.map((value) => azimuthalFactor(m, value) ** 2);
    table = inverseCdfTable(phi, pdf);
    azimuthCache.set(m, table);
  }
  return table;
}

/** Radius in a0 that contains 99.6% of the probability. */
export function radialExtent(n: number, l: number, z = 1): number {
  const table = radialTable(n, l, z);
  return interpolate(0.996, table.cdf, table.grid);
}

/**
 * Scene units per a0. Each orbital is scaled uniformly and its drawn size grows with the
 * cube root of its real size: 3d is drawn with radius 1, 7s with radius 1.73 instead of 26.
 */
export function displayScale(n: number, l: number, z = 1): number {
  const extent = radialExtent(n, l, z);
  return (extent / radialExtent(3, 2, 1)) ** (1 / 3) / extent;
}
