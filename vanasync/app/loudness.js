// (0.6.0, J's NOX Has Concerns handoff) Loudness levelling. Off unless chosen (More settings > Sound).
//
// Each track's integrated loudness is measured once, the way ITU-R BS.1770 / EBU R128 measure it (K-weighting,
// 400 ms blocks with 75 % overlap, the absolute gate at -70 LUFS and the relative gate 10 LU below), and kept on this
// PC (browser storage) by the track's id and file name. A track louder than the target (-16 LUFS) is played quieter by
// the difference; a quieter one is never made louder, so levelling can never push a track into clipping. The file is
// never changed: only the player's volume for it. A track that cannot be measured (unreadable, too short, the browser
// refuses) simply plays as it is.
export const TARGET = -16;            // LUFS
export const FLOOR = 0.25;            // never quieter than -12 dB, whatever a measurement says

// K-weighting at 48 kHz (BS.1770-4, table 1 and 2): a high shelf, then a high pass
const SHELF = { b: [1.53512485958697, -2.69169618940638, 1.19839281085285], a: [-1.69065929318241, 0.73248077421585] };
const HIGHPASS = { b: [1, -2, 1], a: [-1.99004745483398, 0.99007225036621] };

function weighted(samples) {
  const out = new Float64Array(samples.length);
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0, u1 = 0, u2 = 0, z1 = 0, z2 = 0;
  for (let i = 0; i < samples.length; i++) {
    const x = samples[i];
    const y = SHELF.b[0] * x + SHELF.b[1] * x1 + SHELF.b[2] * x2 - SHELF.a[0] * y1 - SHELF.a[1] * y2;
    x2 = x1; x1 = x; y2 = y1; y1 = y;
    const z = HIGHPASS.b[0] * y + HIGHPASS.b[1] * u1 + HIGHPASS.b[2] * u2 - HIGHPASS.a[0] * z1 - HIGHPASS.a[1] * z2;
    u2 = u1; u1 = y; z2 = z1; z1 = z;
    out[i] = z;
  }
  return out;
}

// Integrated loudness in LUFS of channels sampled at 48 kHz (left/right weight 1). null when nothing is above the gates.
export function integratedLoudness(channels, rate = 48000) {
  if (!channels.length || rate !== 48000) return null;
  const block = Math.round(rate * 0.4);
  const step = Math.round(rate * 0.1);
  const length = Math.min(...channels.map(c => c.length));
  if (length < block) return null;
  const squares = channels.map(channel => {
    const w = weighted(channel);
    const sums = new Float64Array(length + 1);           // running sum of squares: each block in O(1)
    for (let i = 0; i < length; i++) sums[i + 1] = sums[i] + w[i] * w[i];
    return sums;
  });
  const powers = [];
  for (let start = 0; start + block <= length; start += step) {
    let z = 0;
    for (const sums of squares) z += (sums[start + block] - sums[start]) / block;
    powers.push(z);
  }
  const lufs = z => -0.691 + 10 * Math.log10(z);
  const loud = powers.filter(z => z > 0 && lufs(z) > -70);
  if (!loud.length) return null;
  const mean = values => values.reduce((a, b) => a + b, 0) / values.length;
  const relative = lufs(mean(loud)) - 10;
  const kept = loud.filter(z => lufs(z) > relative);
  return kept.length ? lufs(mean(kept)) : null;
}

// The volume factor for a measured loudness: quieter for loud tracks only, never below FLOOR.
export function gainFor(lufs) {
  if (typeof lufs !== "number" || !Number.isFinite(lufs)) return 1;
  return Math.max(FLOOR, Math.min(1, 10 ** ((TARGET - lufs) / 20)));
}

const STORE = "vanasync.loudness.v1";

// The browser side: measures tracks one at a time in the background and remembers the results.
export class Leveller {
  constructor(onChange) {
    this.onChange = onChange;
    this.queue = [];
    this.busy = false;
    try {
      this.cache = JSON.parse(localStorage.getItem(STORE)) || {};
    } catch {
      this.cache = {};
    }
  }

  key(id, file) {
    return id + ":" + (file || "");
  }

  // the gains for these tracks (as far as they are known); unknown ones are queued for measuring
  gains(tracks) {
    const out = {};
    for (const [id, file] of tracks) {
      const known = this.cache[this.key(id, file)];
      if (known !== undefined) out[id] = gainFor(known);
      else if (!this.queue.some(([q]) => q === id)) this.queue.push([id, file]);
    }
    this.run();
    return out;
  }

  async run() {
    if (this.busy || !this.queue.length || typeof OfflineAudioContext === "undefined") return;
    this.busy = true;
    const [id, file] = this.queue.shift();
    let lufs = null;
    try {
      const response = await fetch("/media/" + id);
      if (response.ok) {
        const data = await response.arrayBuffer();
        // decoded at 48 kHz, the rate the K-weighting is defined for
        const context = new OfflineAudioContext(2, 48000, 48000);
        const audio = await context.decodeAudioData(data);
        const channels = [];
        for (let c = 0; c < Math.min(2, audio.numberOfChannels); c++) channels.push(audio.getChannelData(c));
        lufs = integratedLoudness(channels, audio.sampleRate);
      }
    } catch {
      lufs = null;
    }
    this.cache[this.key(id, file)] = lufs;     // null: measured, nothing to do (plays as it is)
    try {
      const keys = Object.keys(this.cache);
      if (keys.length > 500) for (const old of keys.slice(0, keys.length - 500)) delete this.cache[old];
      localStorage.setItem(STORE, JSON.stringify(this.cache));
    } catch { /* not kept: measured again next time */ }
    this.busy = false;
    this.onChange?.();
    setTimeout(() => this.run(), 250);
  }

  reset() {
    this.cache = {};
    this.queue = [];
    try { localStorage.removeItem(STORE); } catch { /* nothing kept */ }
  }
}
