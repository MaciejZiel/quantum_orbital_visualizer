import { describe, expect, it } from "vitest";
import { coulombIntegral, exchangeIntegral, lcaoEnergy, LCAO_EQUILIBRIUM, overlapIntegral } from "./molecule";

// Brute-force integrals over a cylindrical grid, protons at z = +-R/2 (atomic units).
function integrate(R: number, f: (rA: number, rB: number) => number): number {
  const steps = 700;
  const extent = R / 2 + 14;
  const dz = (2 * extent) / steps;
  const drho = 14 / steps;
  let sum = 0;
  for (let i = 0; i < steps; i++) {
    const z = -extent + (i + 0.5) * dz;
    for (let j = 0; j < steps; j++) {
      const rho = (j + 0.5) * drho;
      const rA = Math.hypot(rho, z - R / 2);
      const rB = Math.hypot(rho, z + R / 2);
      sum += f(rA, rB) * 2 * Math.PI * rho * drho * dz;
    }
  }
  return sum;
}
const phi = (r: number) => Math.exp(-r) / Math.sqrt(Math.PI);

describe("H2+ in the LCAO approximation", () => {
  for (const R of [1, 2, 4]) {
    it(`closed-form integrals match quadrature at R = ${R}`, () => {
      expect(overlapIntegral(R)).toBeCloseTo(integrate(R, (a, b) => phi(a) * phi(b)), 3);
      expect(coulombIntegral(R)).toBeCloseTo(integrate(R, (a, b) => (phi(a) ** 2) / b), 3);
      expect(exchangeIntegral(R)).toBeCloseTo(integrate(R, (a, b) => (phi(a) * phi(b)) / a), 3);
    });
  }

  it("binds at R = 2.49 a0 by 1.76 eV, the textbook LCAO result", () => {
    expect(LCAO_EQUILIBRIUM.bondA0).toBeCloseTo(2.49, 2);
    expect(LCAO_EQUILIBRIUM.energyHartree).toBeCloseTo(-0.0648, 3);
    expect(lcaoEnergy(LCAO_EQUILIBRIUM.bondA0, 1)).toBeCloseTo(LCAO_EQUILIBRIUM.energyHartree, 10);
  });

  it("the antibonding state is repulsive everywhere and both go to zero far apart", () => {
    for (let R = 0.5; R < 12; R += 0.25) expect(lcaoEnergy(R, -1)).toBeGreaterThan(0);
    expect(Math.abs(lcaoEnergy(40, 1))).toBeLessThan(1e-6);
    expect(Math.abs(lcaoEnergy(40, -1))).toBeLessThan(1e-6);
  });
});
