"""작업본(양식 사본) 방식 시안: 사용자가 준 한글 양식을 그대로 열어 내용을 채우고, 그 모습 그대로 검토한다.

작업본 = `작업폴더/시안/작업본.hwpx` (양식의 사본. 원본 양식은 건드리지 않는다)
Claude는 작업본의 문단을 아래 명령으로 고치고, `serve`로 검토 화면을 띄운다.
검토 화면은 한글이 있으면 한글이 직접 조판한 쪽 그림(정확)을, 없으면 kordoc 근사 그림을 보여 준다.

명령 (모두 JSON 한 줄을 출력):
    python paper.py paras <작업본.hwpx> [--all]
        문단 목록: [{"pid": "p12", "text": "…", "table": true}, …]  (--all이면 빈 문단도)
        pid는 문서 순서 번호라서 문단을 더하거나 지우면 뒤쪽 번호가 바뀐다. 구조를 바꾼 뒤에는 다시 목록을 본다.
    python paper.py paras <작업본.hwpx> --out 목록.json
        같은 목록을 UTF-8 파일로(파이프 인코딩 문제 없음). 표 칸 문단에는 "cell": "표2 3행 1열", "block": 바깥 블록 pid.
    python paper.py outline <작업본.hwpx>
        양식을 블록(바깥 문단) 목록으로: 상자·표 R행×C열·글·빈 줄, 상자·표 안 문단(inner). 뼈대 짜기 전에 본다.
    python paper.py arrange <작업본.hwpx> @뼈대.json
        블록을 원하는 순서·개수로 늘어놓아 본문을 새로 짠다(목록에 없는 블록은 지워짐).
        {"blocks": ["p3", {"from": "p8", "text": "…", "texts": {"p9": "…"}, "table": {"rows": [[…]]}, "keep": true, "break": true}],
         "drop_other_sections": true, "header_texts": {"p34": "머리말 글"}}
        keep: 다음 내용과 같은 쪽에. 머리말·꼬리말은 블록을 빼도 남고, 쓰지 않는 양식 그림은 지운다.
        블록마다 "align": "c|l|r|j", "bold": true/false, "pt": 12 (그 줄만). 글에 \\n을 넣으면 같은 모양 문단 여러 줄.
        표가 없는 블록에 "table"을 주면 기본 표 디자인을 이 문서 본문 글꼴로 만들어 넣는다(양식에 표가 없을 때).
    python paper.py table <작업본.hwpx> <표 안 pid> @표.json
        표를 양식 칸 모양으로 다시 만든다: {"rows": [["머리", …], […]], "widths": [1, 2], "align": ["c", "r"], "header": 1, "row_height": 2300}
        align은 본문 열 정렬(c·l·j·r, 양식에 없는 정렬도 됨). 행 높이는 생략하면 한 줄 높이로 촘촘하게.
    python paper.py delete-section <작업본.hwpx> <구역 번호>
        뒤쪽 구역(붙임 서식 등)을 지운다.
    python paper.py set <작업본.hwpx> '{"p12": "새 글", "p13": "…"}'   또는   set <작업본.hwpx> @바꿀목록.json
        문단 글자 바꾸기. 글자 단위로 비교해 그대로인 부분은 원래 모양(굵게 등)을 지키고,
        새로 들어간 글자는 바로 앞 글자의 모양을 따른다. 여러 문단을 한 번에.
        paras 결과의 "look"(정렬·글꼴·크기·굵게)을 보고 그 자리 역할에 맞는 문단을 고른다(빈 간격 줄에 본문을 넣지 않기).
    python paper.py clone <작업본.hwpx> <pid> "새 글" [--before]
        그 문단을 복제해 바로 뒤(앞)에 넣고 글을 채운다. 목록 항목을 늘릴 때.
    python paper.py delete <작업본.hwpx> <pid> [<pid> …] [--force]
        문단 지우기(표 칸의 마지막 문단은 글만 비운다). 표·상자·그림을 품은 문단은 --force 없이는 지우지 않는다.
    python paper.py clone-row <작업본.hwpx> <칸 안 문단 pid> [--count N]
        그 칸이 든 표 행을 복제해 바로 아래에 붙인다(행 수·주소 자동 조정). 새 행의 글은 비운다.
    python paper.py keep <작업본.hwpx> <pid> [<pid> …] [--off]
        그 문단에 '다음 문단과 함께'를 켠다(표를 소개하는 줄·절 제목이 표·내용과 떨어지지 않게). 그 문단만 바뀐다.
    python paper.py break <작업본.hwpx> <pid> [--off]
        그 문단부터 새 쪽에서 시작(쪽 나눔). fit이 알려 준 '쪽 끝에 홀로 남은 제목'을 다음 쪽으로 넘길 때.
    python paper.py delete-row <작업본.hwpx> <칸 안 문단 pid>
    python paper.py clone-col <작업본.hwpx> <칸 안 문단 pid> [--before]
        그 칸의 열을 복제해 오른쪽(--before면 왼쪽)에 빈 열을 넣는다. 가로로 합친 칸은 넓혀서 새 열까지 덮는다.
    python paper.py delete-col <작업본.hwpx> <칸 안 문단 pid>
        그 칸의 열을 지운다. 그 열을 덮던 합친 칸은 좁힌다. 두 명령 모두 표 전체 너비는 그대로(열 너비 같은 비율).
        그 칸이 든 표 행을 지운다.
    python paper.py valign <작업본.hwpx> <칸 안 pid> [top|center|bottom]
        그 표 칸의 글 세로 정렬. 행 높이가 고정된 양식 칸(회의록 「회의내용」 등)에 글이 적어 위아래가 비면 top으로 위에 붙인다.
    python paper.py emph <작업본.hwpx> <pid> "구절" [--bold] [--underline] [--color 빨강|파랑|남색|초록|주황|#RRGGBB]
        문단 안 한 구절만 꾸민다(기한·날짜·핵심어 강조). 한 문단에 여러 구절이면 여러 번 부른다.
    python paper.py suggest <작업본.hwpx> <pid> [<pid> …] [--off]
        사용자가 주지 않은 내용을 보강해 넣은 문단을 「제안」으로 표시한다(검토 화면에서 노란 바탕·「제안」).
        사용자가 고치면 표시가 저절로 빠지고, 지우라면 delete로 지운다. 한글 파일에는 아무 표시도 남지 않는다.
    python paper.py verify <작업본.hwpx> [--base 바탕.hwpx]
        확정 전 자동 검사: 고정 사항 값이 다 들어갔는지, 양식(바탕 문서)의 옛 날짜·전화·주소·금액·기관명·문장이
        그대로 남았는지, 공문 표기(날짜 띄어쓰기·시간·금액 쉼표·금액 한글 병기·「끝.」)·요일.
        --base를 주지 않으면 forms.py copy가 기록해 둔 양식 글(.기록/양식글.json)과 비교한다.
        결과: {"ok", "missing_fixed", "leftover_values", "leftover_lines", "format", "weekday", "note"}
    python paper.py fit <작업본.hwpx> [--pages N] [--shrink] [--report]
        자동 줄 다듬기(한글 필요). 여러 번 돌려도 이전 fit이 바꾼 것을 되돌린 뒤 다시 맞춘다(겹쳐 줄지 않음).
          1) 줄 나눔을 어절 단위로(낱말이 줄 끝에서 잘리지 않게)
          2) 마지막 줄에 한두 낱말만 남은 문단은 그 문단만 자간을 줄여(최대 -10%) 한 줄을 당김
          3) 쪽 끝에 홀로 남은 제목은 '다음 문단과 함께'를 켜서 다음 쪽 내용과 붙임
          4) --pages N: 넘치면 줄간격·문단 간격을 같은 비율로(최대 약 18%) 줄이고,
             모자라면 같은 비율로 늘려(최대 15%) 보고, 그래도 모자라면 "underfill"로 알린다(빈 쪽으로 채우지 않음)
          5) --shrink: 그래도 넘치면 글자 크기를 같은 비율로(본문 11.5pt까지). 사용자가 허락했을 때만.
          --report: 아무것도 바꾸지 않고 낱말 잘림·홀로 남은 제목·짧은 끝줄·쪽수만 알려 준다("원본 모양 그대로" 요청일 때).
        결과: {"pages", "tightened", "suggest_shorten", "word_splits", "orphan_headings", "line_scale", "font_scale", "note"}
    python paper.py serve <작업본.hwpx> [--no-open] [--timeout 분]
        검토 화면을 띄우고 기다린다. **Claude Code에서는 백그라운드로 실행**한다.
        사용자의 더블클릭 수정은 그 자리에서 작업본에 바로 반영된다(이 명령이 고친다).
        「Claude에게 의견 전송」·「확정하고 한글 파일로 만들기」를 누르면 결과를 출력하고 끝난다.

검토 결과(serve의 마지막 줄):
    {"ok": true, "event": "feedback"|"confirm"|"timeout", "version": 3,
     "comments": [{"pid": "p12", "no": 5, "page": 1, "para": "문단 글 앞부분", "text": "의견"}],
     "overall": "전체 의견", "edited": [{"pid": "p7", "before": "…", "after": "…"}],   # 이미 작업본에 반영됨
     "locked": ["마감한 문단 글", …], "fixed": {"날짜": "…"}, "warnings": [...]}

마감: 사용자가 마감한 문단(직접 고친 문단 포함)의 글은 `.기록/마감.json`에 남는다.
      다음 판을 띄울 때 그 글이 작업본에서 사라졌으면 가장 비슷한 문단을 원래 글로 되돌리고 경고한다.
고정 사항: `시안/고정.json` ({"날짜": "…"}). 화면에서 고칠 수 있고, 문서에 값이 없으면 경고한다.
"""
import datetime
import difflib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hwpx_edit as hx  # noqa: E402

DAYS = "월화수목금토일"


# ================================================================ 문단 모델
def _unesc(s):
    return html.unescape(s)


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


TOK = re.compile(r"<hp:p[ >]|</hp:p>|<hp:t>|<hp:t/>|<hp:tbl[ >]|</hp:tbl>")


def scan(t):
    """section XML에서 문단을 문서 순서대로 찾는다. 각 문단: start, end, t_spans(내용 위치), in_table."""
    out, stack, tbl = [], [], 0
    pos = 0
    while True:
        m = TOK.search(t, pos)
        if not m:
            break
        g = m.group()
        if g.startswith("<hp:p"):
            head = t[m.start():t.find(">", m.start())]
            stack.append({"start": m.start(), "t": [], "table": tbl > 0, "pb": 'pageBreak="1"' in head})
            pos = m.end()
        elif g == "</hp:p>":
            p = stack.pop()
            p["end"] = m.end()
            out.append(p)
            pos = m.end()
        elif g == "<hp:t>":
            close = t.find("</hp:t>", m.end())
            if stack:
                stack[-1]["t"].append((m.end(), close))
            pos = close + 7
        elif g == "<hp:t/>":
            pos = m.end()
        elif g.startswith("<hp:tbl"):
            tbl += 1
            pos = m.end()
        else:
            tbl -= 1
            pos = m.end()
    out.sort(key=lambda p: p["start"])
    return out


def para_text(t, p):
    return "".join(_unesc(re.sub(r"<[^>]+>", "", t[a:b])) for a, b in p["t"])


def model(path):
    infos, data = hx.load(path)
    paras = []
    for n in hx.sections(data):
        t = data[n].decode("utf-8")
        ps = scan(t)
        tops = [p for p in ps if not any(q is not p and q["start"] < p["start"] and q["end"] >= p["end"] for q in ps)]
        for p in ps:
            p["sec"] = n
            p["text"] = para_text(t, p)
            m = re.search(r'paraPrIDRef="(\d+)"', t[p["start"]:t.find(">", p["start"])])
            p["pp"] = m.group(1) if m else None
            p["outer_start"] = next((q["start"] for q in tops if q["start"] <= p["start"] and q["end"] >= p["end"]), p["start"])
            p["box"] = False
            if p["table"]:   # 행 2개 이하·글 40자 이하 표 = 장·절 제목 상자
                sp = hx.element_span(t, p["start"] + 3, "tbl")
                if sp:
                    tb = t[sp[0]:sp[1]]
                    rc = re.search(r'rowCnt="(\d+)"', tb)
                    p["box"] = bool(rc and int(rc.group(1)) <= 2 and len(re.sub(r"<[^>]+>", "", tb).strip()) <= 40)
            paras.append(p)
    for i, p in enumerate(paras, 1):
        p["pid"] = f"p{i}"
    by_start = {(p["sec"], p["start"]): p["pid"] for p in paras}
    for p in paras:
        p["outer"] = by_start.get((p["sec"], p["outer_start"]), p["pid"])
    return infos, data, paras


def strip_lineseg(data):
    for n in hx.sections(data):
        t = data[n].decode("utf-8")
        data[n] = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", t, flags=re.S).encode("utf-8")


def _distribute(old_parts, new):
    """서식 보존: 글자 단위로 옛 글과 새 글을 비교해, 그대로인 글자는 원래 조각(=원래 글자 모양)에,
    새로 들어간 글자는 바로 앞 글자의 조각에 넣는다. 굵게·색 등이 섞인 문단을 고쳐도 모양이 유지된다."""
    old = "".join(old_parts)
    if not old:
        return [new] + [""] * (len(old_parts) - 1)
    lead_ws = len(old) - len(old.lstrip())
    if lead_ws and new and not new[0].isspace():   # 새 글이 공백 없이 시작하면 원래 들여쓰기 공백은 둔다
        new = old[:lead_ws] + new
    owner = [i for i, s in enumerate(old_parts) for _ in s]
    out = [""] * len(old_parts)
    mo, mn = LABEL.match(old), LABEL.match(new)
    if mo and mn and mo.end() < len(old):   # 앞머리 꼬리표 「(기간)」와 나머지를 따로 맞춘다
        _assign(old[:mo.end()], owner[:mo.end()], new[:mn.end()], out)
        _assign(old[mo.end():], owner[mo.end():], new[mn.end():], out)
    else:
        _assign(old, owner, new, out)
    return out


