/**
 * Real end-to-end browser test of a spoken turn.
 *
 * Headless Chromium gets a fake microphone fed from a WAV file, so the page
 * runs the real in-browser VAD, sends the utterance over the real WebSocket, and
 * plays the real streamed reply audio. The script reports the UI's own latency
 * reading (end of speech → first reply sound, including the VAD hangover) and
 * saves screenshots.
 *
 * Usage:  node e2e/voice-e2e.cjs [url] [mic.wav] [outDir]
 *   mic.wav: speech with ~1.5 s silence before and long silence after
 *            (see scripts/make_fake_mic.sh). Needs `playwright` installed.
 */
const { chromium } = require("playwright");

const url = process.argv[2] ?? "http://127.0.0.1:8000/";
const mic = process.argv[3] ?? "evaluation/datasets/fake_mic.wav";
const out = process.argv[4] ?? ".";

(async () => {
  const browser = await chromium.launch({
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      `--use-file-for-fake-audio-capture=${mic}`,
      "--autoplay-policy=no-user-gesture-required",
    ],
  });
  const context = await browser.newContext({ viewport: { width: 1280, height: 820 }, deviceScaleFactor: 2 });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));

  await page.goto(url);
  await page.waitForSelector(".status-idle", { timeout: 15000 });
  await page.click("button.mic");
  await page.waitForSelector(".bubble.user", { timeout: 30000 });
  await page.waitForSelector(".bubble.assistant:not(.streaming) .chip-quiet", { timeout: 30000 });
  const result = {
    transcript: await page.textContent(".bubble.user p"),
    reply: await page.textContent(".bubble.assistant p"),
    latency: (await page.textContent(".bubble.assistant .chip-quiet")).replace(/[^\d.]/g, ""),
  };
  await page.click("button.mic"); // stop the looping fake microphone
  await page.waitForSelector(".bubble.assistant .chip:not(.chip-quiet)", { timeout: 30000 }); // replay ready
  await page.screenshot({ path: `${out}/ui-desktop.png` });

  await page.setViewportSize({ width: 375, height: 812 });
  await page.click("text=English");
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${out}/ui-mobile-en.png` });
  result.mobileOverflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  result.errors = errors;
  console.log(JSON.stringify(result, null, 2));
  await browser.close();
  process.exit(errors.length || result.mobileOverflow ? 1 : 0);
})().catch((e) => {
  console.error("E2E FAILED:", e.message);
  process.exit(1);
});
