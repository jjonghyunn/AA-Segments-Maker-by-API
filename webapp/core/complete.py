# complete.py
# 2026-12-30  Jonghyun Park w/ Claude
"""정의 글 칸(key 가 se_q_ 로 시작하는 text_area)의 자동완성. 치는 대로 후보가 뜨고 Tab 으로 넣는다.

설치할 것 없이 화면에 스크립트 하나만 붙인다. 후보는 core/segdsl.py 의 연산자, 변수 이름 + 지금 세그가 쓰는 변수.
"""
from __future__ import annotations

import json
from collections.abc import Iterable

import streamlit as st

from . import segdsl

AREA = '[class*="st-key-se_q_"] textarea'      # 자동완성을 붙일 글 칸
MAX_ROWS = 9                                   # 한 번에 보여 줄 후보 수
OPS_FIRST = ["contains", "contains-any-of", "starts-with", "=", "in", "exists"]      # 후보에서 먼저 보일 것
JOINS = ["AND", "OR", "THEN"]
SCOPES = ["hit", "visit", "visitor"]


def words(used: Iterable[str]) -> dict:
    """화면에 넘길 후보. [보이는 글, 넣을 글, 커서를 뒤에서 몇 칸 앞에 둘지]"""
    ops = OPS_FIRST + [o for o in segdsl.OPS.values() if o not in OPS_FIRST]

    def op(o: str) -> list:
        f = segdsl.FUNCS[o]
        if f in segdsl.BARE_FUNCS:
            return [o, o, 0]
        if f in segdsl.LIST_FUNCS:
            return [o, f'{o} [""]', 2]
        return [o, f"{o} ", 0] if f in segdsl.NUM_FUNCS else [o, f'{o} ""', 1]
    names = list(dict.fromkeys([*used, *segdsl.ALIASES]))
    return {"ops": [op(o) for o in ops], "vars": [[v, v + " ", 0] for v in names],
            "joins": [[j, j + " ", 0] for j in JOINS],
            "starts": [["NOT", "NOT ", 0], *[[s, f"{s}(  )", 2] for s in SCOPES]],
            "limits": [["WITHIN", "WITHIN 1 page", 0], ["AFTER", "AFTER 1 page", 0]]}


