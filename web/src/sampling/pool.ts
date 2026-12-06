// A few sampler workers sharing one job. The first batch runs alone, because every later
// batch needs its lightness reference; the rest go to whichever worker is free. Results of
// a superseded job are dropped.

import type { CloudSpec } from "../physics/sampler";
import type { BatchFailure, BatchRequest, BatchResult } from "./protocol";

export const FIRST_BATCH = 131_072;
export const BATCH = 131_072;

export interface JobInfo {
  job: number;
  spec: CloudSpec;
  seed: number;
  total: number;
  histogramBins: number;
  histogramMax: number;
}

export interface JobHandlers {
  /** Every batch, in arrival order; `filled` counts points delivered so far, this one included. */
  onBatch(result: BatchResult, info: JobInfo, filled: number): void;
  onDone(info: JobInfo, milliseconds: number): void;
  onError(message: string): void;
}

export function defaultWorkerCount(): number {
  const cores = typeof navigator !== "undefined" ? navigator.hardwareConcurrency || 2 : 2;
  return Math.max(1, Math.min(4, cores - 1));
}

export class SamplerPool {
  readonly size: number;
  private readonly workers: Worker[];
  private readonly idle: Worker[];
  private current: JobInfo | null = null;
  private handlers: JobHandlers | null = null;
  private queue: number[] = [];
  private firstSent = false;
  private reference: number | null = null;
  private filled = 0;
  private started = 0;
  private nextJob = 1;

  constructor(size = defaultWorkerCount()) {
    this.size = size;
    this.workers = Array.from(
      { length: size },
      () => new Worker(new URL("./sampler.worker.ts", import.meta.url), { type: "module" }),
    );
    this.idle = [...this.workers];
    for (const worker of this.workers) {
      worker.onmessage = (event: MessageEvent<BatchResult | BatchFailure>) => this.receive(worker, event.data);
      worker.onerror = (event) => {
        event.preventDefault();
        const handlers = this.handlers;
        this.cancel();
        handlers?.onError(event.message || "a sampling worker failed to start");
      };
    }
  }

  run(spec: CloudSpec, seed: number, total: number, histogram: { bins: number; max: number }, handlers: JobHandlers): void {
    this.current = { job: this.nextJob++, spec, seed, total, histogramBins: histogram.bins, histogramMax: histogram.max };
    this.handlers = handlers;
    this.filled = 0;
    this.firstSent = false;
    this.reference = null;
    this.started = performance.now();
    this.queue = [];
    for (let offset = Math.min(FIRST_BATCH, total); offset < total; offset += BATCH) this.queue.push(offset);
    this.pump();
  }

  cancel(): void {
    this.current = null;
    this.handlers = null;
    this.queue = [];
  }

  dispose(): void {
    this.cancel();
    for (const worker of this.workers) worker.terminate();
  }

  private send(offset: number, count: number, measure: boolean): void {
    const info = this.current!;
    const worker = this.idle.pop()!;
    const request: BatchRequest = {
      job: info.job,
      spec: info.spec,
      seed: info.seed,
      offset,
      count,
      reference: measure ? undefined : (this.reference ?? undefined),
      measure,
      histogramBins: info.histogramBins,
      histogramMax: info.histogramMax,
    };
    worker.postMessage(request);
  }

  /** Hand work to idle workers: the first batch alone, then the rest once its reference is known. */
  private pump(): void {
    const info = this.current;
    if (!info) return;
    if (!this.firstSent) {
      if (this.idle.length === 0) return;
      this.firstSent = true;
      this.send(0, Math.min(FIRST_BATCH, info.total), true);
      return;
    }
    if (this.reference === null) return;
    while (this.idle.length > 0 && this.queue.length > 0) {
      const offset = this.queue.shift()!;
      this.send(offset, Math.min(BATCH, info.total - offset), false);
    }
  }

  private receive(worker: Worker, message: BatchResult | BatchFailure): void {
    this.idle.push(worker);
    const info = this.current;
    const handlers = this.handlers;
    if (!info || !handlers || message.job !== info.job) {
      this.pump();
      return;
    }
    if ("error" in message) {
      this.cancel();
      handlers.onError(message.error);
      return;
    }
    if (message.offset === 0) this.reference = message.reference;
    this.filled += message.count;
    handlers.onBatch(message, info, this.filled);
    if (this.filled >= info.total) {
      this.current = null;
      handlers.onDone(info, performance.now() - this.started);
      return;
    }
    this.pump();
  }
}
