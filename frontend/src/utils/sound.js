// Finco Playful Finance Sound Pack (pure Web Audio API — zero external files)
const SOUND_STORAGE_KEY = 'finco_sound_enabled';

let audioCtx = null;
let noteIndex = 0;

// Cheerful C-major pentatonic frequencies for musical button pops
const POP_SCALE = [523.25, 587.33, 659.25, 783.99, 880.0];

function getAudioContext() {
  if (typeof window === 'undefined') return null;
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  if (!audioCtx) {
    try {
      audioCtx = new Ctx();
    } catch {
      return null;
    }
  }
  if (audioCtx.state === 'suspended') {
    audioCtx.resume().catch(() => {});
  }
  return audioCtx;
}

export function isSoundEnabled() {
  if (typeof window === 'undefined') return true;
  const raw = localStorage.getItem(SOUND_STORAGE_KEY);
  return raw === null ? true : raw === 'true';
}

export function setSoundEnabled(enabled) {
  if (typeof window === 'undefined') return;
  localStorage.setItem(SOUND_STORAGE_KEY, String(Boolean(enabled)));
}

// 1. Musical Piggybank Bubble Pop (cycles notes so rapid clicking plays a melody!)
export function playSoftClick() {
  if (!isSoundEnabled()) return;
  const ctx = getAudioContext();
  if (!ctx) return;
  try {
    const now = ctx.currentTime;
    const baseFreq = POP_SCALE[noteIndex % POP_SCALE.length];
    noteIndex = (noteIndex + 1) % POP_SCALE.length;

    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(baseFreq * 0.85, now);
    osc.frequency.exponentialRampToValueAtTime(baseFreq * 1.45, now + 0.045);

    gain.gain.setValueAtTime(0.032, now);
    gain.gain.exponentialRampToValueAtTime(0.0008, now + 0.055);

    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + 0.06);
  } catch {
    // Ignore autoplay errors cleanly
  }
}

// 2. Classic Cash Register "Cha-Ching!"
export function playSuccessChime() {
  if (!isSoundEnabled()) return;
  const ctx = getAudioContext();
  if (!ctx) return;
  try {
    const now = ctx.currentTime;
    // "Cha-" crisp drawer tick
    const tick = ctx.createOscillator();
    const tickGain = ctx.createGain();
    tick.type = 'square';
    tick.frequency.setValueAtTime(980, now);
    tick.frequency.exponentialRampToValueAtTime(1600, now + 0.025);
    tickGain.gain.setValueAtTime(0.018, now);
    tickGain.gain.exponentialRampToValueAtTime(0.0008, now + 0.03);
    tick.connect(tickGain);
    tickGain.connect(ctx.destination);
    tick.start(now);
    tick.stop(now + 0.035);

    // "-Ching!" bright dual bell ring
    [1318.51, 1975.53].forEach((freq, i) => {
      const bell = ctx.createOscillator();
      const bellGain = ctx.createGain();
      const start = now + 0.055 + i * 0.03;
      bell.type = 'triangle';
      bell.frequency.setValueAtTime(freq, start);
      bellGain.gain.setValueAtTime(0.042, start);
      bellGain.gain.exponentialRampToValueAtTime(0.0008, start + 0.34);
      bell.connect(bellGain);
      bellGain.connect(ctx.destination);
      bell.start(start);
      bell.stop(start + 0.36);
    });
  } catch {
    // Ignore errors cleanly
  }
}

// 3. Piggybank Coin-Spin Clink (for uploads & goal savings)
export function playCoinDrop() {
  if (!isSoundEnabled()) return;
  const ctx = getAudioContext();
  if (!ctx) return;
  try {
    const now = ctx.currentTime;
    const bounces = [
      { t: 0.0, f: 880 },
      { t: 0.075, f: 1174.66 },
      { t: 0.135, f: 1396.91 },
      { t: 0.185, f: 1760.0 },
    ];
    bounces.forEach(({ t, f }) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(f, now + t);
      gain.gain.setValueAtTime(0.032, now + t);
      gain.gain.exponentialRampToValueAtTime(0.0008, now + t + 0.11);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + t);
      osc.stop(now + t + 0.12);
    });
  } catch {
    // Ignore errors cleanly
  }
}

// 4. Funny Mini "Wah-Wah-Waaaah" Sad Trombone (for wrong trivia answers)
export function playSadTrombone() {
  if (!isSoundEnabled()) return;
  const ctx = getAudioContext();
  if (!ctx) return;
  try {
    const now = ctx.currentTime;
    const notes = [
      { start: 0.0, dur: 0.14, f1: 311.13, f2: 300.0 },
      { start: 0.16, dur: 0.14, f1: 293.66, f2: 282.0 },
      { start: 0.32, dur: 0.32, f1: 277.18, f2: 235.0 },
    ];
    notes.forEach(({ start, dur, f1, f2 }) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sawtooth';
      osc.frequency.setValueAtTime(f1, now + start);
      osc.frequency.linearRampToValueAtTime(f2, now + start + dur);
      gain.gain.setValueAtTime(0.02, now + start);
      gain.gain.exponentialRampToValueAtTime(0.0008, now + start + dur);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + start);
      osc.stop(now + start + dur + 0.02);
    });
  } catch {
    // Ignore errors cleanly
  }
}

// 5. Playful Bot Chirp (when Ask AI finishes answering)
export function playBotBeep() {
  if (!isSoundEnabled()) return;
  const ctx = getAudioContext();
  if (!ctx) return;
  try {
    const now = ctx.currentTime;
    [
      { t: 0.0, f1: 660, f2: 990 },
      { t: 0.06, f1: 880, f2: 740 },
      { t: 0.12, f1: 1046.5, f2: 1318.5 },
    ].forEach(({ t, f1, f2 }) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(f1, now + t);
      osc.frequency.exponentialRampToValueAtTime(f2, now + t + 0.05);
      gain.gain.setValueAtTime(0.028, now + t);
      gain.gain.exponentialRampToValueAtTime(0.0008, now + t + 0.055);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + t);
      osc.stop(now + t + 0.06);
    });
  } catch {
    // Ignore errors cleanly
  }
}
