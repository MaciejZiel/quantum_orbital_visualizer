import { describe, expect, it } from "vitest";
import golden from "./fixtures/golden.json";
import {
  beatPeriodFs,
  dipoleMoment,
  emissionLifetimeNs,
  energyHartree,
  seriesName,
  transitionWavelengthNm,
  wavelengthToRgb,
} from "./dynamics";

describe("energies and photons (Bohr levels, infinite nuclear mass)", () => {
  it("E_n = -Z^2 / 2n^2 hartree", () => {
    expect(energyHartree(1, 1)).toBe(-0.5);
    expect(energyHartree(2, 1)).toBe(-0.125);
    expect(energyHartree(3, 2)).toBeCloseTo(-4 / 18, 15);
  });

  it.each([
    [2, 1, 1, 121.502],
    [3, 2, 1, 656.112],
    [4, 2, 1, 486.009],
    [5, 2, 1, 433.937],
    [6, 2, 1, 410.070],
    [4, 3, 1, 1874.606],
    [4, 3, 2, 468.652],
  ])("n = %i -> %i, Z = %i emits at %f nm", (upper, lower, z, nm) => {
    expect(transitionWavelengthNm(upper, lower, z)).toBeCloseTo(nm, 2);
    expect(transitionWavelengthNm(lower, upper, z)).toBeCloseTo(nm, 2);
  });

  it("has no photon between states of the same n", () => {
    expect(transitionWavelengthNm(3, 3, 1)).toBe(Infinity);
    expect(beatPeriodFs(3, 3, 1)).toBe(Infinity);
  });

  it("beats 1s + 2p with a period of 2 pi / dE = 0.405 fs", () => {
    expect(beatPeriodFs(1, 2, 1)).toBeCloseTo(0.40528, 4);
  });

  it("names the series by the lower level", () => {
    expect(seriesName(1)).toBe("Lyman");
    expect(seriesName(2)).toBe("Balmer");
    expect(seriesName(3)).toBe("Paschen");
  });
});

describe("wavelength to display colour", () => {
  it("returns no colour outside the visible range", () => {
    expect(wavelengthToRgb(121.5)).toBeNull();
    expect(wavelengthToRgb(1874.6)).toBeNull();
  });

  it("makes H-alpha red, H-beta cyan-blue and H-delta violet", () => {
    const [r1, g1, b1] = wavelengthToRgb(656.1)!;
    expect(r1).toBeCloseTo(1, 6);
    expect(g1).toBeLessThan(0.35);
    expect(b1).toBeLessThan(0.35);
    const [r2, g2, b2] = wavelengthToRgb(486.0)!;
    expect(r2).toBeLessThan(g2);
    expect(b2).toBeGreaterThan(0.5);
    const [r3, g3, b3] = wavelengthToRgb(410.1)!;
    expect(b3).toBeGreaterThan(r3);
    expect(r3).toBeGreaterThan(g3);
  });
});

describe("dipole matrix elements match the Python quadrature", () => {
  for (const c of golden.dipoles) {
    it(`<${c.a}| r |${c.b}> Z=${c.z}`, () => {
      const [a, b] = [c.a, c.b].map(([n, l, m]) => ({ n, l, m }));
      const vector = dipoleMoment(a, b, c.z);
      vector.forEach((value, i) => expect(value).toBeCloseTo(c.vector[i], 6));
    });
  }

  it("gives the closed form <1s| z |2p_z> = 128 sqrt(2) / 243 a0", () => {
    const [, , zComponent] = dipoleMoment({ n: 1, l: 0, m: 0 }, { n: 2, l: 1, m: 0 }, 1);
    expect(zComponent).toBeCloseTo((128 * Math.SQRT2) / 243, 6);
  });
});

describe("spontaneous emission", () => {
  it("gives the 2p -> 1s lifetime of 1.60 ns from A = 4 w^3 |d|^2 / 3 c^3", () => {
    expect(emissionLifetimeNs({ n: 2, l: 1, m: 0 }, { n: 1, l: 0, m: 0 }, 1)).toBeCloseTo(1.595, 2);
  });

  it("is infinite for a forbidden channel or equal energies", () => {
    expect(emissionLifetimeNs({ n: 2, l: 0, m: 0 }, { n: 1, l: 0, m: 0 }, 1)).toBe(Infinity);
    expect(emissionLifetimeNs({ n: 2, l: 1, m: 0 }, { n: 2, l: 0, m: 0 }, 1)).toBe(Infinity);
  });

  it("scales as Z^-4 for one-electron ions", () => {
    const h = emissionLifetimeNs({ n: 2, l: 1, m: 0 }, { n: 1, l: 0, m: 0 }, 1);
    const he = emissionLifetimeNs({ n: 2, l: 1, m: 0 }, { n: 1, l: 0, m: 0 }, 2);
    expect(h / he).toBeCloseTo(16, 3);
  });
});
