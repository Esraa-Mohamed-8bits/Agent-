/** Audio sample conversions shared by the microphone and the player. */

/** Float32 [-1, 1] samples → PCM16 little-endian bytes (what the backend expects). */
export function floatToPcm16(samples: Float32Array): ArrayBuffer {
  const buffer = new ArrayBuffer(samples.length * 2);
  const view = new DataView(buffer);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return buffer;
}

/** PCM16 little-endian bytes → Float32 samples for WebAudio. */
export function pcm16ToFloat(bytes: Uint8Array): Float32Array {
  const count = Math.floor(bytes.byteLength / 2);
  const view = new DataView(bytes.buffer, bytes.byteOffset, count * 2);
  const out = new Float32Array(count);
  for (let i = 0; i < count; i++) out[i] = view.getInt16(i * 2, true) / 0x8000;
  return out;
}

/**
 * Re-assembles a byte stream into whole 16-bit samples. Network frames are not
 * guaranteed to split on sample boundaries, so an odd trailing byte is carried
 * over to the next frame.
 */
export class SampleAligner {
  private carry: number | null = null;

  push(chunk: Uint8Array): Uint8Array {
    let data = chunk;
    if (this.carry !== null) {
      data = new Uint8Array(chunk.byteLength + 1);
      data[0] = this.carry;
      data.set(chunk, 1);
      this.carry = null;
    }
    if (data.byteLength % 2 === 1) {
      this.carry = data[data.byteLength - 1];
      data = data.subarray(0, data.byteLength - 1);
    }
    return data;
  }

  reset(): void {
    this.carry = null;
  }
}
