import type { CloudSpec } from "../physics/sampler";

export interface BatchRequest {
  job: number;
  spec: CloudSpec;
  seed: number;
  offset: number;
  count: number;
  /** Lightness reference from the first batch; absent for the first batch itself. */
  reference?: number;
  /** Measure the peak projected density on this batch (the first one). */
  measure: boolean;
  /** Histogram of r in a0 over [0, histogramMax) in `histogramBins` bins. */
  histogramBins: number;
  histogramMax: number;
}

export interface BatchResult {
  job: number;
  offset: number;
  count: number;
  points: Float32Array;
  reference: number;
  scale: number;
  /** Peak projected density divided by the batch's point count (first batch only). */
  peakPerPoint?: number;
  histogram: Float64Array;
  milliseconds: number;
}

export interface BatchFailure {
  job: number;
  error: string;
}
