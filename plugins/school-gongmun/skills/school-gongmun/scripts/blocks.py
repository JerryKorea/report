"""블록(바깥 문단) 단위 작업 — 처음 보는 양식을 새 문서의 뼈대로 다시 짜는 도구.

paper.py가 불러 쓴다:
    outline <작업본>                  양식을 블록(제목 상자·표·글 줄·빈 줄) 목록으로 본다
    arrange <작업본> @뼈대.json       블록을 원하는 순서로 늘어놓아(복사 여러 번 가능) 본문을 새로 짠다
    table   <작업본> <pid> @표.json   표를 양식 표의 칸 모양(머리행·본문·마지막 행, 첫·가운데·끝 열)으로 다시 만든다
    delete-section <작업본> <번호>    구역(붙임 서식 등)을 통째로 지운다(0번 구역은 지울 수 없음)
"""
import json
import os
import re

import hwpx_edit as hx

SHAPES = r"tbl|rect|ellipse|arc|polygon|curve|connectLine|pic|ole|container|textart|equation|line"


def _P():
    import paper
    return paper


# ---------------------------------------------------------------- 작은 도구
def _top_children(xml, tag, start_at=0):
    """xml 안에서 같은 태그가 중첩된 경우 바깥 것만 (start, end). 중첩 표 안의 행·칸은 제외."""
    out, depth, tdepth, st = [], 0, 0, None
    pat = re.compile(r"<hp:tbl[ >]|</hp:tbl>|<hp:%s[ >]|</hp:%s>" % (tag, tag))
    for m in pat.finditer(xml, start_at):
        g = m.group()
        if g.startswith("<hp:tbl"):
            tdepth += 1
        elif g == "</hp:tbl>":
            tdepth -= 1
        elif g.startswith("</"):
            if tdepth == 1:
                out.append((st, m.end()))
        elif tdepth == 1:
            st = m.start()
    return out


def _cells(row):
    """행 XML 안의 칸들: [{start, end, col, row, cs, rs, w, h}] (중첩 표 제외)."""
    out, depth = [], 0
    for m in re.finditer(r"<hp:tbl[ >]|</hp:tbl>|<hp:tc[ >]|</hp:tc>", row):
        g = m.group()
        if g.startswith("<hp:tbl"):
            depth += 1
        elif g == "</hp:tbl>":
            depth -= 1
        elif g.startswith("<hp:tc") and depth == 0:
            st = m.start()
        elif g == "</hp:tc>" and depth == 0:
            x = row[st:m.end()]
            tail = x[x.rfind("</hp:subList>"):]
            a = re.search(r'<hp:cellAddr colAddr="(\d+)" rowAddr="(\d+)"', tail)
            s = re.search(r'<hp:cellSpan colSpan="(\d+)" rowSpan="(\d+)"', tail)
            z = re.search(r'<hp:cellSz width="(\d+)" height="(\d+)"', tail)
            out.append({"start": st, "end": m.end(), "xml": x, "col": int(a.group(1)) if a else 0, "row": int(a.group(2)) if a else 0,
                        "cs": int(s.group(1)) if s else 1, "rs": int(s.group(2)) if s else 1,
                        "w": int(z.group(1)) if z else 0, "h": int(z.group(2)) if z else 0})
    return out


def _cell_paras(cell_xml):
    """칸의 subList 바로 아래 문단들 (start, end)."""
    sl = cell_xml.find("<hp:subList")
    out, depth, st = [], 0, None
    for m in re.finditer(r"<hp:p[ >]|</hp:p>", cell_xml[sl:]):
        if m.group().startswith("<hp:p"):
            if depth == 0:
                st = m.start() + sl
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                out.append((st, m.end() + sl))
    return out


def _set_plain(seg, text):
    """문단 XML(seg, 0부터 시작)의 글을 text로. 글자 모양은 그 문단에서 글자가 가장 많은 조각 하나로 통일."""
    P = _P()
    ps = P.scan(seg)
    p = ps[0]
    if not p["t"]:
        return P._set_in_section(seg, p, text)
    parts = [P._unesc(re.sub(r"<[^>]+>", "", seg[a:b])) for a, b in p["t"]]
    nonblank = [i for i, x in enumerate(parts) if x.strip()]
    dom = nonblank[-1] if nonblank else len(parts) - 1   # 바탕 모양 = 마지막 글자 조각(앞머리 꼬리표·굵은 강조 말고)
    pieces, last = [], 0
    for i, (a, b) in enumerate(p["t"]):
        pieces.append(seg[last:a])
        pieces.append(P._esc(text) if i == dom else "")
        last = b
    out = "".join(pieces) + seg[last:]
    # 비워진 조각의 run은 그대로 두면 모양만 남으므로 <hp:t></hp:t>만 남은 run은 지운다
    return re.sub(r'<hp:run charPrIDRef="\d+"><hp:t></hp:t></hp:run>', "", out)


