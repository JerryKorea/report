"""시안 검토 화면: 내용 JSON → 시안(HTML) → 브라우저에서 의견·직접 수정·마감 → Claude에게 전달.

한글 파일을 만들기 전에 내용과 구성을 확인하는 단계다.
실제 한글(HWPX) 조판과 글꼴·줄바꿈·쪽수가 다를 수 있다(화면 위에 늘 표시된다).

사용법:
    python draft.py <작업폴더/시안/내용.json> [--no-serve] [--no-open] [--timeout 분]

    - 같은 폴더에 `시안_v1.html`, `시안_v2.html` … 을 만든다. 판마다 내용 사본을 `.기록/v1.json` … 에 남긴다.
    - 기본으로 이 PC 안에서만 열리는 주소(http://127.0.0.1:포트)로 검토 화면을 띄우고 브라우저를 연 뒤 기다린다.
      사용자가 [피드백 전송]이나 [확정]을 누르면 결과를 출력하고 끝난다.
      **Claude Code에서는 이 명령을 백그라운드로 실행**하면, 끝나는 순간 Claude가 깨어나 결과를 받는다.
    - --no-serve: 화면만 만들고 끝낸다(검사 결과만 볼 때). --no-open: 브라우저를 열지 않는다.
    - --timeout: 기다릴 시간(분, 기본 180). 지나면 {"event": "timeout"}.
    - 추가 설치 없음(Python 3 표준 라이브러리만).

검토 화면에서 사용자가 하는 일
    - 의견: 블록마다 고칠 점을 적는다 → Claude가 반영한다.
    - 직접 수정: 시안 글자를 직접 고친다 → **이 스크립트가 내용.json에 바로 반영하고 그 블록을 마감한다.**
    - 마감: 마음에 드는 블록을 잠근다. 마감 블록은 Claude가 바꾸면 안 된다.
      다음 판을 만들 때 마감 블록이 한 글자라도 바뀌어 있으면 이 스크립트가 원래대로 되돌리고 경고한다.

마감·식별
    - 블록마다 "id"(b1, b2 …)가 붙는다(없으면 자동으로 붙여 내용.json에 저장). **Claude는 id를 지우거나 바꾸지 않는다.**
      새 블록을 넣을 때는 id 없이 넣으면 새 id가 붙는다.
    - 최상위 "locked": ["title", "b3", …] 가 마감 목록이다("title"은 제목·소속).
    - 마감 블록의 원본은 `.기록/마감.json`에 보관한다.

출력:
    첫 줄: 시안 주소: http://127.0.0.1:포트/   (서버를 띄울 때)
    마지막 줄(JSON):
    {"ok": true, "event": "feedback" | "confirm" | "built" | "timeout",
     "html": "...시안_v2.html", "version": 2, "blocks": 14, "unfilled": 3,
     "warnings": [...],            # 요일·물결표·끝맺음, 마감 블록을 되돌린 기록
     "changed": ["b4", "b9"],      # 지난 판과 달라진 블록
     "comments": [{"block": 9, "id": "b9", "label": "9번 · 표: 구분·일정·내용", "text": "…"}],
     "overall": "…",
     "edited": [{"block": 4, "id": "b4", "path": "b4.items.2", "text": "…"}],   # 이미 내용.json에 반영됨
     "locked": ["title", "b4"], "unlocked": []}

내용 JSON 형식:
    {
      "type": "계획안",
      "title": "2026학년도 교복데이 운영 계획(안)",
      "org": "○○중학교 학생안전부",
      "year": 2026,                           # 연도 없는 날짜(12. 7.(월))의 요일 검사용
      "locked": [],                           # 마감 목록(화면에서 정함)
      "blocks": [
        {"id": "b1", "chapter": "목적"},        # Ⅰ 상자 (번호 자동)
        {"id": "b2", "items": ["…함양", "…"], "style": "circle"},   # ❍ 목록
        {"chapter": "세부 추진 계획"},
        {"section": "운영 개요"},               # 1 상자 (장마다 1부터)
        {"items": ["행 사 명: …", "일　　시: …", "- 하위 항목", "※ 참고"]},  # ◦ 목록, "- "는 한 단계 아래, "※"는 참고
        {"table": {"head": ["구분", "일정", "내용"], "rows": [["…", "…", "줄1\\n줄2"]],
                   "widths": [1, 1.6, 2.4], "align": ["c", "c", "l"], "caption": "(단위: 원)"}},
        {"note": "참고 사항"},
        {"text": "문단"},
        {"pagebreak": true},
        {"items": ["…"], "proposed": true},    # Claude가 제안한 내용이면 "제안" 표시
        {"attach": ["포스터 1부"]}              # 붙임 … 끝. (붙임이 없으면 마지막 항목 끝에 "  끝.")
      ]
    }

    번호: blocks 순서대로 1부터(장·절 상자 포함). 맨 위 제목은 "제목".
    표의 head(열 이름·순서)는 바탕 문서의 표와 똑같이 쓴다. 다르면 한글 파일로 옮길 수 없다.
"""
import copy
import datetime
import html
import json
import os
import re
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DAYS = "월화수목금토일"
ROMAN = "ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ"
META_KEYS = ("id",)


# ---------------------------------------------------------------- 검사
def texts(block):
    out = []
    def walk(v):
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for k, x in v.items():
                if k not in ("widths", "align", "style", "proposed", "id"):
                    walk(x)
    walk(block)
    return out


