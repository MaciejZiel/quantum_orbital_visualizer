import {
  HARTREE_EV,
  beatPeriodFs,
  dipoleMoment,
  emissionLifetimeNs,
  energyGap,
  seriesName,
  transitionWavelengthNm,
  wavelengthToRgb,
} from "../physics/dynamics";
import type { QuantumState } from "../physics/orbital";

const GREEK = "αβγδεζηθ";

export interface TransitionFacts {
  upper: QuantumState;
  lower: QuantumState;
  gapEv: number;
  wavelengthNm: number;
  lineName: string | null;
  band: "ultraviolet" | "visible" | "infrared" | null;
  color: [number, number, number] | null;
  beatFs: number;
  /** |<A| r |B>| in a0 and its largest component's axis. */
  dipole: number;
  axis: "x" | "y" | "z";
  lifetimeNs: number;
  forbiddenReason: string | null;
}

const cache = new Map<string, TransitionFacts>();

/** Facts about the A, B pair; cached, since the dipole integral is not cheap. */
export function transitionFacts(a: QuantumState, b: QuantumState, z: number): TransitionFacts {
  const key = `${a.n},${a.l},${a.m}|${b.n},${b.l},${b.m}|${z}`;
  let facts = cache.get(key);
  if (!facts) {
    facts = computeFacts(a, b, z);
    cache.set(key, facts);
  }
  return facts;
}

function computeFacts(a: QuantumState, b: QuantumState, z: number): TransitionFacts {
  const [upper, lower] = a.n >= b.n ? [a, b] : [b, a];
  const gap = energyGap(a.n, b.n, z);
  const wavelengthNm = transitionWavelengthNm(a.n, b.n, z);
  const d = dipoleMoment(a, b, z);
  const dipole = Math.hypot(d[0], d[1], d[2]);
  const largest = d.map(Math.abs).indexOf(Math.max(...d.map(Math.abs)));
  const band = gap === 0 ? null : wavelengthNm < 380 ? "ultraviolet" : wavelengthNm > 750 ? "infrared" : "visible";
  let forbiddenReason: string | null = null;
  if (dipole < 1e-6) {
    const dl = Math.abs(a.l - b.l);
    forbiddenReason =
      dl !== 1
        ? `Δl = ${dl}: a dipole needs Δl = ±1`
        : "the two lobes' shapes cancel: Δm is too large or the parities of cos and sin do not match";
  }
  const dn = upper.n - lower.n;
  return {
    upper,
    lower,
    gapEv: gap * HARTREE_EV,
    wavelengthNm,
    lineName: gap > 0 && z === 1 ? `${seriesName(lower.n)} ${GREEK[dn - 1] ?? `n=${upper.n}`}` : null,
    band,
    color: band === "visible" ? wavelengthToRgb(wavelengthNm) : null,
    beatFs: beatPeriodFs(a.n, b.n, z),
    dipole,
    axis: (["x", "y", "z"] as const)[largest],
    lifetimeNs: upper.n === lower.n ? Infinity : emissionLifetimeNs(upper, lower, z),
    forbiddenReason,
  };
}
