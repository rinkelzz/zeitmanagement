// Schlanker PDF-Text-Auszug ohne fremde Pakete.
//
// Reicht für „normale“ erzeugte PDFs (z. B. ReportLab, Word-Export mit Standardschriften): Streams mit FlateDecode,
// ASCII85Decode oder ASCIIHexDecode, Text aus Tj/TJ/'/" mit WinAnsi-Kodierung, Zeilenumbrüche aus Td/TD/T*/Tm.
// Schriften mit eigener Kodierung (CID/Identity-H, z. B. eingebettete Unicode-Fonts) liefern ggf. keinen lesbaren Text –
// dann gibt extract() einen leeren Text zurück und der Aufrufer meldet „nicht lesbar“.
"use strict";

const zlib = require("zlib");

// WinAnsi 0x80–0x9F (der Rest ist Latin-1)
const WIN = { 0x80: "€", 0x82: "‚", 0x83: "ƒ", 0x84: "„", 0x85: "…", 0x86: "†", 0x87: "‡", 0x88: "ˆ", 0x89: "‰", 0x8a: "Š",
  0x8b: "‹", 0x8c: "Œ", 0x8e: "Ž", 0x91: "‘", 0x92: "’", 0x93: "“", 0x94: "”", 0x95: "•", 0x96: "–", 0x97: "—", 0x98: "˜",
  0x99: "™", 0x9a: "š", 0x9b: "›", 0x9c: "œ", 0x9e: "ž", 0x9f: "Ÿ" };

function winAnsi(bytes) {
  let s = "";
  for (const b of bytes) s += WIN[b] || String.fromCharCode(b);
  return s;
}

function ascii85(buf) {
  let s = buf.toString("latin1").replace(/\s+/g, "");
  if (s.startsWith("<~")) s = s.slice(2);
  const end = s.indexOf("~>");
  if (end >= 0) s = s.slice(0, end);
  const out = [];
  let group = [];
  for (const ch of s) {
    if (ch === "z" && group.length === 0) { out.push(0, 0, 0, 0); continue; }
    const c = ch.charCodeAt(0) - 33;
    if (c < 0 || c > 84) continue;
    group.push(c);
    if (group.length === 5) {
      let v = 0;
      for (const g of group) v = v * 85 + g;
      out.push((v >>> 24) & 255, (v >>> 16) & 255, (v >>> 8) & 255, v & 255);
      group = [];
    }
  }
  if (group.length) {
    const n = group.length;
    while (group.length < 5) group.push(84);
    let v = 0;
    for (const g of group) v = v * 85 + g;
    const bytes = [(v >>> 24) & 255, (v >>> 16) & 255, (v >>> 8) & 255, v & 255];
    out.push(...bytes.slice(0, n - 1));
  }
  return Buffer.from(out);
}

function asciiHex(buf) {
  let s = buf.toString("latin1").replace(/[^0-9a-fA-F]/g, "");
  if (s.length % 2) s += "0";
  return Buffer.from(s, "hex");
}

function decodeStream(dict, raw) {
  const m = /\/Filter\s*(\[[^\]]*\]|\/\w+)/.exec(dict);
  const filters = m ? (m[1].match(/\/\w+/g) || []).map(f => f.slice(1)) : [];
  let data = raw;
  for (const f of filters) {
    if (f === "FlateDecode" || f === "Fl") {
      try { data = zlib.inflateSync(data); } catch (e) {
        try { data = zlib.inflateRawSync(data.subarray(2)); } catch (e2) { return null; }
      }
    } else if (f === "ASCII85Decode" || f === "A85") data = ascii85(data);
    else if (f === "ASCIIHexDecode" || f === "AHx") data = asciiHex(data);
    else return null;  // Bilder (DCT usw.) und Unbekanntes überspringen
  }
  return data;
}

// Literal-String „( … )“ ab Position i (zeigt auf „(“) → [Bytes, neue Position]
function readLiteral(s, i) {
  const bytes = [];
  let depth = 1;
  i++;
  while (i < s.length && depth > 0) {
    const c = s.charCodeAt(i);
    if (c === 0x5c) {  // Backslash
      const n = s[i + 1];
      const map = { n: 10, r: 13, t: 9, b: 8, f: 12, "(": 40, ")": 41, "\\": 92 };
      if (n in map) { bytes.push(map[n]); i += 2; continue; }
      if (/[0-7]/.test(n)) {
        let oct = "";
        let j = i + 1;
        while (j < s.length && oct.length < 3 && /[0-7]/.test(s[j])) oct += s[j++];
        bytes.push(parseInt(oct, 8) & 255);
        i = j;
        continue;
      }
      if (n === "\r" || n === "\n") { i += 2; if (n === "\r" && s[i] === "\n") i++; continue; }
      i++;
      continue;
    }
    if (c === 0x28) depth++;
    if (c === 0x29) { depth--; if (depth === 0) { i++; break; } }
    bytes.push(c & 255);
    i++;
  }
  return [bytes, i];
}

