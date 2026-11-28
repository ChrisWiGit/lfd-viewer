// OPL2 (Yamaha YM3812, the AdLib chip) emulator for the LFD Viewer.
// Written for this project from the chip's documented behaviour: 9 two-operator channels,
// 4 waveforms, ADSR envelopes with key scaling, feedback, FM / additive connection,
// tremolo and vibrato. Rhythm mode is not emulated (the iMUSE AdLib driver does not use it).
// Units follow the chip: phase in cycles, envelope in steps of 0.1875 dB (511 = silent),
// total level in 0.75 dB, operator output scaled to +-1 (the chip's 13-bit range).
(function (global) {
  'use strict';
  const RATE = 3579545 / 72;  // native sample rate, 49716 Hz
  const MULT = [0.5, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 10, 12, 12, 15, 15];
  // key scale level base attenuation (dB) for block 7, by the top 4 bits of the F-number
  const KSL_BASE = [0, 9, 12, 13.875, 15, 16.125, 16.875, 17.625, 18, 18.75, 19.125, 19.5,
    19.875, 20.25, 20.625, 21];
  const KSL_SHIFT = [0, 0.5, 0.25, 1];  // KSL setting 0..3: off, 3, 1.5, 6 dB per octave
  // operator register offsets of the 9 channels (modulator; the carrier is 3 higher)
  const CH_OP = [0, 1, 2, 8, 9, 10, 16, 17, 18];
  const POW2 = Array.from({length: 8}, (_, b) => Math.pow(2, b - 20));
  const SIN = new Float32Array(1024);
  for (let i = 0; i < 1024; i++) SIN[i] = Math.sin((i + 0.5) / 1024 * 2 * Math.PI);
  const ATT = new Float32Array(1024 + 512);  // attenuation (0.1875 dB steps) -> linear
  for (let i = 0; i < ATT.length; i++) ATT[i] = Math.pow(10, -i * 0.1875 / 20);

  function wave(ws, ph) {  // ph: phase in cycles (any value) -> -1..1
    const i = (Math.floor(ph * 1024) & 1023);
    switch (ws) {
      case 1: return i < 512 ? SIN[i] : 0;                     // half sine
      case 2: return SIN[i & 511];                             // absolute sine
      case 3: return (i & 256) ? 0 : SIN[i & 255];             // pulse sine (rising quarters)
      default: return SIN[i];
    }
  }

  class Operator {
    constructor() {
      this.am = 0; this.vib = 0; this.egt = 0; this.ksr = 0; this.mult = 1;
      this.ksl = 0; this.tl = 0; this.ar = 0; this.dr = 0; this.sl = 0; this.rr = 0; this.ws = 0;
      this.phase = 0; this.env = 511; this.state = 0;  // 0 off, 1 attack, 2 decay, 3 sustain, 4 release
      this.egAcc = 0; this.out = 0; this.prev = 0;
    }
  }

  class OPL2 {
    constructor() {
      this.rate = RATE;
      this.reg = new Uint8Array(256);
      this.ops = Array.from({length: 18}, () => new Operator());  // by register offset 0..21 mapped
      this.opAt = new Array(22).fill(null);
      let k = 0;
      for (let c = 0; c < 9; c++) for (const o of [CH_OP[c], CH_OP[c] + 3]) this.opAt[o] = this.ops[k++];
      this.ch = Array.from({length: 9}, (_, c) => ({
        mod: this.opAt[CH_OP[c]], car: this.opAt[CH_OP[c] + 3], fnum: 0, block: 0, kon: 0, fb: 0, con: 0}));
      this.wse = 0; this.dam = 0; this.dvb = 0; this.nts = 0;
      this.t = 0;  // samples since start (for LFOs)
      this.egTick = 0;
    }

    write(r, v) {
      r &= 0xff; v &= 0xff; this.reg[r] = v;
      const hi = r & 0xe0, lo = r & 0x1f;
      if (r === 0x01) { this.wse = v & 0x20; return; }
      if (r === 0x08) { this.nts = (v >> 6) & 1; return; }
      if (r === 0xbd) { this.dam = v >> 7; this.dvb = (v >> 6) & 1; return; }
      if (hi === 0x20 || hi === 0x40 || hi === 0x60 || hi === 0x80 || hi === 0xe0) {
        const op = lo < 22 ? this.opAt[lo] : null;
        if (!op) return;
        if (hi === 0x20) { op.am = v >> 7; op.vib = (v >> 6) & 1; op.egt = (v >> 5) & 1; op.ksr = (v >> 4) & 1; op.mult = MULT[v & 15]; }
        else if (hi === 0x40) { op.ksl = v >> 6; op.tl = v & 63; }
        else if (hi === 0x60) { op.ar = v >> 4; op.dr = v & 15; }
        else if (hi === 0x80) { op.sl = v >> 4; op.rr = v & 15; }
        else op.ws = this.wse ? v & 3 : 0;
        return;
      }
      if (r >= 0xa0 && r <= 0xa8) { const c = this.ch[r - 0xa0]; c.fnum = (c.fnum & 0x300) | v; return; }
      if (r >= 0xb0 && r <= 0xb8) {
        const c = this.ch[r - 0xb0];
        c.fnum = (c.fnum & 0xff) | ((v & 3) << 8); c.block = (v >> 2) & 7;
        const kon = (v >> 5) & 1;
        if (kon && !c.kon) for (const op of [c.mod, c.car]) { op.state = 1; op.phase = 0; op.egAcc = 0; }
        if (!kon && c.kon) for (const op of [c.mod, c.car]) if (op.state) op.state = 4;
        c.kon = kon;
        return;
      }
      if (r >= 0xc0 && r <= 0xc8) { const c = this.ch[r - 0xc0]; c.fb = (v >> 1) & 7; c.con = v & 1; }
    }

    // envelope rate (0..63) of an operator for the given 4-bit rate value
    _rate(op, c, r) {
      if (!r) return 0;
      const kcode = (c.block << 1) | (this.nts ? (c.fnum >> 8) & 1 : (c.fnum >> 9) & 1);
      return Math.min(63, r * 4 + (op.ksr ? kcode : kcode >> 2));
    }

    // one envelope clock (the chip clocks its envelopes at half the sample rate)
    _eg(op, c) {
      let r;
      switch (op.state) {
        case 1: r = this._rate(op, c, op.ar); break;
        case 2: r = this._rate(op, c, op.dr); break;
        case 3: r = op.egt ? 0 : this._rate(op, c, op.rr); break;  // percussive: keep decaying
        case 4: r = this._rate(op, c, op.rr); break;
        default: return;
      }
      if (!r) return;
      const shift = r >> 2, frac = r & 3;
      op.egAcc += shift < 12 ? (4 + frac) / 4 / (1 << (12 - shift)) : (4 + frac) / 4 * (1 << (shift - 12));
      let n = Math.floor(op.egAcc);
      if (!n) return;
      op.egAcc -= n;
      if (op.state === 1) {
        if (r >= 60) { op.env = 0; }
        else while (n-- > 0 && op.env > 0) {
          const d = ((op.env + 1) * 1) >> 3;
          op.env -= d > 0 ? d : 1;
        }
        if (op.env <= 0) { op.env = 0; op.state = 2; }
        return;
      }
      op.env = Math.min(511, op.env + n);
      if (op.state === 2) {
        const sl = op.sl === 15 ? 511 : op.sl * 16;
        if (op.env >= sl) { op.env = sl; op.state = 3; }
      } else if (op.env >= 511 && op.state === 4) { op.state = 0; }
    }

    _level(op, c, trem) {  // total attenuation in 0.1875 dB steps
      let att = op.env + op.tl * 4;
      if (op.ksl) {
        const k = KSL_BASE[c.fnum >> 6] - 6 * (7 - c.block);
        if (k > 0) att += Math.round(k * KSL_SHIFT[op.ksl] / 0.1875);
      }
      if (op.am) att += trem;
      return att >= ATT.length ? 0 : ATT[att];
    }

    // render n samples (mono, float) into out starting at offset o; adds nothing, overwrites
    generate(out, o, n) {
      for (let s = 0; s < n; s++, this.t++) {
        const time = this.t / RATE;
        // tremolo: 3.7 Hz triangle, 1 dB or 4.8 dB; vibrato: 6.1 Hz, 7 or 14 cent
        const tri = 1 - Math.abs(((time * 3.7) % 1) * 2 - 1);
        const trem = Math.round(tri * (this.dam ? 4.8 : 1) / 0.1875);
        const vibF = 1 + Math.sin(time * 6.1 * 2 * Math.PI) * (this.dvb ? 0.0081 : 0.0040);
        if ((this.egTick ^= 1)) for (const c of this.ch) { this._eg(c.mod, c); this._eg(c.car, c); }
        let mix = 0;
        for (const c of this.ch) {
          const m = c.mod, k = c.car;
          if (!m.state && !k.state) continue;
          const base = c.fnum * POW2[c.block];  // cycles per sample
          // modulator with feedback
          m.phase += base * m.mult * (m.vib ? vibF : 1); m.phase -= Math.floor(m.phase);
          const fb = c.fb ? (m.out + m.prev) * 4 / (1 << (9 - c.fb)) : 0;
          const mo = wave(m.ws, m.phase + fb) * this._level(m, c, trem);
          m.prev = m.out; m.out = mo;
          k.phase += base * k.mult * (k.vib ? vibF : 1); k.phase -= Math.floor(k.phase);
          const ko = wave(k.ws, k.phase + (c.con ? 0 : mo * 4)) * this._level(k, c, trem);
          k.out = ko;
          mix += c.con ? mo + ko : ko;
        }
        out[o + s] = mix * 0.14;  // nine full-scale channels stay below clipping in practice
      }
    }
  }
  OPL2.RATE = RATE;
  global.OPL2 = OPL2;
})(typeof window !== 'undefined' ? window : globalThis);