LABEL = re.compile(r"^[\s\-–◦❍○●•·▪ㅇo□■※]*[\(<\[][^()<>\[\]]{1,14}[\)>\]]")


def _assign(old, owner, new, out):
    """old(글자마다 조각 번호 owner)를 new로 바꿀 때 new 글자를 조각에 나눠 담는다.
    거의 다른 글(비슷한 정도 0.4 미만)이면 글자가 가장 많은 조각 하나에 몰아 넣고,
    두 글자 이하의 우연한 일치에는 옛 모양을 남기지 않는다."""
    if not new:
        return
    if len(set(owner)) == 1:
        out[owner[0]] += new
        return
    sm = difflib.SequenceMatcher(None, old, new, autojunk=False)
    if sm.ratio() < 0.4:
        # 문단의 바탕 모양 = 마지막 글자(공백 아닌)의 조각. 굵은 강조 조각이 커도 새 글 전체로 번지지 않게
        k = max((i for i, ch in enumerate(old) if not ch.isspace()), default=len(old) - 1)
        out[owner[k]] += new
        return
    ops = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if ops and ops[-1][0] != "equal" and (tag != "equal" or (i2 - i1 <= 2 and i1 > 0)):
            ops[-1] = ("replace", ops[-1][1], i2, ops[-1][3], j2)
            continue
        ops.append((tag, i1, i2, j1, j2))
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            for k in range(i2 - i1):
                out[owner[i1 + k]] += new[j1 + k]
        elif i1 < i2:
            out[owner[i1]] += new[j1:j2]
        else:
            out[owner[i1 - 1] if i1 > 0 else owner[0]] += new[j1:j2]


def _set_in_section(t, p, new):
    """문단 p(이 section 안 위치)의 글을 new로 바꾼 section 문자열(문단 안 글자 모양 보존)."""
    if p["t"]:
        old_parts = [_unesc(re.sub(r"<[^>]+>", "", t[x:y])) for x, y in p["t"]]
        parts = _distribute(old_parts, new)
        pieces, last = [], p["start"]
        for (x, y), part in zip(p["t"], parts):
            pieces.append(t[last:x])
            pieces.append(_esc(part))
            last = y
        return t[:p["start"]] + "".join(pieces) + t[last:]
    new = _esc(new)
    seg = t[p["start"]:p["end"]]
    m = re.search(r"<hp:run ([^>]*?)/>", seg)
    if m:
        seg = seg[:m.start()] + f"<hp:run {m.group(1)}><hp:t>{new}</hp:t></hp:run>" + seg[m.end():]
    else:
        m = re.search(r"</hp:run>", seg)
        if not m:
            return t
        seg = seg[:m.start()] + f"<hp:t>{new}</hp:t>" + seg[m.start():]
    return t[:p["start"]] + seg + t[p["end"]:]


HYPER = re.compile(r'<hp:ctrl>\s*<hp:fieldBegin [^>]*type="HYPERLINK".*?</hp:fieldBegin>\s*</hp:ctrl>', re.S)


def _strip_links(seg):
    """문단 안 하이퍼링크(필드 시작·끝)를 지운다. 글은 남긴다."""
    ids = re.findall(r'<hp:fieldBegin [^>]*?id="(\d+)"[^>]*type="HYPERLINK"', seg) + \
        re.findall(r'<hp:fieldBegin [^>]*type="HYPERLINK"[^>]*?\bid="(\d+)"', seg)
    if not ids:
        return seg
    seg = HYPER.sub("", seg)
    for i in set(ids):
        seg = re.sub(r'<hp:ctrl>\s*<hp:fieldEnd [^>]*beginIDRef="%s"[^>]*/>\s*</hp:ctrl>' % i, "", seg)
    return seg


def _plain_color(seg, hedit, red_only=False):
    """표 칸 글을 새 글로 바꿨을 때, 옛 글의 강조 글자색(빨강·파랑 등)이 새 글에 묻어 가지 않게 검정으로.
    밝은 글자색(어두운 칸 바탕의 흰 글자 등)은 그대로 둔다."""
    def dark(c):
        r, g, b = int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
        return (0.299 * r + 0.587 * g + 0.114 * b) / 255 < 0.6
    def fix(m):
        cp = m.group(1)
        col = hedit.char_color(cp)
        if col and col != "#000000" and dark(col) and (not red_only or (int(col[1:3], 16) > 150 and int(col[3:5], 16) < 90)):
            return f'charPrIDRef="{hedit.char_variant(cp, color="#000000")}"'
        return m.group()
    return re.sub(r'(?<=<hp:run )charPrIDRef="(\d+)"', fix, seg)


def set_texts(path, changes, out=None):
    """changes: {pid: 새 글}. 같은 section 안에서는 뒤쪽부터 바꿔 위치가 어긋나지 않게 한다."""
    import blocks
    infos, data, paras = model(path)
    hedit = blocks.HeaderEdit(data["Contents/header.xml"].decode("utf-8"))
    by = {p["pid"]: p for p in paras}
    missing = [k for k in changes if k not in by]
    for n in hx.sections(data):
        t = data[n].decode("utf-8")
        targets = sorted((by[k] for k in changes if k in by and by[k]["sec"] == n), key=lambda p: -p["start"])
        for p in targets:
            new = str(changes[p["pid"]])
            seg = t[p["start"]:p["end"]]
            q = dict(p, start=0, end=len(seg), t=[(x - p["start"], y - p["start"]) for x, y in p["t"]])
            if "\n" in new and not re.search(r"<hp:tbl[ >]", seg):   # 줄마다 같은 모양 문단
                seg2 = "".join(_set_in_section(seg, q, ln) for ln in new.split("\n"))
            else:
                seg2 = _set_in_section(seg, q, new)
            had_link = 'type="HYPERLINK"' in seg2
            seg2 = _strip_links(seg2)   # 양식의 옛 누리집 주소(하이퍼링크)가 새 글에 남지 않게
            if had_link:   # 링크를 걷어낸 글에 남은 링크 모양(파랑·보라 글자, 밑줄)도 보통 글자로
                seg2 = re.sub(r'(?<=<hp:run )charPrIDRef="(\d+)"',
                              lambda m: f'charPrIDRef="{hedit.char_variant(m.group(1), color="#000000", underline=False)}"'
                              if hedit.char_underlined(m.group(1)) else m.group(), seg2)
            old_t, new_t = NORM.sub("", p["text"]), NORM.sub("", new)
            if p["table"] and new_t and new_t != old_t:   # 칸 글이 바뀌면 그 칸의 강조색(빨강 등)은 뜻을 잃는다
                seg2 = _plain_color(seg2, hedit)
            elif not p["table"] and new_t and difflib.SequenceMatcher(None, old_t, new_t).ratio() < 0.4:
                seg2 = _plain_color(seg2, hedit, red_only=True)   # 본문 줄: 옛 「※ 기한 엄수」 같은 빨간 강조만 뺀다
            t = t[:p["start"]] + seg2 + t[p["end"]:]
        data[n] = t.encode("utf-8")
    data["Contents/header.xml"] = hedit.result().encode("utf-8")
    strip_lineseg(data)
    hx.save(out or path, infos, data)
    return missing


def _cell_of(t, p):
    span = hx.element_span(t, p["start"] + 3, "tc")
    return span


def cmd_clone(path, pid, text, before=False):
    infos, data, paras = model(path)
    p = next((x for x in paras if x["pid"] == pid), None)
    if not p:
        return {"ok": False, "reason": f"{pid} 없음"}
    t = data[p["sec"]].decode("utf-8")
    seg = t[p["start"]:p["end"]]
    if "<hp:tbl" in seg:
        return {"ok": False, "reason": "표가 든 문단은 복제할 수 없습니다. 표 행은 clone-row를 쓰세요."}
    q = dict(p)
    q["start"], q["end"] = 0, len(seg)
    q["t"] = [(a - p["start"], b - p["start"]) for a, b in p["t"]]
    seg2 = _set_in_section(seg, q, text)
    pos = p["start"] if before else p["end"]
    data[p["sec"]] = (t[:pos] + seg2 + t[pos:]).encode("utf-8")
    strip_lineseg(data)
    hx.save(path, infos, data)
    return {"ok": True, "note": "뒤쪽 pid가 하나씩 밀렸습니다. 다시 paras로 확인하세요."}


def cmd_delete(path, pids, force=False):
    infos, data, paras = model(path)
    by = {p["pid"]: p for p in paras}
    done, emptied, refused = [], [], []
    if not force:
        for k in list(pids):
            if k in by:
                seg = data[by[k]["sec"]].decode("utf-8")[by[k]["start"]:by[k]["end"]]
                if re.search(r"<hp:(tbl|rect|pic|container|ellipse|ole)[ >]", seg):
                    refused.append(k)
        pids = [k for k in pids if k not in refused]
    sel = [by[k] for k in dict.fromkeys(pids) if k in by]   # 다른 고른 문단 안에 든 문단은 바깥 것을 지울 때 함께 사라진다
    pids = [p["pid"] for p in sel if not any(q is not p and q["sec"] == p["sec"] and q["start"] <= p["start"] and p["end"] <= q["end"]
                                             for q in sel)]
    for n in hx.sections(data):
        t = data[n].decode("utf-8")
        for p in sorted((by[k] for k in pids if k in by and by[k]["sec"] == n), key=lambda p: -p["start"]):
            cell = _cell_of(t, p)
            if cell:
                inside = [x for x in scan(t[cell[0]:cell[1]]) if not x["table"] or True]
                own = [x for x in scan(t[cell[0]:cell[1]])]
                if len(own) <= 1:
                    t = _set_in_section(t, p, "")
                    if force:   # 칸 안 그림(로고 등)·글상자도 함께 지운다
                        seg = t[p["start"]:p["end"]]
                        seg2 = re.sub(r"<hp:(pic|rect|ellipse|container|ole)\b[^>]*>.*?</hp:\1>", "", seg, flags=re.S)
                        t = t[:p["start"]] + seg2 + t[p["end"]:]
                    emptied.append(p["pid"])
                    continue
            t = t[:p["start"]] + t[p["end"]:]
            done.append(p["pid"])
        data[n] = t.encode("utf-8")
    strip_lineseg(data)
    hx.save(path, infos, data)
    res = {"ok": not refused, "deleted": done, "emptied": emptied}
    if refused:
        res["refused"] = refused
        res["reason"] = ("표·상자·그림을 품은 문단이라 지우지 않았습니다. 정말 지우려면 --force를 붙이세요"
                         "(outline에서 그 블록이 무엇인지 먼저 확인).")
    return res


def _row_ctx(path, pid):
    infos, data, paras = model(path)
    p = next((x for x in paras if x["pid"] == pid), None)
    if not p or not p["table"]:
        return None
    t = data[p["sec"]].decode("utf-8")
    ts, te = hx.element_span(t, p["start"] + 3, "tbl")
    tbl = t[ts:te]
    rows = hx.top_rows(tbl)
    rel = p["start"] - ts
    ri = next(i for i, (a, b) in enumerate(rows) if a <= rel < b)
    return infos, data, p, t, ts, te, tbl, rows, ri


def _renumber(tbl, rows_xml):
    out = []
    for i, r in enumerate(rows_xml):
        r = re.sub(r'(<hp:cellAddr colAddr="\d+" rowAddr=")\d+(")', lambda m: f"{m.group(1)}{i}{m.group(2)}", r)
        out.append(r)
    return out


def cmd_clone_row(path, pid, count=1):
    ctx = _row_ctx(path, pid)
    if not ctx:
        return {"ok": False, "reason": "표 칸 안의 문단 pid가 아닙니다"}
    infos, data, p, t, ts, te, tbl, rows, ri = ctx
    row = tbl[rows[ri][0]:rows[ri][1]]
    if re.search(r'rowSpan="([2-9]|\d{2,})"', row):
        return {"ok": False, "reason": "세로로 합친 칸이 있는 행은 복제할 수 없습니다"}
    blank = row
    for q in sorted(scan(row), key=lambda q: -q["start"]):
        blank = _set_in_section(blank, q, "")
    rows_xml = [tbl[a:b] for a, b in rows]
    rows_xml[ri + 1:ri + 1] = [blank] * count
    rows_xml = _renumber(tbl, rows_xml)
    head, tail = tbl[:rows[0][0]], tbl[rows[-1][1]:]
    head = re.sub(r'rowCnt="(\d+)"', lambda m: f'rowCnt="{len(rows_xml)}"', head, count=1)
    new_tbl = head + "".join(rows_xml) + tail
    data[p["sec"]] = (t[:ts] + new_tbl + t[te:]).encode("utf-8")
    strip_lineseg(data)
    hx.save(path, infos, data)
    return {"ok": True, "rows": len(rows_xml), "note": "새 행의 칸은 비어 있습니다. paras로 새 pid를 확인해 set으로 채우세요."}