def _set_para(seg, text, plain):
    P = _P()
    if plain:
        return _set_plain(seg, text)
    p = P.scan(seg)[0]
    return P._set_in_section(seg, p, text)


# ---------------------------------------------------------------- 문단 모양 복제(정렬·다음 문단과 함께)
class HeaderEdit:
    """header.xml의 문단 모양(paraPr)을 복제해 정렬·'다음 문단과 함께'만 바꾼 새 모양을 만든다."""
    def __init__(self, hdr):
        self.h = hdr
        self.made = {}
        self.defs = []
        ids = [int(x) for x in re.findall(r'<hh:paraPr id="(\d+)"', hdr)]
        self.next = (max(ids) + 1) if ids else 1

    def align_of(self, pp):
        m = re.search(r'<hh:paraPr id="%s"[ >].*?<hh:align horizontal="(\w+)"' % pp, self.h, re.S)
        return m.group(1) if m else ""

    def variant(self, pp, align=None, keep=None):
        key = (pp, align, keep)
        if key in self.made:
            return self.made[key]
        m = re.search(r'<hh:paraPr id="%s"[ >].*?</hh:paraPr>' % pp, self.h, re.S)
        if not m:
            return pp
        x = re.sub(r'<hh:paraPr id="\d+"', f'<hh:paraPr id="{self.next}"', m.group(), count=1)
        if align:
            x = re.sub(r'(<hh:align horizontal=")\w+"', lambda g: f'{g.group(1)}{align}"', x, count=1)
        if keep is not None:
            x = re.sub(r'(keepWithNext=")\d"', lambda g: f'{g.group(1)}{1 if keep else 0}"', x, count=1)
        self.defs.append(x)
        self.made[key] = str(self.next)
        self.next += 1
        return self.made[key]

    def result(self):
        if not self.defs:
            return self.h
        h = self.h.replace("</hh:paraProperties>", "".join(self.defs) + "</hh:paraProperties>", 1)
        cnt = len(re.findall(r'<hh:paraPr id="', h))
        return re.sub(r'<hh:paraProperties itemCnt="\d+"', f'<hh:paraProperties itemCnt="{cnt}"', h, count=1)


def _set_pp(pxml, new_pp):
    head_end = pxml.find(">")
    return re.sub(r'paraPrIDRef="\d+"', f'paraPrIDRef="{new_pp}"', pxml[:head_end], count=1) + pxml[head_end:]


def _drop_unused_bindata(infos, data):
    """어느 문단에서도 쓰지 않는 그림(BinData)을 지운다(뼈대를 짜며 뺀 양식 그림)."""
    text = "".join(data[n].decode("utf-8", "ignore") for n in data if n.endswith(".xml"))
    used = set(re.findall(r'binaryItemIDRef="([^"]+)"', text))
    removed = []
    for k in [k for k in data if k.endswith("content.hpf")]:
        x = data[k].decode("utf-8")
        for m in list(re.finditer(r'<opf:item [^>]*?id="([^"]+)"[^>]*?href="(BinData/[^"]+)"[^>]*/>', x)):
            if m.group(1) not in used:
                removed.append(m.group(2))
        for href in removed:
            x = re.sub(r'<opf:item [^>]*href="%s"[^>]*/>' % re.escape(href), "", x)
        data[k] = x.encode("utf-8")
    for href in removed:
        data.pop(href, None)
    return [i for i in infos if i.filename not in removed], removed


