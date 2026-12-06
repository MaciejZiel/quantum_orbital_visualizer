import { describe, expect, it } from "vitest";
import golden from "./fixtures/golden.json";
import {
  NEGATIVE_COLORS,
  POSITIVE_COLORS,
  PRESET_STATES,
  associatedLaguerre,
  associatedLegendre,
  azimuthTable,
  displayScale,
  interpolate,
  meanRadius,
  orbitalLabel,
  polarTable,
  radialExtent,
  radialTable,
  radialWavefunction,
  realSphericalHarmonic,
  validateQuantumNumbers,
} from "./orbital";

// Relative tolerance with an absolute floor, for values that cross zero.
function expectClose(actual: number, expected: number, rel = 1e-9, abs = 1e-12) {
  const tolerance = Math.max(abs, rel * Math.abs(expected));
  if (Math.abs(actual - expected) > tolerance) {
    throw new Error(`expected ${expected}, got ${actual} (tolerance ${tolerance})`);
  }
}

describe("special functions match the Python sampler", () => {
  it("associated Laguerre polynomials", () => {
    for (const c of golden.laguerre) {
      c.x.forEach((x, i) => expectClose(associatedLaguerre(c.order, c.alpha, x), c.values[i]));
    }
  });

  it("associated Legendre polynomials, with the Condon-Shortley factor", () => {
    for (const c of golden.legendre) {
      c.x.forEach((x, i) => expectClose(associatedLegendre(c.l, c.m, x), c.values[i]));
    }
  });

  it("normalised radial functions R_nl for n up to 7 and Z = 1, 2", () => {
    for (const c of golden.radial) {
      c.r.forEach((r, i) => expectClose(radialWavefunction(c.n, c.l, r, c.z), c.values[i]));
    }
  });

  it("real spherical harmonics up to l = 6, without the Condon-Shortley phase", () => {
    for (const c of golden.harmonics) {
      c.cosTheta.forEach((x, i) =>
        expectClose(realSphericalHarmonic(c.l, c.m, x, c.phi[i]), c.values[i]),
      );
    }
  });

  it("keeps p_x positive on +x and d_xz positive where x and z are positive", () => {
    expect(realSphericalHarmonic(1, 1, 0, 0)).toBeGreaterThan(0);
    expect(realSphericalHarmonic(2, 1, Math.SQRT1_2, 0)).toBeGreaterThan(0);
    expect(realSphericalHarmonic(1, -1, 0, Math.PI / 2)).toBeGreaterThan(0);
  });
});

describe("inverse-CDF tables match the Python sampler", () => {
  const u = golden.tables.u;

  it("radial quantiles, 99.6% extent, display scale and <r>", () => {
    for (const c of golden.tables.radial) {
      const table = radialTable(c.n, c.l, c.z);
      u.forEach((q, i) => expectClose(interpolate(q, table.cdf, table.grid), c.quantiles[i]));
      expectClose(radialExtent(c.n, c.l, c.z), c.extent);
      expectClose(displayScale(c.n, c.l, c.z), c.displayScale);
      expectClose(meanRadius(c.n, c.l, c.z), c.meanRadius);
    }
  });

  it("polar quantiles of cos(theta)", () => {
    for (const c of golden.tables.polar) {
      const table = polarTable(c.l, c.absM);
      u.forEach((q, i) => expectClose(interpolate(q, table.cdf, table.grid), c.quantiles[i]));
    }
  });

  it("azimuthal quantiles of phi for m = -6..6", () => {
    for (const c of golden.tables.azimuth) {
      const table = azimuthTable(c.m);
      u.forEach((q, i) => expectClose(interpolate(q, table.cdf, table.grid), c.quantiles[i]));
    }
  });
});

describe("labels, presets and colours", () => {
  it("names every state up to n = 7 like the desktop app", () => {
    for (const c of golden.labels) expect(orbitalLabel(c.n, c.l, c.m)).toBe(c.label);
  });

  it("offers the desktop presets", () => {
    expect(PRESET_STATES.map((s) => [s.n, s.l, s.m])).toEqual(golden.presets);
  });

  it("uses the desktop phase colours: orange for psi > 0, blue for psi < 0", () => {
    expect(POSITIVE_COLORS).toEqual(golden.phaseColors.positive);
    expect(NEGATIVE_COLORS).toEqual(golden.phaseColors.negative);
  });
});

describe("validation", () => {
  it.each([
    [0, 0, 0, 1],
    [3, 3, 0, 1],
    [3, 1, 2, 1],
    [3, 1, -2, 1],
    [2, 1, 0, 0],
    [13, 0, 0, 1],
  ])("rejects n=%i l=%i m=%i Z=%i", (n, l, m, z) => {
    expect(() => validateQuantumNumbers(n, l, m, z)).toThrow(RangeError);
  });

  it("accepts the edges of the valid range", () => {
    expect(() => validateQuantumNumbers(7, 6, -6, 1)).not.toThrow();
    expect(() => validateQuantumNumbers(1, 0, 0, 10)).not.toThrow();
  });

  it("accepts a non-integer effective charge for screened atoms, but not below 1", () => {
    expect(() => validateQuantumNumbers(2, 1, 0, 3.25)).not.toThrow();
    expect(() => validateQuantumNumbers(2, 1, 0, 0.5)).toThrow(RangeError);
    expect(() => validateQuantumNumbers(2, 1, 0, Number.NaN)).toThrow(RangeError);
    // Hydrogen-like scaling: <r> = (3n^2 - l(l+1)) / 2Z holds for any Z.
    expect(meanRadius(2, 1, 3.25)).toBeCloseTo(5 / 3.25, 12);
  });
});