def cmd_delete_row(path, pid):
    ctx = _row_ctx(path, pid)
    if not ctx:
        return {"ok": False, "reason": "표 칸 안의 문단 pid가 아닙니다"}
    infos, data, p, t, ts, te, tbl, rows, ri = ctx
    import blocks
    rows_xml = [tbl[a:b] for a, b in rows]
    cells = [blocks._cells(r) for r in rows_xml]
    rh = [max([c["h"] for c in cs if c["rs"] == 1] or [0]) for cs in cells]

    def span_set(x, rs=None, h=None, row=None):
        tail_at = x.rfind("</hp:subList>")
        head_, tail_ = x[:tail_at], x[tail_at:]
        if rs is not None:
            tail_ = re.sub(r'(<hp:cellSpan colSpan="\d+" rowSpan=")\d+', lambda m: f"{m.group(1)}{rs}", tail_, count=1)
        if h is not None:
            tail_ = re.sub(r'(<hp:cellSz width="\d+" height=")\d+', lambda m: f"{m.group(1)}{max(283, h)}", tail_, count=1)
        return head_ + tail_
    # 위에서 이 행까지 세로로 합친 칸은 한 행 줄인다
    for r_ in range(ri):
        for c in cells[r_]:
            if c["rs"] > 1 and r_ + c["rs"] - 1 >= ri:
                new = span_set(c["xml"], rs=c["rs"] - 1, h=c["h"] - (rh[ri] or 0))
                rows_xml[r_] = rows_xml[r_].replace(c["xml"], new, 1)
    # 이 행에서 시작해 아래로 합친 칸은 다음 행으로 옮긴다
    moving = [c for c in cells[ri] if c["rs"] > 1]
    if moving and ri + 1 < len(rows_xml):
        nxt = rows_xml[ri + 1]
        ncells = blocks._cells(nxt)
        for c in moving:
            new = span_set(c["xml"], rs=c["rs"] - 1, h=c["h"] - (rh[ri] or 0))
            after = [x for x in ncells if x["col"] < c["col"]]
            pos = after[-1]["end"] if after else nxt.find(">") + 1
            nxt = nxt[:pos] + new + nxt[pos:]
            ncells = blocks._cells(nxt)
        rows_xml[ri + 1] = nxt
    del rows_xml[ri]
    rows_xml = _renumber(tbl, rows_xml)
    head, tail = tbl[:rows[0][0]], tbl[rows[-1][1]:]
    head = re.sub(r'rowCnt="(\d+)"', lambda m: f'rowCnt="{len(rows_xml)}"', head, count=1)
    data[p["sec"]] = (t[:ts] + head + "".join(rows_xml) + tail + t[te:]).encode("utf-8")
    strip_lineseg(data)
    hx.save(path, infos, data)
    return {"ok": True, "rows": len(rows_xml)}


def _col_widths(rows_cells, ncol):
    """열마다 너비: 합치지 않은 칸에서 읽고, 없으면 합친 칸 너비를 나눠 어림."""
    w = [None] * ncol
    for cells in rows_cells:
        for c in cells:
            if c["cs"] == 1 and c["col"] < ncol and w[c["col"]] is None:
                w[c["col"]] = c["w"]
    for cells in rows_cells:
        for c in cells:
            span = range(c["col"], min(ncol, c["col"] + c["cs"]))
            miss = [k for k in span if w[k] is None]
            if miss:
                known = sum(w[k] for k in span if w[k] is not None)
                for k in miss:
                    w[k] = max(1, (c["w"] - known) // len(miss))
    return [x or 1 for x in w]


def _set_cell_geom(x, col=None, cs=None, w=None, blank=False):
    tail_at = x.rfind("</hp:subList>")
    head, tail = x[:tail_at], x[tail_at:]
    if col is not None:
        tail = re.sub(r'(<hp:cellAddr colAddr=")\d+', lambda m: f"{m.group(1)}{col}", tail, count=1)
    if cs is not None:
        tail = re.sub(r'(<hp:cellSpan colSpan=")\d+', lambda m: f"{m.group(1)}{cs}", tail, count=1)
    if w is not None:
        tail = re.sub(r'(<hp:cellSz width=")\d+', lambda m: f"{m.group(1)}{w}", tail, count=1)
    if blank:
        for q in sorted(scan(head), key=lambda q: -q["start"]):
            head = _set_in_section(head, q, "")
    return head + tail


def cmd_col(path, pid, op, before=False):
    """표 열 하나를 복제(op='clone', 오른쪽에 빈 열; before면 왼쪽)하거나 지운다(op='delete').
    합친 칸(가로로 여러 열을 덮는 칸)은 지우지 않고 넓히거나 좁힌다. 표 전체 너비는 그대로(열 너비를 같은 비율로)."""
    import blocks
    ctx = _row_ctx(path, pid)
    if not ctx:
        return {"ok": False, "reason": "표 칸 안의 문단 pid가 아닙니다"}
    infos, data, p, t, ts, te, tbl, rows, ri = ctx
    rows_xml = [tbl[a:b] for a, b in rows]
    rows_cells = [blocks._cells(r) for r in rows_xml]
    rel = p["start"] - ts - rows[ri][0]
    me = next((c for c in rows_cells[ri] if c["start"] <= rel < c["end"]), None)
    if not me:
        return {"ok": False, "reason": "칸을 찾지 못했습니다"}
    if me["cs"] > 1:
        return {"ok": False, "reason": "가로로 합친 칸입니다. 합치지 않은 칸(같은 열의 다른 행) 안의 pid를 주세요"}
    c0 = me["col"]
    ncol = int(re.search(r'colCnt="(\d+)"', tbl).group(1))
    widths = _col_widths(rows_cells, ncol)
    total = sum(widths)
    if op == "delete":
        if ncol <= 1:
            return {"ok": False, "reason": "열이 하나뿐입니다"}
        neww = widths[:c0] + widths[c0 + 1:]
    else:
        at = c0 if before else c0 + 1
        neww = widths[:at] + [widths[c0]] + widths[at:]
    fixed0 = 0 if c0 == 0 else neww[0]   # 첫 열(항목 이름 열)은 너비를 그대로 두고 나머지 열에서 맞춘다
    rest = sum(neww) - fixed0
    s = (total - fixed0) / rest if rest else 1
    neww = ([fixed0] if fixed0 else []) + [max(1, int(round(w * s))) for w in neww[(1 if fixed0 else 0):]]
    neww[-1] += total - sum(neww)
    out_rows = []
    for r, cells in zip(rows_xml, rows_cells):
        pieces, last = [], 0
        for c in cells:
            pieces.append(r[last:c["start"]])
            last = c["end"]
            a, b = c["col"], c["col"] + c["cs"]   # 이 칸이 덮는 열 [a, b)
            x = c["xml"]
            if op == "delete":
                if a == c0 and c["cs"] == 1:
                    continue   # 지운 열의 칸
                na = a - 1 if a > c0 else a
                ncs = c["cs"] - 1 if a <= c0 < b else c["cs"]
            else:
                at = c0 if before else c0 + 1
                if c["cs"] > 1 and a <= c0 < b:   # 복제하는 열을 덮는 합친 칸은 한 열 넓힌다(시작 열 그대로)
                    na, ncs = a, c["cs"] + 1
                else:
                    na, ncs = (a + 1 if a >= at else a), c["cs"]
            x2 = _set_cell_geom(x, col=na, cs=ncs, w=sum(neww[na:na + ncs]))
            if op != "delete" and a == c0 and c["cs"] == 1:   # 복제할 열의 칸: 빈 사본을 옆에
                at = c0 if before else c0 + 1
                dup = _set_cell_geom(x, col=at, cs=1, w=neww[at], blank=True)
                inner = next((q for q in cells if q["col"] + q["cs"] == c0 and q["cs"] == 1), None)
                ibf = inner and re.search(r'borderFillIDRef="(\d+)"', inner["xml"][:inner["xml"].find(">")])
                if before:
                    x2 = _set_cell_geom(x, col=c0 + 1, cs=1, w=neww[c0 + 1])
                    if c0 == 0:   # 첫 열 앞에 넣으면 원래 첫 열 칸은 안쪽 칸 테두리로
                        right = next((q for q in cells if q["col"] == c0 + 1 and q["cs"] == 1), None)
                        rbf = right and re.search(r'borderFillIDRef="(\d+)"', right["xml"][:right["xml"].find(">")])
                        if rbf:
                            x2 = re.sub(r'borderFillIDRef="\d+"', f'borderFillIDRef="{rbf.group(1)}"', x2, count=1)
                    pieces.append(dup + x2)
                else:
                    if c0 + 1 == len(widths) and ibf:   # 마지막 열 뒤에 넣으면 원래 마지막 열 칸은 안쪽 칸 테두리로
                        x2 = re.sub(r'borderFillIDRef="\d+"', f'borderFillIDRef="{ibf.group(1)}"', x2, count=1)
                    pieces.append(x2 + dup)
                continue
            pieces.append(x2)
        pieces.append(r[last:])
        out_rows.append("".join(pieces))
    head, tail = tbl[:rows[0][0]], tbl[rows[-1][1]:]
    head = re.sub(r'colCnt="\d+"', f'colCnt="{len(neww)}"', head, count=1)
    head = re.sub(r"<hp:cellzoneList>.*?</hp:cellzoneList>", "", head, flags=re.S)
    data[p["sec"]] = (t[:ts] + head + "".join(out_rows) + tail + t[te:]).encode("utf-8")
    strip_lineseg(data)
    hx.save(path, infos, data)
    return {"ok": True, "cols": len(neww),
            "note": ("열을 지웠습니다." if op == "delete" else "빈 열을 넣었습니다. paras로 새 pid를 확인해 set으로 채우세요.")
            + " 합친 칸은 그대로 두고 넓이만 맞췄습니다. 표 전체 너비는 같습니다."}


ALIGN = {"LEFT": "왼쪽", "RIGHT": "오른쪽", "CENTER": "가운데", "JUSTIFY": "양쪽", "DISTRIBUTE": "배분", "DISTRIBUTE_SPACE": "나눔"}


def cell_positions(data, paras):
    """표 칸 문단의 위치: {pid: "표3 2행 1열"} (표 번호는 문서 순서, 행·열은 1부터)."""
    out, tbl_no = {}, {}
    for p in paras:
        if not p["table"]:
            continue
        t = data[p["sec"]].decode("utf-8")
        tb = hx.element_span(t, p["start"] + 3, "tbl")
        tc = hx.element_span(t, p["start"] + 3, "tc")
        if not tb or not tc:
            continue
        key = (p["sec"], tb[0])
        tbl_no.setdefault(key, len(tbl_no) + 1)
        tail = t[tc[0]:tc[1]]
        tail = tail[tail.rfind("</hp:subList>"):]
        m = re.search(r'colAddr="(\d+)" rowAddr="(\d+)"', tail)
        if m:
            out[p["pid"]] = f"표{tbl_no[key]} {int(m.group(2)) + 1}행 {int(m.group(1)) + 1}열"
    return out


def para_looks(data, paras):
    """문단마다 '가운데·휴먼명조 14pt·굵게' 같은 모양 요약. 빈 문단의 역할(간격 줄인지 본문 줄인지)을 가리는 데 쓴다."""
    h = data["Contents/header.xml"].decode("utf-8")
    fonts = {}
    m = re.search(r'<hh:fontface lang="HANGUL".*?</hh:fontface>', h, re.S)
    if m:
        fonts = dict(re.findall(r'<hh:font id="(\d+)" face="([^"]+)"', m.group()))
    out = {}
    for p in paras:
        seg = data[p["sec"]].decode("utf-8")[p["start"]:p["end"]]
        pp = re.search(r'paraPrIDRef="(\d+)"', seg)
        cp = re.search(r'charPrIDRef="(\d+)"', seg)
        bits = []
        if pp:
            a = re.search(r'<hh:paraPr id="%s"[ >].*?<hh:align horizontal="(\w+)"' % pp.group(1), h, re.S)
            ls = re.search(r'<hh:paraPr id="%s"[ >].*?<hh:lineSpacing type="PERCENT" value="(\d+)"' % pp.group(1), h, re.S)
            if a:
                bits.append(ALIGN.get(a.group(1), a.group(1)))
            if ls:
                bits.append(f"줄간격 {ls.group(1)}%")
        if cp:
            c = re.search(r'<hh:charPr id="%s" height="(\d+)".*?</hh:charPr>' % cp.group(1), h, re.S)
            if c:
                f = re.search(r'<hh:fontRef hangul="(\d+)"', c.group())
                bits.append(f'{fonts.get(f.group(1), "") if f else ""} {int(c.group(1)) / 100:g}pt'.strip())
                if "<hh:bold" in c.group():
                    bits.append("굵게")
        out[p["pid"]] = "·".join(bits)
    return out


# ================================================================ 그리기 + 짝짓기
def kordoc_cmd():
    exe = shutil.which("kordoc")
    if exe:
        return [exe]
    npx = shutil.which("npx")
    return [npx, "-y", "kordoc@4.7.2"] if npx else None


def render(path):
    """작업본을 SVG로 그린다(조판 캐시를 지운 사본으로). (svg 문자열, 쪽 수)"""
    infos, data = hx.load(path)
    strip_lineseg(data)
    tmpdir = tempfile.mkdtemp(prefix="gongmun-render-")
    tmp = os.path.join(tmpdir, "r.hwpx")
    hx.save(tmp, infos, data)
    cmd = kordoc_cmd()
    if not cmd:
        raise RuntimeError("kordoc을 찾을 수 없습니다(Node.js 필요)")
    out = os.path.join(tmpdir, "r.svg")
    r = subprocess.run(cmd + ["render", tmp, "-o", out, "--silent"], capture_output=True, text=True, encoding="utf-8")
    if not os.path.exists(out):
        raise RuntimeError("그리기 실패: " + (r.stderr or r.stdout)[-300:])
    svg = open(out, encoding="utf-8").read()
    shutil.rmtree(tmpdir, ignore_errors=True)
    pages = len(re.findall(r'<g data-page="', svg))
    return svg, pages


NORM = re.compile(r"\s+")


def link(svg, paras):
    """SVG의 줄(<text>)을 문단과 짝지어 data-pid를 붙인다. 줄은 문서 순서로 나온다고 본다."""
    cand = [(p["pid"], KEYCLEAN.sub("", p["text"])) for p in paras if KEYCLEAN.sub("", p["text"])]
    i, used = 0, {}
    page = 0
    pieces, last = [], 0
    line_page = {}
    for m in re.finditer(r'<g data-page="(\d+)"|<text ([^>]*)>([^<]*)</text>', svg):
        if m.group(1):
            page = int(m.group(1))
            continue
        raw = _unesc(m.group(3))
        key = NORM.sub("", raw)
        pid = None
        if key:
            # 현재 문단의 남은 글이 이 줄로 시작하면 이어서, 아니면 앞으로 몇 문단 찾아 본다
            for j in range(i, min(i + 12, len(cand))):
                ppid, ptext = cand[j]
                rest = ptext[used.get(ppid, 0):]
                if rest.startswith(key) or (len(key) > 3 and key in rest[:len(key) + 6]):
                    pid = ppid
                    used[ppid] = used.get(ppid, 0) + (rest.find(key) + len(key))
                    if used[ppid] >= len(ptext):
                        i = j + 1
                    else:
                        i = j
                    break
        if pid:
            line_page.setdefault(pid, page)
            pieces.append(svg[last:m.start()])
            pieces.append(f'<text data-pid="{pid}" {m.group(2)}>{m.group(3)}</text>')
            last = m.end()
    pieces.append(svg[last:])
    out = "".join(pieces)
    out = re.sub(r'<svg ([^>]*?)width="[^"]+" height="[^"]+"', r'<svg \1', out, count=1)
    return out, line_page


KEYCLEAN = re.compile(r"[\s-]+")   # 공백과 사용자 정의 글자(번호 상자 등)는 줄 맞추기에서 뺀다
BULLET = re.compile(r"^[\-–·•Ÿ•]+")


def link_lines(texts, paras):
    """줄 글자 목록 → 각 줄의 pid(없으면 None). 문서 순서로 맞춰 가고, 안 맞으면 전체에서 찾는다."""
    cand = [(p["pid"], NORM.sub("", p["text"])) for p in paras if NORM.sub("", p["text"])]
    i, used, out = 0, {}, []
    for raw in texts:
        key = KEYCLEAN.sub("", raw)
        pid = None
        for k in (key, BULLET.sub("", key), key[1:] if len(key) > 3 else ""):   # 자동 글머리(-, Ÿ)·번호 글자는 문단 글에 없을 수 있다
            if not k or pid:
                continue
            for j in range(i, min(i + 15, len(cand))):
                ppid, pt = cand[j]
                rest = pt[used.get(ppid, 0):]
                if rest.startswith(k):
                    pid = ppid
                    used[ppid] = used.get(ppid, 0) + len(k)
                    i = j + 1 if used[ppid] >= len(pt) else j
                    break
            if not pid and len(k) >= 2:
                hit = [ppid for ppid, pt in cand if k in pt]
                if len(hit) == 1:
                    pid = hit[0]
        out.append(pid)
    return out


def hangul_available():
    if os.name != "nt":
        return False
    try:
        import win32com.client  # noqa: F401
        import fitz  # noqa: F401
        return True
    except ImportError:
        return False


class _HangulSession:
    """한글 프로그램 하나를 켜 둔 채 이 파이썬 프로세스가 끝날 때까지 다시 쓴다.

    한글은 자동화로 파일을 열 때 「접근 허용」 창을 띄울 수 있고, 그 허용은 켜져 있는 한글 하나에만 남는다.
    쪽 그림을 그릴 때마다 한글을 새로 켜면(쪽 다듬기 한 번에 10~20번) 그때마다 창이 다시 뜬다.
    그래서 한글을 다루는 일은 모두 전용 스레드 하나(COM 개체는 만든 스레드에서만 쓸 수 있다)에 맡긴다.
    검토 화면(serve)은 요청마다 다른 스레드에서 부르지만 실제 한글 호출은 이 스레드에서만 한다."""

    def __init__(self):
        import queue
        import threading
        self.jobs = queue.Queue()
        self.thread = None
        self.guard = threading.Lock()

    def _start(self, hwp_factory):
        hwp = hwp_factory()
        try:
            hwp.XHwpWindows.Item(0).Visible = False
        except Exception:
            pass
        try:   # 사용자가 한컴 공식 보안 모듈을 직접 등록해 두었으면 그것을 쓴다(없으면 아무 일도 하지 않음)
            hwp.RegisterModule("FilePathCheckDLL", "FilePathCheckerModule")
        except Exception:
            pass
        return hwp

    def _loop(self):
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        hwp = None
        try:
            while True:
                job = self.jobs.get()
                if job is None:
                    break
                fn, box, done = job
                for _ in range(2):   # 한글이 꺼졌거나 멈췄으면 새로 켜서 한 번 더
                    try:
                        if hwp is None:
                            hwp = self._start(lambda: win32com.client.Dispatch("HWPFrame.HwpObject"))
                        box.pop("err", None)
                        box["ok"] = fn(hwp)
                        break
                    except Exception as e:  # noqa: BLE001
                        box["err"] = e
                        try:
                            hwp.Quit()
                        except Exception:
                            pass
                        hwp = None
                done.set()
        finally:
            if hwp is not None:
                try:
                    hwp.Quit()
                except Exception:
                    pass
            pythoncom.CoUninitialize()

    def run(self, fn, timeout=600):
        import threading
        with self.guard:
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._loop, name="hangul", daemon=True)
                self.thread.start()
        box, done = {}, threading.Event()
        self.jobs.put((fn, box, done))
        if not done.wait(timeout):
            raise RuntimeError("한글이 응답하지 않습니다. 한글의 「접근 허용」 창이 떠 있으면 허용을 눌러 주세요.")
        if "ok" in box:
            return box["ok"]
        raise box["err"]

    def close(self):
        if self.thread is not None and self.thread.is_alive():
            self.jobs.put(None)
            self.thread.join(15)


