import { describe, expect, it } from "vitest";
import golden from "./fixtures/golden.json";
import { peakSurfaceDensity, percentile } from "./exposure";
import { meanRadius } from "./orbital";
import { acceptance, halton, pointColor, randomUniforms, sampleCloud, single, superposition } from "./sampler";

function haltonUniforms(count: number) {
  const make = (base: number) => Float64Array.from({ length: count }, (_, i) => halton(i + 1, base));
  return { r: make(2), cosTheta: make(3), phi: make(5), choose: make(7) };
}

describe("point clouds match the Python sampler for the same uniforms", () => {
  for (const c of golden.clouds) {
    it(`${c.n},${c.l},${c.m} Z=${c.z}: positions, phase colours and peak density`, () => {
      const spec = single(c, c.z);
      const { points, densityReference } = sampleCloud(spec, haltonUniforms(c.count));
      expect(points.length).toBe(c.count * 5);
      const rgbAt = (i: number) =>
        pointColor(points[i * 5 + 3], points[i * 5 + 4], spec.amplitudes, 0, densityReference);

      c.rows.forEach((row, k) => {
        const i = k * c.stride;
        for (let axis = 0; axis < 3; axis++) {
          expect(points[i * 5 + axis]).toBeCloseTo(row[axis], 5);
        }
        const rgb = rgbAt(i);
        for (let channel = 0; channel < 3; channel++) {
          expect(rgb[channel]).toBeCloseTo(row[3 + channel], 5);
        }
      });

      const sums = [0, 0, 0, 0, 0, 0];
      for (let i = 0; i < c.count; i++) {
        for (let axis = 0; axis < 3; axis++) sums[axis] += points[i * 5 + axis];
        const rgb = rgbAt(i);
        for (let channel = 0; channel < 3; channel++) sums[3 + channel] += rgb[channel];
      }
      sums.forEach((sum, j) => expect(sum).toBeCloseTo(c.columnSums[j], 2));

      const peak = peakSurfaceDensity(points, c.count, 5);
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
    const { points, scale } = sampleCloud(single({ n, l, m: 0 }, 1), randomUniforms(11, 0, count));
    let r1 = 0;
    let r2 = 0;
    for (let i = 0; i < count; i++) {
      const x = points[i * 5] / scale;
      const y = points[i * 5 + 1] / scale;
      const z = points[i * 5 + 2] / scale;
      const rr = x * x + y * y + z * z;
      r1 += Math.sqrt(rr);
      r2 += rr;
    }
    const expectedR2 = (n * n * (5 * n * n + 1 - 3 * l * (l + 1))) / 2;
    expect(r1 / count / meanRadius(n, l)).toBeCloseTo(1, 1.7);
    expect(r2 / count / expectedR2).toBeCloseTo(1, 1.4);
  });

  it("keeps the colour reference of the first batch for later batches", () => {
    const spec = single({ n: 3, l: 2, m: 1 }, 1);
    const first = sampleCloud(spec, randomUniforms(5, 0, 5000));
    const second = sampleCloud(spec, randomUniforms(5, 5000, 5000), first.densityReference);
    expect(second.densityReference).toBe(first.densityReference);
  });
});

describe("phase colours", () => {
  const amplitudes: [number, number] = [1, 0];

  it("uses the desktop colours for a real psi: orange where psi >= 0, blue where psi < 0", () => {
    const cases: [number, number[]][] = [
      [0.0, [0.4, 0.16, 0.02]],
      [1.0, [1.0, 0.7, 0.32]],
      [-1e-9, [0.04, 0.16, 0.42]],
      [-1.0, [0.42, 0.72, 1.0]],
    ];
    for (const [psi, rgb] of cases) {
      pointColor(psi, 0, amplitudes, 0, 1).forEach((channel, i) => expect(channel).toBeCloseTo(rgb[i], 6));
    }
  });

  it("turns the hue continuously with the complex phase of a superposition", () => {
    const half: [number, number] = [Math.SQRT1_2, Math.SQRT1_2];
    let previous = pointColor(0, 1, half, 0, 1);
    for (let k = 1; k <= 64; k++) {
      const next = pointColor(0, 1, half, (k / 64) * 2 * Math.PI, 1);
      const jump = Math.hypot(...next.map((v, i) => v - previous[i]));
      expect(jump).toBeLessThan(0.12);
      previous = next;
    }
    const quarter = pointColor(0, 1, half, Math.PI / 2, 1);
    const positive = pointColor(0, 1, half, 0, 1);
    const negative = pointColor(0, 1, half, Math.PI, 1);
    expect(Math.hypot(...quarter.map((v, i) => v - positive[i]))).toBeGreaterThan(0.2);
    expect(Math.hypot(...quarter.map((v, i) => v - negative[i]))).toBeGreaterThan(0.2);
  });
});

describe("superpositions", () => {
  const s1 = { n: 1, l: 0, m: 0 };
  const p0 = { n: 2, l: 1, m: 0 };
  const count = 400_000;

  // Keep each point with probability acceptance(); the kept points sample |psi(t)|^2.
  function moments(phase: number) {
    const spec = superposition(s1, p0, 0.5, 1);
    const { points, scale } = sampleCloud(spec, randomUniforms(21, 0, count));
    const keep = randomUniforms(99, 0, count).r;
    let kept = 0;
    let zSum = 0;
    let rSum = 0;
    for (let i = 0; i < count; i++) {
      const w = acceptance(points[i * 5 + 3], points[i * 5 + 4], spec.amplitudes, phase);
      expect(w).toBeLessThanOrEqual(1 + 1e-12);
      if (keep[i] >= w) continue;
      kept++;
      const x = points[i * 5] / scale;
      const y = points[i * 5 + 1] / scale;
      const z = points[i * 5 + 2] / scale;
      zSum += z;
      rSum += Math.sqrt(x * x + y * y + z * z);
    }
    return { fraction: kept / count, meanZ: zSum / kept, meanR: rSum / kept };
  }

  it("keeps half the points and puts <z> at +2ab<1s|z|2p_z> at t = 0", () => {
    const { fraction, meanZ, meanR } = moments(0);
    expect(fraction).toBeCloseTo(0.5, 2);
    expect(meanZ).toBeCloseTo((128 * Math.SQRT2) / 243, 1);
    expect(meanR).toBeCloseTo(0.5 * 1.5 + 0.5 * 5, 1);
  });

  it("moves the charge to <z> = -0.745 a0 half a beat later", () => {
    expect(moments(Math.PI).meanZ).toBeCloseTo((-128 * Math.SQRT2) / 243, 1);
  });

  it("shows any amplitudes from one 50/50 sample: <r> = a^2 <r>_1s + b^2 <r>_2p", () => {
    const spec = superposition(s1, p0, 0.5, 1);
    const { points, scale } = sampleCloud(spec, randomUniforms(31, 0, count));
    const keep = randomUniforms(77, 0, count).r;
    const shown: [number, number] = [Math.sqrt(0.9), Math.sqrt(0.1)];
    let kept = 0;
    let rSum = 0;
    for (let i = 0; i < count; i++) {
      const w = acceptance(points[i * 5 + 3], points[i * 5 + 4], shown, 1.3, spec.amplitudes);
      expect(w).toBeLessThanOrEqual(1 + 1e-12);
      if (keep[i] >= w) continue;
      kept++;
      rSum += Math.hypot(points[i * 5], points[i * 5 + 1], points[i * 5 + 2]) / scale;
    }
    expect(kept / count).toBeCloseTo(1 / (2 * 1.8), 2);
    expect(rSum / kept).toBeCloseTo(0.9 * 1.5 + 0.1 * 5, 1);
  });

  it("rejects equal states and invalid weights", () => {
    expect(() => superposition(s1, s1, 0.5, 1)).toThrow(RangeError);
    expect(() => superposition(s1, p0, 1.5, 1)).toThrow(RangeError);
  });

  it("uses a given scale, so screened orbitals of one atom share their true sizes", () => {
    const count = 20_000;
    const uniforms = randomUniforms(3, 0, count);
    const spec = { ...single({ n: 2, l: 1, m: 0 }, 3.25), scale: 0.05 };
    const cloud = sampleCloud(spec, uniforms);
    expect(cloud.scale).toBe(0.05);
    let sum = 0;
    for (let i = 0; i < count; i++) {
      const o = i * 5;
      sum += Math.hypot(cloud.points[o], cloud.points[o + 1], cloud.points[o + 2]) / 0.05;
    }
    expect(sum / count).toBeCloseTo(meanRadius(2, 1, 3.25), 1);
  });
});
