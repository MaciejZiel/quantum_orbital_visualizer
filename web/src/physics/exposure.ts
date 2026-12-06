// Brightness normalisation, ported from exposure.py.
//
// Points are blended additively, so a pixel's brightness grows with the number of points on
// it. The renderer scales each point by the cloud's peak projected density, so the densest
// part of any orbital lands near the same brightness whatever its size or point count.

// Smallest histogram cell in scene units: about 4 px at the default zoom in a 900 px view.
const CELL = 0.02;
// With few points per cell the 99.9th percentile reads Poisson noise, so the cell grows
// until its densest cells hold about this many points.
const MIN_PEAK_COUNT = 100;

/** In-place selection of the k-th smallest value (Hoare partition, median of three). */
function select(values: Float64Array, k: number): number {
  let left = 0;
  let right = values.length - 1;
  while (right > left) {
    const mid = (left + right) >> 1;
    let a = values[left];
    let b = values[mid];
    let c = values[right];
    if (a > b) [a, b] = [b, a];
    if (b > c) [b, c] = [c, b];
    if (a > b) [a, b] = [b, a];
    const pivot = b;
    let i = left;
    let j = right;
    while (i <= j) {
      while (values[i] < pivot) i++;
      while (values[j] > pivot) j--;
      if (i <= j) {
        const t = values[i];
        values[i] = values[j];
        values[j] = t;
        i++;
        j--;
      }
    }
    if (k <= j) right = j;
    else if (k >= i) left = i;
    else return values[k];
  }
  return values[k];
}

/** numpy.percentile with the default linear method. Leaves `values` untouched. */
export function percentile(values: ArrayLike<number>, q: number): number {
  const copy = Float64Array.from(values);
  const virtual = (copy.length - 1) * (q / 100);
  const lowIndex = Math.floor(virtual);
  const t = virtual - lowIndex;
  const low = select(copy, lowIndex);
  if (t === 0 || lowIndex + 1 >= copy.length) return low;
  // After select(), everything above lowIndex is >= low; the next order statistic is its min.
  let high = Infinity;
  for (let i = lowIndex + 1; i < copy.length; i++) high = Math.min(high, copy[i]);
  // numpy's _lerp, which switches form at t = 0.5 to stay monotonic.
  return t >= 0.5 ? high - (high - low) * (1 - t) : low + (high - low) * t;
}

/**
 * Points per scene unit squared in the densest cells of the cloud's three axis projections
 * (99.9th percentile of each 2D histogram, largest of the three). `points` holds
 * `stride` floats per point, x, y, z first; only the first `count` points are read.
 */
export function peakSurfaceDensity(points: Float32Array, count: number, stride: number): number {
  if (count === 0) return 1;
  const absolute = new Float64Array(count * 3);
  for (let i = 0; i < count; i++) {
    absolute[i * 3] = Math.abs(points[i * stride]);
    absolute[i * 3 + 1] = Math.abs(points[i * stride + 1]);
    absolute[i * 3 + 2] = Math.abs(points[i * stride + 2]);
  }
  // numpy computes this percentile of a float32 array in float32.
  const extent = Math.max(Math.fround(percentile(absolute, 99.9)), CELL);
  let cell = CELL;
  let peakCount = 0;
  for (let attempt = 0; attempt < 3; attempt++) {
    peakCount = peakCount3(points, count, stride, extent, cell);
    if (peakCount >= MIN_PEAK_COUNT) break;
    cell *= Math.sqrt(MIN_PEAK_COUNT / Math.max(peakCount, 1));
  }
  return Math.max(peakCount, 1) / cell ** 2;
}

function peakCount3(points: Float32Array, count: number, stride: number, extent: number, cell: number): number {
  const bins = Math.ceil((2 * extent) / cell);
  // numpy.linspace(-bins * cell / 2, bins * cell / 2, bins + 1)
  const start = (-bins * cell) / 2;
  const stop = (bins * cell) / 2;
  const step = (stop - start) / bins;
  const edges = new Float64Array(bins + 1);
  for (let i = 0; i <= bins; i++) edges[i] = i * step + start;
  edges[bins] = stop;

  const binOf = (value: number): number => {
    if (value < edges[0] || value > edges[bins]) return -1;
    // Same rule as numpy.histogramdd: searchsorted(side="right") - 1, last edge inclusive.
    let j = Math.min(bins - 1, Math.max(0, Math.floor((value - start) / step)));
    while (j > 0 && value < edges[j]) j--;
    while (j < bins - 1 && value >= edges[j + 1]) j++;
    return j;
  };

  let peak = 0;
  const counts = new Float64Array(bins * bins);
  for (const [a, b] of [
    [0, 1],
    [0, 2],
    [1, 2],
  ]) {
    counts.fill(0);
    for (let i = 0; i < count; i++) {
      const ia = binOf(points[i * stride + a]);
      const ib = binOf(points[i * stride + b]);
      if (ia >= 0 && ib >= 0) counts[ia * bins + ib] += 1;
    }
    peak = Math.max(peak, percentile(counts, 99.9));
  }
  return peak;
}
