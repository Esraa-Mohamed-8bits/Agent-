import { describe, expect, it } from "vitest";
import { floatToPcm16, pcm16ToFloat, SampleAligner } from "./pcm";

describe("pcm", () => {
  it("round-trips float samples through PCM16", () => {
    const input = new Float32Array([0, 0.5, -0.5, 1, -1]);
    const output = pcm16ToFloat(new Uint8Array(floatToPcm16(input)));
    output.forEach((v, i) => expect(v).toBeCloseTo(input[i], 3));
  });

  it("clamps out-of-range samples", () => {
    const view = new DataView(floatToPcm16(new Float32Array([2, -2])));
    expect(view.getInt16(0, true)).toBe(32767);
    expect(view.getInt16(2, true)).toBe(-32768);
  });

  it("re-aligns frames that split a sample", () => {
    const aligner = new SampleAligner();
    const a = aligner.push(new Uint8Array([1, 2, 3]));
    const b = aligner.push(new Uint8Array([4, 5, 6, 7]));
    expect(Array.from(a)).toEqual([1, 2]);
    expect(Array.from(b)).toEqual([3, 4, 5, 6]);
    expect(Array.from(aligner.push(new Uint8Array([8])))).toEqual([7, 8]);
  });
});