HANGUL = _HangulSession()
import atexit  # noqa: E402
atexit.register(HANGUL.close)


def render_hangul(path):
    """한글로 PDF를 만들어 쪽 그림 + 줄 위치를 얻는다(실제 한글 조판 그대로).
    한글은 프로세스마다 하나만 켜 두고 다시 쓴다(HANGUL)."""
    import base64
    import fitz
    tmpdir = tempfile.mkdtemp(prefix="gongmun-hwp-")
    pdf = os.path.join(tmpdir, "r.pdf")
    src = os.path.abspath(path)

    def job(hwp):
        if not hwp.Open(src, "HWPX", "forceopen:true"):
            raise RuntimeError("한글이 작업본을 열지 못함")
        try:
            n = int(hwp.PageCount)
        except Exception:
            n = 0
        try:
            hwp.SaveAs(pdf, "PDF", "")
        finally:
            hwp.Clear(1)   # 문서를 닫아야 다음에 같은 파일을 고쳐 쓸 수 있다
        return n

    real_pages = HANGUL.run(job)
    doc = fitz.open(pdf)
    pages = []
    # 모아찍기: 한글 쪽수가 PDF 장 수보다 많으면 한 장을 가로로 나눠 쪽마다 따로 본다
    nup = 1
    if real_pages and len(doc) and real_pages > len(doc):
        nup = max(1, min(4, round(real_pages / len(doc))))
    for pg in doc:
        W, H = pg.rect.width, pg.rect.height
        raw = []
        for b in pg.get_text("dict")["blocks"]:
            for l in b.get("lines", []):
                tx = "".join(s["text"] for s in l["spans"])
                if tx.strip():
                    raw.append((l["bbox"], tx))
        n_here = nup if W > H else 1
        for k in range(n_here):
            x_lo, x_hi = W * k / n_here, W * (k + 1) / n_here
            if len(pages) >= (real_pages or 10 ** 6):
                break
            clip = fitz.Rect(x_lo, 0, x_hi, H)
            w, h = x_hi - x_lo, H
            png = pg.get_pixmap(dpi=144, clip=clip).tobytes("png")
            lines = []
            for (x0, y0, x1, y1), tx in raw:
                cx = (x0 + x1) / 2
                if x_lo <= cx < x_hi:
                    lines.append({"x": (x0 - x_lo) / w, "y": y0 / h, "w": (x1 - x0) / w, "h": (y1 - y0) / h, "text": tx})
            lines.sort(key=lambda l: (round(l["y"], 3), l["x"]))
            pages.append({"ratio": h / w, "img": "data:image/png;base64," + base64.b64encode(png).decode(), "lines": lines})
    doc.close()
    shutil.rmtree(tmpdir, ignore_errors=True)
    return pages


def attach_pids(pages, paras):
    texts = [l["text"] for p in pages for l in p["lines"]]
    pids = iter(link_lines(texts, paras))
    line_page = {}
    for n, p in enumerate(pages, 1):
        for l in p["lines"]:
            l["pid"] = next(pids)
            if l["pid"]:
                line_page.setdefault(l["pid"], n)
    return line_page


SENT_END = ("함", "음", "임", "됨", "다", ".")


HEAD_FONTS = ("헤드라인", "견고딕", "울릉도", "중고딕", "태고딕", "그래픽", "견명조")


def _pt(look):
    m = re.search(r"([\d.]+)pt", look or "")
    return float(m.group(1)) if m else 0.0


def heading_like(text, look="", box=False, body_pt=0.0):
    if re.search(r"[:：]\s*\S", text.strip()):   # 「주    관: ○○중학교」처럼 꼬리표: 값 줄은 목록 항목
        return False
    """쪽 끝에 홀로 남으면 안 되는 제목 줄인가.
    □·■·①·1.·가.·Ⅰ로 시작하는 짧은 줄, 제목 상자, 꼬리표만 있는 글머리 줄(「ㅇ (연수 일정)」)은 제목.
    내용이 붙은 글머리 줄(「ㅇ (예산 과목) 교원 연수비」, 「◦ 희망 교사 …」)과 문장(…함.)은 제목이 아니다."""
    t = text.strip()
    if t and "" <= t[0] <= "":   # 사용자 정의 글자(번호 상자 등)로 시작하면 번호 제목처럼 본다
        return len(t) <= 25 and not t.endswith(SENT_END)
    if not t or len(t) > 40:
        return False
    if box:
        return True
    if re.match(r"[□■❏▣◆◇▶▷►]", t):
        return True
    if re.match(r"([①-⑳]|\d{1,2}\.\s|\d{1,2}\)|[가-하]\.\s|[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ])", t):
        return len(t) <= 25 and not t.endswith(SENT_END)
    m = re.match(r"[◦❍○●•·▪\-–※ㅇoO>]\s*", t)
    if m:
        rest = t[m.end():].strip()
        if t.startswith("※"):
            return False
        if re.fullmatch(r"[\(<\[]?[^()<>\[\]]{1,14}[\)>\]]", rest):
            return True                      # 꼬리표만: (연수 일정), <운영 방법>
        return "굵게" in look and len(rest) <= 15 and not rest.endswith(SENT_END)
    # 글머리 글자가 없는 줄(그림 글머리 항목 포함): 굵거나 본문보다 크거나 제목 글꼴일 때만 제목
    if t.endswith(SENT_END) or len(t) > 30:
        return False
    big = body_pt and _pt(look) >= body_pt + 1
    return "굵게" in look or bool(big) or any(f in (look or "") for f in HEAD_FONTS)


def analyze(pages, paras, looks=None):
    """조판 결과 점검: 줄 끝에서 낱말이 잘린 곳, 쪽 끝에 홀로 남은 제목."""
    text = {p["pid"]: p for p in paras}
    from collections import Counter
    pts = Counter(_pt((looks or {}).get(p["pid"], "")) for p in paras if not p["table"] and NORM.sub("", p["text"]))
    pts.pop(0.0, None)
    body_pt = pts.most_common(1)[0][0] if pts else 0.0
    flat = [(n, l) for n, p in enumerate(pages, 1) for l in p["lines"] if l.get("pid")]
    splits = []
    for (n1, a), (n2, b) in zip(flat, flat[1:]):
        if a["pid"] != b["pid"] or a["text"].endswith(" ") or b["text"].startswith(" "):
            continue
        A, B = a["text"].rstrip(), b["text"].lstrip()
        if A and B and re.match(r"[가-힣]", A[-1]) and re.match(r"[가-힣]", B[0]):
            splits.append({"pid": a["pid"], "at": A[-6:] + "/" + B[:5], "table": bool(text.get(a["pid"], {}).get("table"))})
    orphans = []
    for n, p in enumerate(pages[:-1], 1):
        ls = [l for l in p["lines"] if l.get("pid")]
        if not ls:
            continue
        last = ls[-1]
        nxt = next((l for l in pages[n]["lines"] if l.get("pid")), None)
        para = text.get(last["pid"])
        nxt_para = text.get(nxt["pid"]) if nxt else None
        if nxt_para and nxt_para.get("pb"):
            continue
        if n == 1 and len(ls) <= 8:
            continue   # 줄이 적은 1쪽(표지)의 끝 줄(부서명 등)은 제목으로 보지 않는다
        intro = bool(para and nxt_para and nxt_para.get("table") and not nxt_para.get("box") and not para["table"]
                     and len(para["text"].strip()) <= 20 and not para["text"].strip().endswith(SENT_END)
                     and not re.search(r"[:：]\s*\S", para["text"]))
        is_head = not para or intro or heading_like(para["text"], (looks or {}).get(last["pid"], ""), para.get("box"), body_pt)
        if is_head and (para and (not para["table"] or para.get("box")) and len(para["text"].strip()) <= 40 and last["y"] + last["h"] > 0.72
                and sum(1 for l in ls if l["pid"] == last["pid"]) == 1 and nxt and nxt["pid"] != last["pid"]):
            orphans.append({"pid": last["pid"], "page": n, "text": para["text"].strip()[:30]})
            continue
        # 장 제목 + 짧은 설명 몇 줄만 쪽 끝에 남고 그 장의 표는 다음 쪽 첫머리로 넘어간 경우: 제목부터 다음 쪽으로
        if nxt_para and nxt_para.get("table") and not nxt_para.get("box"):
            tail_pids = []
            for l in reversed(ls):
                if l["pid"] not in tail_pids:
                    tail_pids.append(l["pid"])
                if len(tail_pids) > 4:
                    break
            tail_pids = tail_pids[:4]
            for k, pid_ in enumerate(tail_pids[1:], 1):   # 마지막 줄이 아닌, 그 위 1~3문단 중 제목
                hp = text.get(pid_)
                if not hp or (hp["table"] and not hp.get("box")):
                    break
                if heading_like(hp["text"], (looks or {}).get(pid_, ""), hp.get("box"), body_pt):
                    first_line = next(l for l in ls if l["pid"] == pid_)
                    between = [text.get(q) for q in tail_pids[:k]]
                    if first_line["y"] > 0.55 and all(b and not b["table"] for b in between) \
                            and sum(1 for l in ls if l["pid"] in tail_pids[:k]) <= 4:
                        orphans.append({"pid": pid_, "page": n, "text": hp["text"].strip()[:30], "kind": "section_before_table"})
                    break
    return splits, orphans


