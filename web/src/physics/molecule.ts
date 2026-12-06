// H2+ in the LCAO approximation: one electron, two protons a distance R apart, and trial
// orbitals sigma = (1s_A + 1s_B) / sqrt(2 (1 + S)) and sigma* = (1s_A - 1s_B) / sqrt(2 (1 - S)).
// Atomic units throughout; energies are relative to a hydrogen atom plus a far proton.
// The exact (Born-Oppenheimer) answer binds more tightly, 2.79 eV at R = 2.00 a0; LCAO gives
// 1.76 eV at 2.49 a0.

/** S = <1s_A | 1s_B>. */
export function overlapIntegral(R: number): number {
  return Math.exp(-R) * (1 + R + (R * R) / 3);
}

/** J = <1s_A | 1/r_B | 1s_A>: the A cloud attracted by proton B. */
export function coulombIntegral(R: number): number {
  return 1 / R - Math.exp(-2 * R) * (1 + 1 / R);
}

/** K = <1s_A | 1/r_A | 1s_B>. */
export function exchangeIntegral(R: number): number {
  return Math.exp(-R) * (1 + R);
}

/** E(R) - E(H) in hartree; sign +1 for the bonding sigma, -1 for the antibonding sigma*. */
export function lcaoEnergy(R: number, sign: 1 | -1): number {
  const S = overlapIntegral(R);
  return 1 / R - (coulombIntegral(R) + sign * exchangeIntegral(R)) / (1 + sign * S);
}

/** Minimum of the bonding curve, by golden-section search. */
export const LCAO_EQUILIBRIUM = (() => {
  let a = 1;
  let b = 5;
  const g = (Math.sqrt(5) - 1) / 2;
  for (let i = 0; i < 80; i++) {
    const c = b - g * (b - a);
    const d = a + g * (b - a);
    if (lcaoEnergy(c, 1) < lcaoEnergy(d, 1)) b = d;
    else a = c;
  }
  const bondA0 = (a + b) / 2;
  return { bondA0, energyHartree: lcaoEnergy(bondA0, 1) };
})();

/** The exact Born-Oppenheimer values, for comparison in the text. */
export const EXACT_EQUILIBRIUM = { bondA0: 2.0, bindingEv: 2.79 };

/** 1s of hydrogen at distance r (a0). */
export function hydrogen1s(r: number): number {
  return Math.exp(-r) / Math.sqrt(Math.PI);
}