def check(data):
    warnings, unfilled = [], 0
    year = data.get("year")
    full = re.compile(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\.\s*\((.)\)")
    short = re.compile(r"(?<![\d.])\s?(\d{1,2})\.\s*(\d{1,2})\.\s*\(([월화수목금토일])\)")
    items = [("제목", [data.get("title", ""), data.get("org", "")])]
    items += [(f"{i}번", texts(b)) for i, b in enumerate(data.get("blocks", []), 1)]
    for name, ts in items:
        for t in ts:
            unfilled += len(re.findall(r"○+", t))
            for m in full.finditer(t):
                y, mo, d, w = int(m[1]), int(m[2]), int(m[3]), m[4]
                year = year or y
                try:
                    real = DAYS[datetime.date(y, mo, d).weekday()]
                    if w != real:
                        warnings.append(f"{name} {m[0]}: 실제로는 {real}요일")
                except ValueError:
                    warnings.append(f"{name} {m[0]}: 없는 날짜")
            if year:
                for m in short.finditer(t):
                    if full.search(t[max(0, m.start() - 6):m.end()]):
                        continue
                    mo, d, w = int(m[1]), int(m[2]), m[3]
                    try:
                        real = DAYS[datetime.date(year, mo, d).weekday()]
                        if w != real:
                            warnings.append(f"{name} {m[0].strip()}: {year}년 기준 실제로는 {real}요일")
                    except ValueError:
                        pass
            if re.search(r"\d \~|\~ \d", t):
                warnings.append(f"{name} 물결표(~) 앞뒤 띄어쓰기: 「{t.strip()[:30]}」")
    alltext_ns = re.sub(r"\s+", "", "".join(t for _, ts in items for t in ts))
    for k, v in (data.get("fixed") or {}).items():
        v = str(v).strip()
        if not v or k in ("쪽수", "분량"):
            continue
        parts = [x.strip() for x in re.split(r"[,，、/]", v)] if k in ("참석자 명단", "참석자") else [v]
        miss = [x for x in parts if x and re.sub(r"\s+", "", x) not in alltext_ns]
        if miss:
            warnings.append(f"고정 사항 「{k}: {', '.join(miss)}」이(가) 문서에 없습니다")
    if data.get("type") in ("계획안", "공문"):
        alltext = "".join(t for _, ts in items for t in ts)
        if "끝." not in alltext and not any("attach" in b for b in data.get("blocks", [])):
            warnings.append('끝맺음 없음: 마지막에 {"attach": [...]}를 넣거나 마지막 항목 끝에 "  끝."을 붙이세요')
    return warnings, unfilled


# ---------------------------------------------------------------- id·마감·변경
def ensure_ids(data):
    used = {b["id"] for b in data.get("blocks", []) if b.get("id")}
    n, changed = 0, False
    for b in data.get("blocks", []):
        if not b.get("id"):
            n += 1
            while f"b{n}" in used:
                n += 1
            b["id"] = f"b{n}"
            used.add(b["id"])
            changed = True
    data.setdefault("locked", [])
    return changed


def body(b):
    return {k: v for k, v in b.items() if k not in META_KEYS}


def title_part(data):
    return {"title": data.get("title", ""), "org": data.get("org", "")}


def enforce_locks(data, rec_dir):
    """마감 블록이 바뀌었으면 원래대로 되돌린다."""
    path = os.path.join(rec_dir, "마감.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        snap = json.load(f)
    warn = []
    byid = {b.get("id"): b for b in data.get("blocks", [])}
    for bid, content in snap.items():
        if bid not in data.get("locked", []):
            data["locked"].append(bid)
        if bid == "title":
            if title_part(data) != content:
                data.update(content)
                warn.append("마감한 제목·소속이 바뀌어 원래대로 되돌렸습니다")
            continue
        b = byid.get(bid)
        if b is None:
            warn.append(f"마감 블록 {bid}가 없어졌습니다(마감 블록은 지우지 마세요)")
            continue
        if body(b) != content:
            b.clear()
            b.update(content)
            b["id"] = bid
            warn.append(f"마감 블록 {bid}가 바뀌어 원래대로 되돌렸습니다")
    return warn


def save_lock_snapshot(data, rec_dir):
    byid = {b.get("id"): b for b in data.get("blocks", [])}
    snap = {}
    for bid in data.get("locked", []):
        if bid == "title":
            snap["title"] = title_part(data)
        elif bid in byid:
            snap[bid] = body(byid[bid])
    with open(os.path.join(rec_dir, "마감.json"), "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=1)


def changed_ids(data, prev):
    if not prev:
        return set()
    pb = {b.get("id"): body(b) for b in prev.get("blocks", [])}
    out = {b["id"] for b in data.get("blocks", []) if pb.get(b["id"]) != body(b)}
    if title_part(prev) != title_part(data):
        out.add("title")
    return out


# ---------------------------------------------------------------- HTML
def t(s):
    s = html.escape(str(s))
    s = re.sub(r"○+", lambda m: f'<mark>{m[0]}</mark>', s)
    return s.replace("\n", "<br>")


def kind_of(b):
    for k, name in (("chapter", "장 제목"), ("section", "절 제목"), ("items", "목록"), ("table", "표"),
                    ("note", "참고"), ("text", "문단"), ("attach", "붙임"), ("pagebreak", "쪽 나눔")):
        if k in b:
            return name
    return "기타"


def summary_of(b):
    if "chapter" in b:
        return b["chapter"]
    if "section" in b:
        return b["section"]
    if "items" in b:
        return " / ".join(x.lstrip("-※ ").strip() for x in b["items"])
    if "table" in b:
        return "표: " + "·".join(b["table"].get("head", []))
    if "attach" in b:
        return "붙임 " + " / ".join(b["attach"])
    for k in ("note", "text"):
        if k in b:
            return str(b[k])
    return ""


def ed(path, inner):
    return f'<span class="ed" data-path="{path}">{inner}</span>'


def render_block(b, counters):
    bid = b["id"]
    if "chapter" in b:
        counters["chap"] += 1
        counters["sec"] = 0
        name = b["chapter"]
        shown = " ".join(name) if len(name) <= 3 else name
        rn = ROMAN[counters["chap"] - 1] if counters["chap"] <= 10 else str(counters["chap"])
        return f'<div class="chap"><span class="rn">{rn}</span><span class="ct">{ed(bid + ".chapter", t(shown))}</span></div>'
    if "section" in b:
        counters["sec"] += 1
        return f'<div class="sec"><span class="sn">{counters["sec"]}</span><span class="st">{ed(bid + ".section", t(b["section"]))}</span></div>'
    if "items" in b:
        style = b.get("style", "dot")
        rows = []
        for k, it in enumerate(b["items"]):
            p = f"{bid}.items.{k}"
            if it.startswith("- "):
                rows.append(f'<div class="li l2"><i>-</i>{ed(p, t(it[2:]))}</div>')
            elif it.startswith("※"):
                rows.append(f'<div class="li note"><i>※</i>{ed(p, t(it.lstrip("※").strip()))}</div>')
            elif style == "circle":
                rows.append(f'<div class="li l0"><i>❍</i>{ed(p, t(it))}</div>')
            else:
                rows.append(f'<div class="li l1"><i>◦</i>{ed(p, t(it))}</div>')
        return "".join(rows)
    if "table" in b:
        tb = b["table"]
        head = tb.get("head", [])
        widths = tb.get("widths") or [1] * len(head)
        total = sum(widths) or 1
        al = tb.get("align") or []
        cols = "".join(f'<col style="width:{w / total * 100:.1f}%">' for w in widths)
        th = "".join(f'<th>{ed(f"{bid}.table.head.{c}", t(h))}</th>' for c, h in enumerate(head))
        trs = []
        for r, row in enumerate(tb.get("rows", [])):
            tds = []
            for c, cell in enumerate(row):
                cls = []
                if c == 0 and tb.get("bold-first", True):
                    cls.append("b")
                if c < len(al) and al[c] == "l":
                    cls.append("l")
                tds.append(f'<td class="{" ".join(cls)}">{ed(f"{bid}.table.rows.{r}.{c}", t(cell))}</td>')
            trs.append("<tr>" + "".join(tds) + "</tr>")
        cap = f'<div class="cap">{t(tb["caption"])}</div>' if tb.get("caption") else ""
        return f'{cap}<table><colgroup>{cols}</colgroup><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table>'
    if "note" in b:
        return f'<div class="li note"><i>※</i>{ed(bid + ".note", t(b["note"]))}</div>'
    if "text" in b:
        return f'<p class="tx">{ed(bid + ".text", t(b["text"]))}</p>'
    if "attach" in b:
        a = b["attach"]
        dot = lambda s: "" if s.endswith(".") else "."
        if len(a) == 1:
            inner = f'{ed(bid + ".attach.0", t(a[0]))}{dot(a[0])}&emsp;끝.'
        else:
            inner = "<br>".join(f'{n}. {ed(f"{bid}.attach.{n - 1}", t(s))}{dot(s)}' + ("&emsp;끝." if n == len(a) else "")
                                for n, s in enumerate(a, 1))
        return f'<div class="att"><b>붙임</b><span>{inner}</span></div>'
    if "pagebreak" in b:
        return '<div class="pb">쪽 나눔</div>'
    return ""


PAGE = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>시안 검토 v__VER__ · __TITLE__</title>
<style>
:root{--blue:#2f6fe8;--blue2:#2f74e9;--navy:#27365a;--green:#1f9d55;--line:#d5dae2;--line2:#e7eaef;--th:#f1f3f6;--sel:#eaf2ff;--txt:#222;--muted:#6b7280;--lock:#f1f4f8;--chg:#f0faf3;--edit:#fff6ec}
*{box-sizing:border-box}
html,body{margin:0;height:100%}
body{font:12.5px/1.5 "Malgun Gothic","맑은 고딕","Apple SD Gothic Neo",sans-serif;color:var(--txt);background:#fff;display:flex;flex-direction:column}
button,textarea,input{font:inherit}
button{cursor:pointer}
/* 상단 막대 + 메뉴 */
.top{height:36px;background:var(--blue);color:#fff;display:flex;align-items:center;padding:0 14px;gap:10px;flex:none}
.top .brand{font-weight:700;font-size:13.5px}
.top .chip{border:1px solid rgba(255,255,255,.85);border-radius:3px;padding:0 6px;font-weight:700;font-size:12px;line-height:20px}
.top .sp{flex:1}
.top .tb{background:#fff;color:#333;border:1px solid #cfd8ea;border-radius:3px;height:24px;padding:0 9px;font-size:12px}
.menu{display:flex;gap:22px;padding:0 20px;border-bottom:1px solid var(--line);height:34px;align-items:stretch;flex:none}
.menu a{display:flex;align-items:center;font-size:13.5px;color:#333;text-decoration:none;border-bottom:2px solid transparent}
.menu a.on{color:var(--blue);border-bottom-color:var(--blue);font-weight:700}
.menu a.off{color:#aaa;cursor:default}
/* 제목·조회조건 */
.pagehead{display:flex;align-items:center;padding:12px 20px 8px;flex:none}
.pagehead h1{margin:0;font-size:16px;font-weight:700;display:flex;align-items:center;gap:7px}
.pagehead h1::before{content:"";width:3px;height:15px;background:var(--blue);border-radius:1px}
.pagehead .sp{flex:1}
.ic{width:26px;height:26px;border:1px solid var(--line);border-radius:3px;background:#fff;color:#555}
.cond{margin:0 20px;background:#f4f5f7;border-radius:4px;padding:10px 16px;display:flex;flex-wrap:wrap;gap:10px 26px;align-items:center;flex:none}
.cond label{display:flex;align-items:center;gap:8px;color:#333}
.cond label span{color:#555}
.cond .v{min-width:72px;height:26px;padding:0 9px;border:1px solid #c9d0db;border-radius:3px;background:#fff;display:inline-flex;align-items:center;white-space:nowrap;color:#222}
.cond .v.wide{min-width:260px;max-width:420px;overflow:hidden;text-overflow:ellipsis;display:inline-block;line-height:24px}
.cond b.r{color:#d23c3c}.cond b.bl{color:var(--blue)}
.note{margin:6px 20px 0;color:#a15c07;font-size:12px;flex:none}
.warnbar{margin:6px 20px 0;border:1px solid #f0c36d;background:#fff8e6;border-radius:4px;padding:6px 10px;color:#8a5a00;flex:none}
/* 본문 2분할 */
.body{flex:1;min-height:0;display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);gap:14px;margin:10px 20px 0}
.pane{min-height:0;display:flex;flex-direction:column;border:1px solid var(--line);border-radius:4px;overflow:hidden}
.ph{display:flex;align-items:center;gap:6px;padding:7px 10px;border-bottom:1px solid var(--line);background:#fff;flex:none}
.ph h2{margin:0;font-size:13.5px;font-weight:700}
.ph .tot{color:#444;font-size:12px}
.ph .sp{flex:1}
.ph .hint{color:#555;font-size:12px;margin-left:8px}.ph .hint b{color:#e8590c}
.btn{height:26px;padding:0 10px;border:0;color:#fff;font-size:12px;font-weight:700;border-radius:3px;white-space:nowrap}
.btn.blue{background:var(--blue2)}.btn.navy{background:var(--navy)}.btn.green{background:var(--green)}
.btn.line{background:#fff;color:#333;border:1px solid #bcc4d1;font-weight:400}
.btn.on{background:#e8590c;color:#fff;border-color:#e8590c;font-weight:700}
.btn:disabled{opacity:.45;cursor:default}
.scroll{flex:1;min-height:0;overflow:auto}
/* 시안 용지: 한글 양식과 같은 글꼴·pt 크기, A4(210mm) 비율 */
.canvas{background:#eceff3;padding:18px;overflow:auto}
.sheet{background:#fff;border:1px solid #d6dbe3;box-shadow:0 1px 3px rgba(0,0,0,.06);width:210mm;min-height:297mm;margin:0 auto;padding:15mm 20mm;position:relative;transform-origin:top left}
.doc{--myeongjo:"휴먼명조","HCR Batang","함초롬바탕","Batang",serif;--headline:"HYHeadLine","HY헤드라인M","Malgun Gothic",sans-serif;--gothic:"맑은 고딕","Malgun Gothic",sans-serif;
  font-family:var(--myeongjo);font-size:14pt;line-height:1.6;letter-spacing:-.02em;color:#000}
.blk{position:relative;margin:0 -6px;padding:0 6px;border-radius:3px;cursor:pointer}
.blk:hover{background:#f6f8fb}
.blk.chg{background:var(--chg)}
.blk.lock{background:var(--lock)}
.blk.edt{background:var(--edit)}
.blk.sel{background:var(--sel)}
.no{position:absolute;left:-15mm;top:2px;width:10mm;text-align:right;font:11px/16px "Malgun Gothic",sans-serif;letter-spacing:0;color:#9aa3b2;opacity:0}
.blk:hover .no,.blk.sel .no{opacity:1}
.blk.sel .no{color:var(--blue);font-weight:700}
.prop{display:none}
.title{margin-bottom:4mm}
.bar{display:grid;grid-template-columns:30% 70%;height:3px}.bar i:first-child{background:#000}.bar i:last-child{background:#1F6FD6}
.bar.b2{height:4px}.bar.b2 i:first-child{background:#E01E1E}.bar.b2 i:last-child{background:#000}
.title h1{margin:0;padding:2mm 0;text-align:center;font-family:var(--headline);font-weight:400;font-size:22pt;line-height:1.35;letter-spacing:-.08em}
.org{text-align:right;margin-top:2mm}
.chap{display:grid;grid-template-columns:13mm 1fr;gap:1.6mm;margin:6mm 0 3mm}
.chap .rn{background:#0B6FB8;color:#fff;display:grid;place-items:center;font-family:"HYMyeongJo-Extra","HY견명조",var(--myeongjo);font-weight:700;font-size:17pt;height:10.5mm;letter-spacing:0}
.chap .ct{background:#EDF4FD;border:1px solid #5A6270;display:flex;align-items:center;padding-left:5mm;font-family:var(--headline);font-size:20pt;line-height:1;height:10.5mm;letter-spacing:0}
.sec{display:grid;grid-template-columns:12mm 75mm;margin:4mm 0 2mm}
.sec .sn{background:#1C2E4A;color:#fff;display:grid;place-items:center;font-family:var(--headline);font-weight:700;font-size:17pt;height:9mm;letter-spacing:0}
.sec .st{border-bottom:1.5px solid #000;display:flex;align-items:center;padding-left:4mm;font-family:var(--headline);font-size:17pt;line-height:1;letter-spacing:0}
.li{display:grid;grid-template-columns:auto 1fr;gap:1.2mm;margin:0}
.li i{font-style:normal}
.doc{word-break:keep-all;overflow-wrap:break-word}
.li .ed,.tx .ed{white-space:pre-wrap;text-align:justify}
.li.l0{padding-left:1mm}.li.l1{padding-left:7mm}.li.l2{padding-left:13mm}
.li.note{padding-left:10mm;font-family:var(--gothic);font-size:13pt;letter-spacing:-.02em}
.doc table{width:calc(100% - 2mm);margin:2mm 0 2mm 2mm;border-collapse:collapse;font-family:var(--gothic);font-size:12pt;font-weight:700;line-height:1.45;letter-spacing:0;border:1.5px solid #000}
.doc th{background:#E8EEF7;font-size:13pt;font-weight:700;padding:1.5mm 2mm;border:1px solid #888;border-bottom:3px double #000}
.doc td{padding:1.5mm 2mm;border:1px solid #999;text-align:center;vertical-align:middle}
.doc td.l{text-align:left}
.cap{text-align:right;font-family:var(--gothic);font-size:11pt;margin-top:2mm}
.tx{margin:0}
.att{display:grid;grid-template-columns:auto 1fr;gap:4mm;margin-top:5mm}.att b{font-weight:400}
.pb{margin:5mm 0;border-top:2px dashed #c9cedb;text-align:center;font:11px "Malgun Gothic",sans-serif;color:#888;padding-top:3px}
mark{background:#ffe58a;color:inherit}
.ed[data-fit="no"]{text-decoration:underline dotted #e0a36b;text-underline-offset:4px}
/* 더블클릭으로 고치기 */
.ed[contenteditable=plaintext-only],.ed[contenteditable=true]{outline:none;box-shadow:0 0 0 2px #e8590c;background:#fff;border-radius:2px;cursor:text}
/* 전체 의견 */
.overall{padding:10px 12px;border-bottom:1px solid var(--line);background:#fafbfc;flex:none}
.overall label{display:block;font-weight:700;font-size:13px;margin-bottom:6px}
.overall textarea{width:100%;height:84px;border:1px solid #c9d0db;border-radius:3px;padding:8px 10px;resize:vertical;background:#fff;line-height:1.55}
.overall textarea:focus,.grid textarea:focus{outline:none;border-color:var(--blue2)}
/* 고정 사항 */
.fixed{padding:10px 12px 8px;border-bottom:1px solid var(--line);background:#fff;flex:none}
.fh,.oh{display:flex;align-items:center;gap:8px;margin-bottom:6px}
.fh b,.oh label{font-weight:700;font-size:13px}
.fh span:not(.sp){color:#777;font-size:11.5px}
.fh .sp,.oh .sp{flex:1}
.btn.sm{height:24px;padding:0 8px;font-size:11.5px}
.fx{width:100%;border-collapse:collapse}
.fx td{padding:2px 3px}
.fx select,.fx input,.sel{height:26px;border:1px solid #c9d0db;border-radius:3px;padding:0 6px;background:#fff;font:inherit;color:#222}
.fx td:nth-child(1){width:128px}.fx td:nth-child(3){width:28px;text-align:center}
.fx select,.fx input{width:100%}
.fx .x{width:22px;height:22px;border:0;background:none;color:#999;font-size:15px;line-height:1}
.fx .x:hover{color:#d23c3c}
.fx .empty{color:#999;font-size:12px;padding:4px 3px}
/* 전체 의견: 예시가 돌아가며 보임 */
.owrap{position:relative}
.ghost{position:absolute;left:11px;top:9px;right:11px;color:#9aa3b2;pointer-events:none;line-height:1.55;transition:opacity .45s;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ghost.out{opacity:0}
.ghost b{color:#7b8496;font-weight:400}
.sel{max-width:230px}
/* 목록 표 */
.grid{width:100%;border-collapse:collapse;table-layout:fixed}
.grid th{position:sticky;top:0;z-index:1;background:var(--th);border-bottom:1px solid var(--line);border-right:1px solid var(--line2);font-weight:400;color:#333;padding:8px 4px;text-align:center}
.grid th:last-child,.grid td:last-child{border-right:0}
.grid td{border-bottom:1px solid var(--line2);border-right:1px solid var(--line2);padding:6px;vertical-align:middle;text-align:center}
.grid tr:hover td{background:#f8fafc}
.grid tr.sel td{background:var(--sel)}
.grid textarea{display:block;width:100%;height:46px;border:1px solid #c9d0db;border-radius:3px;padding:5px 8px;resize:vertical;background:#fff;line-height:1.45}
.grid textarea.filled{border-color:#8fb1ee;background:#f7faff}
.grid input[type=checkbox]{width:14px;height:14px;accent-color:var(--blue2)}
.st{font-weight:700}.st.lock{color:#4b5b75}.st.chg{color:#15803d}.st.edt{color:#c2410c}.st.prop{color:#777;font-weight:400}.st.none{color:#b0b6c0;font-weight:400}
/* 하단 상태 줄 */
.foot{flex:none;margin:8px 20px 12px;padding:8px 14px;background:#f4f5f7;border-radius:4px;color:#444;display:flex;gap:18px}
.modal{position:fixed;inset:0;background:rgba(20,24,32,.4);display:none;place-items:center;z-index:9}
.modal div{background:#fff;border-radius:6px;width:420px;padding:18px 20px;box-shadow:0 10px 30px rgba(0,0,0,.2)}
.modal b{display:block;font-size:14.5px;margin-bottom:8px}
.modal p{margin:0 0 16px;color:#444;line-height:1.65}
.modal .r{text-align:right}
@media (max-width:1100px){.body{grid-template-columns:1fr}}
</style></head><body>
<div class="top"><span class="brand">5E 공문서</span><span class="chip">__FOLDER__</span><span class="sp"></span><span>시안 v__VER__</span><button class="tb" id="help">도움말</button></div>
<nav class="menu"><a class="on">시안 검토</a><a class="off" title="확정하면 만들어집니다">한글 파일</a></nav>
<div class="pagehead"><h1>시안 검토</h1><span class="sp"></span><button class="ic" id="help2" title="도움말">?</button></div>
<div class="cond">
  <label><span>문서명</span><span class="v wide" title="__TITLE__">__TITLE__</span></label>
  <label><span>시안</span><span class="v"><b class="bl">v__VER__</b></span></label>
  <label><span>빈칸(○○)</span><span class="v"><b class="r">__UNFILLED__</b>&nbsp;곳</span></label>
  <label><span>지난 판 대비 변경</span><span class="v">__NCHG__&nbsp;블록</span></label>
  <label><span>마감</span><span class="v"><b class="bl" id="cLock">0</b>&nbsp;블록</span></label>
  <label><span>상태</span><span class="v" id="cState">검토중</span></label>
</div>
<p class="note">※ 내용 확인용 미리보기입니다. 실제 한글 조판(글꼴·줄바꿈·쪽수)과 다를 수 있습니다.</p>
__WARN__
<div class="body">
  <section class="pane">
    <div class="ph"><h2>시안</h2><span class="hint">글자를 <b>더블클릭</b>하면 바로 고칠 수 있습니다 · 마감된 블록은 마감취소 후 고칠 수 있습니다</span></div>
    <div class="scroll canvas" id="docScroll"><div class="sheet"><div class="doc">__BODY__</div></div></div>
  </section>
  <section class="pane">
    <div class="fixed">
      <div class="fh"><b>고정 사항</b><span>반드시 지킬 값 · Claude가 바꾸지 못합니다</span><span class="sp"></span><button class="btn line sm" id="fxAdd">+ 항목 추가</button></div>
      <table class="fx"><tbody id="fxRows"></tbody></table>
    </div>
    <div class="overall">
      <div class="oh"><label for="overall">전체 의견</label><span class="sp"></span>
        <select id="preset" class="sel"><option value="">자주 쓰는 요청 고르기 ▾</option></select></div>
      <div class="owrap"><textarea id="overall"></textarea><div class="ghost" id="ghost"></div></div>
    </div>
    <div class="ph"><span class="tot">Total <b id="tot">0</b></span><span class="sp"></span>
      <button class="btn line" id="clearBtn">의견 지우기</button>
      <button class="btn line" id="unlockBtn">마감취소</button>
      <button class="btn navy" id="lockBtn">마감</button>
      <button class="btn blue" id="sendBtn">Claude에게 의견 전송</button>
      <button class="btn green" id="confirmBtn">확정하고 한글 파일로 만들기</button></div>
    <div class="scroll"><table class="grid"><colgroup><col style="width:38px"><col style="width:48px"><col style="width:66px"><col style="width:66px"><col></colgroup>
      <thead><tr><th><input type="checkbox" id="all"></th><th>번호</th><th>구분</th><th>상태</th><th>의견</th></tr></thead>
      <tbody id="rows"></tbody></table></div>
  </section>
</div>
<div class="foot"><span id="cnt">의견 0건 · 직접수정 0곳</span><span id="fitInfo"></span><span>시안의 블록을 누르면 오른쪽 목록의 해당 줄로 이동합니다.</span></div>
<div class="modal" id="modal"><div><b id="mT"></b><p id="mP"></p><div class="r"><button class="btn line" id="mC">취소</button> <button class="btn blue" id="mOk">확인</button></div></div></div>
<script>
const VER = __VER__, BLOCKS = __BLOCKS__, INIT_LOCK = __LOCKED__, INIT_FIXED = __FIXED__;
const KEY = 'gongmun-review-' + location.pathname + '-v' + VER;
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const S = { comments: {}, edits: {}, locks: new Set(INIT_LOCK), checked: new Set(), sel: null };
const orig = {}; $$('.ed').forEach(e => orig[e.dataset.path] = e.innerText);
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function save(){ try { localStorage.setItem(KEY, JSON.stringify({ c: S.comments, e: S.edits, l: [...S.locks], o: $('#overall').value, f: S.fixed })); } catch (e) {} }
function load(){ try { const d = JSON.parse(localStorage.getItem(KEY) || 'null'); if (!d) return;
  S.comments = d.c || {}; S.edits = d.e || {}; if (d.f) S.fixed = d.f; S.locks = new Set(d.l || INIT_LOCK); $('#overall').value = d.o || '';
  Object.entries(S.edits).forEach(([p, v]) => { const el = document.querySelector(`.ed[data-path="${p}"]`); if (el) el.innerText = v; }); } catch (e) {} }
const editedIds = () => new Set(Object.keys(S.edits).map(p => p.split('.')[0]));
function status(b){
  if (editedIds().has(b.id)) return ['edt', '직접수정'];
  if (S.locks.has(b.id)) return ['lock', '마감'];
  if (b.changed) return ['chg', '변경'];
  if (b.proposed) return ['prop', '제안'];
  return ['none', '-'];
}
function paint(){
  const eds = editedIds();
  $('#rows').innerHTML = BLOCKS.map(b => { const [c, s] = status(b), v = S.comments[b.id] || '';
    return `<tr data-id="${b.id}" class="${S.sel === b.id ? 'sel' : ''}"><td><input type="checkbox" data-ck="${b.id}"${S.checked.has(b.id) ? ' checked' : ''}></td><td>${b.no}</td><td>${b.kind}</td>
      <td><span class="st ${c}">${s}</span></td>
      <td><textarea data-cm="${b.id}" class="${v.trim() ? 'filled' : ''}" placeholder="${b.no === '제목' ? '제목' : b.no + '번'}에 대한 의견">${esc(v)}</textarea></td></tr>`; }).join('');
  $$('.blk').forEach(el => { const id = el.dataset.id;
    el.classList.toggle('lock', S.locks.has(id) || eds.has(id)); el.classList.toggle('edt', eds.has(id));
    el.classList.toggle('has', !!(S.comments[id] || '').trim()); el.classList.toggle('sel', S.sel === id); });
  $$('.ed').forEach(e => e.classList.toggle('changed', e.dataset.path in S.edits));
  $('#tot').textContent = BLOCKS.length;
  $('#cLock').textContent = new Set([...S.locks, ...eds]).size;
  const nc = Object.values(S.comments).filter(v => v.trim()).length + ($('#overall').value.trim() ? 1 : 0);
  $('#cnt').textContent = `의견 ${nc}건 · 직접수정 ${Object.keys(S.edits).length}곳`;
  $('#all').checked = S.checked.size === BLOCKS.length && BLOCKS.length > 0;
  setEditable();
}
function select(id, scrollDoc){
  S.sel = id; paint();
  const row = document.querySelector(`tr[data-id="${id}"]`); if (row) row.scrollIntoView({ block: 'nearest' });
  if (scrollDoc) { const b = document.querySelector(`.blk[data-id="${id}"]`); if (b) b.scrollIntoView({ block: 'center', behavior: 'smooth' }); }
}
$('#rows').addEventListener('click', e => {
  const ck = e.target.closest('[data-ck]'); if (ck) { ck.checked ? S.checked.add(ck.dataset.ck) : S.checked.delete(ck.dataset.ck); return; }
  if (e.target.closest('input,textarea')) return;
  const tr = e.target.closest('tr[data-id]'); if (tr) select(tr.dataset.id, true);
});
$('#rows').addEventListener('input', e => { const i = e.target.closest('[data-cm]'); if (!i) return;
  S.comments[i.dataset.cm] = i.value; i.classList.toggle('filled', !!i.value.trim()); save();
  $$('.blk').forEach(el => el.classList.toggle('has', !!(S.comments[el.dataset.id] || '').trim()));
  const nc = Object.values(S.comments).filter(v => v.trim()).length + ($('#overall').value.trim() ? 1 : 0);
  $('#cnt').textContent = `의견 ${nc}건 · 직접수정 ${Object.keys(S.edits).length}곳`; });
$('#rows').addEventListener('focusin', e => { const i = e.target.closest('[data-cm]'); if (i && S.sel !== i.dataset.cm) { S.sel = i.dataset.cm; $$('#rows tr').forEach(r => r.classList.toggle('sel', r.dataset.id === S.sel)); $$('.blk').forEach(b => b.classList.toggle('sel', b.dataset.id === S.sel)); const b = document.querySelector(`.blk[data-id="${S.sel}"]`); if (b) b.scrollIntoView({ block: 'center', behavior: 'smooth' }); } });
$('#all').onchange = e => { S.checked = e.target.checked ? new Set(BLOCKS.map(b => b.id)) : new Set(); paint(); };
$$('.blk').forEach(el => el.addEventListener('click', e => { if (e.target.closest('.ed') && e.target.closest('.ed').isContentEditable) return; select(el.dataset.id, false); }));
// 더블클릭으로 바로 고치기
function setEditable(){}
const isLocked = id => S.locks.has(id) && !editedIds().has(id);
document.addEventListener('dblclick', e => {
  const el = e.target.closest('.ed'); if (!el) return;
  const id = el.dataset.path.split('.')[0];
  if (isLocked(id)) return dialog('마감된 블록', '마감된 블록은 고칠 수 없습니다. 목록에서 체크하고 [마감취소]를 누른 뒤 고쳐 주세요.', null);
  el.contentEditable = 'plaintext-only'; el.focus();
  $('#cState').textContent = '고치는 중 · 다 고치면 바깥을 누르세요';
});
function stopEdit(except){ let any = false; $$('.ed').forEach(x => { if (x !== except && x.isContentEditable) { x.contentEditable = 'false'; $('#cState').textContent = '검토중'; any = true; } }); if (any && typeof fitLines === 'function') fitLines(); }
document.addEventListener('focusout', e => { const el = e.target.closest && e.target.closest('.ed'); if (el) stopEdit(null); });
document.addEventListener('mousedown', e => stopEdit(e.target.closest && e.target.closest('.ed')));
document.addEventListener('keydown', e => { const el = e.target.closest && e.target.closest('.ed'); if (!el) return;
  if (e.key === 'Escape' || (e.key === 'Enter' && !e.shiftKey && !el.closest('td'))) { e.preventDefault(); stopEdit(null); el.blur(); } });
document.addEventListener('input', e => { const el = e.target.closest('.ed'); if (!el) return; const p = el.dataset.path, v = el.innerText.replace(/\n$/, '');
  if (v === orig[p]) delete S.edits[p]; else S.edits[p] = v; save();
  el.classList.toggle('changed', p in S.edits); const id = p.split('.')[0], blk = document.querySelector(`.blk[data-id="${id}"]`);
  const eds = editedIds(); if (blk) { blk.classList.toggle('edt', eds.has(id)); blk.classList.toggle('lock', S.locks.has(id) || eds.has(id)); }
  const row = document.querySelector(`tr[data-id="${id}"] .st`); if (row) { const b = BLOCKS.find(x => x.id === id); const [c, s] = status(b); row.className = 'st ' + c; row.textContent = s; }
  $('#cLock').textContent = new Set([...S.locks, ...eds]).size;
  $('#cnt').textContent = `의견 ${Object.values(S.comments).filter(v => v.trim()).length + ($('#overall').value.trim() ? 1 : 0)}건 · 직접수정 ${Object.keys(S.edits).length}곳`; });
// 마감
$('#lockBtn').onclick = () => { if (!S.checked.size && S.sel) S.checked.add(S.sel); if (!S.checked.size) return dialog('마감', '마감할 블록을 목록에서 선택(체크)해 주세요.', null);
  S.checked.forEach(id => S.locks.add(id)); S.checked.clear(); save(); paint(); };
$('#unlockBtn').onclick = () => { if (!S.checked.size && S.sel) S.checked.add(S.sel); if (!S.checked.size) return dialog('마감취소', '마감을 풀 블록을 목록에서 선택(체크)해 주세요.', null);
  const eds = editedIds(); let kept = 0; S.checked.forEach(id => { if (eds.has(id)) kept++; else S.locks.delete(id); }); S.checked.clear(); save(); paint();
  if (kept) dialog('마감취소', '직접 수정한 블록은 마감을 풀 수 없습니다. 수정한 글을 원래대로 되돌리면 풀립니다.', null); };
$('#clearBtn').onclick = () => dialog('의견 지우기', '적어 둔 의견을 모두 지울까요?', () => { S.comments = {}; $('#overall').value = ''; save(); paint(); });
$('#overall').addEventListener('input', () => { save(); paint(); });
$('#help2').onclick = () => $('#help').click();
$('#help').onclick = () => dialog('도움말', '· 의견: 오른쪽 목록의 의견 칸에 고칠 점을 적고 [Claude에게 의견 전송]을 누르면 Claude가 반영해 새 시안을 띄웁니다.<br>· 직접 수정: 시안 글자를 더블클릭하면 바로 고칠 수 있습니다. 고친 블록은 자동으로 마감됩니다.<br>· 마감: 마음에 드는 블록을 체크하고 [마감]을 누르면 Claude가 바꾸지 못합니다.<br>· [확정하고 한글 파일로 만들기]: 지금 시안으로 한글(HWPX) 파일을 만듭니다.', null);
// 대화상자
let mOk = null;
function dialog(t, p, ok){ $('#mT').textContent = t; $('#mP').innerHTML = p; mOk = ok; $('#mC').style.display = ok ? '' : 'none'; $('#modal').style.display = 'grid'; }
$('#mC').onclick = () => $('#modal').style.display = 'none';
$('#mOk').onclick = () => { $('#modal').style.display = 'none'; if (mOk) mOk(); };
// 전송
function payload(action){
  const no = id => (BLOCKS.find(b => b.id === id) || {}).no;
  return { action, version: VER,
    comments: Object.entries(S.comments).filter(([, v]) => v.trim()).map(([id, v]) => ({ id, block: no(id), text: v.trim() })),
    edits: Object.entries(S.edits).map(([path, text]) => ({ path, text })),
    locked: [...new Set([...S.locks, ...editedIds()])], overall: $('#overall').value.trim(), fixed: fixedObj() };
}
function asText(p){
  const L = [(p.action === 'confirm' ? `시안 v${p.version} 확정.` : `시안 v${p.version} 피드백:`)];
  p.comments.forEach(c => L.push(`- ${c.block}번: ${c.text}`)); if (p.overall) L.push(`- 전체: ${p.overall}`);
  p.edits.forEach(e => L.push(`- 직접 수정 ${e.path}: ${e.text}`)); Object.entries(p.fixed || {}).forEach(([k, v]) => L.push(`- 고정 사항 ${k}: ${v}`)); if (p.locked.length) L.push(`- 마감: ${p.locked.join(', ')}`);
  return L.join('\n');
}
async function submit(action){
  const p = payload(action);
  $('#sendBtn').disabled = $('#confirmBtn').disabled = true;
  try {
    const r = await fetch('/feedback', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(p) });
    if (!r.ok) throw new Error(r.status);
    try { localStorage.removeItem(KEY); } catch (e) {}
    $('#cState').textContent = action === 'confirm' ? '확정됨' : '의견 전송됨';
    dialog(action === 'confirm' ? '확정 전송 완료' : '의견 전송 완료', action === 'confirm' ? 'Claude 창으로 돌아가 주세요. 한글(HWPX) 파일을 만들기 시작합니다.' : 'Claude 창으로 돌아가 주세요. 반영한 새 시안이 열립니다. 이 창은 닫아도 됩니다.', null);
  } catch (e) {
    const txt = asText(p); let ok = false; try { await navigator.clipboard.writeText(txt); ok = true; } catch (e2) {}
    dialog('직접 전달 필요', ok ? '연결이 끊겨 있어 내용을 복사했습니다. Claude 창에 붙여 넣어(Ctrl+V) 보내 주세요.' : 'Claude 창에 아래 내용을 붙여 넣어 주세요.<br><br>' + esc(txt).replace(/\n/g, '<br>'), null);
    $('#sendBtn').disabled = $('#confirmBtn').disabled = false;
  }
}
$('#sendBtn').onclick = () => { const p = payload('feedback'); if (!p.comments.length && !p.overall && !p.edits.length && p.locked.join() === INIT_LOCK.join() && JSON.stringify(p.fixed) === JSON.stringify(INIT_FIXED)) return dialog('Claude에게 의견 전송', '보낼 의견·수정·마감이 없습니다.', null);
  dialog('Claude에게 의견 전송', `의견 ${p.comments.length + (p.overall ? 1 : 0)}건, 직접 수정 ${p.edits.length}곳, 마감 ${p.locked.length}블록을 Claude에게 보냅니다.`, () => submit('feedback')); };
$('#confirmBtn').onclick = () => { const p = payload('confirm');
  dialog('확정하고 한글 파일로 만들기', '이 시안으로 확정하고 한글(HWPX) 파일을 만들까요?' + (p.comments.length || p.edits.length || p.overall ? '<br>적어 둔 의견·수정도 함께 반영합니다.' : ''), () => submit('confirm')); };


// ---- 고정 사항 ----
const FX_KEYS = ['학교명', '날짜', '시간', '장소', '대상', '참석자 명단', '쪽수', '예산 총액', '담당 부서', '직접 입력'];
S.fixed = Object.entries(INIT_FIXED).map(([k, v]) => ({ k, v }));
function fxRow(r, i){
  const known = FX_KEYS.includes(r.k) && r.k !== '직접 입력';
  const sel = `<select data-fx="${i}" data-f="sel">${FX_KEYS.map(k => `<option${(known ? r.k === k : k === '직접 입력') ? ' selected' : ''}>${k}</option>`).join('')}</select>`;
  const custom = known ? '' : `<input data-fx="${i}" data-f="k" value="${esc(r.k === '직접 입력' ? '' : r.k)}" placeholder="항목 이름" style="margin-top:3px">`;
  const ph = { '날짜': '예: 2026. 12. 18.(금)', '시간': '예: 12:40~13:20', '쪽수': '예: 2쪽', '참석자 명단': '예: 김○○, 이○○, 박○○', '예산 총액': '예: 금400,000원' }[r.k] || '값';
  return `<tr><td>${sel}${custom}</td><td><input data-fx="${i}" data-f="v" value="${esc(r.v)}" placeholder="${ph}"></td><td><button class="x" data-fxdel="${i}" title="삭제">×</button></td></tr>`;
}
function paintFixed(){
  $('#fxRows').innerHTML = S.fixed.length ? S.fixed.map(fxRow).join('') : '<tr><td colspan="3" class="empty">예: 학교명, 날짜, 시간, 쪽수, 참석자 명단처럼 바뀌면 안 되는 값을 적어 두세요.</td></tr>';
}
$('#fxAdd').onclick = () => { S.fixed.push({ k: '날짜', v: '' }); paintFixed(); save(); const ins = $$('#fxRows input[data-f="v"]'); if (ins.length) ins[ins.length - 1].focus(); };
$('#fxRows').addEventListener('click', e => { const d = e.target.closest('[data-fxdel]'); if (!d) return; S.fixed.splice(+d.dataset.fxdel, 1); paintFixed(); save(); });
$('#fxRows').addEventListener('change', e => { const el = e.target.closest('[data-f="sel"]'); if (!el) return; const r = S.fixed[+el.dataset.fx]; r.k = el.value; paintFixed(); save(); });
$('#fxRows').addEventListener('input', e => { const el = e.target.closest('[data-fx]'); if (!el || el.dataset.f === 'sel') return; const r = S.fixed[+el.dataset.fx]; if (el.dataset.f === 'k') r.k = el.value; else r.v = el.value; save(); });
const fixedObj = () => Object.fromEntries(S.fixed.filter(r => r.k && r.k !== '직접 입력' && r.v.trim()).map(r => [r.k.trim(), r.v.trim()]));

// ---- 전체 의견: 예시가 돌아가며 보이고, 자주 쓰는 요청을 골라 넣는다 ----
const PRESETS = ['전체적으로 문장을 짧고 간결하게 다듬어 줘', '2쪽 안에 들어가게 줄여 줘', '개조식(~함)으로 문체를 통일해 줘',
  '가정통신문 말투(~드립니다)로 바꿔 줘', '날짜·요일·시간을 다시 확인해 줘', '예산표 합계와 한글 금액을 다시 계산해 줘',
  '목적과 기대 효과가 짝이 맞게 고쳐 줘', '안전 관련 유의 사항을 보강해 줘', '학부모님이 할 일을 맨 앞에 잘 보이게 해 줘',
  '어려운 행정 용어를 쉬운 말로 바꿔 줘', '표 안의 글을 한 줄에 들어가게 줄여 줘'];
$('#preset').innerHTML += PRESETS.map(p => `<option>${p}</option>`).join('');
$('#preset').onchange = e => { const v = e.target.value; if (!v) return; const ta = $('#overall');
  ta.value = (ta.value.trim() ? ta.value.replace(/\s*$/, '') + '\n' : '') + '- ' + v; e.target.value = ''; ta.dispatchEvent(new Event('input')); ghost(); };
let gi = 0;
function ghost(){ const g = $('#ghost'), ta = $('#overall'); g.style.display = (ta.value || document.activeElement === ta) ? 'none' : ''; }
setInterval(() => { const g = $('#ghost'); g.classList.add('out'); setTimeout(() => { gi = (gi + 1) % PRESETS.length; g.innerHTML = '<b>예:</b> ' + PRESETS[gi]; g.classList.remove('out'); }, 450); }, 2800);
$('#ghost').innerHTML = '<b>예:</b> ' + PRESETS[0];
$('#overall').addEventListener('focus', ghost); $('#overall').addEventListener('blur', ghost); $('#overall').addEventListener('input', ghost);

// ---- 자간 맞춤 ----
const FIT_MAX = 10;           // 최대 -10%
function lineInfo(el){
  const r = document.createRange(); r.selectNodeContents(el);
  const rects = [...r.getClientRects()].filter(x => x.width > 0);
  if (!rects.length) return { lines: 0, last: 0, width: 1 };
  const tops = [...new Set(rects.map(x => Math.round(x.top)))].sort((a, b) => a - b);
  const lastTop = tops[tops.length - 1];
  const last = rects.filter(x => Math.round(x.top) === lastTop).reduce((s, x) => s + x.width, 0);
  return { lines: tops.length, last, width: el.getBoundingClientRect().width || 1 };
}
function fitLines(){
  let n = 0;
  $$('.li .ed, .tx .ed, .doc td .ed').forEach(el => {
    el.style.letterSpacing = ''; delete el.dataset.fit;
    const base = lineInfo(el);
    if (base.lines < 2 || base.last / base.width > 0.12) return;   // 마지막 줄이 넉넉하면 그대로
    const cur = parseFloat(getComputedStyle(el).letterSpacing) / parseFloat(getComputedStyle(el).fontSize) || 0;
    for (let k = 1; k <= FIT_MAX; k++) {
      el.style.letterSpacing = (cur - k / 100).toFixed(3) + 'em';
      if (lineInfo(el).lines < base.lines) { el.dataset.fit = -k; n++; return; }
    }
    el.style.letterSpacing = '';   // 10%로도 안 되면 억지로 줄이지 않는다
    el.dataset.fit = 'no';
  });
  const no = $$('.ed[data-fit="no"]').length;
  $('#fitInfo').textContent = `자간 맞춤 ${n}곳` + (no ? ` · 문장을 줄이면 좋은 곳 ${no}곳` : '');
}
function fitSheet(){ const box = $('#docScroll'), sh = document.querySelector('.sheet'); sh.style.zoom = 1;
  const z = Math.min(1, (box.clientWidth - 40) / sh.offsetWidth); sh.style.zoom = z; }
addEventListener('resize', fitSheet);
load(); paint(); paintFixed(); ghost(); fitSheet();
(document.fonts ? document.fonts.ready : Promise.resolve()).then(() => { fitSheet(); fitLines(); });
</script></body></html>"""


def build_html(data, ver, warnings, changed, unfilled, folder_name):
    counters = {"chap": 0, "sec": 0}
    rows = [{"id": "title", "no": "제목", "kind": "제목", "summary": f'{data.get("title", "")} / {data.get("org", "")}',
             "changed": "title" in changed, "proposed": False}]
    parts = [
        '<div class="blk title" data-id="title"><span class="no">제목</span>'
        '<div class="bar"><i></i><i></i></div>'
        f'<h1>{ed("title", t(data.get("title", "")))}</h1>'
        '<div class="bar b2"><i></i><i></i></div>'
        f'<div class="org">{ed("org", t(data.get("org", "")))}</div></div>'
    ]
    for i, b in enumerate(data.get("blocks", []), 1):
        rows.append({"id": b["id"], "no": i, "kind": kind_of(b), "summary": summary_of(b),
                     "changed": b["id"] in changed, "proposed": bool(b.get("proposed"))})
        prop = '<span class="prop">제안</span>' if b.get("proposed") else ""
        cls = "blk" + (" chg" if b["id"] in changed else "")
        parts.append(f'<div class="{cls}" data-id="{b["id"]}"><span class="no">{i}</span>{prop}{render_block(b, counters)}</div>')
    warn = ""
    if warnings:
        warn = '<div class="warnbar"><b>확인할 점</b> · ' + " · ".join(html.escape(w) for w in warnings) + "</div>"
    # 제목·소속 편집 경로는 "title"/"org" → 마감 단위는 "title"
    page = (PAGE.replace("__BODY__", "".join(parts)).replace("__WARN__", warn)
            .replace("__BLOCKS__", json.dumps(rows, ensure_ascii=False))
            .replace("__LOCKED__", json.dumps(data.get("locked", []), ensure_ascii=False))
            .replace("__FIXED__", json.dumps(data.get("fixed", {}), ensure_ascii=False))
            .replace("__TITLE__", html.escape(data.get("title", "시안")))
            .replace("__FOLDER__", html.escape(folder_name))
            .replace("__UNFILLED__", str(unfilled)).replace("__NCHG__", str(len(changed)))
            .replace("__VER__", str(ver)))
    # org 편집은 title 블록에 속하도록 경로 앞부분을 맞춘다(JS는 경로의 첫 마디로 블록을 찾는다)
    return page.replace('data-path="org"', 'data-path="title.org"').replace('data-path="title"', 'data-path="title.title"')


# ---------------------------------------------------------------- 받은 결과 반영
def apply_edits(data, edits):
    byid = {b.get("id"): b for b in data.get("blocks", [])}
    done = []
    for e in edits:
        path, text = e.get("path", ""), e.get("text", "")
        parts = path.split(".")
        try:
            if parts[0] == "title":
                data[parts[1]] = text
            else:
                b = byid[parts[0]]
                key = parts[1]
                if key in ("chapter", "section", "note", "text"):
                    b[key] = text
                elif key == "items":
                    k = int(parts[2])
                    old = b["items"][k]
                    prefix = "- " if old.startswith("- ") else ("※ " if old.startswith("※") else "")
                    b["items"][k] = prefix + text
                elif key == "attach":
                    b["attach"][int(parts[2])] = text
                elif key == "table":
                    tb = b["table"]
                    if parts[2] == "head":
                        tb["head"][int(parts[3])] = text
                    else:
                        tb["rows"][int(parts[3])][int(parts[4])] = text
            done.append(e)
        except (KeyError, IndexError, ValueError):
            continue
    return done


def serve(page, timeout_min, open_browser):
    got, done = {}, threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.split("?")[0] not in ("/", "/index.html"):
                self.send_response(404)
                self.end_headers()
                return
            body_ = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body_)))
            self.end_headers()
            self.wfile.write(body_)

        def do_POST(self):
            if self.path != "/feedback":
                self.send_response(404)
                self.end_headers()
                return
            try:
                got.update(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8")))
            except Exception:
                self.send_response(400)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok":true}')
            done.set()

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"시안 주소: {url}", flush=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if open_browser:
        webbrowser.open(url)
    ok = done.wait(timeout_min * 60)
    srv.shutdown()
    return got if ok else None


def next_version(folder):
    n = 0
    for f in os.listdir(folder):
        m = re.fullmatch(r"시안_v(\d+)\.(?:html|pdf)", f)
        if m:
            n = max(n, int(m[1]))
    return n + 1


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    src = os.path.abspath(args[0])
    timeout_min = float(args[args.index("--timeout") + 1]) if "--timeout" in args else 180
    with open(src, encoding="utf-8-sig") as f:
        data = json.load(f)
    folder = os.path.dirname(src)
    rec = os.path.join(folder, ".기록")
    os.makedirs(rec, exist_ok=True)

    dirty = ensure_ids(data)
    lock_warn = enforce_locks(data, rec)
    if dirty or lock_warn:
        write_json(src, data)
    ver = next_version(folder)
    prev = None
    if ver > 1 and os.path.exists(os.path.join(rec, f"v{ver - 1}.json")):
        with open(os.path.join(rec, f"v{ver - 1}.json"), encoding="utf-8") as f:
            prev = json.load(f)
    changed = changed_ids(data, prev)
    warnings, unfilled = check(data)
    warnings = lock_warn + warnings
    folder_name = os.path.basename(os.path.dirname(folder)) or os.path.basename(folder)
    page = build_html(data, ver, warnings, changed, unfilled, folder_name)
    out = os.path.join(folder, f"시안_v{ver}.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    write_json(os.path.join(rec, f"v{ver}.json"), data)
    save_lock_snapshot(data, rec)

    labels = {"title": "제목"}
    for i, b in enumerate(data.get("blocks", []), 1):
        labels[b["id"]] = f"{i}번 · {kind_of(b)}: {summary_of(b)[:24]}"
    result = {"ok": True, "event": "built", "html": out, "version": ver,
              "blocks": len(data.get("blocks", [])), "unfilled": unfilled,
              "warnings": warnings, "changed": sorted(changed)}

    if "--no-serve" not in args:
        got = serve(page, timeout_min, "--no-open" not in args)
        if got is None:
            result["event"] = "timeout"
        else:
            before = set(data.get("locked", []))
            edited = apply_edits(data, got.get("edits", []))
            data["locked"] = list(dict.fromkeys(got.get("locked", list(before))))
            if "fixed" in got:
                data["fixed"] = got["fixed"]
            write_json(src, data)
            save_lock_snapshot(data, rec)
            write_json(os.path.join(folder, f"피드백_v{ver}.json"), got)
            no = {b["id"]: i for i, b in enumerate(data.get("blocks", []), 1)}
            result.update({
                "event": "confirm" if got.get("action") == "confirm" else "feedback",
                "comments": [{"block": no.get(c["id"], "제목"), "id": c["id"], "label": labels.get(c["id"], c["id"]), "text": c["text"]}
                             for c in got.get("comments", [])],
                "overall": got.get("overall", ""),
                "edited": [{"block": no.get(e["path"].split(".")[0], "제목"), "id": e["path"].split(".")[0], **e} for e in edited],
                "locked": data["locked"],
                "unlocked": sorted(before - set(data["locked"])),
                "fixed": data.get("fixed", {}),
                "note": "직접 수정·마감·고정 사항은 이미 내용.json에 반영됨. 마감 블록과 고정 사항 값은 바꾸지 말 것.",
            })
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
