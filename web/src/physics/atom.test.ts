import { describe, expect, it } from "vitest";
import { ELEMENTS, atomOrbitals, configuration, configurationText, MADELUNG, slaterZeff } from "./atom";

const label = (n: number, l: number) => `${n}${"spdf"[l]}`;

describe("aufbau filling", () => {
  it("follows the Madelung n + l rule", () => {
    expect(MADELUNG.slice(0, 12).map(([n, l]) => label(n, l))).toEqual([
      "1s", "2s", "2p", "3s", "3p", "4s", "3d", "4p", "5s", "4d", "5p", "6s",
    ]);
  });

  it("fills elements up to krypton", () => {
    expect(ELEMENTS).toHaveLength(36);
    expect(ELEMENTS[25]).toMatchObject({ z: 26, symbol: "Fe", period: 4, group: 8 });
    expect(configurationText(8)).toBe("1s² 2s² 2p⁴");
    expect(configurationText(26)).toBe("[Ar] 3d⁶ 4s²");
    expect(configurationText(36)).toBe("[Ar] 3d¹⁰ 4s² 4p⁶");
    for (const element of ELEMENTS) {
      const total = configuration(element.z).reduce((sum, s) => sum + s.electrons, 0);
      expect(total).toBe(element.z);
    }
  });

  it("knows the chromium and copper exceptions", () => {
    expect(configurationText(24)).toBe("[Ar] 3d⁵ 4s¹");
    expect(configurationText(29)).toBe("[Ar] 3d¹⁰ 4s¹");
    expect(configurationText(23)).toBe("[Ar] 3d³ 4s²");
  });

  it("puts one electron in each orbital of a subshell before pairing (Hund)", () => {
    const carbon = atomOrbitals(6).filter((o) => o.l === 1);
    expect(carbon.map((o) => o.electrons)).toEqual([1, 1]);
    const oxygen = atomOrbitals(8).filter((o) => o.l === 1);
    expect(oxygen.map((o) => o.electrons).sort()).toEqual([1, 1, 2]);
    expect(atomOrbitals(26).filter((o) => o.l === 2).map((o) => o.electrons).sort()).toEqual([1, 1, 1, 1, 2]);
  });
});

describe("Slater's rules", () => {
  // Textbook values (Slater 1930; e.g. Housecroft & Sharpe, Inorganic Chemistry).
  const cases: [number, string, number][] = [
    [1, "1s", 1.0],
    [2, "1s", 1.7],
    [6, "2p", 3.25],
    [8, "2p", 4.55],
    [11, "3s", 2.2],
    [19, "4s", 2.2],
    [24, "4s", 2.95],
    [26, "3d", 6.25],
    [29, "4s", 3.7],
    [30, "4s", 4.35],
    [30, "3d", 8.85],
  ];
  for (const [z, subshell, expected] of cases) {
    it(`Z_eff(${ELEMENTS[z - 1].symbol} ${subshell}) = ${expected}`, () => {
      const n = Number(subshell[0]);
      const l = "spdf".indexOf(subshell[1]);
      expect(slaterZeff(z, n, l)).toBeCloseTo(expected, 10);
    });
  }

  it("gives every orbital of an atom its subshell's Z_eff", () => {
    for (const orbital of atomOrbitals(26)) {
      expect(orbital.zeff).toBeCloseTo(slaterZeff(26, orbital.n, orbital.l), 12);
    }
  });
});