JS = r"""<script>
(function () {
  const W = __WORDS__, AREA = '__AREA__', MAX = __MAX__;
  if (window.__segComplete) window.__segComplete.off();
  let box = null, rows = [], at = 0, ta = null, from = 0, leave = false;
  const OPS = new Set(W.ops.map(o => o[0].toLowerCase()).concat(['equals', 'equals-any-of', 'not-in', '!=', '<>']));
  const BARE = new Set(['exists', 'not-exists', 'event-exists', 'not-event-exists']);
  const isArea = t => t && t.matches && t.matches(AREA);

  function close() { if (box) box.remove(); box = null; rows = []; }

  function inQuote(s) {                                   // 커서가 따옴표 값 안이면 후보를 띄우지 않는다
    const line = s.slice(s.lastIndexOf('\n') + 1).replace(/\\./g, '');
    return (line.match(/"/g) || []).length % 2 === 1;
  }
  function find(t, all) {
    const s = t.value.slice(0, t.selectionStart), next = t.value.slice(t.selectionStart);
    if (t.selectionStart !== t.selectionEnd || inQuote(s) || /^[\w-]/.test(next)) return [];
    const w = s.match(/[\w-]*$/)[0], before = s.slice(0, s.length - w.length);
    if (!w && !all) return [];
    from = before.length;
    const prev = (before.trimEnd().match(/("|\)|\]|\}|[^\s()\[\]{}"',]+|[(\[,'])$/) || [''])[0], p = prev.toLowerCase();
    let pool;
    if (!prev || prev === '(' || ['and', 'or', 'not'].includes(p)) pool = [...W.vars, ...W.starts];
    else if (p === 'then') pool = [...W.limits, ...W.vars, ...W.starts];
    else if (['"', ')', ']', '}'].includes(prev) || BARE.has(p) || /^\d+$/.test(p)) pool = W.joins;
    else if (OPS.has(p) || ['[', ',', "'"].includes(prev)) return [];
    else pool = W.ops;
    const q = w.toLowerCase(), low = x => x[0].toLowerCase();
    const pick = l => [...l.filter(x => low(x).startsWith(q)), ...l.filter(x => q.length > 1 && !low(x).startsWith(q) && low(x).includes(q))];
    let out = pick(pool);
    if (!out.length && w) out = pick([...W.ops, ...W.joins, ...W.vars, ...W.starts]);
    if (!all && out.length && low(out[0]) === q) return [];   // 다 친 낱말이면 방해하지 않는다
    return out.slice(0, MAX);
  }
  function caret(t) {                                     // 커서의 화면 위치: 같은 모양의 숨은 상자로 잰다
    const m = document.createElement('div'), c = getComputedStyle(t), r = t.getBoundingClientRect();
    for (const k of ['fontFamily', 'fontSize', 'fontWeight', 'lineHeight', 'letterSpacing', 'paddingTop', 'paddingLeft', 'paddingRight',
      'borderTopWidth', 'borderLeftWidth', 'tabSize']) m.style[k] = c[k];
    m.style.cssText += ';position:fixed;visibility:hidden;white-space:pre-wrap;overflow-wrap:break-word;box-sizing:border-box;top:0;left:0;width:' + t.clientWidth + 'px';
    m.textContent = t.value.slice(0, from);
    const e = document.createElement('span'); e.textContent = '.'; m.appendChild(e); document.body.appendChild(m);
    const p = { x: r.left + e.offsetLeft, y: r.top + e.offsetTop - t.scrollTop, h: e.offsetHeight };
    m.remove(); return p;
  }
  function draw() {
    const c = getComputedStyle(ta), p = caret(ta);
    let bg = 'rgb(255,255,255)';
    for (let n = ta; n; n = n.parentElement) { const b = getComputedStyle(n).backgroundColor; if (!/, 0\)$|transparent/.test(b)) { bg = b; break; } }
    if (!box) { box = document.createElement('div'); box.id = 'seg-complete'; document.body.appendChild(box); }
    box.style.cssText = 'position:fixed;z-index:1000000;min-width:210px;padding:4px;border-radius:8px;border:1px solid rgba(128,128,128,.45);' +
      'box-shadow:0 6px 20px rgba(0,0,0,.22);background:' + bg + ';color:' + c.color + ';font:' + c.fontSize + ' ' + c.fontFamily;
    box.innerHTML = '';
    rows.forEach((r, i) => {
      const d = document.createElement('div'); d.textContent = r[0];
      d.style.cssText = 'padding:2px 8px;border-radius:5px;cursor:pointer;' + (i === at ? 'background:rgba(99,102,241,.28);font-weight:700' : '');
      d.addEventListener('mousedown', e => { e.preventDefault(); at = i; put(); });
      box.appendChild(d);
    });
    const h = document.createElement('div'); h.textContent = 'Tab 넣기   ↑↓ 고르기   Esc 닫기';
    h.style.cssText = 'padding:3px 8px 1px;font-size:11px;opacity:.6'; box.appendChild(h);
    const up = p.y + p.h + box.offsetHeight > innerHeight;
    box.style.left = Math.max(4, Math.min(p.x, innerWidth - box.offsetWidth - 8)) + 'px';
    box.style.top = (up ? p.y - box.offsetHeight - 2 : p.y + p.h + 2) + 'px';
  }
  function show(t, all) {
    const r = find(t, all);
    if (!r.length) { close(); return false; }
    ta = t; rows = r; at = 0; draw(); return true;
  }
  function type(t, a, b, text) {                          // 실행 취소(Ctrl+Z)가 되도록 브라우저 입력으로 넣는다
    t.focus(); t.setSelectionRange(a, b);
    if (!document.execCommand('insertText', false, text)) {
      const v = t.value.slice(0, a) + text + t.value.slice(b);
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(t, v);
      t.dispatchEvent(new Event('input', { bubbles: true })); t.setSelectionRange(a + text.length, a + text.length);
    }
  }
  function put() {
    const t = ta, r = rows[at], end = t.selectionStart, next = t.value.slice(end);
    const has = /^\s*["\[(\d]/.test(next) && r[1] !== r[0];     // 뒤에 값이나 괄호가 이미 있으면 낱말만 바꾼다
    let text = has ? r[0] : r[1];
    if (text.endsWith(' ') && next.startsWith(' ')) text = text.trimEnd();
    close(); type(t, from, end, text); close();
    if (!has && r[2]) t.setSelectionRange(t.selectionStart - r[2], t.selectionStart - r[2]);
  }
  function key(e) {
    if (!isArea(e.target) || e.isComposing) return;
    if (box && e.target === ta) {
      const move = { ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (move) { at = (at + move + rows.length) % rows.length; draw(); }
      else if (e.key === 'Tab' && !e.shiftKey) put();
      else if (e.key === 'Escape') { close(); leave = true; }
      else { if (e.key === 'Enter' || e.key.startsWith('Arrow')) close(); return; }
      e.preventDefault(); e.stopPropagation(); return;
    }
    if (e.key === 'Escape') { leave = true; return; }
    if (e.key === 'Tab' && !e.shiftKey && !e.ctrlKey && !e.altKey && !leave) {      // Esc 다음의 Tab 은 원래대로 다음 칸으로
      e.preventDefault(); e.stopPropagation();
      if (!show(e.target, true)) type(e.target, e.target.selectionStart, e.target.selectionEnd, '  ');
      return;
    }
    leave = false;
  }
  function input(e) {
    if (!isArea(e.target)) return;
    if (e.inputType && e.inputType.startsWith('insertText') || (box && e.inputType === 'deleteContentBackward')) show(e.target, false); else close();
  }
  function away(e) { if (box && !box.contains(e.target)) close(); }
  const L = [['keydown', key], ['input', input], ['mousedown', away], ['scroll', away], ['focusout', close]];
  L.forEach(([n, f]) => document.addEventListener(n, f, true));
  window.__segComplete = { off() { close(); L.forEach(([n, f]) => document.removeEventListener(n, f, true)); } };
})();
</script>"""


def attach(used: Iterable[str] = ()) -> None:
    """used: 지금 세그가 쓰는 변수 (후보 맨 앞에 나온다)"""
    data = json.dumps(words(used), ensure_ascii=False).replace("<", "\\u003c")
    st.html(JS.replace("__WORDS__", data).replace("__AREA__", AREA).replace("__MAX__", str(MAX_ROWS)), unsafe_allow_javascript=True)