def build_view(path, paras):
    """화면용 쪽 데이터. 한글이 있으면 한글 조판(정확), 없으면 kordoc 그림(근사)."""
    if hangul_available():
        try:
            pages = render_hangul(path)
            line_page = attach_pids(pages, paras)
            return {"kind": "hangul", "pages": pages}, line_page
        except Exception as e:  # 한글 자동화 실패 시 kordoc으로
            sys.stderr.write(f"한글 그리기 실패, kordoc으로 그립니다: {e}\n")
    svg, _ = render(path)
    svg, line_page = link(svg, paras)
    return {"kind": "kordoc", "svg": svg}, line_page


# ================================================================ 자동 줄 다듬기
FIT_MAX = 10          # 자간은 최대 -10%까지
SHORT_TAIL = 0.14     # 마지막 줄이 줄 너비의 14% 이하면(한두 낱말) 당긴다
BODY_MIN = 1150       # 글자 비율을 줄여도 본문은 11.5pt 아래로 내리지 않는다
# 한글 HWPX 실측: breakNonLatinWord="BREAK_WORD"가 '어절' 단위(낱말을 자르지 않음),
# "KEEP_WORD"가 '글자' 단위다(이름과 반대). 그래서 어절 줄나눔은 BREAK_WORD로 맞춘다.
WORD_BREAK = 'breakNonLatinWord="BREAK_WORD"'


def _base_path(path):
    return os.path.join(os.path.dirname(os.path.abspath(path)), ".기록", "fit-base.json")


def _restore_base(path):
    """이전 fit이 바꾼 것(줄간격·문단 간격·글자 크기·자간 복제본)을 되돌린다. 처음이면 기준을 기록한다."""
    bp = _base_path(path)
    infos, data = hx.load(path)
    h = data["Contents/header.xml"].decode("utf-8")
    if os.path.exists(bp):
        base = json.load(open(bp, encoding="utf-8"))
        sig = base.get("clone_sig", {})
        for cid, want in sig.items():   # fit이 만든 글자 모양이 그대로 있어야 같은 문서다
            m = re.search(r'<hh:charPr id="%s"[ >].*?</hh:charPr>' % cid, h, re.S)
            if not m or str(hash(re.sub(r'<hh:charPr id="\d+"', "", m.group()))) != want:
                base = None
                break
        if base is None or len(re.findall(r'<hh:paraPr id="', h)) < len(base.get("para", {})):
            os.remove(bp)
    if os.path.exists(bp):
        base = json.load(open(bp, encoding="utf-8"))
        for pid_, vals in base["para"].items():
            m = re.search(r'<hh:paraPr id="%s"[ >].*?</hh:paraPr>' % pid_, h, re.S)
            if not m:
                continue
            seg = m.group()
            it = iter(vals["line"])
            seg = re.sub(r'(<hh:lineSpacing type="PERCENT" value=")\d+"', lambda x: f'{x.group(1)}{next(it, 160)}"', seg)
            it2 = iter(vals["gap"])
            seg = re.sub(r'(<hc:(?:prev|next) value=")\d+"', lambda x: f'{x.group(1)}{next(it2, 0)}"', seg)
            h = h[:m.start()] + seg + h[m.end():]
        if base.get("font_scaled"):
            for cid, ht in base["height"].items():
                h = re.sub(r'(<hh:charPr id="%s" height=")\d+"' % cid, lambda x: f'{x.group(1)}{ht}"', h)
        clones = base.get("clones", {})
        for n in hx.sections(data):
            t = data[n].decode("utf-8")
            t = re.sub(r'charPrIDRef="(\d+)"', lambda x: f'charPrIDRef="{clones.get(x.group(1), x.group(1))}"', t)
            data[n] = t.encode("utf-8")
        for cid in clones:
            h = re.sub(r'<hh:charPr id="%s"[ >].*?</hh:charPr>' % cid, "", h, flags=re.S)
        cnt = len(re.findall(r'<hh:charPr id="', h))
        h = re.sub(r'<hh:charProperties itemCnt="\d+"', f'<hh:charProperties itemCnt="{cnt}"', h, count=1)
        data["Contents/header.xml"] = h.encode("utf-8")
        hx.save(path, infos, data)
        base.update({"clones": {}, "font_scaled": False})
    else:
        base = {"para": {}, "height": {}, "clones": {}, "font_scaled": False}
        for m in re.finditer(r'<hh:paraPr id="(\d+)"[ >].*?</hh:paraPr>', h, re.S):
            seg = m.group()
            base["para"][m.group(1)] = {"line": [int(v) for v in re.findall(r'<hh:lineSpacing type="PERCENT" value="(\d+)"', seg)],
                                       "gap": [int(v) for v in re.findall(r'<hc:(?:prev|next) value="(\d+)"', seg)]}
        base["height"] = {cid: int(ht) for cid, ht in re.findall(r'<hh:charPr id="(\d+)" height="(\d+)"', h)}
    os.makedirs(os.path.dirname(bp), exist_ok=True)
    json.dump(base, open(bp, "w", encoding="utf-8"), ensure_ascii=False)
    return base


def _body_height(h, data):
    """가장 많이 쓰인 글자 모양(본문)의 크기."""
    from collections import Counter
    c = Counter()
    for n in hx.sections(data):
        c.update(re.findall(r'<hp:run charPrIDRef="(\d+)"><hp:t>', data[n].decode("utf-8")))
    if not c:
        return None
    m = re.search(r'<hh:charPr id="%s" height="(\d+)"' % c.most_common(1)[0][0], h)
    return int(m.group(1)) if m else None


def _apply_layout(src, dst, deltas, line_scale=1.0, font_scale=1.0, keep_next=()):
    """원본(src)에서 출발해 어절 줄나눔, 문단별 자간(deltas: {pid: -n}), 줄간격·문단 간격 비율,
    글자 크기 비율, '다음 문단과 함께'(keep_next: paraPr id들)를 적용해 dst로 저장. 자간 복제본 지도(복제→원래)를 돌려준다."""
    infos, data, paras = model(src)
    h = data["Contents/header.xml"].decode("utf-8")
    body_pp = {p["pp"] for p in paras if not p["table"] and p["pp"]}
    for p in paras:   # 표 칸: 양쪽·배분 정렬이 아니면 어절 줄나눔이어도 띄어쓰기가 벌어지지 않는다
        if p["table"] and p["pp"] and p["pp"] not in body_pp:
            m = re.search(r'<hh:paraPr id="%s"[ >].*?<hh:align horizontal="(\w+)"' % p["pp"], h, re.S)
            if m and m.group(1) not in ("JUSTIFY", "DISTRIBUTE", "DISTRIBUTE_SPACE"):
                body_pp.add(p["pp"])
    for pp in body_pp:   # 표 칸에서만 쓰는 모양은 그대로(좁은 칸에서 어절 줄나눔은 띄어쓰기를 크게 벌린다)
        h = re.sub(r'(<hh:paraPr id="%s"[ >].*?breakNonLatinWord=")KEEP_WORD"' % pp, r'\g<1>BREAK_WORD"', h, count=1, flags=re.S)
    if line_scale != 1.0:
        h = re.sub(r'(<hh:lineSpacing type="PERCENT" value=")(\d+)"',
                   lambda m: f'{m.group(1)}{max(100, round(int(m.group(2)) * line_scale))}"', h)
        h = re.sub(r'(<hc:(?:prev|next) value=")(\d+)"', lambda m: f'{m.group(1)}{round(int(m.group(2)) * line_scale)}"', h)
    if font_scale != 1.0:
        h = re.sub(r'(<hh:charPr id="\d+" height=")(\d+)"', lambda m: f'{m.group(1)}{round(int(m.group(2)) * font_scale)}"', h)
    for pp in keep_next:
        h = re.sub(r'(<hh:paraPr id="%s"[ >].*?keepWithNext=")0"' % pp, r'\g<1>1"', h, count=1, flags=re.S)
    made, back, next_id = {}, {}, max(int(x) for x in re.findall(r'<hh:charPr id="(\d+)"', h)) + 1
    new_defs = []

    def clone(base, d):
        nonlocal next_id
        if (base, d) in made:
            return made[(base, d)]
        m = re.search(r'<hh:charPr id="%s"[ >].*?</hh:charPr>' % base, h, re.S)
        if not m:
            return base
        x = re.sub(r'<hh:charPr id="\d+"', f'<hh:charPr id="{next_id}"', m.group(), count=1)
        x = re.sub(r'<hh:spacing ([^/]*)/>', lambda s: "<hh:spacing " + re.sub(
            r'="(-?\d+)"', lambda v: f'="{max(-50, min(50, int(v.group(1)) + d))}"', s.group(1)) + "/>", x, count=1)
        new_defs.append(x)
        made[(base, d)] = str(next_id)
        back[str(next_id)] = base
        next_id += 1
        return made[(base, d)]

    by = {p["pid"]: p for p in paras}
    for n in hx.sections(data):
        t = data[n].decode("utf-8")
        for pid, d in sorted(((k, v) for k, v in deltas.items() if k in by and by[k]["sec"] == n and v),
                             key=lambda kv: -by[kv[0]]["start"]):
            p = by[pid]
            seg = t[p["start"]:p["end"]]
            if "<hp:tbl" in seg or "<hp:p " in seg[5:]:
                continue
            seg = re.sub(r'<hp:run charPrIDRef="(\d+)"', lambda m: f'<hp:run charPrIDRef="{clone(m.group(1), d)}"', seg)
            # 앞 공백(글머리 들여쓰기)은 원래 모양으로 남겨 ◦·❍ 위치가 다른 줄과 같게
            seg = re.sub(r'<hp:run charPrIDRef="(\d+)"><hp:t>([ \u3000]+)([^<]+)</hp:t>',
                         lambda m: (f'<hp:run charPrIDRef="{back.get(m.group(1), m.group(1))}"><hp:t>{m.group(2)}</hp:t></hp:run>'
                                    f'<hp:run charPrIDRef="{m.group(1)}"><hp:t>{m.group(3)}</hp:t>'), seg, count=1)
            t = t[:p["start"]] + seg + t[p["end"]:]
        data[n] = t.encode("utf-8")
    if new_defs:
        h = h.replace("</hh:charProperties>", "".join(new_defs) + "</hh:charProperties>", 1)
        cnt = len(re.findall(r'<hh:charPr id="', h))
        h = re.sub(r'<hh:charProperties itemCnt="\d+"', f'<hh:charProperties itemCnt="{cnt}"', h, count=1)
    data["Contents/header.xml"] = h.encode("utf-8")
    strip_lineseg(data)
    hx.save(dst, infos, data)
    return back


def _measure(path, paras):
    """한글 조판으로 문단별 줄 수·마지막 줄 비율, 쪽 수, 낱말 잘림·홀로 남은 제목을 잰다."""
    pages = render_hangul(path)
    attach_pids(pages, paras)
    rows = {}
    for n, p in enumerate(pages):
        for l in p["lines"]:
            if not l.get("pid"):
                continue
            lst = rows.setdefault(l["pid"], [])
            for r in lst:   # 같은 쪽·같은 높이의 조각(탭으로 띄운 「붙임」 등)은 한 줄
                if r[0] == n and abs(r[1] - l["y"]) < l["h"] * 0.5:
                    r[2], r[3] = max(r[2], l["x"] + l["w"]), min(r[3], l["x"])
                    break
            else:
                lst.append([n, l["y"], l["x"] + l["w"], l["x"]])
    per = {pid: [r[2] - r[3] for r in lst] for pid, lst in rows.items()}
    info = {pid: ({"lines": len(ws), "tail": ws[-1] / max(ws[:-1])} if len(ws) >= 2 else {"lines": 1, "tail": 1.0})
            for pid, ws in per.items()}
    _, data, _ = model(path)
    splits, orphans = analyze(pages, paras, para_looks(data, paras))
    global LAST_FILL
    LAST_FILL = [round(max([l["y"] + l["h"] for l in pg["lines"] if l["y"] < 0.93] or [0]), 2) for pg in pages]
    return info, len(pages), splits, orphans


LAST_FILL = []


def set_page_break(path, pid, on=True):
    """pid가 든 바깥 문단(제목 상자면 상자를 품은 문단)부터 새 쪽에서 시작하게 한다(on=False면 그 쪽 나눔을 없앤다)."""
    infos, data, paras = model(path)
    p = next((x for x in paras if x["pid"] == pid), None)
    if not p:
        return None
    o = next(x for x in paras if x["pid"] == p["outer"])
    t = data[o["sec"]].decode("utf-8")
    head_end = t.find(">", o["start"])
    head = t[o["start"]:head_end]
    want = "1" if on else "0"
    head = re.sub(r'pageBreak="\d"', f'pageBreak="{want}"', head) if 'pageBreak="' in head else head + f' pageBreak="{want}"'
    data[o["sec"]] = (t[:o["start"]] + head + t[head_end:]).encode("utf-8")
    strip_lineseg(data)
    hx.save(path, infos, data)
    return o["pid"]