# ---------------------------------------------------------------- outline
def outline(path):
    P = _P()
    infos, data, paras = P.model(path)
    looks = P.para_looks(data, paras)
    inner = {}
    for p in paras:
        if p["outer"] != p["pid"]:
            inner.setdefault(p["outer"], []).append(p)
    out = []
    for p in paras:
        if p["outer"] != p["pid"]:
            continue
        t = data[p["sec"]].decode("utf-8")
        seg = t[p["start"]:p["end"]]
        ins = inner.get(p["pid"], [])
        e = {"pid": p["pid"], "sec": int(re.search(r"(\d+)", p["sec"]).group(1))}
        if "<hp:secPr" in seg:
            e["setup"] = "구역 설정(쪽 크기·머리말)이 든 첫 문단 — arrange가 알아서 옮김"
        hf = [x for x in ins if hx.element_span(t, x["start"] + 3, "header") or hx.element_span(t, x["start"] + 3, "footer")]
        if hf:
            e["header_footer"] = [{"pid": x["pid"], "text": x["text"].strip()[:40]} for x in hf if x["text"].strip()]
            e["header_note"] = "이 블록에 머리말·꼬리말이 들어 있다. 블록을 빼도 arrange가 머리말은 남긴다. 머리말 글은 그 블록을 쓸 때 texts로, 안 쓰면 arrange의 header_texts로 바꾼다."
        if p.get("pb"):
            e["page_break"] = True
        if "<hp:tbl" in seg:
            ts = seg.find("<hp:tbl")
            tb = seg[ts:hx.element_span(seg, ts + 9, "tbl")[1]]
            rc, cc = re.search(r'rowCnt="(\d+)"', tb), re.search(r'colCnt="(\d+)"', tb)
            merged = bool(re.search(r'(colSpan|rowSpan)="([2-9]|\d{2,})"', tb))
            txt = [x["text"].strip() for x in ins if x["text"].strip()]
            if p.get("box") or any(x.get("box") for x in ins[:1]):
                e["kind"] = "상자"
            else:
                e["kind"] = f"표 {rc.group(1) if rc else '?'}행×{cc.group(1) if cc else '?'}열" + (" (합친 칸 있음)" if merged else "")
            e["text"] = " | ".join(txt)[:80]
            e["inner"] = [{"pid": x["pid"], "text": x["text"].strip()[:30], "look": looks.get(x["pid"], "")}
                          for x in ins if x["text"].strip()][:10]
        elif re.search(r"<hp:(%s)[ >]" % SHAPES, seg) and P.NORM.sub("", p["text"]):
            e["kind"] = "글(그림 글머리·글상자 포함)"
            e["text"] = p["text"][:60]
        elif re.search(r"<hp:(%s)[ >]" % SHAPES, seg):
            e["kind"] = "글상자·그림"
            e["text"] = " | ".join(x["text"].strip() for x in ins if x["text"].strip())[:80] or p["text"].strip()[:60]
            e["inner"] = [{"pid": x["pid"], "text": x["text"].strip()[:30]} for x in ins if x["text"].strip()][:10]
        elif not P.NORM.sub("", p["text"]):
            e["kind"] = "빈 줄"
        else:
            e["kind"] = "글"
            e["text"] = p["text"][:60]
        e["look"] = looks.get(p["pid"], "")
        out.append(e)
    # 같은 모양 블록 묶음 요약(복사해 쓸 후보)
    return {"ok": True, "blocks": out,
            "note": "arrange로 이 블록들을 원하는 순서로 늘어놓으세요. 같은 블록을 여러 번 써도 됩니다. 목록에 없는 블록은 지워집니다."}


# ---------------------------------------------------------------- 표 다시 만들기
ALIGN_KEY = {"c": "CENTER", "l": "LEFT", "j": "JUSTIFY", "r": "RIGHT"}


def _style_info(hdr):
    """header.xml → (굵은 글자 모양 id들, 문단 모양 id→정렬)."""
    if not hdr:
        return set(), {}
    bold = {m.group(1) for m in re.finditer(r'<hh:charPr id="(\d+)"[ >].*?</hh:charPr>', hdr, re.S) if "<hh:bold" in m.group()}
    align = {m.group(1): m.group(2) for m in re.finditer(r'<hh:paraPr id="(\d+)"[ >].*?<hh:align horizontal="(\w+)"', hdr, re.S)}
    return bold, align


def _run_chars(pxml):
    """문단 안 run별 글자 수: {charPr id: 글자 수} (빈 run은 0)."""
    cnt = {}
    for m in re.finditer(r'<hp:run charPrIDRef="(\d+)"(?:/>|>(.*?)</hp:run>)', pxml, re.S):
        cnt[m.group(1)] = cnt.get(m.group(1), 0) + len(re.sub(r"<[^>]+>", "", m.group(2) or ""))
    return cnt


def _cell_style(cell_xml, bold_ids, align_of):
    ps = _cell_paras(cell_xml)
    first = cell_xml[ps[0][0]:ps[0][1]] if ps else ""
    pp = re.search(r'paraPrIDRef="(\d+)"', first)
    cnt = _run_chars(first)
    b = sum(v for k, v in cnt.items() if k in bold_ids)
    n = sum(v for k, v in cnt.items() if k not in bold_ids)
    return {"bold": b > n, "align": align_of.get(pp.group(1) if pp else "", "")}


def _one_run_para(pxml, text, bold_ids, want_bold):
    """칸 문단을 run 하나짜리로: 원하는 굵기(want_bold)의 글자 모양 중 글자가 가장 많은 것으로 text를 담는다."""
    head = pxml[:pxml.find(">") + 1]
    cnt = _run_chars(pxml) or {"0": 0}
    pref = [k for k in cnt if (k in bold_ids) == want_bold] if want_bold is not None else []
    cp = max(pref or list(cnt), key=lambda k: cnt[k])
    from paper import _esc
    return f'{head}<hp:run charPrIDRef="{cp}"><hp:t>{_esc(text)}</hp:t></hp:run></hp:p>'


