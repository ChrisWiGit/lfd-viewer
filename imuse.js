// iMUSE AdLib playback for the LFD Viewer. Rebuilds what X-Wing's AdLib driver (ADLIB.IMS: the
// iMUSE sequencer with its OPL2 backend) does, and feeds the OPL2 emulation (opl.js):
// - a sequencer clocked by the 291.3 Hz timer, 480 ticks per quarter note;
// - MIDI format 2: one track plays at a time, iMUSE jump hooks (SysEx 7D 30) switch track and
//   position; hook 0 is unconditional (the loops), other hooks are set by the game and ignored;
// - parts per MIDI channel with priority (CC 18), detune (CC 17), bend range (CC 16), sustain;
// - 9 OPL voices, allocated round-robin, stealing the oldest voice of a lower-priority part;
// - instruments from SysEx 7D 10 (30 bytes), the game's frequency and volume tables;
// - the two modulation units of each instrument, updated at 60 Hz.
// The driver's tables are read from the game's ADLIB.IMS by extract.py (lfdview/music.py, window.LFD_ADLIB).
// TIE Fighter (IMUSE.ENG + FM2.MDR) works differently in several points: see TiePlayer.
(function (global) {
  'use strict';
  const ISR_HZ = 1193182 / 4096;  // 291.304 Hz
  const OP1 = [0, 1, 2, 8, 9, 10, 16, 17, 18], OP2 = [3, 4, 5, 11, 12, 13, 19, 20, 21];
  // T[a][b] = b ? (a * (b + 1)) >> 5 : 0, flat index a * 32 + b (scales a by (b + 1) / 32)
  const T = new Int16Array(64 * 32);
  for (let a = 0; a < 64; a++) for (let b = 0; b < 32; b++) T[a * 32 + b] = b ? (a * (b + 1)) >> 5 : 0;
  const Tv = (a, b) => T[Math.max(0, Math.min(63, a)) * 32 + Math.max(0, Math.min(31, b))];
  const s16 = x => ((x << 16) >> 16);
  const trunc = x => (x < 0 ? Math.ceil(x) : Math.floor(x));

  function vlq(b, p) {
    let v = 0, c;
    do { c = b[p.i++]; v = (v * 128) + (c & 0x7f); } while (c & 0x80);
    return v;
  }

  // MIDI data -> tracks of [delta, event]
  function parseTracks(b) {
    let p = 0;
    for (; p + 4 <= b.length; p++) if (b[p] === 0x4d && b[p + 1] === 0x54 && b[p + 2] === 0x68 && b[p + 3] === 0x64) break;
    if (p + 14 > b.length) throw new Error('no MIDI data');
    const ntr = (b[p + 10] << 8) | b[p + 11];
    p += 14;
    const tracks = [];
    for (let tr = 0; tr < ntr && p + 8 <= b.length; tr++) {
      if (String.fromCharCode(b[p], b[p + 1], b[p + 2], b[p + 3]) !== 'MTrk') break;
      const len = ((b[p + 4] << 24) | (b[p + 5] << 16) | (b[p + 6] << 8) | b[p + 7]) >>> 0;
      const ptr = {i: p + 8}, end = Math.min(b.length, p + 8 + len), evs = [];
      while (ptr.i < end) {
        const d = vlq(b, ptr), st = b[ptr.i++];
        if (st === 0xff) {
          const type = b[ptr.i++], l = vlq(b, ptr), data = b.subarray(ptr.i, ptr.i + l); ptr.i += l;
          evs.push([d, {type: 'meta', meta: type, data}]);
          if (type === 0x2f) break;
        } else if (st === 0xf0 || st === 0xf7) {
          const l = vlq(b, ptr), data = b.subarray(ptr.i, ptr.i + l); ptr.i += l;
          evs.push([d, {type: 'sysex', data}]);
        } else if (st & 0x80) {
          const hi = st & 0xf0, ch = st & 15, a = b[ptr.i++];
          const c = (hi === 0xc0 || hi === 0xd0) ? 0 : b[ptr.i++];
          evs.push([d, {type: hi, ch, a, b: c}]);
        } else break;  // running status: the driver stops the sound
      }
      tracks.push(evs);
      p = end;
    }
    return tracks;
  }

  function nibbles(d, from, n) {
    const out = [];
    for (let k = 0; k < n; k++) out.push(((d[from + 2 * k] & 15) << 4) | (d[from + 2 * k + 1] & 15));
    return out;
  }

  class Player {
    constructor(bytes, tab, opts) {
      this.tab = tab;
      this.opts = opts || {};
      this.opl = new OPL2();
      this.tracks = parseTracks(bytes);
      this.reg = this.opl.reg;
      // OPL init as in the driver: all registers 0, waveform select on, NTS, no rhythm
      for (let r = 0xff; r >= 0; r--) this.opl.write(r, 0);
      this.opl.write(0x01, 0x20); this.opl.write(0x08, 0x40); this.opl.write(0xbd, 0);
      this.parts = Array.from({length: 16}, (_, ch) => ({ch, inst: null, cc7: 127, volEff: 127, pri: 0, priEff: 128,
        range: 2, bend: 0, detune: 0, transpose: 0, pitch: 0, mod: 0, sustain: false, on: true, voices: []}));
      this.voices = Array.from({length: 9}, (_, ch) => ({ch, part: null, note: 0, a: {}, b: {}, sa: {}, sb: {}}));
      for (const v of this.voices) { v.sa.other = v.b; v.sb.other = v.a; }
      this.curNote = new Int32Array(9); this.paramOfs = new Int32Array(9);
      this.vi = 0; this.seed = 1; this.adlAcc = 0;
      // sequencer
      this.track = 0; this.ei = 0; this.pos = 0; this.frac = 0; this.nextEvt = 0;
      this.speed = 128; this._setTempo(500000);
      this.pending = [];   // note-offs carried over a jump: {ch, note, left}
      this.ended = false; this.loops = 0;
      // hooks the game sets at given times (seconds): jump hook value, as in a cutscene
      this.jumpHook = 0; this.time = 0;
      this.timedHooks = (this.opts.hooks || []).slice().sort((a, b) => a.t - b.t);
    }

    // start at a position like the game's 'scan': instruments, controllers and tempo up to there
    // take effect, notes and jumps do not
    scanTo(beat, tick, measure, track) {
      track = track || 0;
      const tr = this.tracks[track] || [];
      const target = ((Math.max(1, measure || 1) - 1) * 4 + Math.max(1, beat) - 1) * 480 + (tick || 0);
      if (target <= 0) return;
      this.scanning = true;
      let pos = 0, i = 0;
      while (i < tr.length && pos + tr[i][0] < target) {
        pos += tr[i][0];
        const e = tr[i++][1];
        if (e.type === 'meta' && e.meta === 0x2f) break;
        this._exec(e);
      }
      this.scanning = false;
      this.track = track; this.ei = i; this.pos = target;
      this.nextEvt = i < tr.length ? pos + tr[i][0] : target;
      (this.reached = {})[track] = target;
    }

    // ---- sequencer
    // a jump repeats music if its target was already played (furthest position per track)
    _repeats(track, target) {
      const r = (this.reached = this.reached || {});
      r[this.track] = Math.max(r[this.track] || 0, this.pos);
      return r[track] !== undefined && target <= r[track];
    }
    _setTempo(t) {
      let A = 1647840, B = t;  // 480 * 3433
      while ((A >>> 16) || (B >>> 16)) { A >>>= 1; B >>>= 1; }
      const ratio = Math.floor(A * 65536 / B);
      this.inc = Math.floor(ratio * this.speed / 128);
    }
    _isr() {
      this.time += 1 / ISR_HZ;
      while (this.timedHooks.length && this.timedHooks[0].t <= this.time) this.jumpHook = this.timedHooks.shift().v;
      if (!this.ended) {
        this.frac += this.inc;
        const adv = this.frac >>> 16;
        this.pos += adv; this.frac &= 0xffff;
        this.jumped = false;
        while (!this.ended && !this.jumped && this.nextEvt <= this.pos) {
          const tr = this.tracks[this.track] || [];
          if (this.ei >= tr.length) { this.ended = true; break; }
          const e = tr[this.ei++][1];
          this._exec(e);
          if (!this.jumped && this.ei < tr.length) this.nextEvt += tr[this.ei][0];
        }
        // note-offs left over from a jump
        if (this.pending.length && adv) {
          this.pending = this.pending.filter(p => {
            p.left -= adv;
            if (p.left > 0) return true;
            this.noteOff(p.ch, p.note, true);
            return false;
          });
        }
      }
      this.adlAcc += 0xd69;
      while (this.adlAcc >= 0x411b) { this.adlAcc -= 0x411b; this._update(); }
    }
    _exec(e) {
      if (e.type === 'meta') {
        if (e.meta === 0x51 && e.data.length === 3) this._setTempo((e.data[0] << 16) | (e.data[1] << 8) | e.data[2]);
        else if (e.meta === 0x2f) this.ended = true;
        return;
      }
      if (e.type === 'sysex') return this._sysex(e.data);
      const P = this.parts[e.ch];
      if (this.scanning && (e.type === 0x90 || e.type === 0x80)) return;
      switch (e.type) {
        case 0x90:
          if (!e.b) return this.noteOff(e.ch, e.a);
          this.pending = this.pending.filter(p => !(p.ch === e.ch && p.note === e.a));
          return this.noteOn(P, e.a, e.b);
        case 0x80: return this.noteOff(e.ch, e.a);
        case 0xe0:
          P.bend = ((e.b - 0x40) << 7) + e.a;
          return this._pitch(P);
        case 0xb0: return this._cc(P, e.a, e.b);
      }
    }
    _cc(P, c, v) {
      switch (c) {
        case 1:
          P.mod = v;
          for (const x of P.voices) for (const [s, s11] of [[x.a, x.sa], [x.b, x.sb]]) if (s11.f40) s.modWheel = v >> 2;
          return;
        case 7: {
          P.cc7 = v; P.volEff = ((v + 1) * 127) >> 7;
          const c4 = P.volEff >> 2;
          for (const x of P.voices) {
            this._setParam(x.ch, 0, this.tab.vol[Tv(x.vol2, c4)]);
            if (x.twoChan) this._setParam(x.ch, 13, this.tab.vol[Tv(x.vol1, c4)]);
          }
          return;
        }
        case 16: if (v <= 12) { P.range = v; P.bend = 0; this._pitch(P); } return;
        case 17: P.detune = Math.max(-128, Math.min(127, v - 0x40)); return this._pitch(P);
        case 18: P.pri = v - 0x40; P.priEff = Math.max(0, Math.min(255, 128 + P.pri)); return;
        case 64:
          P.sustain = v >= 64;
          if (!P.sustain) for (const x of [...P.voices]) if (x.waitPedal) this._mcOff(x);
          return;
      }
    }
    _sysex(d) {
      if (d[0] !== 0x7d) return;
      const cmd = d[1];
      if (cmd === 0x10) {  // instrument for a part: chan, hardware id (1 = AdLib), 60 nibbles
        if (d[3] !== 1 || d.length < 64) return;
        this.parts[d[2] & 15].inst = nibbles(d, 4, 30);
      } else if (cmd === 0x11) {  // global instrument bank
        if (d[2] !== 1) return;
        (this.bank = this.bank || [])[d[3] & 31] = nibbles(d, 4, 30);
      } else if (cmd === 0x60) {  // part takes an instrument from the bank
        const slot = nibbles(d, 3, 2), n = ((slot[0] << 8) | slot[1]) & 31;
        if (this.bank && this.bank[n]) this.parts[d[2] & 15].inst = this.bank[n];
      } else if (cmd === 0x30) {  // jump hook: [hook, track, beat, tick]
        const x = nibbles(d, 3, 7);
        // hook 0 always jumps; hook n only when the game has set n (once for 1..127)
        if (this.scanning || (x[0] !== 0 && x[0] !== this.jumpHook)) return;
        if (x[0] >= 1 && x[0] <= 127) this.jumpHook = 0;
        this._jump((x[1] << 8) | x[2], (x[3] << 8) | x[4], (x[5] << 8) | x[6]);
      } else if (cmd === 0x32) {  // part on/off hook: chan, [hook, on]
        const x = nibbles(d, 3, 2);
        if (x[0] !== 0) return;
        const P = this.parts[d[2] & 15];
        P.on = !!x[1];
        if (!P.on) for (const v of [...P.voices]) this._mcOff(v);
      }
    }
    _jump(track, beat, tick) {
      if (!this.tracks[track]) return;
      // a jump back (or to another track) repeats music: count it, and end after opts.loops
      const target0 = (Math.max(1, beat) - 1) * 480 + tick;
      if (this._repeats(track, target0)) {
        this.loops++;
        if (this.opts.loops !== undefined && this.loops > this.opts.loops) { this.ended = true; return; }
      }
      // notes that sound keep sounding until their note-off in the old track
      const old = this.tracks[this.track];
      let t = this.nextEvt - this.pos;
      for (let i = this.ei; i < old.length; i++) {
        if (i > this.ei) t += old[i][0];
        const e = old[i][1];
        if ((e.type === 0x80 || (e.type === 0x90 && !e.b)) &&
            this.parts[e.ch].voices.some(v => v.note === e.a) &&
            !this.pending.some(p => p.ch === e.ch && p.note === e.a)) this.pending.push({ch: e.ch, note: e.a, left: Math.max(1, t)});
      }
      for (const P of this.parts) if (P.sustain) { P.sustain = false; for (const x of [...P.voices]) if (x.waitPedal) this._mcOff(x); }
      // go to the target position in the new track without executing anything on the way
      const target = (Math.max(1, beat) - 1) * 480 + tick, tr = this.tracks[track];
      let pos = 0, i = 0;
      while (i < tr.length && pos + tr[i][0] < target) { pos += tr[i][0]; i++; }
      this.track = track; this.ei = i; this.pos = target;
      this.nextEvt = i < tr.length ? pos + tr[i][0] : target;
      this.jumped = true;
    }

    // ---- notes and voices
    noteOn(P, note, vel) {
      const I = P.inst;
      if (!I || !P.on) return;
      const v = this._allocVoice(P.priEff);
      if (!v) return;
      v.part = P; v.note = note; v.waitPedal = false;
      P.voices.unshift(v);
      const twoChan = I[10] & 1, c4 = P.volEff >> 2, vol = this.tab.vol;
      v.vol1 = Math.min(63, (I[1] & 63) + Tv(vel >> 1, I[4] >> 2));
      v.vol2 = Math.min(63, (I[6] & 63) + Tv(vel >> 1, I[9] >> 2));
      v.twoChan = twoChan;
      const out2 = vol[Tv(v.vol2, c4)], out1 = twoChan ? vol[Tv(v.vol1, c4)] : v.vol1;
      this._setupChannel(v.ch, I, out1, out2);
      v.dur = I[29] * 63;
      if (I[11] & 0x80) this._initStuff(v, v.a, v.sa, I[11], I.slice(12, 20)); else v.a.active = 0;
      if (I[20] & 0x80) this._initStuff(v, v.b, v.sb, I[20], I.slice(21, 29)); else v.b.active = 0;
      this.curNote[v.ch] = (((note + P.transpose) & 255) << 7) + P.pitch;
      this.paramOfs[v.ch] = 0;
      this._playNote(v.ch, this.curNote[v.ch]);
    }
    noteOff(ch, note, force) {
      const P = this.parts[ch];
      for (const v of [...P.voices]) {
        if (v.note !== note) continue;
        if (P.sustain && !force) v.waitPedal = true; else this._mcOff(v);
      }
    }
    _allocVoice(pri) {
      let best = null;
      for (let k = 0; k < 9; k++) {
        this.vi = (this.vi + 1) % 9;
        const v = this.voices[this.vi];
        if (!v.part) return v;
        const P = v.part;
        if (P.voices[P.voices.length - 1] === v && P.priEff <= pri) { pri = P.priEff; best = v; }
      }
      if (best) this._mcOff(best);
      return best;
    }
    _mcOff(v) {
      this.opl.write(0xb0 + v.ch, this.reg[0xb0 + v.ch] & 0xdf);
      if (v.part) v.part.voices = v.part.voices.filter(x => x !== v);
      v.part = null; v.a.active = 0; v.b.active = 0;
    }
    _pitch(P) {
      P.pitch = P.detune + ((P.range * P.bend) >> 6);
      for (const v of P.voices) {
        this.curNote[v.ch] = (((v.note + P.transpose) & 255) << 7) + P.pitch;
        this._playNote(v.ch, this.curNote[v.ch] + this.paramOfs[v.ch]);
      }
    }

    // ---- registers
    _w(r, x) { this.opl.write(r, x & 255); }
    _setupChannel(ch, I, vol1, vol2) {
      let o = OP1[ch];
      this._w(0x20 + o, I[0]); this._w(0x40 + o, (I[1] | 0x3f) - vol1); this._w(0x60 + o, ~I[2]); this._w(0x80 + o, ~I[3]); this._w(0xe0 + o, I[4]);
      o = OP2[ch];
      this._w(0x20 + o, I[5]); this._w(0x40 + o, (I[6] | 0x3f) - vol2); this._w(0x60 + o, ~I[7]); this._w(0x80 + o, ~I[8]); this._w(0xe0 + o, I[9]);
      this._w(0xc0 + ch, I[10]);
    }
    _playNote(ch, v) {
      v &= 0xffff;
      const n2 = Math.min(127, ((v >> 7) - 4) & 0xff), sub = (v >> 4) & 7;
      let blk = this.tab.oct[n2] << 2, nx = this.tab.note[n2];
      const old = this.reg[0xb0 + ch];
      if (old & 0x20) {  // key already on (bend): avoid octave jumps
        const ob = old & 0xdf;
        if (blk > ob) { if (nx < 6) { nx += 12; blk -= 4; } }
        else if (blk < ob) { if (nx > 11) { nx -= 12; blk += 4; } }
      }
      this._w(0xa0 + ch, this.tab.freq[Math.max(0, Math.min(143, nx * 8 + sub))]);
      this._w(0xb0 + ch, blk | 0x20);
    }
    _setParam(ch, p, val) {
      let o;
      if (p <= 12) o = OP2[ch];
      else if (p <= 25) { p -= 13; o = OP1[ch]; }
      else if (p <= 27) { p -= 13; o = ch; }
      else if (p === 28 || p === 29) {
        this.paramOfs[ch] = s16((val - (p === 28 ? 15 : 383)) << 4);
        this._playNote(ch, this.curNote[ch] + this.paramOfs[ch]);
        return;
      } else return;
      const [base, sh, mask, inv] = this.tab.setp[p];
      let x = inv ? inv - val : val;
      x = (x << sh) & mask & 255;
      this._w(base + o, (this.reg[base + o] & ~mask) | x);
    }
    _getParam(ch, p) {
      if (p === 28) return 15;
      if (p === 29) return 383;
      let o;
      if (p <= 12) o = OP2[ch];
      else if (p <= 25) { p -= 13; o = OP1[ch]; }
      else if (p <= 27) { p -= 13; o = ch; }
      else return 0;
      const [base, sh, mask, inv] = this.tab.setp[p];
      const x = (this.reg[base + o] & mask) >> sh;
      return inv ? inv - x : x;
    }

    // ---- instrument modulation (two units per voice), 60 Hz
    _rnd(a) { this.seed = (this.seed & 1) ? ((this.seed >> 1) ^ 0xb8) : (this.seed >> 1); return (this.seed * a) >> 8; }
    _lookupVol(a, b) {
      b = (b << 24) >> 24;
      if (b === 0) return 0;
      if (b === 31) return a;
      if (a > 63 || a < -63) return ((a + 1) * b) >> 5;
      if (b < 0) return a < 0 ? T[-a * 32 - b] : -T[a * 32 - b];
      return a < 0 ? -T[-a * 32 + b] : T[a * 32 + b];
    }
    _initStuff(v, s, s11, fl, x) {
      s11.mod = 0; s11.f40 = fl & 0x40; s.loop = fl & 0x20; s11.f10 = fl & 0x10;
      s11.param = this.tab.param[fl & 15]; s.maxValue = this.tab.maxv[fl & 15];
      s.unk3 = 31; s.modWheel = s11.f40 ? (v.part.mod >> 2) : 31;
      switch (s11.param) {
        case 0: s.start = v.vol2; break;
        case 13: s.start = v.vol1; break;
        case 30: s.start = 31; s11.other.modWheel = 0; break;
        case 31: s.start = 0; s11.other.unk3 = 0; break;
        default: s.start = this._getParam(v.ch, s11.param);
      }
      s.active = 1; s.cur = 0; s.modWheelLast = 31;
      s.count = x[0] * 63;
      s.A = [x[1], x[3], x[5], x[6]];
      s.B = [x[2], x[4], 0, x[7]];
      this._setup(s);
    }
    _setup(s) {
      const f = s.active - 1, t = s.A[f];
      let e = this.tab.steps[T[(t & 0x7f) * 32 + s.unk3] & 31];
      if (t & 0x80) e = this._rnd(e);
      if (!e) e = 1;
      s.N = s.left = e;
      let h = 0;
      if (f !== 2) {
        const c = s.maxValue, g = s.start, tb = s.B[f];
        let d = this._lookupVol(c, (tb & 0x7f) - 31);
        if (tb & 0x80) d = this._rnd(d);
        h = (d + g > c) ? c - g : (d + g < 0 ? -g : d);
        h -= s.cur;
      }
      s.hi = trunc(h / e); s.dir = h < 0 ? -1 : 1; s.lo = Math.abs(h) % e; s.acc = 0;
    }
    _onTimer10(s, s11) {
      if (s.count && (s.count -= 17) <= 0) { s.active = 0; return 0; }
      let i = s.cur + s.hi, r = 0;
      s.acc += s.lo;
      if (s.acc >= s.N) { s.acc -= s.N; i += s.dir; }
      if (s.cur !== i || s.modWheel !== s.modWheelLast) {
        s.cur = i; s.modWheelLast = s.modWheel;
        const m = this._lookupVol(i, s.modWheel);
        if (m !== s11.mod) { s11.mod = m; r = 1; }
      }
      if (--s.left === 0) {
        if (++s.active > 4) { if (s.loop) { s.active = 1; r |= 2; this._setup(s); } else s.active = 0; }
        else this._setup(s);
      }
      return r;
    }
    _mcInc(v, s, s11) {
      const r = this._onTimer10(s, s11), c4 = v.part.volEff >> 2, vol = this.tab.vol;
      if (r & 1) switch (s11.param) {
        case 0: v.vol2 = (s.start + s11.mod) & 255; this._setParam(v.ch, 0, vol[Tv(v.vol2, c4)]); break;
        case 13: v.vol1 = (s.start + s11.mod) & 255; this._setParam(v.ch, 13, v.twoChan ? vol[Tv(v.vol1, c4)] : Math.min(63, v.vol1)); break;
        case 30: s11.other.modWheel = s11.mod; break;
        case 31: s11.other.unk3 = Math.max(0, Math.min(31, s11.mod)); break;
        default: this._setParam(v.ch, s11.param, s.start + s11.mod);
      }
      if ((r & 2) && s11.f10) {  // retrigger the key on each loop
        const b0 = this.reg[0xb0 + v.ch];
        this._w(0xb0 + v.ch, b0 & 0xdf); this._w(0xb0 + v.ch, b0 | 0x20);
      }
    }
    _update() {
      for (const v of this.voices) {
        if (!v.part) continue;
        if (v.dur && (v.dur -= 17) <= 0) { this._mcOff(v); return; }  // ends the whole update, as in the driver
        if (v.a.active) this._mcInc(v, v.a, v.sa);
        if (v.b.active && v.part) this._mcInc(v, v.b, v.sb);
      }
    }

    // render n samples into out (from index 0)
    render(out, n) {
      const per = OPL2.RATE / ISR_HZ;
      let done = 0;
      while (done < n) {
        if (!(this.isrLeft > 0)) { this._isr(); this.isrLeft = (this.isrLeft || 0) + per; }
        const k = Math.min(n - done, Math.max(1, Math.floor(this.isrLeft)));
        this.opl.generate(out, done, k);
        done += k; this.isrLeft -= k;
      }
    }
  }

  // ---- TIE Fighter: iMUSE engine IMUSE.ENG with the AdLib driver FM2.MDR. Same clock, tempo
  // maths and format-2 playback; but General MIDI data with a fixed instrument bank in the driver
  // (program change selects it; parts without a program change are drums), no instrument
  // modulation, a different voice allocation and volume formula, jump SysEx 7D 01.
  class TiePlayer extends Player {
    constructor(bytes, tab, opts) {
      super(bytes, tab, opts);
      // driver channel state (one per MIDI channel): priority, reserve, voices in use
      this.dc = Array.from({length: 16}, () => ({pri: 0, reserve: 1, count: 0, flag: false, vol: 127, pitch: 0}));
      for (const P of this.parts) { P.melodic = false; P.cut = false; P.held = new Set(); P.sounding = new Map(); }
      this.free = [8, 7, 6, 5, 4, 3, 2, 1, 0].map(i => this.voices[i]);  // allocation takes the tail
      this.used = [];  // newest first
    }
    _update() {}  // no modulation units, no voice duration
    _exec(e) {
      if (e.type === 'meta') return super._exec(e);
      if (e.type === 'sysex') return this._sysex(e.data);
      const P = this.parts[e.ch];
      if (this.scanning && (e.type === 0x90 || e.type === 0x80)) return;
      switch (e.type) {
        case 0x90:
          if (!e.b) return this.noteOff(e.ch, e.a);
          this.pending = this.pending.filter(p => !(p.ch === e.ch && p.note === e.a));
          return this.noteOn(P, e.a, e.b);
        case 0x80: return this.noteOff(e.ch, e.a);
        case 0xc0: P.melodic = true; P.inst = this.tab.bank[e.a & 127]; return;
        case 0xe0: P.bend = ((e.b << 7) | e.a) - 0x2000; return this._bend(P);
        case 0xb0: return this._cc(P, e.a, e.b);
      }
    }
    _volEff(P) {  // volume sent to the driver (range 0: the bend wheel swells the volume)
      let v = P.cc7 + 1;
      if (P.range === 0) {
        const bv = P.bend >> 6, d = bv >= 0 ? 127 - P.cc7 : P.cc7;
        v = P.cc7 + 1 + (((d + 1) * bv) >> 7);
      }
      return Math.max(0, Math.min(127, (128 * v * 127) >> 14));
    }
    _bend(P) {
      if (P.range === 0) return this._setVol(P);
      P.pitch = (P.range * P.bend) >> 5;  // 1/256 semitone
      if (!P.melodic) return;  // the driver ignores bends on the drum channel
      const c = this.dc[P.ch];
      c.pitch = P.pitch;
      for (const v of this.used) if (v.dc === c) this._freqT(v, v.note, c.pitch);
    }
    _setVol(P) {
      const c = this.dc[P.ch], vol = this.tab.vol;
      c.vol = this._volEff(P);
      for (const v of this.used) if (v.dc === c) {
        const o1 = OP1[v.ch], o2 = OP2[v.ch];
        this._w(0x40 + o2, (this.reg[0x40 + o2] | 0x3f) - vol[((v.car + 1) * c.vol) >> 7]);
        if (v.I[10] & 1) this._w(0x40 + o1, (this.reg[0x40 + o1] | 0x3f) - vol[((v.mod + 1) * c.vol) >> 7]);
      }
    }
    _cc(P, c, v) {
      const d = this.dc[P.ch];
      switch (c) {
        case 7: {
          const was = P.cc7; P.cc7 = v;
          if (v === 0) { P.cut = true; this._allOff(P, true); }
          else if (was === 0) P.cut = false;
          return this._setVol(P);
        }
        case 16: if (v <= 12) { P.range = v; P.bend = 0; this._bend(P); this._setVol(P); } return;
        case 17: d.reserve = v; d.flag = d.count > d.reserve; return;
        case 18: d.pri = v; return;
        case 64:
          P.sustain = v !== 0;
          if (!P.sustain) { for (const n of P.held) this._driverOff(P, n); P.held.clear(); }
          return;
        case 123: return this._allOff(P, true);
      }
    }
    _sysex(d) {
      if (d[0] !== 0x7d || d[1] !== 0x01 || d.length < 10) return;  // 7D 01: jump
      // hook 0 always jumps; hook n only when the game has set n (once for 1..127)
      if (this.scanning || (d[2] !== 0 && d[2] !== this.jumpHook)) return;
      if (d[2] >= 1 && d[2] <= 127) this.jumpHook = 0;
      const m = (d[4] << 7) | d[5], beat = d[6], tick = (d[7] << 7) | d[8];
      this._jumpT(d[3] - 1, ((Math.max(1, m) - 1) * 4 + (Math.max(1, beat) - 1)) * 480 + tick, d[9]);
    }
    _jumpT(track, target, flag) {
      const tr = this.tracks[track];
      if (!tr) return;
      if (this._repeats(track, target)) {
        this.loops++;
        if (this.opts.loops !== undefined && this.loops > this.opts.loops) { this.ended = true; return; }
      }
      if (flag === 0) {  // cut all melodic notes
        for (const P of this.parts) if (P.melodic) this._allOff(P, false);
      } else {  // notes keep sounding until their note-off in the old track
        const old = this.tracks[this.track];
        let t = this.nextEvt - this.pos;
        for (let i = this.ei; i < old.length; i++) {
          if (i > this.ei) t += old[i][0];
          const e = old[i][1];
          if ((e.type === 0x80 || (e.type === 0x90 && !e.b)) && this.parts[e.ch].sounding.has(e.a) &&
              !this.pending.some(p => p.ch === e.ch && p.note === e.a)) this.pending.push({ch: e.ch, note: e.a, left: Math.max(1, t)});
        }
        for (const P of this.parts) {
          if (P.sustain) { P.sustain = false; for (const n of P.held) this._driverOff(P, n); P.held.clear(); }
          for (const n of [...P.sounding.keys()]) if (!this.pending.some(p => p.ch === P.ch && p.note === n)) this._driverOff(P, n);
        }
      }
      for (const P of this.parts) { P.bend = 0; this._bend(P); if (P.range === 0) this._setVol(P); }
      // seek: forward from here in the same track, else from the start; tempo events apply
      let pos = 0, i = 0;
      if (track === this.track && target > this.pos) { i = this.ei; pos = this.nextEvt - (i < tr.length ? tr[i][0] : 0); }
      while (i < tr.length && pos + tr[i][0] < target) {
        pos += tr[i][0];
        const e = tr[i][1];
        if (e.type === 'meta' && e.meta === 0x51 && e.data.length === 3) this._setTempo((e.data[0] << 16) | (e.data[1] << 8) | e.data[2]);
        i++;
      }
      this.track = track; this.ei = i; this.pos = target;
      this.nextEvt = i < tr.length ? pos + tr[i][0] : target;
      this.jumped = true;
    }
    // engine level: notes of a part
    noteOn(P, note, vel) {
      if (P.cut) return;
      if (P.sounding.has(note) || P.held.has(note)) { P.held.delete(note); this._driverOff(P, note); }
      let I, c, pitch;
      if (P.melodic) { I = P.inst; c = this.dc[P.ch]; pitch = c.pitch; }
      else {
        const k = this.tab.percmap[note];
        if (k === 255 || !this.tab.bank[128 + k]) return;
        I = this.tab.bank[128 + k]; c = this.dc[9]; c.vol = this._volEff(P); pitch = this.tab.percpitch[note] >> 1;
      }
      if (!I) return;
      const v = this._alloc(c);
      if (!v) return;
      v.dc = c; v.note = note; v.I = I; v.part = P;
      P.sounding.set(note, v);
      const vol = this.tab.vol, velc = 2 * vol[vel >> 1];
      v.car = Math.min(63, (I[6] & 63) + (((((I[9] >> 2) & 31) + 1) * velc) >> 6));
      v.mod = Math.min(63, (I[1] & 63) + (((((I[4] >> 2) & 31) + 1) * velc) >> 6));
      const outCar = vol[((v.car + 1) * c.vol) >> 7], outMod = (I[10] & 1) ? vol[((v.mod + 1) * c.vol) >> 7] : v.mod;
      const o1 = OP1[v.ch], o2 = OP2[v.ch];
      this._w(0x40 + o1, 0x3f); this._w(0x40 + o2, 0x3f);
      this._w(0x20 + o1, I[0]); this._w(0x40 + o1, I[1] | 0x3f); this._w(0x60 + o1, ~I[2]); this._w(0x80 + o1, ~I[3]); this._w(0xe0 + o1, I[4]);
      this._w(0x20 + o2, I[5]); this._w(0x40 + o2, I[6] | 0x3f); this._w(0x60 + o2, ~I[7]); this._w(0x80 + o2, ~I[8]); this._w(0xe0 + o2, I[9]);
      this._w(0xc0 + v.ch, I[10]);
      this._freqT(v, note, pitch);
      this._w(0x40 + o1, (this.reg[0x40 + o1] | 0x3f) - outMod);
      this._w(0x40 + o2, (this.reg[0x40 + o2] | 0x3f) - outCar);
      this._w(0xb0 + v.ch, this.reg[0xb0 + v.ch] | 0x20);
    }
    noteOff(ch, note) {
      const P = this.parts[ch];
      if (!P.sounding.has(note)) return;
      if (P.sustain) { P.held.add(note); return; }
      this._driverOff(P, note);
    }
    _driverOff(P, note) {
      const v = P.sounding.get(note);
      P.sounding.delete(note);
      if (!v || v.part !== P || v.note !== note || !this.used.includes(v)) return;
      this._release(v);
    }
    _release(v) {
      this._w(0xb0 + v.ch, this.reg[0xb0 + v.ch] & 0xdf);
      const c = v.dc; c.count--; c.flag = c.count > c.reserve;
      this.used = this.used.filter(x => x !== v);
      this.free.unshift(v);  // freed voices go to the head of the free list
      v.part = null;
    }
    _allOff(P, all) {
      for (const n of [...P.sounding.keys()]) this._driverOff(P, n);
      if (all) P.held.clear();
    }
    _alloc(R) {
      let v = this.free.pop();
      if (!v) {
        let best = null, bc = R;
        for (const x of this.used) {
          if (x.dc.flag === bc.flag) { if (x.dc.pri <= bc.pri) { best = x; bc = x.dc; } }
          else if (x.dc.flag) { best = x; bc = x.dc; }
        }
        if (!best) return null;
        if (best.part) best.part.sounding.delete(best.note);
        this._release(best);
        v = this.free.shift();
      }
      this.used.unshift(v);
      R.count++; R.flag = R.count > R.reserve;
      return v;
    }
    _freqT(v, note, s) {
      const n = Math.max(0, Math.min(127, note + (s >> 8) - 7)), sub = (s >> 4) & 15;
      const f = this.tab.freq[Math.min(191, this.tab.note[n] + sub)];
      this._w(0xa0 + v.ch, f & 255);
      this._w(0xb0 + v.ch, (this.tab.oct[n] << 2) | (f >> 8) | (this.reg[0xb0 + v.ch] & 0x20));
    }
  }

  // render a resource until the song ends (plus a tail for the release) or opts.maxSeconds;
  // opts.loops = how many unconditional loop jumps to follow (default 1)
  function render(bytes, opts) {
    opts = Object.assign({loops: 1, maxSeconds: 600}, opts || {});
    const tab = opts.tables || global.LFD_ADLIB;
    if (!tab) throw new Error('AdLib driver tables missing (run extract.py)');
    const pl = new (tab.bank ? TiePlayer : Player)(bytes, tab, opts), rate = OPL2.RATE;
    if (opts.beat > 1 || opts.tick || opts.measure > 1 || opts.track) pl.scanTo(opts.beat || 1, opts.tick || 0, opts.measure || 1, opts.track || 0);
    const chunk = 4096, max = Math.ceil(opts.maxSeconds * rate);
    const parts = [];
    let total = 0, tail = -1;
    while (total < max) {
      const buf = new Float32Array(chunk);
      pl.render(buf, chunk);
      parts.push(buf); total += chunk;
      if (pl.ended && tail < 0) {
        tail = Math.ceil(1.5 * rate);  // let the last notes ring out
        for (const v of pl.voices) if (v.part) pl._mcOff(v);
      }
      if (tail >= 0 && (tail -= chunk) <= 0) break;
    }
    const out = new Float32Array(total);
    parts.forEach((b, i) => out.set(b, i * chunk));
    let end = out.length;
    while (end > 0 && Math.abs(out[end - 1]) < 1e-4) end--;
    return {samples: out.subarray(0, Math.min(out.length, end + 256)), rate, loops: pl.loops};
  }

  // length in seconds of one pass: follows the unconditional jumps, stops at the end of a track
  // or at the first jump to music already played
  function duration(bytes) {
    const tracks = parseTracks(bytes);
    let tr = tracks[0] || [], tempo = 500000, t = 0, pos = 0, i = 0, guard = 0, cur = 0;
    const reached = {};
    while (i < tr.length && guard++ < 100000) {
      const [d, e] = tr[i++];
      pos += d; t += d * tempo / 480 / 1e6;
      if (e.type === 'meta' && e.meta === 0x51 && e.data.length === 3) tempo = (e.data[0] << 16) | (e.data[1] << 8) | e.data[2];
      if (e.type === 'sysex' && e.data[0] === 0x7d && (e.data[1] === 0x30 || (e.data[1] === 0x01 && e.data.length >= 10))) {
        let track, target;
        if (e.data[1] === 0x30) {  // X-Wing: nibbles [hook, track, beat, tick]
          const x = nibbles(e.data, 3, 7);
          if (x[0] !== 0) continue;
          track = (x[1] << 8) | x[2]; target = (Math.max(1, (x[3] << 8) | x[4]) - 1) * 480 + ((x[5] << 8) | x[6]);
        } else {  // TIE Fighter: hook, track (1-based), measure, beat, tick
          const d = e.data;
          if (d[2] !== 0) continue;
          track = d[3] - 1; target = ((Math.max(1, (d[4] << 7) | d[5]) - 1) * 4 + Math.max(1, d[6]) - 1) * 480 + ((d[7] << 7) | d[8]);
        }
        reached[cur] = Math.max(reached[cur] || 0, pos);
        if (!tracks[track] || (reached[track] !== undefined && target <= reached[track])) break;
        if (tracks[track] !== tr) { tr = tracks[track]; cur = track; }
        let p = 0, k = 0;  // skip to the target
        while (k < tr.length && p + tr[k][0] < target) { p += tr[k][0]; k++; }
        i = k; pos = target;
        if (k < tr.length) { const rest = p + tr[k][0] - target; tr = tr.slice(); tr[k] = [rest, tr[k][1]]; }
      }
    }
    return t;
  }

  function b64(s) {
    const bin = atob(s), u = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
    return u;
  }

  function toBuffer(actx, bytes, opts) {
    const r = render(bytes, opts);
    const buf = actx.createBuffer(1, Math.max(1, r.samples.length), r.rate);
    buf.copyToChannel(r.samples, 0);
    return buf;
  }

  global.IMUSE = {parseTracks, Player, TiePlayer, render, toBuffer, duration, b64};
})(typeof window !== 'undefined' ? window : globalThis);
