// Runs sampleCloud() off the main thread. Each message is one batch; the result's buffers
// are transferred, not copied.

import { peakSurfaceDensity } from "../physics/exposure";
import { FLOATS_PER_POINT, randomUniforms, sampleCloud } from "../physics/sampler";
import type { BatchFailure, BatchRequest, BatchResult } from "./protocol";

self.onmessage = (event: MessageEvent<BatchRequest>) => {
  const request = event.data;
  const started = performance.now();
  try {
    const uniforms = randomUniforms(request.seed, request.offset, request.count);
    const cloud = sampleCloud(request.spec, uniforms, request.reference);
    const histogram = new Float64Array(request.histogramBins);
    const binsPerA0 = request.histogramBins / request.histogramMax;
    const { points, scale } = cloud;
    for (let i = 0; i < request.count; i++) {
      const o = i * FLOATS_PER_POINT;
      const r = Math.hypot(points[o], points[o + 1], points[o + 2]) / scale;
      const bin = Math.floor(r * binsPerA0);
      if (bin < request.histogramBins) histogram[bin] += 1;
    }
    const result: BatchResult = {
      job: request.job,
      offset: request.offset,
      count: request.count,
      points,
      reference: cloud.densityReference,
      scale,
      peakPerPoint: request.measure
        ? peakSurfaceDensity(points, request.count, FLOATS_PER_POINT) / request.count
        : undefined,
      histogram,
      milliseconds: performance.now() - started,
    };
    self.postMessage(result, { transfer: [points.buffer, histogram.buffer] });
  } catch (error) {
    const failure: BatchFailure = { job: request.job, error: String(error) };
    self.postMessage(failure);
  }
};
