// Measures sampling time and frame rate of a running build in headless Chromium on the real GPU.
//
//   npm run build && npx vite preview --port 5138 &
//   node scripts/measure.mjs http://127.0.0.1:5138/ [chromium-executable]
//
// For each scene it loads the page, waits for the cloud to finish sampling, then reads the
// page's own metrics (fps, GPU ms from EXT_disjoint_timer_query) for a few seconds while the
// view turns. Prints a Markdown table.

import { chromium } from "playwright";

const [base = "http://127.0.0.1:5138/", executablePath] = process.argv.slice(2);
const VIEWPORT = { width: 1440, height: 900 };
const SCENES = [
  ...[500_000, 1_000_000, 2_000_000, 4_000_000].map((points) => ({ name: "3d xz", hash: `o=3,2,1&pts=${points}`, points })),
  ...[2_000_000, 4_000_000].map((points) => ({ name: "2p z + 3d z², time running", hash: `p=2,1,0+3,2,0&pts=${points}`, points })),
];
const RUNS = 3;

const browser = await chromium.launch({
  executablePath,
  headless: true,
  // Without these, headless Chromium falls back to SwiftShader on the CPU.
  args: ["--use-angle=vulkan", "--enable-features=Vulkan", "--ignore-gpu-blocklist", "--enable-gpu"],
});

const median = (values) => {
  const sorted = values.filter(Number.isFinite).sort((a, b) => a - b);
  return sorted.length ? sorted[Math.floor(sorted.length / 2)] : NaN;
};

const rows = [];
let gpuName = "";
for (const scene of SCENES) {
  const samples = [];
  const fps = [];
  const gpu = [];
  for (let run = 0; run < RUNS; run++) {
    const page = await browser.newPage({ viewport: VIEWPORT, deviceScaleFactor: 1 });
    await page.goto(`${base}#${scene.hash}&seed=${run + 1}`);
    await page.waitForFunction(() => /sampled in \d+ ms/.test(document.querySelector(".caption")?.textContent ?? ""), null, {
      timeout: 30_000,
    });
    const caption = await page.locator(".caption").first().textContent();
    samples.push(Number(caption.match(/sampled in (\d+) ms/)[1]));
    await page.waitForTimeout(1500);
    for (let i = 0; i < 8; i++) {
      await page.waitForTimeout(500);
      const metrics = (await page.locator(".metrics").first().textContent()) ?? "";
      fps.push(Number(metrics.match(/(\d+) fps/)?.[1]));
      gpu.push(Number(metrics.match(/GPU ([\d.]+) ms/)?.[1]));
      gpuName ||= metrics.replace(/.*GPU [\d.]+ ms/, "").trim();
    }
    await page.close();
  }
  rows.push({ ...scene, sample: median(samples), fps: median(fps), gpu: median(gpu) });
}
await browser.close();

console.log(`GPU: ${gpuName}, viewport ${VIEWPORT.width}x${VIEWPORT.height} at 1x, median of ${RUNS} loads\n`);
console.log("| Scene | Points | Sampling | Frame rate | GPU time per frame |");
console.log("| --- | ---: | ---: | ---: | ---: |");
for (const row of rows) {
  console.log(
    `| ${row.name} | ${row.points.toLocaleString("en-US")} | ${row.sample} ms | ${row.fps} fps | ${row.gpu.toFixed(1)} ms |`,
  );
}
