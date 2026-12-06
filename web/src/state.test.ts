import { describe, expect, it } from "vitest";
import { DEFAULT_STATE, clampState, parseHash, serializeHash, type AppState } from "./state";

describe("URL hash state", () => {
  it("leaves the hash empty for the default view", () => {
    expect(serializeHash(DEFAULT_STATE)).toBe("");
    expect(parseHash("")).toEqual(DEFAULT_STATE);
  });

  it("round-trips an orbital view", () => {
    const state: AppState = { ...DEFAULT_STATE, orbital: { n: 5, l: 3, m: -2 }, z: 2, seed: 42, points: 4_000_000, cut: "xz" };
    const hash = serializeHash(state);
    expect(hash).toBe("o=5,3,-2&z=2&seed=42&pts=4000000&cut=xz");
    expect(parseHash(`#${hash}`)).toEqual(state);
  });

  it("round-trips a superposition", () => {
    const state: AppState = {
      ...DEFAULT_STATE,
      mode: "superposition",
      pair: [{ n: 1, l: 0, m: 0 }, { n: 2, l: 1, m: 1 }],
      weight: 0.25,
    };
    const hash = serializeHash(state);
    expect(hash).toBe("p=1,0,0+2,1,1&w=0.25");
    expect(parseHash(hash)).toEqual(state);
  });

  it("clamps l and m into range like the desktop spin boxes", () => {
    expect(clampState({ n: 2, l: 5, m: 4 })).toEqual({ n: 2, l: 1, m: 1 });
    expect(clampState({ n: 9, l: 8, m: -8 })).toEqual({ n: 7, l: 6, m: -6 });
    expect(clampState({ n: 0, l: 0, m: 0 })).toEqual({ n: 1, l: 0, m: 0 });
    expect(parseHash("o=3,7,-9").orbital).toEqual({ n: 3, l: 2, m: -2 });
  });

  it("falls back to defaults on junk", () => {
    expect(parseHash("o=x,y&z=999&pts=lots&w=7&cut=diagonal&seed=-1")).toEqual({ ...DEFAULT_STATE, z: 10 });
    expect(parseHash("p=2,1,0+2,1,0").pair).toEqual(DEFAULT_STATE.pair);
    expect(parseHash("p=2,1,0").mode).toBe("orbital");
  });

  it("ignores keys with empty values", () => {
    expect(parseHash("p=2,1,0+3,2,0&w=&seed=&z=&pts=")).toEqual({ ...DEFAULT_STATE, mode: "superposition" });
  });

  it("snaps the point count to the nearest offered size", () => {
    expect(parseHash("pts=900000").points).toBe(1_000_000);
    expect(parseHash("pts=300000").points).toBe(500_000);
    expect(parseHash("pts=9000000").points).toBe(4_000_000);
  });

  it("round-trips the H2+ view, and clamps the bond length", () => {
    const state: AppState = { ...DEFAULT_STATE, mode: "molecule", bond: 3.2, bonding: -1 };
    expect(serializeHash(state)).toBe("h2=3.2,-");
    expect(parseHash("#h2=3.2,-")).toEqual(state);
    expect(parseHash("h2=2.5")).toEqual({ ...DEFAULT_STATE, mode: "molecule" });
    expect(parseHash("h2=50").bond).toBe(8);
    expect(parseHash("h2=").mode).toBe("orbital");
    expect(parseHash("h2=x").mode).toBe("orbital");
  });
});