def rebuild_table(tbl, rows, widths=None, header=1, hdr=None, align=None, hedit=None, row_height=None):
    """양식 표(tbl XML)의 칸 모양을 본떠 rows(2차원 글 목록) 크기의 새 표 XML을 만든다(합친 칸 없음).
    칸 테두리·배경은 위치(머리행·본문·마지막 행 × 첫·가운데·끝 열)대로, 글 모양은 본문 칸 중 알맞은 것으로.
    align: 열마다 "c"(가운데)·"l"(왼쪽)·"j"(양쪽)·"r"(오른쪽). 주지 않으면 양식 칸 정렬을 따른다."""
    if not rows or not all(isinstance(r, list) for r in rows):
        raise ValueError("rows는 [[칸, 칸, …], …] 형태여야 합니다")
    ncol = max(len(r) for r in rows)
    rows = [list(r) + [""] * (ncol - len(r)) for r in rows]
    rspans = hx.top_rows(tbl)
    orig = [_cells(tbl[a:b]) for a, b in rspans]
    if not orig or not any(orig):
        raise ValueError("양식 표에서 칸을 찾지 못했습니다")

    def plain_cells(r):
        cs = [c for c in r if c["cs"] == 1 and c["rs"] == 1]
        return cs or r

    R = len(orig)
    head_tpl = plain_cells(orig[0])
    body_i = 1 if R >= 3 else R - 1
    body_tpl = plain_cells(orig[body_i]) if orig[body_i] else head_tpl
    last_tpl = plain_cells(orig[-1]) if orig[-1] else body_tpl
    if header == 0:
        head_tpl = body_tpl

    def pick(tpl, c):
        if c == 0:
            return tpl[0]
        if c == ncol - 1:
            return tpl[-1]
        return tpl[len(tpl) // 2] if len(tpl) >= 3 else tpl[0] if c < ncol / 2 else tpl[-1]

    total = sum(c["w"] for c in orig[0]) or int(re.search(r'<hp:sz width="(\d+)"', tbl).group(1))
    if widths and len(widths) == ncol:
        wts = [max(0.1, float(x)) for x in widths]
    else:   # 칸 글 길이로 어림(2~20자 사이로 자름)
        wts = [max(2, min(20, max(len(str(r[c])) for r in rows))) for c in range(ncol)]
    ws = [int(total * w / sum(wts)) for w in wts]
    # 좁은 열이 세로 글씨가 되지 않게: 칸 여백 + 글자(최대 5자) 너비만큼은 보장하고, 넓은 열에서 덜어 온다
    mg = re.search(r'<hp:cellMargin left="(\d+)" right="(\d+)"', body_tpl[0]["xml"])
    margin = (int(mg.group(1)) + int(mg.group(2))) if mg else 1000
    need = [margin + 300 + 1300 * min(5, max(2, max(len(str(r[c]).split(chr(10))[0]) for r in rows))) for c in range(ncol)]
    for _ in range(ncol * 3):
        short = [c for c in range(ncol) if ws[c] < need[c]]
        if not short:
            break
        c = short[0]
        give = max(range(ncol), key=lambda k: ws[k] - need[k])
        amt = min(need[c] - ws[c], max(0, ws[give] - need[give]))
        if amt <= 0:
            break
        ws[c] += amt
        ws[give] -= amt
    ws[-1] += total - sum(ws)

    bold_ids, align_of = _style_info(hdr)

    def row_h(h):
        """행 높이: row_height(HWPUNIT, 1mm≈283)를 주면 그 값, 아니면 양식 높이와 한 줄 높이(약 2300) 중 작은 것.
        한글은 글이 많으면 행을 알아서 늘린다. 양식 표의 여러 줄짜리 행 높이를 그대로 쓰면 성기게 보인다."""
        if row_height:
            return int(row_height)
        return min(h, 2300) if h else 2300
    body_cells = [c for r in orig[1:] for c in plain_cells(r)] or head_tpl
    for c in body_cells:
        c.update(_cell_style(c["xml"], bold_ids, align_of))

    def content_src(frame, ci):
        """본문 칸 글 모양: 첫 열은 양식 그대로(행 제목이 굵으면 굵게), 나머지는 굵지 않은 칸(정렬이 같은 것 우선)."""
        st = _cell_style(frame["xml"], bold_ids, align_of)
        if ci == 0 or not st["bold"]:
            return frame
        cands = [c for c in body_cells if not c["bold"]]
        same = [c for c in cands if c["align"] == st["align"]]
        return (same or cands or [frame])[0]

    def want_align(ci):
        if not align or ci >= len(align) or not align[ci]:
            return None
        return ALIGN_KEY.get(str(align[ci]).lower()[:1])

    new_rows, heights = [], []
    for ri, r in enumerate(rows):
        tpl = head_tpl if ri < header else (last_tpl if ri == len(rows) - 1 and len(rows) - 1 >= header else body_tpl)
        cells = []
        for ci, text in enumerate(r):
            src = pick(tpl, ci)
            x = src["xml"]
            ps = _cell_paras(x)
            csrc = src if ri < header else content_src(src, ci)
            cps = _cell_paras(csrc["xml"])
            first = csrc["xml"][cps[0][0]:cps[0][1]]
            first = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", first, flags=re.S)
            if ri < header or ci == 0:
                wb = _cell_style(csrc["xml"], bold_ids, align_of)["bold"]
            else:
                wb = False
            wa = want_align(ci)
            if wa and hedit is not None and ri >= header:   # 정렬 지정: 같은 문단 모양을 복제해 정렬만 바꾼다
                ppm = re.search(r'paraPrIDRef="(\d+)"', first)
                if ppm and hedit.align_of(ppm.group(1)) != wa:
                    first = _set_pp(first, hedit.variant(ppm.group(1), align=wa))
            paras_xml = "".join(_one_run_para(first, line, bold_ids, wb) for line in str(text).split(chr(10)))
            x = x[:ps[0][0]] + paras_xml + x[ps[-1][1]:]
            x = re.sub(r'(<hp:tc [^>]*?header=")\d(")', lambda m: f'{m.group(1)}{1 if ri < header else 0}{m.group(2)}', x, count=1)
            tail_at = x.rfind("</hp:subList>")
            tail = x[tail_at:]
            tail = re.sub(r'<hp:cellAddr colAddr="\d+" rowAddr="\d+"', f'<hp:cellAddr colAddr="{ci}" rowAddr="{ri}"', tail, count=1)
            tail = re.sub(r'<hp:cellSpan colSpan="\d+" rowSpan="\d+"', '<hp:cellSpan colSpan="1" rowSpan="1"', tail, count=1)
            rh = row_h(src["h"])
            tail = re.sub(r'<hp:cellSz width="\d+" height="\d+"', f'<hp:cellSz width="{ws[ci]}" height="{rh}"', tail, count=1)
            cells.append(x[:tail_at] + tail)
        heights.append(max(row_h(pick(tpl, ci)["h"]) for ci in range(ncol)))
        new_rows.append("<hp:tr>" + "".join(cells) + "</hp:tr>")
    head, foot = tbl[:rspans[0][0]], tbl[rspans[-1][1]:]
    head = re.sub(r"<hp:cellzoneList>.*?</hp:cellzoneList>", "", head, flags=re.S)
    head = re.sub(r'rowCnt="\d+"', f'rowCnt="{len(rows)}"', head, count=1)
    head = re.sub(r'colCnt="\d+"', f'colCnt="{ncol}"', head, count=1)
    head = re.sub(r'(<hp:sz width=")\d+(" [^>]*?height=")\d+', lambda m: f"{m.group(1)}{total}{m.group(2)}{sum(heights)}", head, count=1)
    return head + "".join(new_rows) + foot


def _table_in(seg, rel_pos=None):
    """seg 안의 표 (start, end): rel_pos를 감싸는 가장 바깥 표, 없으면 첫 표."""
    if rel_pos is not None:
        sp = hx.element_span(seg, rel_pos, "tbl")
        if sp:
            return sp
    ts = seg.find("<hp:tbl")
    return hx.element_span(seg, ts + 9, "tbl") if ts >= 0 else None


def cmd_table(path, pid, spec):
    P = _P()
    infos, data, paras = P.model(path)
    p = next((x for x in paras if x["pid"] == pid), None)
    if not p:
        return {"ok": False, "reason": f"{pid} 없음"}
    t = data[p["sec"]].decode("utf-8")
    sp = hx.element_span(t, p["start"] + 3, "tbl") if p["table"] else None
    if not sp:
        o = next(x for x in paras if x["pid"] == p["outer"])
        rel = _table_in(t[o["start"]:o["end"]])
        if not rel:
            return {"ok": False, "reason": "이 문단 안이나 주변에 표가 없습니다"}
        sp = (o["start"] + rel[0], o["start"] + rel[1])
    else:   # 칸 안 문단이면 그 문단을 품은 가장 가까운 표
        pass
    try:
        hed = HeaderEdit(data["Contents/header.xml"].decode("utf-8"))
        new = rebuild_table(t[sp[0]:sp[1]], spec["rows"], spec.get("widths"), int(spec.get("header", 1)),
                            hed.h, spec.get("align"), hed, spec.get("row_height"))
        data["Contents/header.xml"] = hed.result().encode("utf-8")
    except ValueError as e:
        return {"ok": False, "reason": str(e)}
    data[p["sec"]] = (t[:sp[0]] + new + t[sp[1]:]).encode("utf-8")
    P.strip_lineseg(data)
    hx.save(path, infos, data)
    return {"ok": True, "rows": len(spec["rows"]), "cols": max(len(r) for r in spec["rows"]),
            "note": "표를 양식 칸 모양으로 다시 만들었습니다(합친 칸 없음). pid가 바뀌었으니 paras로 다시 확인하세요."}


# ---------------------------------------------------------------- 구역
def _drop_sections(infos, data, keep):
    names = hx.sections(data)
    drop = [n for n in names if n not in keep]
    if not drop:
        return [], infos
    for n in drop:
        data.pop(n, None)
    infos = [i for i in infos if i.filename not in drop]
    for k in [k for k in data if k.endswith("content.hpf")]:
        x = data[k].decode("utf-8")
        for n in drop:
            sid = os.path.splitext(os.path.basename(n))[0]
            x = re.sub(r'<opf:item [^>]*href="%s"[^>]*/>' % re.escape(n), "", x)
            x = re.sub(r'<opf:itemref [^>]*idref="%s"[^>]*/>' % re.escape(sid), "", x)
        data[k] = x.encode("utf-8")
    h = data["Contents/header.xml"].decode("utf-8")
    h = re.sub(r'secCnt="\d+"', f'secCnt="{len(names) - len(drop)}"', h, count=1)
    data["Contents/header.xml"] = h.encode("utf-8")
    return drop, infos


def cmd_delete_section(path, n):
    P = _P()
    infos, data = hx.load(path)
    names = hx.sections(data)
    target = f"Contents/section{n}.xml"
    if n == 0 or target not in names:
        return {"ok": False, "reason": f"지울 수 없는 구역입니다(있는 구역: {', '.join(names)}). 0번 구역은 본문이라 지우지 않습니다."}
    if names[-1] != target:
        return {"ok": False, "reason": "마지막 구역부터 지워 주세요(구역 번호가 밀리지 않게)."}
    dropped, infos = _drop_sections(infos, data, [x for x in names if x != target])
    P.strip_lineseg(data)
    hx.save(path, infos, data)
    return {"ok": True, "deleted": dropped}


# ---------------------------------------------------------------- arrange
def _top_runs(pxml):
    """문단 XML의 맨 바깥 run들 (start, end)."""
    out, depth, st = [], 0, None
    body_start = pxml.find(">") + 1
    for m in re.finditer(r"<hp:run[ >][^>]*?/>|<hp:run[ >]|</hp:run>|<hp:run/>", pxml[body_start:]):
        g = m.group()
        a = m.start() + body_start
        if g.endswith("/>"):
            if depth == 0:
                out.append((a, m.end() + body_start))
            continue
        if g.startswith("<hp:run"):
            if depth == 0:
                st = a
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                out.append((st, m.end() + body_start))
    return out


def _split_controls(pxml):
    """첫 문단에서 구역 설정·머리말 같은 조판 부호(run 바로 아래 secPr·ctrl)를 떼어 낸다 → (부호 없는 문단, 부호 run XML)."""
    pieces, keep_char, removed = [], None, []
    out, last = [], 0
    for a, b in _top_runs(pxml):
        run = pxml[a:b]
        if run.endswith("/>") and not run.endswith("</hp:run>"):
            continue
        open_end = run.find(">") + 1
        inner = run[open_end:-len("</hp:run>")]
        kids, pos, rest = [], 0, []
        for m in re.finditer(r"<hp:(secPr|ctrl)[ >]", inner):
            if m.start() < pos:
                continue
            if hx.element_span(inner, m.start() + 3, "run") is not None:   # 이 run 안의 다른 run 속(표 안 등)
                continue
            sp = hx.element_span(inner, m.end(), m.group(1))
            if not sp:
                continue
            kids.append(inner[sp[0]:sp[1]])
            removed.append((a + open_end + sp[0], a + open_end + sp[1]))
            rest.append(inner[pos:sp[0]])
            pos = sp[1]
        if not kids:
            continue
        rest.append(inner[pos:])
        if keep_char is None:
            keep_char = re.search(r'charPrIDRef="(\d+)"', run[:open_end])
        pieces.extend(kids)
        out.append(pxml[last:a] + run[:open_end] + "".join(rest) + "</hp:run>")
        last = b
    out.append(pxml[last:])
    clean = "".join(out)
    clean = re.sub(r'<hp:run charPrIDRef="\d+"></hp:run>', "", clean)
    ctrl = ""
    if pieces:
        ctrl = f'<hp:run charPrIDRef="{keep_char.group(1) if keep_char else 0}">' + "".join(pieces) + "</hp:run>"
    return clean, ctrl, removed


PAGE_CTRL = re.compile(r"<hp:ctrl>\s*<hp:(header|footer|pageNum|pageHiding|pageNumCtrl)[ >/]")


def _page_controls(pxml):
    """블록 안(맨 바깥 run 바로 아래)의 머리말·꼬리말·쪽 번호 조판 부호 XML을 이어 붙여 돌려준다."""
    out = []
    for m in PAGE_CTRL.finditer(pxml):
        if hx.element_span(pxml, m.start() + 3, "subList") or hx.element_span(pxml, m.start() + 3, "tbl"):
            continue   # 표·글상자 안의 것은 건드리지 않는다
        sp = hx.element_span(pxml, m.start() + 10, "ctrl")
        if sp and sp[0] == m.start():
            out.append(pxml[sp[0]:sp[1]])
    return "".join(out)


def _strip_page_controls(seg):
    for _ in range(5):
        m = next((m for m in PAGE_CTRL.finditer(seg)
                  if not hx.element_span(seg, m.start() + 3, "subList") and not hx.element_span(seg, m.start() + 3, "tbl")), None)
        if not m:
            break
        sp = hx.element_span(seg, m.start() + 10, "ctrl")
        if not sp:
            break
        seg = seg[:sp[0]] + seg[sp[1]:]
    return seg


def _renumber_ids(seg, used, counter):
    def new_id(m):
        while counter[0] in used:
            counter[0] += 1
        used.add(counter[0])
        return f'{m.group(1)}{counter[0]}"'
    seg = re.sub(r'(<hp:(?:%s)\b[^>]*?\bid=")(\d+)"' % SHAPES, new_id, seg)
    seg = re.sub(r'(\binstid=")(\d+)"', new_id, seg)
    return seg


def _apply_entry(P, t, top, members, entry, hdr=None, hedit=None):
    """블록 하나를 entry(글·안쪽 글·표)대로 고친 XML."""
    seg = t[top["start"]:top["end"]]
    order = sorted(members, key=lambda x: x["start"])          # scan 순서와 같다
    idx = {m["pid"]: i for i, m in enumerate(order)}
    plain = bool(entry.get("plain"))
    edits = []
    if "text" in entry:
        edits.append((top["pid"], entry["text"]))
    for k, v in (entry.get("texts") or {}).items():
        if k not in idx:
            raise ValueError(f"{k}는 {top['pid']} 블록 안의 문단이 아닙니다")
        edits.append((k, v))
    for k, v in edits:
        ps = P.scan(seg)
        q = ps[idx[k]]
        sub = seg[q["start"]:q["end"]]
        has_obj = bool(re.search(r"<hp:(%s)[ >]" % SHAPES, sub))
        if not q["t"] and has_obj:
            raise ValueError(f"{k}는 표·상자를 품은 문단이라 글을 넣을 수 없습니다. 안쪽 문단 pid를 texts로 주세요")
        if plain and not has_obj:
            seg = seg[:q["start"]] + _set_plain(sub, v) + seg[q["end"]:]
        else:
            seg = P._set_in_section(seg, q, v)
    if entry.get("table"):
        spec = entry["table"]
        rel = _table_in(seg)
        if not rel:
            raise ValueError(f"{top['pid']} 블록에 표가 없습니다")
        seg = seg[:rel[0]] + rebuild_table(seg[rel[0]:rel[1]], spec["rows"], spec.get("widths"), int(spec.get("header", 1)),
                                           hdr, spec.get("align"), hedit, spec.get("row_height")) + seg[rel[1]:]
    if entry.get("keep") and hedit is not None:   # 이 블록을 다음 블록과 같은 쪽에(표 소개 줄 + 표)
        ppm = re.search(r'paraPrIDRef="(\d+)"', seg[:seg.find(">")])
        if ppm:
            seg = _set_pp(seg, hedit.variant(ppm.group(1), keep=True))
    head_end = seg.find(">")
    head = seg[:head_end]
    want = "1" if entry.get("break") else "0"
    head = re.sub(r'pageBreak="\d"', f'pageBreak="{want}"', head) if 'pageBreak="' in head else head + f' pageBreak="{want}"'
    return head + seg[head_end:]


def cmd_arrange(path, plan):
    """plan: {"blocks": ["p3", {"from": "p8", "text": "…", "texts": {"p9": "…"}, "table": {...}, "break": true, "plain": true}, …],
              "drop_other_sections": true}"""
    P = _P()
    if plan.get("header_texts"):   # 머리말·꼬리말 글은 원래 pid로 먼저 바꿔 둔다(구조는 그대로라 pid가 안 바뀜)
        miss = P.set_texts(path, plan["header_texts"])
        if miss:
            return {"ok": False, "reason": f"header_texts의 pid가 없습니다: {miss}"}
    infos, data, paras = P.model(path)
    by = {p["pid"]: p for p in paras}
    members = {}
    for p in paras:
        members.setdefault(p["outer"], []).append(p)
    entries = []
    for e in plan.get("blocks", []):
        e = {"from": e} if isinstance(e, str) else dict(e)
        src = e.get("from")
        if src not in by:
            return {"ok": False, "reason": f"{src} 없음 — outline의 pid를 쓰세요"}
        if by[src]["outer"] != src:
            e["resolved_from"], e["from"] = src, by[src]["outer"]
        entries.append(e)
    if not entries:
        return {"ok": False, "reason": "blocks가 비었습니다"}
    secs = hx.sections(data)
    target = secs[0]
    t0 = data[target].decode("utf-8")
    tops0 = [p for p in paras if p["sec"] == target and p["outer"] == p["pid"]]
    first = tops0[0]
    clean_first, ctrl, removed = _split_controls(t0[first["start"]:first["end"]])
    texts_cache = {n: data[n].decode("utf-8") for n in secs}
    used = {int(x) for n in secs for x in re.findall(r'(?:<hp:(?:%s)\b[^>]*?\bid="|\binstid=")(\d+)"' % SHAPES, texts_cache[n])}
    counter = [max([1000] + [u for u in used if u < 2 ** 31 - 10 ** 6]) + 1]
    seen, out, notes = set(), [], []
    hedit = HeaderEdit(data["Contents/header.xml"].decode("utf-8"))
    # 뼈대에서 뺀 블록에 든 머리말·꼬리말·쪽 번호는 새 첫 블록으로 옮긴다(양식 머리말이 사라지지 않게)
    used_from = {e["from"] for e in entries}
    for tp in tops0[1:]:
        if tp["pid"] in used_from:
            continue
        kept = _page_controls(t0[tp["start"]:tp["end"]])
        if kept:
            ctrl = (ctrl[:-len("</hp:run>")] + kept + "</hp:run>") if ctrl else f'<hp:run charPrIDRef="0">{kept}</hp:run>'
            notes.append(f"{tp['pid']} 블록의 머리말·꼬리말을 옮겼습니다")
    for e in entries:
        top = by[e["from"]]
        t = texts_cache[top["sec"]]
        if top["pid"] == first["pid"]:   # 첫 문단은 조판 부호를 뗀 모양으로
            t = t[:top["start"]] + clean_first + t[top["end"]:]
            delta = len(clean_first) - (top["end"] - top["start"])
            top = dict(top, end=top["end"] + delta)
            # 떼어 낸 조판 부호(머리말 등) 속 문단은 빼고 순서를 센다
            mem = [m for m in members[e["from"]] if not any(a <= m["start"] - first["start"] < b for a, b in removed)]
        else:
            mem = members[e["from"]]
        try:
            seg = _apply_entry(P, t, top, mem, e, hedit.h, hedit)
        except (ValueError, IndexError) as ex:
            return {"ok": False, "reason": f"{e['from']}: {ex}"}
        if e["from"] in seen:
            seg = _renumber_ids(seg, used, counter)
            seg = _strip_page_controls(seg)   # 같은 블록을 또 쓸 때 머리말이 겹치지 않게
        seen.add(e["from"])
        out.append(seg)
    # keep: 바로 뒤 빈 간격 줄에도 '다음 문단과 함께'를 이어 켜야 다음 내용(표 등)까지 붙는다
    for i, e in enumerate(entries):
        if not e.get("keep"):
            continue
        j = i + 1
        while j < len(out) and not P.NORM.sub("", re.sub(r"<[^>]+>", "", out[j])) and not re.search(r"<hp:(%s)[ >]" % SHAPES, out[j]):
            ppm = re.search(r'paraPrIDRef="(\d+)"', out[j][:out[j].find(">")])
            if ppm:
                out[j] = _set_pp(out[j], hedit.variant(ppm.group(1), keep=True))
            j += 1
    # 조판 부호를 첫 블록 맨 앞에
    if ctrl:
        h_end = out[0].find(">") + 1
        out[0] = out[0][:h_end] + ctrl + out[0][h_end:]
    last = tops0[-1]
    new_t = t0[:first["start"]] + "".join(out) + t0[last["end"]:]
    data[target] = new_t.encode("utf-8")
    if plan.get("drop_other_sections"):
        dropped, infos = _drop_sections(infos, data, [target])
        if dropped:
            notes.append(f"구역 {len(dropped)}개를 지웠습니다")
    data["Contents/header.xml"] = hedit.result().encode("utf-8")
    infos, gone = _drop_unused_bindata(infos, data)
    if gone:
        notes.append(f"쓰지 않는 그림 {len(gone)}개를 지웠습니다")
    P.strip_lineseg(data)
    hx.save(path, infos, data)
    _, _, paras2 = P.model(path)
    return {"ok": True, "blocks": len(out), "paragraphs": len(paras2), "notes": notes,
            "note": "뼈대를 새로 짰습니다. pid가 모두 바뀌었으니 paras로 다시 보고 set으로 글을 채우세요."}