def set_valign(path, pid, where):
    """pid가 든 표 칸의 글 세로 정렬(top·center·bottom). 행 높이가 고정된 양식 칸에 글이 적어 위아래가 빌 때 위로 붙인다."""
    va = {"top": "TOP", "위": "TOP", "center": "CENTER", "가운데": "CENTER", "bottom": "BOTTOM", "아래": "BOTTOM"}.get(where.lower())
    if not va:
        return None
    infos, data, paras = model(path)
    p = next((x for x in paras if x["pid"] == pid), None)
    if not p:
        return None
    t = data[p["sec"]].decode("utf-8")
    tc = t.rfind("<hp:tc ", 0, p["start"])
    if tc < 0 or t.rfind("</hp:tc>", 0, p["start"]) > tc:
        return None
    sl = t.find("<hp:subList", tc)
    sl_end = t.find(">", sl)
    head = t[sl:sl_end]
    head = re.sub(r'vertAlign="\w+"', f'vertAlign="{va}"', head) if "vertAlign=" in head else head + f' vertAlign="{va}"'
    data[p["sec"]] = (t[:sl] + head + t[sl_end:]).encode("utf-8")
    hx.save(path, infos, data)
    return va


def _para_pr(path, pid):
    """그 문단의 문단 모양 id. 같은 모양을 쓰는 문단 중 긴 글(본문)이 하나라도 있으면 None
    ('다음 문단과 함께'를 켜면 그 모양을 쓰는 모든 문단에 걸리므로 제목 전용 모양일 때만 쓴다)."""
    infos, data, paras = model(path)
    by = {x["pid"]: x for x in paras}
    if pid not in by:
        return None
    pid = by[pid]["outer"]
    pp_of = {x["pid"]: x["pp"] for x in paras}
    pp = pp_of.get(pid)
    if not pp:
        return None
    if any(len(x["text"].strip()) > 40 for x in paras if pp_of.get(x["pid"]) == pp):
        return None
    return pp


def _spacer_pps_after(path, pid):
    """제목 바로 뒤 빈 간격 줄(최대 2개)의 문단 모양 — 제목과 함께 '다음 문단과 함께'를 켜야 표·본문까지 이어 붙는다.
    그 모양을 쓰는 문단이 모두 짧은(빈) 줄일 때만."""
    _, _, paras = model(path)
    by = {x["pid"]: x for x in paras}
    if pid not in by:
        return set()
    o = by[by[pid]["outer"]]
    tops = [x for x in paras if x["outer"] == x["pid"] and x["sec"] == o["sec"]]
    i = next((k for k, x in enumerate(tops) if x["pid"] == o["pid"]), None)
    out = set()
    if i is None:
        return out
    for x in tops[i + 1:i + 3]:
        if NORM.sub("", x["text"]) or x["table"] or not x["pp"]:
            break
        if all(len(y["text"].strip()) <= 40 for y in paras if y["pp"] == x["pp"]):
            out.add(x["pp"])
    return out


def _float_tables(path):
    """행이 3개 이상인 바깥 표 중 '글자처럼 취급'(treatAsChar=1)인 것을 쪽에서 나뉠 수 있는 표로 바꾼다. 바꾼 개수."""
    infos, data = hx.load(path)
    n = 0
    for sec in hx.sections(data):
        t = data[sec].decode("utf-8")
        out, last, depth = [], 0, 0
        for m in re.finditer(r"<hp:tbl [^>]*>|</hp:tbl>", t):
            if m.group().startswith("</"):
                depth -= 1
                continue
            depth += 1
            if depth != 1 or int((re.search(r'rowCnt="(\d+)"', m.group()) or [0, 0])[1]) < 3:
                continue
            pm = re.compile(r'<hp:pos treatAsChar="1"').search(t, m.end(), m.end() + 600)
            if pm:
                out.append(t[last:pm.start()] + '<hp:pos treatAsChar="0"')
                last = pm.end()
                n += 1
        if n:
            data[sec] = ("".join(out) + t[last:]).encode("utf-8")
    if n:
        hx.save(path, infos, data)
    return n


def cmd_fit(path, target_pages=None, shrink=False, report_only=False):
    """어절 줄나눔 → 짧은 끝줄 자간 당기기(최대 -10%) → 홀로 남은 제목 붙이기
    → (쪽수가 넘치면) 줄간격·문단 간격 비율 → (--shrink면) 글자 크기 비율(본문 11.5pt까지)."""
    if not hangul_available():
        return {"ok": False, "reason": "한글(pywin32·pymupdf)이 없어 자동 줄 다듬기를 할 수 없습니다. 한글에서 직접 확인해 주세요."}
    path = os.path.abspath(path)
    _, _, paras = model(path)
    text = {p["pid"]: p["text"] for p in paras}
    if report_only:
        info, pages, splits, orphans = _measure(path, paras)
        short = [{"pid": k, "text": text[k].strip()[:30]} for k, v in info.items() if v["lines"] >= 2 and v["tail"] <= SHORT_TAIL]
        fill_ = list(LAST_FILL)
        return {"ok": True, "report_only": True, "pages": pages, "target_pages": target_pages, "page_fill": fill_,
                "sparse_pages": [i + 1 for i, f in enumerate(fill_[:-1]) if f < 0.65], "last_page_fill": fill_[-1] if fill_ else None,
                "underfill": bool(target_pages and pages < target_pages),
                "word_splits": splits, "orphan_headings": orphans, "short_tails": short}
    base = _restore_base(path)
    orig = path + ".fit-orig"
    shutil.copyfile(path, orig)
    deltas, gave_up, scale, fscale, keep_next, clones, breaks, skipped = {}, [], 1.0, 1.0, set(), {}, [], []

    def apply():
        clones.update(_apply_layout(orig, path, deltas, scale, fscale, keep_next))
        return _measure(path, paras)

    try:
        info, pages, splits, orphans = apply()
        base_lines = {k: v["lines"] for k, v in info.items()}
        pages0 = pages   # 손대기 전 쪽수(다듬기가 쪽수를 늘리지 않았는지 볼 기준)
        todo = {pid: v for pid, v in info.items() if v["lines"] >= 2 and v["tail"] <= SHORT_TAIL}
        for _ in range(4):
            if not todo:
                break
            for pid, v in todo.items():
                need = int(100 * v["tail"] / max(1, v["lines"] - 1)) + 2
                deltas[pid] = -min(FIT_MAX, max(abs(deltas.get(pid, 0)) + 1, need))
            info, pages, splits, orphans = apply()
            nxt = {}
            for pid in todo:
                now = info.get(pid, {"lines": base_lines.get(pid, 0)})
                if now["lines"] < base_lines.get(pid, 0):
                    continue
                if abs(deltas[pid]) >= FIT_MAX:
                    gave_up.append(pid)
                    deltas.pop(pid)
                else:
                    deltas[pid] -= 2
                    nxt[pid] = now if "tail" in now else todo[pid]
            todo = nxt
        if gave_up:
            info, pages, splits, orphans = apply()
        # 쪽 끝에 홀로 남은 제목: 제목 전용 문단 모양이면 '다음 문단과 함께', 아니면 그 제목부터 새 쪽(쪽 나눔)
        tried = set()
        for _ in range(4):
            if not orphans:
                break
            changed_ = False
            for o in orphans:
                pp = _para_pr(orig, o["pid"])
                if pp and o["text"] not in tried and o.get("kind") != "section_before_table":   # 1차: 제목(+뒤 빈 간격 줄)에 '다음 문단과 함께'
                    tried.add(o["text"])
                    new_ = ({pp} | _spacer_pps_after(orig, o["pid"])) - keep_next
                    if new_:
                        keep_next |= new_
                        changed_ = True
                        continue
                if not any(b["text"] == o["text"] for b in breaks + skipped):   # 2차: 그래도 남으면 쪽 나눔
                    keep = orig + ".before-break"
                    shutil.copyfile(orig, keep)
                    pages_before = pages
                    done_ = set_page_break(orig, o["pid"])
                    if done_:
                        _, pages2, _, _ = apply()
                        # 쪽 나눔이 쪽수를 늘리면(목표를 넘거나 쪽이 하나 더 생김) 되돌리고 보고만
                        if pages2 > pages_before or (target_pages and pages2 > target_pages):
                            shutil.copyfile(keep, orig)
                            skipped.append({"pid": o["pid"], "text": o["text"]})
                            info, pages, splits, orphans = apply()
                        else:
                            breaks.append({"pid": done_, "text": o["text"]})
                            changed_ = True
                    os.remove(keep)
            if not changed_:
                break
            info, pages, splits, orphans = apply()
        # 쪽 아래가 크게 빈 것이 '글자처럼 취급' 표(쪽을 넘어 나뉘지 못하고 통째로 넘어감) 때문이면,
        # 표를 쪽에서 나뉠 수 있게 바꿔 본다. 빈 쪽이 줄지 않거나 쪽수가 늘면 되돌린다.
        floated = 0
        if any(f < 0.8 for f in LAST_FILL[:-1]):
            sparse_before, pages_before = sum(1 - f for f in LAST_FILL[:-1]), pages
            keep_ = orig + ".before-float"
            shutil.copyfile(orig, keep_)
            n_ = _float_tables(orig)
            if n_:
                info, pages, splits, orphans = apply()
                if pages > pages_before or (target_pages and pages > target_pages) \
                        or sum(1 - f for f in LAST_FILL[:-1]) >= sparse_before - 0.05:
                    shutil.copyfile(keep_, orig)
                    info, pages, splits, orphans = apply()
                else:
                    floated = n_
            os.remove(keep_)
        # 「다음 문단과 함께」 묶음이 길게 이어져 내용이 통째로 밀리면 쪽이 늘 수 있다: 그러면 묶음을 되돌린다
        dropped_keep = []
        if pages > pages0 and keep_next:
            dropped_keep = sorted(keep_next)
            keep_next.clear()
            info, pages, splits, orphans = apply()
        # 쪽수 맞추기 1: 줄간격·문단 간격을 같은 비율로(최대 약 18%)
        if target_pages and pages > target_pages:
            best = (pages, 1.0)
            for s_ in (0.95, 0.9, 0.86, 0.82):
                scale = s_
                info, pages, splits, orphans = apply()
                if pages < best[0]:
                    best = (pages, s_)
                if pages <= target_pages:
                    break
            if pages > best[0] or (pages > target_pages and best[1] != scale):
                # 목표에 못 닿았으면 쪽수가 가장 적었던(같으면 덜 줄인) 비율로 되돌린다.
                # 줄간격을 줄이다 큰 묶음이 다음 쪽으로 밀려 오히려 쪽이 늘 수 있다.
                scale = best[1]
                info, pages, splits, orphans = apply()
        # 쪽수가 모자라면: 줄간격·문단 간격을 같은 비율로 늘려(최대 15%) 목표 쪽수에 닿는지 본다.
        # 닿지 않으면 원래대로 두고 보고만 한다(빈 쪽 나눔으로 채우지 않는다).
        under = None
        if target_pages and pages < target_pages:
            reached = False
            for s_ in (1.05, 1.1, 1.15):
                scale = s_
                info, pages, splits, orphans = apply()
                if pages >= target_pages:
                    reached = pages == target_pages
                    break
            if not reached:
                scale = 1.0
                info, pages, splits, orphans = apply()
                under = {"pages": pages, "target_pages": target_pages,
                         "note": ("내용이 목표 쪽수보다 적습니다. 빈 줄·쪽 나눔으로 채우지 말고, 날짜·금액·이름 없는 "
                                  "보강 항목(유의 사항, 홍보 방법, 평가·환류 등)을 사용자에게 「제안」으로 묻거나 그대로 보고하세요.")}
        # 쪽수 맞추기 2: 글자 크기를 같은 비율로(사용자가 허락했을 때만, 본문 11.5pt까지)
        if shrink and target_pages and pages > target_pages:
            body = _body_height(open_header(orig), load_data(orig)) or 1400
            for f in (0.95, 0.9, 0.86, 0.82):
                if body * f < BODY_MIN:
                    break
                fscale = f
                info, pages, splits, orphans = apply()
                if pages <= target_pages:
                    break
        base["clones"] = clones
        base["font_scaled"] = fscale != 1.0
        h_now = open_header(path)
        base["clone_sig"] = {}
        for cid in clones:
            m = re.search(r'<hh:charPr id="%s"[ >].*?</hh:charPr>' % cid, h_now, re.S)
            if m:
                base["clone_sig"][cid] = str(hash(re.sub(r'<hh:charPr id="\d+"', "", m.group())))
        json.dump(base, open(_base_path(path), "w", encoding="utf-8"), ensure_ascii=False)
    finally:
        os.remove(orig)
    over = bool(target_pages and pages > target_pages)
    splits = [x for x in splits if not x.get("table")]
    fill = list(LAST_FILL)
    sparse = [i + 1 for i, f in enumerate(fill[:-1]) if f < 0.65]
    return {"ok": True, "pages": pages, "target_pages": target_pages,
            "tightened": [{"pid": k, "pct": v, "text": text[k].strip()[:30]} for k, v in deltas.items()],
            "suggest_shorten": [{"pid": k, "text": text[k].strip()[:40]} for k in gave_up],
            "line_scale": scale, "font_scale": fscale, "word_break": "어절",
            "word_splits": splits, "orphan_headings": orphans, "kept_with_next": sorted(keep_next), "page_breaks": breaks,
            "underfill": under,
            "split_tables": floated,
            "dropped_keep": dropped_keep,
            "page_fill": fill,
            "sparse_pages": [{"page": n, "note": "이 쪽 아래가 35% 넘게 비었습니다(keep·쪽 나눔으로 다음 내용이 통째로 넘어감). keep 묶음을 줄이거나 표 행 높이를 낮추세요."} for n in sparse],
            "last_page_fill": fill[-1] if fill else None,
            "note": ("쪽수를 맞추지 못했습니다. 내용을 줄이거나(사용자 허락) --shrink로 글자 크기를 같은 비율로 줄이세요."
                     if over else "")}


