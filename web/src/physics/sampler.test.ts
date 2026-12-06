import { describe, expect, it } from "vitest";
import golden from "./fixtures/golden.json";
import { peakSurfaceDensity, percentile } from "./exposure";
import { meanRadius } from "./orbital";
import { decodeColor, halton, randomUniforms, sampleCloud } from "./sampler";

function haltonUniforms(count: number) {
  const make = (base: number) => Float64Array.from({ length: count }, (_, i) => halton(i + 1, base));
  return { r: make(2), cosTheta: make(3), phi: make(5) };
}

describe("point clouds match the Python sampler for the same uniforms", () => {
  for (const c of golden.clouds) {
    it(`${c.n},${c.l},${c.m} Z=${c.z}: positions, phase colours and peak density`, () => {
      const { points } = sampleCloud(c, haltonUniforms(c.count));
      expect(points.length).toBe(c.count * 4);

      c.rows.forEach((row, k) => {
        const i = k * c.stride;
        for (let axis = 0; axis < 3; axis++) {
          expect(points[i * 4 + axis]).toBeCloseTo(row[axis], 5);
        }
        const rgb = decodeColor(points[i * 4 + 3]);
        for (let channel = 0; channel < 3; channel++) {
          expect(rgb[channel]).toBeCloseTo(row[3 + channel], 5);
        }
      });

      const sums = [0, 0, 0, 0, 0, 0];
      for (let i = 0; i < c.count; i++) {
        for (let axis = 0; axis < 3; axis++) sums[axis] += points[i * 4 + axis];
        const rgb = decodeColor(points[i * 4 + 3]);
        for (let channel = 0; channel < 3; channel++) sums[3 + channel] += rgb[channel];
      }
      sums.forEach((sum, j) => expect(sum).toBeCloseTo(c.columnSums[j], 2));

      const peak = peakSurfaceDensity(points, c.count);
      expect(peak / c.peakSurfaceDensity).toBeCloseTo(1, 9);
    });
  }
});

describe("percentile", () => {
  it("interpolates linearly between order statistics, like numpy", () => {
    const values = Float64Array.from([5, 1, 4, 2, 3]);
    expect(percentile(values, 50)).toBe(3);
    expect(percentile(values, 90)).toBeCloseTo(4.6, 12);
    expect(percentile(values, 0)).toBe(1);
    expect(percentile(values, 100)).toBe(5);
    expect(Array.from(values)).toEqual([5, 1, 4, 2, 3]);
  });
});

describe("sampling with the seeded generator", () => {
  it("is reproducible for a seed and different across seeds", () => {
    const a = randomUniforms(7, 0, 1000);
    const b = randomUniforms(7, 0, 1000);
    const c = randomUniforms(8, 0, 1000);
    expect(Array.from(a.r)).toEqual(Array.from(b.r));
    expect(Array.from(a.r)).not.toEqual(Array.from(c.r));
  });

  it("continues the same stream when sampled in batches", () => {
    const whole = randomUniforms(3, 0, 600);
    const second = randomUniforms(3, 400, 200);
    expect(Array.from(second.phi)).toEqual(Array.from(whole.phi.subarray(400)));
  });

  it.each([
    [1, 0],
    [3, 2],
    [7, 0],
  ])("reproduces <r> and <r^2> for n=%i l=%i from 200k samples", (n, l) => {
    const count = 200_000;
    const spec = { n, l, m: 0, z: 1 };
    const { points, scale } = sampleCloud(spec, randomUniforms(11, 0, count));
    let r1 = 0;
    let r2 = 0;
    for (let i = 0; i < count; i++) {
      const x = points[i * 4] / scale;
      const y = points[i * 4 + 1] / scale;
      const z = points[i * 4 + 2] / scale;
      const rr = x * x + y * y + z * z;
      r1 += Math.sqrt(rr);
      r2 += rr;
    }
    const expectedR2 = (n * n * (5 * n * n + 1 - 3 * l * (l + 1))) / 2;
    expect(r1 / count / meanRadius(n, l)).toBeCloseTo(1, 1.7);
    expect(r2 / count / expectedR2).toBeCloseTo(1, 1.4);
  });

  it("keeps the colour reference of the first batch for later batches", () => {
    const spec = { n: 3, l: 2, m: 1, z: 1 };
    const first = sampleCloud(spec, randomUniforms(5, 0, 5000));
    const second = sampleCloud(spec, randomUniforms(5, 5000, 5000), first.densityReference);
    expect(second.densityReference).toBe(first.densityReference);
  });
});

describe("phase colour encoding", () => {
  it("decodes orange for psi >= 0 and blue for psi < 0, brighter where denser", () => {
    const cases: [number, number[]][] = [
      [1, [0.4, 0.16, 0.02]],
      [2, [1.0, 0.7, 0.32]],
      [-1, [0.04, 0.16, 0.42]],
      [-2, [0.42, 0.72, 1.0]],
    ];
    for (const [encoded, rgb] of cases) {
      decodeColor(encoded).forEach((channel, i) => expect(channel).toBeCloseTo(rgb[i], 12));
    }
  });
});
