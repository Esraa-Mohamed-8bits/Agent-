// Copies the Silero VAD model, its audio worklet and the ONNX Runtime WASM files
// into public/vad/ so the browser can load them from our own origin.
import { copyFileSync, mkdirSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const out = join(root, "public", "vad");
mkdirSync(out, { recursive: true });

const vadDist = join(root, "node_modules", "@ricky0123", "vad-web", "dist");
for (const file of ["silero_vad_v5.onnx", "silero_vad_legacy.onnx", "vad.worklet.bundle.min.js"]) {
  copyFileSync(join(vadDist, file), join(out, file));
}
const ortDist = join(root, "node_modules", "onnxruntime-web", "dist");
let count = 0;
for (const file of readdirSync(ortDist)) {
  if (/^ort-wasm.*\.(wasm|mjs)$/.test(file)) {
    copyFileSync(join(ortDist, file), join(out, file));
    count += 1;
  }
}
console.log(`VAD assets copied to public/vad (${count} ONNX Runtime files)`);

// The recorder page (public/recorder.html) reads the evaluation sentences.
const evalOut = join(root, "public", "eval");
mkdirSync(evalOut, { recursive: true });
copyFileSync(join(root, "..", "evaluation", "datasets", "testset.json"), join(evalOut, "testset.json"));
console.log("Evaluation test set copied to public/eval");