function textFromContent(content) {
  const s = content.toString("latin1");
  let out = "";
  let line = "";
  const flush = () => { if (line.trim()) out += line.replace(/\s+$/, "") + "\n"; line = ""; };
  let i = 0;
  let pending = [];  // Strings seit dem letzten Operator
  let nums = [];     // Zahlen seit dem letzten Operator
  let y = null;      // aktuelle Zeilenhöhe – gleiche Höhe = gleiche Zeile (Tabellenzellen nebeneinander)
  let brk = false;   // T* gesehen: neue Zeile, außer die nächste Position liegt auf gleicher Höhe (Tabellenzelle)
  const moveTo = (newY, relative) => {
    const target = relative ? (y === null ? 0 : y) + newY : newY;
    if (y === null || Math.abs(target - y) > 0.5) flush(); else if (line) line += " · ";
    y = target;
    brk = false;
  };
  let inArray = false;
  let arrayParts = [];
  while (i < s.length) {
    const ch = s[i];
    if (ch === "(") {
      const [bytes, j] = readLiteral(s, i);
      (inArray ? arrayParts : pending).push(winAnsi(bytes));
      i = j;
      continue;
    }
    if (ch === "<" && s[i + 1] !== "<") {
      const j = s.indexOf(">", i);
      if (j < 0) break;
      const str = winAnsi(asciiHex(Buffer.from(s.slice(i + 1, j), "latin1")));
      (inArray ? arrayParts : pending).push(str);
      i = j + 1;
      continue;
    }
    if (ch === "[") { inArray = true; arrayParts = []; i++; continue; }
    if (ch === "]") {
      inArray = false;
      pending.push(arrayParts.join(""));
      i++;
      continue;
    }
    if (inArray) {
      // Große negative Abstände in TJ-Arrays sind Wortabstände
      const m = /^-?\d+(\.\d+)?/.exec(s.slice(i, i + 12));
      if (m) { if (parseFloat(m[0]) < -200) arrayParts.push(" "); i += m[0].length; continue; }
      i++;
      continue;
    }
    if (/[A-Za-z'"*]/.test(ch)) {
      const m = /^[A-Za-z'"*]+/.exec(s.slice(i, i + 4));
      const op = m[0];
      if (op === "Tj" || op === "TJ") { if (brk) { flush(); brk = false; } line += pending.join(""); }
      else if (op === "'" || op === "\"") { flush(); line += pending.join(""); }
      else if ((op === "Td" || op === "TD") && nums.length >= 2) moveTo(nums[nums.length - 1], true);
      else if (op === "Tm" && nums.length >= 6) moveTo(nums[nums.length - 1], false);
      else if (op === "T*") { brk = true; }
      pending = [];
      nums = [];
      i += op.length;
      continue;
    }
    if (ch === "%") { const j = s.indexOf("\n", i); i = j < 0 ? s.length : j + 1; continue; }
    const num = /^-?(\d+\.?\d*|\.\d+)/.exec(s.slice(i, i + 20));
    if (num && (i === 0 || /[\s\[\]()<>\/]/.test(s[i - 1]))) { nums.push(parseFloat(num[0])); i += num[0].length; continue; }
    i++;
  }
  flush();
  return out;
}

// Ganze Datei → Text (leer, wenn nichts Lesbares gefunden)
function extract(buf) {
  const s = buf.toString("latin1");
  const texts = [];
  const re = /(\d+)\s+(\d+)\s+obj\b([\s\S]*?)\bstream\r?\n/g;
  let m;
  while ((m = re.exec(s))) {
    const dict = m[3];
    if (/\/Subtype\s*\/(Image|XML)|\/Type\s*\/(XRef|ObjStm|Metadata)|\/Length1|\/FontFile/.test(dict)) continue;
    const start = m.index + m[0].length;
    const lenMatch = /\/Length\s+(\d+)(?!\s+\d+\s+R)/.exec(dict);
    let end = lenMatch ? start + parseInt(lenMatch[1], 10) : s.indexOf("endstream", start);
    if (end < start || end > s.length) end = s.indexOf("endstream", start);
    if (end < 0) break;
    const data = decodeStream(dict, buf.subarray(start, end));
    re.lastIndex = end;
    if (!data) continue;
    const t = textFromContent(data);
    if (t.trim()) texts.push(t);
  }
  const text = texts.join("\n").replace(/[^\S\n]+/g, " ").replace(/\n{3,}/g, "\n\n").trim();
  // Nur „lesbar“, wenn genug normale Zeichen drin sind (sonst z. B. CID-Glyphnummern)
  const letters = (text.match(/[A-Za-zÄÖÜäöüß0-9]/g) || []).length;
  return letters >= Math.max(10, text.length * 0.4) ? text : "";
}

module.exports = { extract, ascii85, textFromContent };