def open_header(path):
    return hx.load(path)[1]["Contents/header.xml"].decode("utf-8")


def load_data(path):
    return hx.load(path)[1]


# ================================================================ 검사
def check(paras, fixed):
    warnings, unfilled = [], 0
    alltext = "\n".join(p["text"] for p in paras)
    full = re.compile(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\.\s*\((.)\)")
    short = re.compile(r"(?<![\d.])(\d{1,2})\.\s*(\d{1,2})\.\s*\(([월화수목금토일])\)")
    years = [int(y) for y in re.findall(r"(20\d{2})\.\s*\d{1,2}\.", alltext)]
    year = max(set(years), key=years.count) if years else None
    for p in paras:
        tx = p["text"]
        unfilled += len(re.findall(r"○{2,}", tx))   # 글머리 ○ 하나는 빈칸이 아니다
        for m in full.finditer(tx):
            try:
                real = DAYS[datetime.date(int(m[1]), int(m[2]), int(m[3])).weekday()]
                if m[4] != real:
                    warnings.append(f"「{m[0]}」 실제로는 {real}요일")
                elif real in "토일":
                    warnings.append(f"「{m[0]}」 주말입니다(맞는지 확인)")
            except ValueError:
                warnings.append(f"「{m[0]}」 없는 날짜")
        if year:
            for m in short.finditer(tx):
                if full.search(tx[max(0, m.start() - 6):m.end()]):
                    continue
                try:
                    real = DAYS[datetime.date(year, int(m[1]), int(m[2])).weekday()]
                    if m[3] != real:
                        warnings.append(f"「{m[0]}」 {year}년 기준 실제로는 {real}요일")
                    elif real in "토일":
                        warnings.append(f"「{m[0]}」 주말입니다(맞는지 확인)")
                except ValueError:
                    pass
        if re.search(r"\d \~|\~ \d", tx):
            warnings.append(f"물결표(~) 앞뒤 띄어쓰기: 「{tx.strip()[:24]}」")
    import checks
    warnings += checks.lint(paras)
    warnings = list(dict.fromkeys(warnings))
    ns = NORM.sub("", alltext)
    for k, v in (fixed or {}).items():
        v = str(v).strip()
        if not v or k in ("쪽수", "분량"):
            continue
        parts = [x.strip() for x in re.split(r"[,，、/]", v)] if "참석자" in k else [v]
        miss = [x for x in parts if x and NORM.sub("", x) not in ns]
        if miss:
            warnings.append(f"고정 사항 「{k}: {', '.join(miss)}」이(가) 문서에 없습니다")
    return warnings, unfilled


def cmd_verify(path, base=None):
    """확정 전 자동 검사(고정 사항·양식 흔적·표기·요일)."""
    import checks
    _, _, paras = model(path)
    fx = os.path.join(os.path.dirname(os.path.abspath(path)), "고정.json")
    fixed = json.load(open(fx, encoding="utf-8-sig")) if os.path.exists(fx) else {}
    warnings, unfilled = check(paras, fixed)
    missing = [w for w in warnings if w.startswith("고정 사항")]
    fmt = checks.lint(paras)
    weekday = [w for w in warnings if "요일" in w or "주말" in w or "없는 날짜" in w]
    if base:
        _, _, bparas = model(base)
        btexts = [p["text"] for p in bparas]
    else:
        btexts = checks.load_base_texts(path)
    left = checks.leftovers(btexts, paras, fixed) if btexts else None
    meta_left = []   # 파일 속성(문서 정보)에 남은 옛 작성자·제목
    try:
        _, d_ = hx.load(path)
        hpf = next((d_[k].decode("utf-8") for k in d_ if k.endswith("content.hpf")), "")
        for name in ("creator", "subject", "description", "keyword"):
            m_ = re.search(r'<opf:meta name="%s"[^>]*>([^<]+)</opf:meta>' % name, hpf)
            if m_ and m_.group(1).strip():
                meta_left.append(f"{name}: {m_.group(1).strip()[:40]}")
        tm = re.search(r"<opf:title>([^<]+)</opf:title>", hpf)
        if tm and btexts and NORM.sub("", tm.group(1)) and NORM.sub("", tm.group(1)) not in NORM.sub("", " ".join(p["text"] for p in paras)):
            meta_left.append(f"title: {tm.group(1).strip()[:40]}")
    except Exception:
        pass
    ok = not missing and not (left and (left["ident"] or left["lines"])) and not fmt and not weekday and not meta_left
    note = []
    if btexts is None:
        note.append("양식 글 기록이 없어 옛 글 검사는 못 했습니다(--base 바탕.hwpx로 다시 돌리세요).")
    if left and left["ident"]:
        note.append("leftover_values: 양식에 있던 값이 그대로 있습니다. 이번 문서의 값이 맞는지 하나씩 확인하고, 아니면 고치거나 ○○로 비우세요.")
    if left and left["lines"]:
        note.append("leftover_lines: 양식 문장이 글자 하나 다르지 않고 남았습니다. 이번 문서에 맞는 글인지 확인하세요.")
    if meta_left:
        note.append("file_info: 파일 속성(문서 정보)에 옛 작성자·제목이 남았습니다. `python scripts/hwpx_edit.py scrub-meta <작업본>`으로 지우세요.")
    if fmt:
        note.append("format: 공문 표기를 제안대로 고치세요(바탕 문서에 원래 있던 오류면 고치고 보고에 적기).")
    if unfilled:
        note.append(f"○○ 빈칸 {unfilled}곳이 남았습니다(사용자가 채울 칸이면 보고에 적기).")
    return {"ok": ok, "missing_fixed": missing, "leftover_values": (left or {}).get("ident", []),
            "leftover_lines": (left or {}).get("lines", [])[:30], "format": fmt, "weekday": weekday,
            "unfilled": unfilled, "file_info": meta_left, "note": " ".join(note)}


COLOR_NAMES = {"빨강": "#C00000", "red": "#C00000", "파랑": "#0047AB", "blue": "#0047AB", "초록": "#1E7B34", "green": "#1E7B34",
               "남색": "#1F3864", "navy": "#1F3864", "주황": "#C55A11", "orange": "#C55A11", "검정": "#000000", "black": "#000000"}


def cmd_emph(path, pid, phrase, bold=None, underline=None, color=None):
    """문단 안 한 구절만 굵게·밑줄·글자색으로(공문 강조: 기한·날짜·핵심어). 그 구절이 든 글 조각을 셋으로 나눠
    가운데만 같은 글자 모양을 복제해 꾸민다. 구절은 한 글 조각 안에 있어야 한다(set으로 쓴 문단은 대개 한 조각)."""
    import blocks
    import html as _html
    infos, data, paras = model(path)
    p = next((x for x in paras if x["pid"] == pid), None)
    if not p:
        return {"ok": False, "reason": f"{pid} 없음"}
    t = data[p["sec"]].decode("utf-8")
    seg = t[p["start"]:p["end"]]
    key = _html.escape(phrase, quote=False)
    hedit = blocks.HeaderEdit(data["Contents/header.xml"].decode("utf-8"))
    col = COLOR_NAMES.get(str(color).lower(), color) if color else None
    for m in re.finditer(r'<hp:run charPrIDRef="(\d+)"><hp:t>([^<]*)</hp:t></hp:run>', seg):
        txt = m.group(2)
        i = txt.find(key)
        if i < 0:
            continue
        cp = m.group(1)
        ncp = hedit.char_variant(cp, bold=True if bold else None, underline=True if underline else None, color=col)
        run = lambda c, s_: f'<hp:run charPrIDRef="{c}"><hp:t>{s_}</hp:t></hp:run>' if s_ else ""
        new = run(cp, txt[:i]) + run(ncp, key) + run(cp, txt[i + len(key):])
        seg = seg[:m.start()] + new + seg[m.end():]
        data[p["sec"]] = (t[:p["start"]] + seg + t[p["end"]:]).encode("utf-8")
        data["Contents/header.xml"] = hedit.result().encode("utf-8")
        strip_lineseg(data)
        hx.save(path, infos, data)
        return {"ok": True, "pid": pid, "phrase": phrase}
    return {"ok": False, "reason": "그 구절을 한 글 조각 안에서 찾지 못했습니다(구절을 짧게 하거나, set으로 문단을 다시 쓴 뒤 하세요)."}


def _sugg_path(path):
    return os.path.join(os.path.dirname(os.path.abspath(path)), ".기록", "제안.json")


def load_suggestions(path):
    sp = _sugg_path(path)
    return json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else []


def cmd_suggest(path, pids, on=True):
    """사용자가 주지 않은 내용을 Claude가 보강해 넣은 문단을 「제안」으로 표시(검토 화면에서 노란색). 글이 바뀌면 표시는 저절로 빠진다."""
    _, _, paras = model(path)
    by = {p["pid"]: p["text"] for p in paras}
    now = {NORM.sub("", t) for t in by.values()}
    cur = [t for t in load_suggestions(path) if NORM.sub("", t) in now]   # 지금 문서에 없는 옛 글은 버린다
    texts = [by[x] for x in pids if x in by and NORM.sub("", by[x])]
    if on:
        cur += [t for t in texts if t not in cur]
    else:
        cur = [t for t in cur if t not in texts]
    os.makedirs(os.path.dirname(_sugg_path(path)), exist_ok=True)
    json.dump(cur, open(_sugg_path(path), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {"ok": True, "suggested": len(cur), "missing": [x for x in pids if x not in by]}


def _lock_items(raw):
    return [x if isinstance(x, dict) else {"text": x, "prev": None, "next": None} for x in raw]


def enforce_locks(path, rec):
    """마감한 글이 작업본에서 사라졌으면 원래 자리(앞뒤 문단으로 찾음)나 가장 비슷한 문단을 원래 글로 되돌린다."""
    lp = os.path.join(rec, "마감.json")
    if not os.path.exists(lp):
        return []
    items = _lock_items(json.load(open(lp, encoding="utf-8")))
    _, _, paras = model(path)
    ne = [p for p in paras if NORM.sub("", p["text"])]
    texts = [p["text"] for p in ne]
    ntexts = {NORM.sub("", x) for x in texts}
    locked_texts = {x["text"] for x in items}
    fix, warn = {}, []
    for it in items:
        txt = it["text"]
        if txt in texts or NORM.sub("", txt) in ntexts:
            continue
        best = None
        for i, p in enumerate(ne):                       # 1) 앞뒤 문단이 같은 자리
            if p["pid"] in fix or p["text"] in locked_texts:
                continue
            prev_ok = it.get("prev") is not None and i > 0 and ne[i - 1]["text"] == it["prev"]
            next_ok = it.get("next") is not None and i + 1 < len(ne) and ne[i + 1]["text"] == it["next"]
            if prev_ok or next_ok:
                best = p
                break
        if not best:                                      # 2) 가장 비슷한 문단
            score = 0.0
            for p in ne:
                if p["pid"] in fix or p["text"] in locked_texts:
                    continue
                r = difflib.SequenceMatcher(None, p["text"], txt).ratio()
                if r > score:
                    best, score = p, r
            if score < 0.5:
                best = None
        if best:
            fix[best["pid"]] = txt
            warn.append(f"마감한 문단이 바뀌어 원래대로 되돌렸습니다: 「{txt.strip()[:24]}」")
        else:
            warn.append(f"마감한 문단이 없어졌습니다: 「{txt.strip()[:24]}」 (다시 넣어 주세요)")
    if fix:
        set_texts(path, fix)
    return warn


# ================================================================ 화면
PAGE = open(os.path.join(HERE, "paper_page.html"), encoding="utf-8").read() if os.path.exists(os.path.join(HERE, "paper_page.html")) else ""


def build_page(state):
    return (PAGE.replace("__STATE__", json.dumps(state, ensure_ascii=False).replace("</", "<\\/"))
            .replace("__TITLE__", html.escape(state["title"])).replace("__FOLDER__", html.escape(state["folder"]))
            .replace("__VER__", str(state["version"])))


class Session:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.dir = os.path.dirname(self.path)
        self.rec = os.path.join(self.dir, ".기록")
        os.makedirs(self.rec, exist_ok=True)
        self.fixed_path = os.path.join(self.dir, "고정.json")
        self.lock_path = os.path.join(self.rec, "마감.json")
        self.edited = []

    def locks(self):
        if not os.path.exists(self.lock_path):
            return []
        return [x["text"] for x in _lock_items(json.load(open(self.lock_path, encoding="utf-8")))]

    def save_locks(self, texts):
        _, _, paras = model(self.path)
        ne = [p for p in paras if NORM.sub("", p["text"])]
        pos = {p["text"]: i for i, p in enumerate(ne)}
        npos = {NORM.sub("", p["text"]): i for i, p in enumerate(ne)}
        items = []
        for t in dict.fromkeys(texts):
            i = pos.get(t)
            if i is None and NORM.sub("", t) in npos:   # 앞 공백 등만 다르면 문서의 실제 글로 맞춘다
                i = npos[NORM.sub("", t)]
                t = ne[i]["text"]
            items.append({"text": t, "prev": ne[i - 1]["text"] if i not in (None, 0) else None,
                          "next": ne[i + 1]["text"] if i is not None and i + 1 < len(ne) else None})
        json.dump(items, open(self.lock_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    def fixed(self):
        return json.load(open(self.fixed_path, encoding="utf-8-sig")) if os.path.exists(self.fixed_path) else {}

    def state(self, version, changed_texts, extra_warn):
        _, _, paras = model(self.path)
        view, line_page = build_view(self.path, paras)
        pages = len(view["pages"]) if view["kind"] == "hangul" else len(re.findall(r'<g data-page="', view["svg"]))
        fixed = self.fixed()
        warnings, unfilled = check(paras, fixed)
        if view["kind"] == "hangul":
            _, data_, _ = model(self.path)
            sp, orph = analyze(view["pages"], paras, para_looks(data_, paras))
            if sp:
                warnings.append(f"줄 끝에서 낱말이 잘린 곳 {len(sp)}곳(확정 때 fit이 어절 단위로 고칩니다): " + ", ".join(x["at"] for x in sp[:3]))
            for o in orph:
                warnings.append(f"{o['page']}쪽 끝에 제목만 남음: 「{o['text']}」(확정 때 fit이 다음 쪽으로 붙입니다)")
        want = next((v for k, v in fixed.items() if k in ("쪽수", "분량")), None)
        m = re.search(r"\d+", str(want or ""))
        if m and pages > int(m.group()):
            warnings.append(f"고정 사항 쪽수 {m.group()}쪽인데 지금 {pages}쪽입니다(확정 때 맞춥니다)")
        elif m and pages < int(m.group()) and not (re.search(r"정도|가량|내외|안팎|쯤", str(want)) and pages >= int(m.group()) - 1):
            warnings.append(f"고정 사항 쪽수 {m.group()}쪽인데 지금 {pages}쪽입니다(내용이 모자랍니다. 보강할지 정해 주세요)")
        locks = set(self.locks())
        sugg = {NORM.sub("", x) for x in load_suggestions(self.path)}
        rows, no = [], 0
        for p in paras:
            if not NORM.sub("", p["text"]):
                continue
            no += 1
            st = "lock" if p["text"] in locks else ("sug" if NORM.sub("", p["text"]) in sugg
                                                      else ("chg" if p["text"] in changed_texts else ""))
            rows.append({"pid": p["pid"], "no": no, "page": line_page.get(p["pid"], "-"), "table": p["table"],
                         "text": p["text"], "st": st, "shown": p["pid"] in line_page})
        key = re.compile(r"계획|안내|알림|개최|회의|협의|보고|결과|신청|협조|운영|통신|공고|공문")
        title = next((r["text"].strip() for r in rows[:25] if key.search(r["text"]) and 6 <= len(r["text"].strip()) <= 60
                      and not re.search(r"[가-힣] [가-힣] [가-힣] [가-힣]", r["text"])), None) \
            or next((r["text"].strip() for r in rows if len(r["text"].strip()) > 4), os.path.basename(self.path))
        return {"version": version, "view": view, "pages": pages, "rows": rows, "fixed": fixed, "locks": sorted(locks),
                "warnings": extra_warn + warnings, "unfilled": unfilled, "nchg": sum(1 for r in rows if r["st"] == "chg"), "nsug": sum(1 for r in rows if r["st"] == "sug"),
                "title": title[:60], "folder": os.path.basename(os.path.dirname(self.dir)) or os.path.basename(self.dir),
                "questions": self.questions()}

    def questions(self):
        """시안/질문.json: Claude가 사용자에게 물을 것 [{"id","q","suggest"}]. 검토 화면 「확인할 것」에 답 칸으로 나온다."""
        qp = os.path.join(self.dir, "질문.json")
        try:
            raw = json.load(open(qp, encoding="utf-8-sig")) if os.path.exists(qp) else []
        except (OSError, ValueError):
            return []
        out = []
        for i, x in enumerate(raw, 1):
            if isinstance(x, str):
                x = {"q": x}
            if isinstance(x, dict) and str(x.get("q", "")).strip():
                out.append({"id": str(x.get("id", i)), "q": str(x["q"]).strip(), "suggest": str(x.get("suggest", "") or "").strip()})
        return out

    def apply_edit(self, pid, text):
        _, _, paras = model(self.path)
        p = next((x for x in paras if x["pid"] == pid), None)
        if not p:
            return False
        if p["text"] in self.locks():
            return False
        set_texts(self.path, {pid: text})
        self.edited.append({"pid": pid, "before": p["text"], "after": text})
        self.save_locks([t for t in self.locks() if t != p["text"]] + [text])
        return True


def next_version(rec):
    n = 0
    for f in os.listdir(rec):
        m = re.fullmatch(r"v(\d+)\.hwpx", f)
        if m:
            n = max(n, int(m[1]))
    return n + 1


def cmd_serve(path, open_browser=True, timeout_min=180):
    ses = Session(path)
    lock_warn = enforce_locks(ses.path, ses.rec)
    ver = next_version(ses.rec)
    prev = os.path.join(ses.rec, f"v{ver - 1}.hwpx")
    changed = set()
    if os.path.exists(prev):
        _, _, pp = model(prev)
        _, _, cp = model(ses.path)
        before = {p["text"] for p in pp}
        changed = {p["text"] for p in cp if p["text"] not in before}
    shutil.copyfile(ses.path, os.path.join(ses.rec, f"v{ver}.hwpx"))
    st = ses.state(ver, changed, lock_warn)
    latest = {"st": st}
    page = build_page(st)
    got, done = {}, threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            b = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _json(self):
            return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8"))

        def do_GET(self):
            if self.path.split("?")[0] in ("/", "/index.html"):
                return self._send(200, page, "text/html")
            self._send(404, "{}")

        def do_POST(self):
            try:
                body = self._json()
            except Exception:
                return self._send(400, "{}")
            if self.path == "/edit":
                ok = ses.apply_edit(body.get("pid"), body.get("text", ""))
                if not ok:
                    return self._send(409, json.dumps({"ok": False, "reason": "마감된 문단이거나 찾을 수 없습니다"}, ensure_ascii=False))
                s2 = ses.state(ver, changed, lock_warn)
                latest["st"] = s2
                return self._send(200, json.dumps({"ok": True, "state": s2}, ensure_ascii=False))
            if self.path == "/fixed":
                json.dump(body.get("fixed", {}), open(ses.fixed_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                s2 = ses.state(ver, changed, lock_warn)
                latest["st"] = s2
                return self._send(200, json.dumps({"ok": True, "state": s2}, ensure_ascii=False))
            if self.path == "/feedback":
                got.update(body)
                self._send(200, '{"ok":true}')
                done.set()
                return
            self._send(404, "{}")

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"시안 주소: {url}", flush=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if open_browser:
        webbrowser.open(url)
    finished = done.wait(timeout_min * 60)
    srv.shutdown()
    st = latest["st"]
    result = {"ok": True, "version": ver, "worksheet": ses.path, "pages_render": st["pages"],
              "warnings": st["warnings"], "edited": ses.edited}
    if not finished:
        result["event"] = "timeout"
        return result
    _, _, paras = model(ses.path)
    by = {p["pid"]: p for p in paras}
    rowno = {r["pid"]: r for r in st["rows"]}
    # 의견이 글자열만 오거나(["…"]) pid가 없어도 죽지 않게: 전체 의견으로 받는다
    got["comments"] = [c if isinstance(c, dict) else {"pid": None, "text": str(c)} for c in got.get("comments", []) or []]
    for c in got["comments"]:
        c.setdefault("pid", None)
        c.setdefault("text", "")
    locks = ses.locks()
    for txt in got.get("lock", []):
        if txt not in locks:
            locks.append(txt)
    locks = [x for x in locks if x not in set(got.get("unlock", []))]
    ses.save_locks(locks)
    if "fixed" in got:
        json.dump(got["fixed"], open(ses.fixed_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(got, open(os.path.join(ses.dir, f"피드백_v{ver}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    result.update({
        "event": "confirm" if got.get("action") == "confirm" else "feedback",
        "comments": [{"pid": c["pid"], "no": rowno.get(c["pid"], {}).get("no"), "page": rowno.get(c["pid"], {}).get("page"),
                      "para": (by.get(c["pid"]) or {}).get("text", "")[:60], "text": c["text"]} for c in got.get("comments", [])],
        "overall": got.get("overall", ""), "locked": locks, "fixed": got.get("fixed", ses.fixed()),
        "answers": [a for a in got.get("answers", []) or [] if isinstance(a, dict) and str(a.get("a", "")).strip()],
        "note": "answers(확인할 것에 대한 답)를 반영하고, 답한 질문은 시안/질문.json에서 뺀다. 직접 수정은 이미 작업본에 반영됨. 마감한 문단의 글과 고정 사항 값은 바꾸지 말 것. pid는 이 판 기준.",
    })
    return result


# ================================================================ 실행
def main():
    for st_ in (sys.stdout, sys.stderr):
        if hasattr(st_, "reconfigure"):
            st_.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if "--help" in a or "-h" in a:   # paper.py arrange --help → 그 명령 설명만
        lines, out, on = __doc__.splitlines(), [], False
        for ln in lines:
            if ln.startswith("    python paper.py "):
                on = ln.split()[2] == a[0]
            elif ln and not ln.startswith(" "):
                on = False
            if on:
                out.append(ln)
        print("\n".join(out) or __doc__)
        return 0
    cmd, path = a[0], (a[1] if len(a) > 1 else "")
    if not os.path.exists(path):
        print(json.dumps({"ok": False, "reason": f"작업본이 없습니다: {path}"}, ensure_ascii=False))
        return 1
    if cmd == "paras":
        _, data, paras = model(path)
        looks = para_looks(data, paras)
        where = cell_positions(data, paras)
        res = []
        for p in paras:
            if "--all" in a or NORM.sub("", p["text"]):
                e = {"pid": p["pid"], "text": p["text"], "table": p["table"], "look": looks.get(p["pid"], "")}
                if p["pid"] in where:
                    e["cell"] = where[p["pid"]]
                if p["outer"] != p["pid"]:
                    e["block"] = p["outer"]
                res.append(e)
        if "--out" in a:   # 파이프 대신 파일로(UTF-8)
            out_p = a[a.index("--out") + 1]
            with open(out_p, "w", encoding="utf-8") as f:
                json.dump(res, f, ensure_ascii=False, indent=0)
            res = {"ok": True, "out": os.path.abspath(out_p), "count": len(res)}
    elif cmd == "valign":
        v = set_valign(path, a[2], a[3] if len(a) > 3 else "top")
        res = {"ok": bool(v), "pid": a[2], "vertAlign": v, "note": "" if v else "표 칸 안 문단 pid와 top·center·bottom을 주세요"}
    elif cmd == "emph":
        opt_ = lambda n: a[a.index(n) + 1] if n in a else None
        res = cmd_emph(path, a[2], a[3], bold="--bold" in a, underline="--underline" in a, color=opt_("--color"))
    elif cmd == "suggest":
        res = cmd_suggest(path, [x for x in a[2:] if re.fullmatch(r"p\d+", x)], "--off" not in a)
    elif cmd == "verify":
        res = cmd_verify(path, a[a.index("--base") + 1] if "--base" in a else None)
    elif cmd == "keep":
        import blocks
        res = blocks.cmd_keep(path, [x for x in a[2:] if re.fullmatch(r"p\d+", x)], "--off" not in a)
    elif cmd in ("outline", "arrange", "table", "delete-section"):
        import blocks
        if cmd == "outline":
            res = blocks.outline(path)
        elif cmd == "delete-section":
            res = blocks.cmd_delete_section(path, int(a[2]))
        else:
            arg = a[3] if cmd == "table" else a[2]
            if arg.startswith("@") or (os.path.exists(arg) and arg.lower().endswith(".json")):
                arg = open(arg.lstrip("@"), encoding="utf-8-sig").read()
            spec = json.loads(arg)
            res = blocks.cmd_table(path, a[2], spec) if cmd == "table" else blocks.cmd_arrange(path, spec)
    elif cmd == "set":
        arg = a[2]
        if arg.startswith("@") or (os.path.exists(arg) and arg.lower().endswith(".json")):
            arg = open(arg.lstrip("@"), encoding="utf-8-sig").read()
        missing = set_texts(path, json.loads(arg))
        res = {"ok": not missing, "missing": missing}
    elif cmd == "clone":
        res = cmd_clone(path, a[2], a[3], "--before" in a)
    elif cmd == "delete":
        res = cmd_delete(path, [x for x in a[2:] if re.fullmatch(r"p\d+", x)], "--force" in a)
    elif cmd == "break":
        off = "--off" in a
        o = set_page_break(path, a[2], not off)
        res = {"ok": bool(o), "pid": a[2], "applied_to": o,
               "note": (("그 문단 앞의 쪽 나눔을 없앴습니다." if off else "이 문단(제목 상자면 상자 전체)부터 새 쪽에서 시작합니다.")
                        if o else f"{a[2]} 없음")}
    elif cmd in ("clone-col", "delete-col"):
        res = cmd_col(path, a[2], "delete" if cmd == "delete-col" else "clone", "--before" in a)
    elif cmd == "clone-row":
        res = cmd_clone_row(path, a[2], int(a[a.index("--count") + 1]) if "--count" in a else 1)
    elif cmd == "delete-row":
        res = cmd_delete_row(path, a[2])
    elif cmd == "fit":
        res = cmd_fit(path, int(a[a.index("--pages") + 1]) if "--pages" in a else None, "--shrink" in a, "--report" in a)
    elif cmd == "serve":
        res = cmd_serve(path, "--no-open" not in a, float(a[a.index("--timeout") + 1]) if "--timeout" in a else 180)
    else:
        res = {"ok": False, "reason": "알 수 없는 명령"}
    print(json.dumps(res, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
