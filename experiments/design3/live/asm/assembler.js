// SPDX-License-Identifier: Apache-2.0
// A bounded, origin-zero PIO v0 assembler. No browser or Node dependencies.
const labAsm = (() => {
  "use strict";

  const reserved = new Set((
    "jmp wait in out push pull mov irq set nop public opt optional side side_set sideset " +
    "gpio pin pins x y osre null pindirs exec pc isr osr status block noblock iffull " +
    "ifempty rel clear nowait one zero jmppin next prev tx rx txrx txput txget putget " +
    "rp2040 rp2350 rxfifo txfifo left right auto manual"
  ).split(" "));
  const sources = ["pins", "x", "y", "null", null, "status", "isr", "osr"];
  const outTo = ["pins", "x", "y", "null", "pindirs", "pc", "isr", "exec"];
  const movTo = ["pins", "x", "y", null, "exec", "pc", "isr", "osr"];
  const setTo = ["pins", "x", "y", null, "pindirs"];

  function fail(line, message) {
    const error = new Error("line " + line + ": " + message);
    error.line = line;
    throw error;
  }

  // Keep block comment boundaries separate from tokens and preserve source lines.
  function scan(source) {
    if (typeof source !== "string") fail(1, "expected PIO source text");
    if (source.length > 16384) fail(1, "source exceeds 16384 characters");
    const lines = source.split(/\r\n?|\n/);
    if (lines.length > 512) fail(513, "source exceeds 512 lines");
    const pattern = /[ \t]+|\/\*|\/\/|;|\.?[a-z_]\w*|0x[0-9a-f]+|0b[01]+|\d+|::|!=|--|[:,!~+*\-()[\]]/iy;
    const rows = [];
    let block = 0;
    for (let line = 1; line <= lines.length; ++line) {
      const text = lines[line - 1], tokens = [];
      for (let i = 0; i < text.length;) {
        if (block) {
          const end = text.indexOf("*/", i);
          if (end < 0) break;
          block = 0;
          i = end + 2;
          continue;
        }
        pattern.lastIndex = i;
        const found = pattern.exec(text);
        if (!found) fail(line, "unexpected character at column " + (i + 1));
        const token = found[0];
        i = pattern.lastIndex;
        if (token === "//" || token === ";") break;
        if (token === "/*") { block = line; continue; }
        if (/^[ \t]/.test(token)) continue;
        if (tokens.length === 128) fail(line, "too many tokens on one line");
        const lower = token.toLowerCase();
        tokens.push(lower[0] === "." || reserved.has(lower) ? lower : token);
      }
      if (tokens.length) rows.push({line, tokens});
    }
    if (block) fail(block, "unterminated block comment");
    return rows;
  }

  class Row {
    constructor(line, tokens, resolve) {
      this.line = line;
      this.tokens = tokens;
      this.index = 0;
      this.resolve = resolve;
    }
    error(message) { fail(this.line, message); }
    peek() { return this.tokens[this.index]; }
    take() {
      if (!this.peek()) this.error("unexpected end of line");
      return this.tokens[this.index++];
    }
    accept(word) {
      if (this.peek() !== word) return false;
      ++this.index;
      return true;
    }
    need(word) { if (!this.accept(word)) this.error("expected '" + word + "'"); }
    finish() { if (this.peek()) this.error("unexpected token '" + this.peek() + "'"); }
    id() {
      const word = this.take();
      if (!/^[a-z_]\w*$/i.test(word)) this.error("expected an identifier");
      if (reserved.has(word)) this.error("'" + word + "' is reserved");
      return word;
    }
    field(names) {
      const value = names.indexOf(this.take());
      if (value < 0) this.error("expected " + names.filter(Boolean).join(", "));
      return value;
    }
    range(n, lo, hi, label) {
      if (!Number.isSafeInteger(n) || n < lo || n > hi)
        this.error(label + " must be in " + lo + ".." + hi);
      return n;
    }
    value(depth = 0) {
      if (depth > 32) this.error("expression is too deeply nested");
      if (this.accept("(")) {
        const n = this.sum(depth + 1);
        this.need(")");
        return n;
      }
      if (this.accept("one")) return 1;
      if (this.accept("zero")) return 0;
      if (/^\d/.test(this.peek())) return this.range(Number(this.take()), 0, 0x7fffffff, "integer");
      return this.resolve(this.id(), this.line, depth + 1);
    }
    sum(depth = 0) {
      const sign = this.accept("-") ? -1 : 1;
      let n = sign * this.value(depth);
      while (this.peek() === "+" || this.peek() === "-") {
        const op = this.take();
        const b = this.value(depth);
        n = this.range(op === "+" ? n + b : n - b, -0x7fffffff, 0x7fffffff, "integer");
      }
      return n;
    }
    number(label, max, min = 0) { return this.range(this.value(), min, max, label); }
    irq() { return this.number("IRQ number", 7) | (this.accept("rel") ? 16 : 0); }
  }

  function branch(r) {
    if (r.accept("!")) return [1, 3, 7][r.field(["x", "y", "osre"])];
    if (r.accept("x")) {
      if (r.accept("!=")) { r.need("y"); return 5; }
      r.need("--");
      return 2;
    }
    if (r.accept("y")) { r.need("--"); return 4; }
    return r.accept("pin") ? 6 : 0;
  }

  function instruction(r, length) {
    const op = r.take();
    switch (op) {
      case "nop": return 0xa042;
      case "jmp": {
        const cond = branch(r);
        if (cond) r.accept(",");
        return (cond << 5) | r.range(r.sum(), 0, length - 1, "jump target");
      }
      case "wait": {
        const names = ["gpio", "pin", "irq"];
        const polarity = names.includes(r.peek()) ? 1 : r.number("wait polarity", 1);
        const from = r.field(names);
        r.accept(",");
        return 0x2000 | (polarity << 7) | (from << 5) |
          (from === 2 ? r.irq() : r.number("pin number", 31));
      }
      case "in":
      case "out": {
        const port = r.field(op === "in" ? sources : outTo);
        r.accept(",");
        const count = r.number("shift count", 32, 1);
        return (op === "in" ? 0x4000 : 0x6000) | (port << 5) | (count === 32 ? 0 : count);
      }
      case "push":
      case "pull": {
        const pull = op === "pull";
        const conditional = r.accept(pull ? "ifempty" : "iffull");
        const blocking = !r.accept("noblock");
        if (blocking) r.accept("block");
        return 0x8000 | (pull ? 128 : 0) | (conditional ? 64 : 0) | (blocking ? 32 : 0);
      }
      case "mov": {
        const to = r.field(movTo);
        r.accept(",");
        const transform = r.accept("::") ? 16 : r.accept("!") || r.accept("~") ? 8 : 0;
        return 0xa000 | (to << 5) | transform | r.field(sources);
      }
      case "irq": {
        let mode = 0;
        if (r.accept("clear")) mode = 64;
        else if (r.accept("wait")) mode = 32;
        else if (!r.accept("nowait")) r.accept("set");
        return 0xc000 | mode | r.irq();
      }
      case "set": {
        const to = r.field(setTo);
        r.accept(",");
        return 0xe000 | (to << 5) | r.number("SET value", 31);
      }
      default: r.error("unknown instruction '" + op + "'");
    }
  }

  function encode(r, length, count, optional) {
    const delayBits = 5 - count - Number(optional);
    const raw = r.accept(".word");
    let word = raw ? r.number(".word", 65535) : instruction(r, length);
    let side = false, delay = false;
    while (!raw && r.peek()) {
      if (r.accept("side") || r.accept("sideset") || r.accept("side_set")) {
        if (!count) r.error("side requires a .side_set declaration");
        if (side) r.error("duplicate side value");
        side = true;
        word |= r.number("side value", (1 << count) - 1) << (delayBits + 8);
        if (optional) word |= 0x1000;
      } else if (r.accept("[")) {
        if (delay) r.error("duplicate delay");
        delay = true;
        word |= r.range(r.sum(), 0, (1 << delayBits) - 1, "delay") << 8;
        r.need("]");
      } else break;
    }
    r.finish();
    if (count && !optional && !side) r.error("this program requires side on every instruction");
    return word;
  }

  function assemble(source) {
    const symbols = new Map(), code = [];
    let name, programLine, side, wrap, wrapTarget, targetLine;

    function define(r, key, value) {
      if (symbols.has(key)) r.error("duplicate symbol '" + key + "'");
      if (symbols.size >= 128) r.error("too many symbols");
      symbols.set(key, value);
    }

    function resolve(key, line, depth) {
      const item = symbols.get(key);
      if (item === undefined) fail(line, "unknown symbol '" + key + "'");
      if (typeof item === "number") return item;
      if (item.busy) fail(line, "circular definition of '" + key + "'");
      item.busy = true;
      const value = item.sum(depth);
      item.finish();
      symbols.set(key, value);
      return value;
    }

    // Bind labels first. Fields are encoded only after the final length is known.
    for (const {line, tokens} of scan(source)) {
      const r = new Row(line, tokens, resolve);
      if (r.accept(".program")) {
        if (name) r.error("only one .program is allowed");
        name = r.id();
        programLine = line;
      } else if (r.accept(".define")) {
        if (!r.accept("public")) r.accept("*");
        define(r, r.id(), r);
        continue;
      } else {
        if (!name) r.error("expected .program before this line");
        if (r.peek() === "public" || r.peek() === "*" || tokens[1] === ":") {
          if (!r.accept("public")) r.accept("*");
          const label = r.id();
          r.need(":");
          define(r, label, code.length);
          if (!r.peek()) continue;
          if (r.peek()[0] === ".") r.error("place the directive on its own line");
        }
        if (r.accept(".side_set")) {
          if (side || code.length) r.error("declare .side_set once before instructions");
          side = r;
          continue;
        }
        if (r.accept(".wrap_target")) {
          if (wrapTarget !== undefined) r.error("duplicate .wrap_target");
          wrapTarget = code.length;
          targetLine = line;
        } else if (r.accept(".wrap")) {
          if (wrap !== undefined) r.error("duplicate .wrap");
          if (!code.length) r.error(".wrap must follow an instruction");
          wrap = code.length - 1;
        } else {
          if (r.peek()[0] === "." && r.peek() !== ".word") r.error("unsupported directive " + r.peek());
          if (code.length === 32) r.error("a program may contain at most 32 words");
          code.push(r);
          continue;
        }
      }
      r.finish();
    }

    if (!name) fail(1, "expected .program and a name");
    if (!code.length) fail(programLine, "the program contains no instructions");
    if (wrapTarget === code.length) fail(targetLine, ".wrap_target must precede an instruction");
    for (const key of symbols.keys()) resolve(key, programLine, 0);
    let sideCount = 0, sideOptional = false, sidePindirs = false;
    if (side) {
      sideCount = side.number("side-set width", 5, 1);
      sideOptional = side.accept("opt") || side.accept("optional");
      sidePindirs = side.accept("pindirs");
      side.finish();
      if (sideOptional && sideCount === 5) side.error("optional side-set uses at most four data bits");
    }
    const words = code.map(r => encode(r, code.length, sideCount, sideOptional));
    return {name, words, wrapTarget: wrapTarget ?? 0, wrap: wrap ?? code.length - 1,
            sideCount, sideOptional, sidePindirs};
  }

  return Object.freeze({assemble});
})();

if (typeof module !== "undefined" && module.exports) module.exports = labAsm;
