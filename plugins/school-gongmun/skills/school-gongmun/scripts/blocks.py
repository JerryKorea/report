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


def _new_bold(hedit):
    """HeaderEdit가 새로 만든 굵은 글자 모양 id들."""
    if hedit is None or not getattr(hedit, "cdefs", None):
        return set()
    return {re.search(r'id="(\d+)"', d).group(1) for d in hedit.cdefs if "<hh:bold" in d}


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

    def _all(self):
        """원래 header + 이번에 새로 만든 모양들(새 모양에서 또 변형을 만들 수 있게)."""
        return self.h + "".join(self.defs) + "".join(getattr(self, "cdefs", [])) + "".join(getattr(self, "bdefs", []))

    def align_of(self, pp):
        m = re.search(r'<hh:paraPr id="%s"[ >].*?<hh:align horizontal="(\w+)"' % pp, self._all(), re.S)
        return m.group(1) if m else ""

    def variant(self, pp, align=None, keep=None):
        key = (pp, align, keep)
        if key in self.made:
            return self.made[key]
        m = re.search(r'<hh:paraPr id="%s"[ >].*?</hh:paraPr>' % pp, self._all(), re.S)
        if not m:
            return pp
        x = re.sub(r'<hh:paraPr id="\d+"', f'<hh:paraPr id="{self.next}"', m.group(), count=1)
        if align:
            x = re.sub(r'(<hh:align horizontal=")\w+"', lambda g: f'{g.group(1)}{align}"', x, count=1)
            if align == "CENTER":   # 가운데 맞춘 짧은 칸에는 글머리(•)를 붙이지 않는다
                x = re.sub(r'(<hh:heading type=")BULLET"', r'\g<1>NONE"', x, count=1)
        if keep is not None:
            x = re.sub(r'(keepWithNext=")\d"', lambda g: f'{g.group(1)}{1 if keep else 0}"', x, count=1)
        self.defs.append(x)
        self.made[key] = str(self.next)
        self.next += 1
        return self.made[key]

    def char_pt(self, cp):
        m = re.search(r'<hh:charPr id="%s" height="(\d+)"' % cp, self._all())
        return int(m.group(1)) / 100 if m else 0.0

    def char_bold(self, cp):
        m = re.search(r'<hh:charPr id="%s"[ >].*?</hh:charPr>' % cp, self._all(), re.S)
        return bool(m and "<hh:bold" in m.group())

    def char_color(self, cp):
        m = re.search(r'<hh:charPr id="%s"[ >][^>]*?textColor="(#[0-9A-Fa-f]{6})"' % cp, self._all())
        return m.group(1).upper() if m else None

    def char_underlined(self, cp):
        m = re.search(r'<hh:charPr id="%s"[ >].*?</hh:charPr>' % cp, self._all(), re.S)
        u = m and re.search(r'<hh:underline type="(\w+)"', m.group())
        return bool(u and u.group(1) != "NONE")

    def char_variant(self, cp, pt=None, bold=None, color=None, underline=None):
        """글자 모양을 복제해 크기·굵기(·글자색·밑줄)만 바꾼다. underline=False면 밑줄을 없앤다."""
        key = ("c", cp, pt, bold, color, underline)
        if key in self.made:
            return self.made[key]
        if (pt is None or abs(self.char_pt(cp) - pt) < 0.05) and (bold is None or self.char_bold(cp) == bold)                 and (color is None or self.char_color(cp) == color.upper())                 and (underline is None or self.char_underlined(cp) == bool(underline)):
            return cp
        m = re.search(r'<hh:charPr id="%s"[ >].*?</hh:charPr>' % cp, self._all(), re.S)
        if not m:
            return cp
        if not hasattr(self, "cnext"):
            ids = [int(x) for x in re.findall(r'<hh:charPr id="(\d+)"', self.h)]
            self.cnext, self.cdefs = (max(ids) + 1) if ids else 1, []
        x = re.sub(r'<hh:charPr id="\d+"', f'<hh:charPr id="{self.cnext}"', m.group(), count=1)
        if pt is not None:
            x = re.sub(r'(<hh:charPr id="\d+" height=")\d+"', lambda g: f'{g.group(1)}{int(round(pt * 100))}"', x, count=1)
        if color is not None:
            x = re.sub(r'textColor="#[0-9A-Fa-f]{6}"', f'textColor="{color}"', x, count=1)
        if underline is False:
            x = re.sub(r'(<hh:underline type=")\w+"', r'\g<1>NONE"', x, count=1)
        elif underline:
            if "<hh:underline" in x:
                x = re.sub(r'<hh:underline [^>]*/>', '<hh:underline type="BOTTOM" shape="SOLID" color="#000000"/>', x, count=1)
            else:
                x = x.replace("</hh:charPr>", '<hh:underline type="BOTTOM" shape="SOLID" color="#000000"/></hh:charPr>', 1)
        if bold is False:
            x = re.sub(r"<hh:bold/>", "", x)
        elif bold and "<hh:bold" not in x:
            x = x.replace("<hh:underline", "<hh:bold/><hh:underline", 1) if "<hh:underline" in x else x.replace("</hh:charPr>", "<hh:bold/></hh:charPr>", 1)
        self.cdefs.append(x)
        self.made[key] = str(self.cnext)
        self.cnext += 1
        return self.made[key]

    def border_variant(self, bf, top_thin=False, bottom_thin=False):
        """칸 테두리를 복제해 위·아래 선을 가는 안쪽 선으로(양식 표의 본문 행이 하나뿐이라 그 행의 굵은 아래선이 행마다 복사될 때)."""
        key = ("b", bf, top_thin, bottom_thin)
        if key in self.made:
            return self.made[key]
        m = re.search(r'<hh:borderFill id="%s"[ >].*?</hh:borderFill>' % bf, self._all(), re.S)
        if not m or not (top_thin or bottom_thin):
            return bf
        x = m.group()
        lb = re.search(r'<hh:leftBorder type="(\w+)" width="([\d.]+) mm" color="([^"]+)"', x)
        if lb and lb.group(1) != "NONE" and float(lb.group(2)) <= 0.2:
            thin = f'type="{lb.group(1)}" width="{lb.group(2)} mm" color="{lb.group(3)}"'
        else:
            col = re.search(r'<hh:bottomBorder [^>]*color="([^"]+)"', x)
            thin = f'type="SOLID" width="0.12 mm" color="{col.group(1) if col else "#000000"}"'
        if top_thin:
            x = re.sub(r'<hh:topBorder [^>]*/>', f'<hh:topBorder {thin}/>', x, count=1)
        if bottom_thin:
            x = re.sub(r'<hh:bottomBorder [^>]*/>', f'<hh:bottomBorder {thin}/>', x, count=1)
        self.made[key] = self.add_borderfill(x)
        return self.made[key]

    def fill_variant(self, bf, color):
        """칸 테두리·배경(borderFill)을 복제해 배경색만 color로(#RRGGBB). color가 None/""이면 배경을 없앤다."""
        key = ("f", bf, color)
        if key in self.made:
            return self.made[key]
        m = re.search(r'<hh:borderFill id="%s"[ >].*?</hh:borderFill>' % bf, self._all(), re.S)
        if not m:
            return bf
        x = re.sub(r"<hc:fillBrush>.*?</hc:fillBrush>", "", m.group(), flags=re.S)
        if color:
            brush = (f'<hc:fillBrush><hc:winBrush faceColor="{color}" hatchColor="#000000" alpha="0"/></hc:fillBrush>')
            x = x.replace("</hh:borderFill>", brush + "</hh:borderFill>", 1)
        self.made[key] = self.add_borderfill(x)
        return self.made[key]

    def noline_variant(self, bf, sides="ltrb"):
        """칸 선을 없앤다(sides: l·t·r·b 중 지울 쪽). 흐름도의 화살표 칸, 도식의 빈칸에 쓴다."""
        key = ("n", bf, sides)
        if key in self.made:
            return self.made[key]
        m = re.search(r'<hh:borderFill id="%s"[ >].*?</hh:borderFill>' % bf, self._all(), re.S)
        if not m:
            return bf
        x = m.group()
        for k, name in (("l", "left"), ("r", "right"), ("t", "top"), ("b", "bottom")):
            if k in sides:
                x = re.sub(r'<hh:%sBorder type="\w+"' % name, f'<hh:{name}Border type="NONE"', x, count=1)
        x = re.sub(r"<hc:fillBrush>.*?</hc:fillBrush>", "", x, flags=re.S)
        self.made[key] = self.add_borderfill(x)
        return self.made[key]

    def add_borderfill(self, xml):
        if not hasattr(self, "bnext"):
            ids = [int(x) for x in re.findall(r'<hh:borderFill id="(\d+)"', self.h)]
            self.bnext, self.bdefs = (max(ids) + 1) if ids else 1, []
        x = re.sub(r'<hh:borderFill id="\d+"', f'<hh:borderFill id="{self.bnext}"', xml, count=1)
        self.bdefs.append(x)
        self.bnext += 1
        return str(self.bnext - 1)

    def result(self):
        h = self.h
        if self.defs:
            h = h.replace("</hh:paraProperties>", "".join(self.defs) + "</hh:paraProperties>", 1)
            cnt = len(re.findall(r'<hh:paraPr id="', h))
            h = re.sub(r'<hh:paraProperties itemCnt="\d+"', f'<hh:paraProperties itemCnt="{cnt}"', h, count=1)
        if getattr(self, "cdefs", None):
            h = h.replace("</hh:charProperties>", "".join(self.cdefs) + "</hh:charProperties>", 1)
            cnt = len(re.findall(r'<hh:charPr id="', h))
            h = re.sub(r'<hh:charProperties itemCnt="\d+"', f'<hh:charProperties itemCnt="{cnt}"', h, count=1)
        if getattr(self, "bdefs", None):
            h = h.replace("</hh:borderFills>", "".join(self.bdefs) + "</hh:borderFills>", 1)
            cnt = len(re.findall(r'<hh:borderFill id="', h))
            h = re.sub(r'<hh:borderFills itemCnt="\d+"', f'<hh:borderFills itemCnt="{cnt}"', h, count=1)
        return h


def _set_chars(pxml, cp):
    """문단의 바깥 run 글자 모양을 모두 cp로(표·글상자 안은 그대로)."""
    out, last = [], 0
    for a, b in _top_runs(pxml):
        out.append(pxml[last:a])
        run = pxml[a:b]
        out.append(re.sub(r'charPrIDRef="\d+"', f'charPrIDRef="{cp}"', run[:run.find(">") + 1], count=1) + run[run.find(">") + 1:])
        last = b
    out.append(pxml[last:])
    return "".join(out)


# ---------- 표 없는 양식용 기본 표(플러그인 기본 계획안 양식의 표 디자인을 이 문서로 옮김)
def default_table_para(hedit, char_id, para_id, total_width, font_pt=None):
    """기본 양식의 6행×3열 표가 든 문단 XML을 이 문서의 글자·문단 모양과 새 테두리 id로 바꿔 돌려준다."""
    import zipfile
    here = os.path.dirname(os.path.abspath(__file__))
    z = zipfile.ZipFile(os.path.join(os.path.dirname(here), "templates", "계획안.hwpx"))
    t = z.read("Contents/section0.xml").decode("utf-8")
    th = z.read("Contents/header.xml").decode("utf-8")
    i = t.find("<hp:t>사전 홍보</hp:t>")
    ts, te = hx.element_span(t, i, "tbl", outermost=True)
    ps, pe = hx.element_span(t, ts, "p")
    para = t[ps:pe]
    bmap = {}
    for bid in sorted(set(re.findall(r'borderFillIDRef="(\d+)"', para)), key=int):
        m = re.search(r'<hh:borderFill id="%s"[ >].*?</hh:borderFill>' % bid, th, re.S)
        if m:
            bmap[bid] = hedit.add_borderfill(m.group())
    para = re.sub(r'borderFillIDRef="(\d+)"', lambda m: f'borderFillIDRef="{bmap.get(m.group(1), m.group(1))}"', para)
    # 머리행 칸은 굵게, 나머지는 본문 글자
    rows = hx.top_rows(para[para.find("<hp:tbl"):])
    off = para.find("<hp:tbl")
    body_cp = hedit.char_variant(char_id, pt=font_pt, bold=False) if font_pt else char_id
    head_cp = hedit.char_variant(char_id, pt=font_pt, bold=True)
    cell_pp = hedit.variant(para_id, align="CENTER")
    if rows:
        a, b = rows[0]
        r0 = re.sub(r'charPrIDRef="\d+"', f'charPrIDRef="{head_cp}"', para[off + a:off + b])
        para = para[:off + a] + r0 + para[off + b:]
    para = re.sub(r'charPrIDRef="(\d+)"', lambda m: m.group(0) if m.group(1) == head_cp else f'charPrIDRef="{body_cp}"', para)
    para = re.sub(r'paraPrIDRef="\d+"', f'paraPrIDRef="{cell_pp}"', para)
    # 바깥 문단은 가운데 정렬, 너비는 이 문서 본문 너비에 맞춤
    para = _set_pp(para, hedit.variant(para_id, align="CENTER"))
    return para


def _text_width(sec_xml):
    m = re.search(r'<hp:pagePr [^>]*?width="(\d+)" height="(\d+)"[^>]*>\s*<hp:margin [^>]*?left="(\d+)" right="(\d+)"', sec_xml)
    if not m:
        return 46800
    land = re.search(r'<hp:pagePr [^>]*landscape="NARROWLY"', sec_xml)
    w = int(m.group(2)) if land else int(m.group(1))
    return max(20000, w - int(m.group(3)) - int(m.group(4)) - 600)


def _body_char(paras, data, hedit):
    """본문 글자 모양(글이 있는 표 밖 문단에서 가장 많이 쓴 것)과 그 크기."""
    from collections import Counter
    c = Counter()
    for p in paras:
        if p["table"] or not p["text"].strip():
            continue
        seg = data[p["sec"]].decode("utf-8")[p["start"]:p["end"]]
        for m in re.finditer(r'<hp:run charPrIDRef="(\d+)"><hp:t>([^<]*)', seg):
            c[m.group(1)] += len(m.group(2))
    if not c:
        return None, 0.0
    cp = c.most_common(1)[0][0]
    return cp, hedit.char_pt(cp)


# ---------------------------------------------------------------- outline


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
        pc = sorted(set(re.findall(r"<hp:ctrl>\s*<hp:(newNum|pageHiding|pageNum|header|footer)", seg)))
        if pc:
            names = {"newNum": "쪽 번호 새로(arrange가 지움)", "pageHiding": "쪽 번호 감추기(arrange가 지움)",
                     "pageNum": "쪽 번호 위치", "header": "머리말", "footer": "꼬리말"}
            e["page_controls"] = [names[x] for x in pc]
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
            wm = re.search(r'<hp:sz width="(\d+)"', tb)
            if wm:
                e["width_mm"] = round(int(wm.group(1)) / 283.5)
            if 'lineWrap="SQUEEZE"' in tb:
                e["one_line_cells"] = "칸 글이 길면 한 줄에 눌려 겹친다 — 긴 글은 \n으로 줄을 나누거나 더 넓은 상자를 쓴다"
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


def rebuild_table(tbl, rows, widths=None, header=1, hdr=None, align=None, hedit=None, row_height=None, body_pt=0.0,
                  total_width=None, font_pt=None, bold_cols=None):
    """양식 표(tbl XML)의 칸 모양을 본떠 rows(2차원 글 목록) 크기의 새 표 XML을 만든다(합친 칸 없음).
    칸 테두리·배경은 위치(머리행·본문·마지막 행 × 첫·가운데·끝 열)대로, 글 모양은 본문 칸 중 알맞은 것으로.
    align: 열마다 "c"(가운데)·"l"(왼쪽)·"j"(양쪽)·"r"(오른쪽). 주지 않으면 양식 칸 정렬을 따른다."""
    if not rows or not all(isinstance(r, list) for r in rows):
        raise ValueError("rows는 [[칸, 칸, …], …] 형태여야 합니다")
    # 칸은 글자열 또는 {"t": 글, "cs": 가로 합칠 칸 수, "rs": 세로 합칠 행 수, "bg": "#RRGGBB" 배경,
    #   "b": 굵게, "u": 밑줄, "c": "#RRGGBB" 글자색, "al": "c|l|r", "line": "none"(선 없음)}.
    # HTML 표처럼 위에서 세로로 합친 칸이 덮는 자리는 아래 행에서 빼고 적는다.
    layout, occ = [], set()
    for ri, r in enumerate(rows):
        placed, ci = [], 0
        for cell in r:
            cd = dict(cell) if isinstance(cell, dict) else {"t": cell}
            cd["t"] = str(cd.get("t", "") if cd.get("t") is not None else "")
            while (ri, ci) in occ:
                ci += 1
            cs, rs = max(1, int(cd.get("cs", 1))), max(1, min(int(cd.get("rs", 1)), len(rows) - ri))
            for dr in range(rs):
                for dc in range(cs):
                    occ.add((ri + dr, ci + dc))
            placed.append((ci, cs, rs, cd))
            ci += cs
        layout.append(placed)
    ncol = max([c + 1 for (_, c) in occ] or [1])
    for ri, placed in enumerate(layout):   # 모자란 칸은 빈칸으로 채운다
        for c in range(ncol):
            if (ri, c) not in occ:
                placed.append((c, 1, 1, {"t": ""}))
                occ.add((ri, c))
        placed.sort(key=lambda x: x[0])
    rows = [[""] * ncol for _ in rows]   # 너비·정렬 어림용 글 격자(합친 칸은 왼쪽 위 자리에만)
    for ri, placed in enumerate(layout):
        for ci, cs, rs, cd in placed:
            rows[ri][ci] = cd["t"] if cs == 1 else ""
    merged = any(cs > 1 or rs > 1 for placed in layout for _, cs, rs, _ in placed)
    rspans = hx.top_rows(tbl)
    orig = [_cells(tbl[a:b]) for a, b in rspans]
    if not orig or not any(orig):
        raise ValueError("양식 표에서 칸을 찾지 못했습니다")

    def plain_cells(r):
        cs = [c for c in r if c["cs"] == 1 and c["rs"] == 1]
        return cs or r

    R = len(orig)
    head_tpl = plain_cells(orig[0])
    body_i = R // 2 if R >= 3 else R - 1   # 머리행 바로 아래 행은 위가 이중선인 경우가 많아 가운데 행을 본보기로
    if R >= 3:   # 양식 표의 머리가 2행 이상이면(머리 색 행이 본문 본보기가 되지 않게) 머리 배경색이 없는 행 중 가운데
        def fills(r):
            out = set()
            for c in r:
                m = re.search(r'borderFillIDRef="(\d+)"', c["xml"])
                bm = m and re.search(r'<hh:borderFill id="%s"[ >].*?</hh:borderFill>' % m.group(1), hdr or "", re.S)
                fc = bm and re.search(r'faceColor="(#[0-9A-Fa-f]{6})"', bm.group())
                col = fc.group(1).upper() if fc else None
                if col and col not in ("#FFFFFF",):
                    out.add(col)
            return out
        head_fill = fills(orig[0])
        if head_fill:
            cand = [i for i in range(1, R) if orig[i] and not (fills(orig[i]) and fills(orig[i]) <= head_fill)]
            if cand and body_i not in cand:
                body_i = cand[len(cand) // 2]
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

    total = total_width or sum(c["w"] for c in orig[0]) or int(re.search(r'<hp:sz width="(\d+)"', tbl).group(1))
    if widths:
        wts = ([max(0.1, float(x)) for x in widths] + [1.0] * ncol)[:ncol]
    else:   # 칸 글 길이로 어림(2~20자 사이로 자름)
        wts = [max(2, min(20, max(len(str(r[c])) for r in rows))) for c in range(ncol)]
    ws = [int(total * w / sum(wts)) for w in wts]
    # 좁은 열이 세로 글씨가 되지 않게: 칸 여백 + 글자(최대 5자) 너비만큼은 보장하고, 넓은 열에서 덜어 온다
    mg = re.search(r'<hp:cellMargin left="(\d+)" right="(\d+)"', body_tpl[0]["xml"])
    margin = (int(mg.group(1)) + int(mg.group(2))) if mg else 1000
    def longest(c):
        return max(len(str(r[c]).split(chr(10))[0]) for r in rows)
    # 「●」·「3」처럼 한 글자뿐인 열(월별 일정표의 달 칸)은 한 글자 너비만 잡아 넓은 열(항목 이름)이 좁아지지 않게
    need = [margin + 300 + 1300 * min(2 if widths else 5, max(1 if longest(c) <= 1 else 2, longest(c))) for c in range(ncol)]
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

    NUM = re.compile(r"^[-+]?[\d,]+(\.\d+)?\s*(원|명|개|회|권|부|시간|%)?$")

    def guess_align(ci):
        """정렬을 주지 않은 열: 본문이 모두 금액(쉼표 있는 수)이면 오른쪽, 짧은 수·짧은 낱말이면 가운데."""
        vals = [str(r[ci]).strip() for r in rows[header:] if str(r[ci]).strip()]
        vals = [v for v in vals if v.replace(" ", "") not in ("합계", "계", "소계", "총계", "총액")]
        if not vals:
            return None
        if all(NUM.match(v) for v in vals):
            return "RIGHT" if any("," in v or len(re.sub(r"\D", "", v)) >= 5 for v in vals) else "CENTER"
        return None

    def want_align(ci):
        if not align or ci >= len(align) or not align[ci]:
            return guess_align(ci)
        return ALIGN_KEY.get(str(align[ci]).lower()[:1])

    new_rows, heights = [], []
    for ri, r in enumerate(rows):
        tpl = head_tpl if ri < header else (last_tpl if ri == len(rows) - 1 and len(rows) - 1 >= header else body_tpl)
        cells = []
        for ci, cs, rs, cd in layout[ri]:
            text = cd["t"]
            last_c = ci + cs - 1
            src = pick(tpl, ncol - 1 if last_c == ncol - 1 else ci)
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
            want_b = None   # bold_cols: 열마다 본문 칸 굵게(true)·보통(false), 주지 않으면 양식대로
            if bold_cols and ri >= header and ci < len(bold_cols) and bold_cols[ci] is not None:
                want_b = bool(bold_cols[ci])
                wb = want_b
            wa = "CENTER" if ri < header else (want_align(ci) if cs == 1 else None)   # 머리 행은 늘 가운데
            if str(text).strip().replace(" ", "") in ("합계", "계", "소계", "총계", "총액"):
                wa = "CENTER"
            if cd.get("al"):
                wa = ALIGN_KEY.get(str(cd["al"]).lower()[:1], wa)
            if cd.get("b") is not None and ri >= header:
                want_b, wb = bool(cd["b"]), bool(cd["b"])
            if wa and hedit is not None:   # 정렬 지정: 같은 문단 모양을 복제해 정렬만 바꾼다
                ppm = re.search(r'paraPrIDRef="(\d+)"', first)
                if ppm and hedit.align_of(ppm.group(1)) != wa:
                    first = _set_pp(first, hedit.variant(ppm.group(1), align=wa))
            if hedit is not None:   # 칸 글자 크기: font_pt를 주면 그 크기, 아니면 양식 칸 글이 본문보다 크면(제목 상자를 표로 쓴 경우) 줄인다
                cpm = re.search(r'charPrIDRef="(\d+)"', first[first.find("<hp:run"):]) if "<hp:run" in first else None
                if cpm:
                    cur = hedit.char_pt(cpm.group(1))
                    tgt = font_pt or (max(10.0, min(12.0, body_pt - 2)) if body_pt and cur > body_pt else None)
                    isb = hedit.char_bold(cpm.group(1))
                    if (tgt and abs(cur - tgt) >= 0.05) or (ri >= header and ci > 0 and isb and want_b is not True)                             or (want_b is not None and want_b != isb):
                        nb = None if ri < header else (want_b if want_b is not None else (False if ci > 0 else None))
                        first = re.sub(r'charPrIDRef="\d+"', f'charPrIDRef="{hedit.char_variant(cpm.group(1), pt=tgt, bold=nb)}"', first)
            if hedit is not None and (cd.get("c") or cd.get("u") or (cd.get("b") and ri < header)):   # 칸 글자색·밑줄
                cpm2 = re.search(r'charPrIDRef="(\d+)"', first[first.find("<hp:run"):]) if "<hp:run" in first else None
                if cpm2:
                    first = re.sub(r'charPrIDRef="\d+"', f'charPrIDRef="{hedit.char_variant(cpm2.group(1), color=cd.get("c"), underline=True if cd.get("u") else None, bold=True if cd.get("b") else None)}"', first)
            paras_xml = "".join(_one_run_para(first, line, bold_ids | _new_bold(hedit), wb) for line in str(text).split(chr(10)))
            x = x[:ps[0][0]] + paras_xml + x[ps[-1][1]:]
            x = re.sub(r'(<hp:tc [^>]*?header=")\d(")', lambda m: f'{m.group(1)}{1 if ri < header else 0}{m.group(2)}', x, count=1)
            tail_at = x.rfind("</hp:subList>")
            tail = x[tail_at:]
            tail = re.sub(r'<hp:cellAddr colAddr="\d+" rowAddr="\d+"', f'<hp:cellAddr colAddr="{ci}" rowAddr="{ri}"', tail, count=1)
            tail = re.sub(r'<hp:cellSpan colSpan="\d+" rowSpan="\d+"', f'<hp:cellSpan colSpan="{cs}" rowSpan="{rs}"', tail, count=1)
            if hedit is not None and R <= 2 and ri >= header:   # 양식 표 본문 행이 하나뿐: 안쪽 가로선은 가늘게
                bfm = re.search(r'(<hp:tc [^>]*?borderFillIDRef=")(\d+)"', x)
                if bfm:
                    nb_ = hedit.border_variant(bfm.group(2), top_thin=ri > header, bottom_thin=ri + rs - 1 < len(rows) - 1)
                    x = x[:bfm.start(2)] + nb_ + x[bfm.end(2):]
            if hedit is not None and ("bg" in cd or cd.get("line") == "none"):   # 칸 배경색·선 없음
                bfm = re.search(r'(<hp:tc [^>]*?borderFillIDRef=")(\d+)"', x)
                if bfm:
                    nb_ = bfm.group(2)
                    if cd.get("line") == "none":
                        nb_ = hedit.noline_variant(nb_)
                    if "bg" in cd:
                        nb_ = hedit.fill_variant(nb_, cd.get("bg") or None)
                    x = x[:bfm.start(2)] + nb_ + x[bfm.end(2):]
            rh = row_h(src["h"])
            tail = re.sub(r'<hp:cellSz width="\d+" height="\d+"', f'<hp:cellSz width="{sum(ws[ci:ci + cs])}" height="{rh * rs}"', tail, count=1)
            tail = re.sub(r'<hp:cellMargin left="(\d+)" right="(\d+)"',
                          lambda m: f'<hp:cellMargin left="{max(int(m.group(1)), 425)}" right="{max(int(m.group(2)), 425)}"', tail, count=1)
            x = re.sub(r'(<hp:tc [^>]*?hasMargin=")0"', r'\g<1>1"', x, count=1)
            cells.append(x[:x.rfind("</hp:subList>")] + tail)   # x의 테두리 번호 자릿수가 바뀌었을 수 있어 위치를 다시 잰다
        heights.append(max(row_h(pick(tpl, c_)["h"]) for c_ in range(ncol)))
        new_rows.append("<hp:tr>" + "".join(cells) + "</hp:tr>")
    head, foot = tbl[:rspans[0][0]], tbl[rspans[-1][1]:]
    head = re.sub(r"<hp:cellzoneList>.*?</hp:cellzoneList>", "", head, flags=re.S)
    head = re.sub(r'rowCnt="\d+"', f'rowCnt="{len(rows)}"', head, count=1)
    head = re.sub(r'colCnt="\d+"', f'colCnt="{ncol}"', head, count=1)
    if len(rows) <= 3:   # 흐름도·조직도·상자·짧은 표는 쪽에서 갈리지 않고 통째로 넘어가게
        head = re.sub(r'pageBreak="\w+"', 'pageBreak="NONE"', head, count=1)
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
        _, bpt = _body_char(paras, data, hed)
        new = rebuild_table(t[sp[0]:sp[1]], spec["rows"], spec.get("widths"), int(spec.get("header", 1)),
                            hed.h, spec.get("align"), hed, spec.get("row_height"), bpt, None, spec.get("font_pt"),
                            spec.get("bold"))
        data["Contents/header.xml"] = hed.result().encode("utf-8")
    except ValueError as e:
        return {"ok": False, "reason": str(e)}
    data[p["sec"]] = (t[:sp[0]] + new + t[sp[1]:]).encode("utf-8")
    P.strip_lineseg(data)
    hx.save(path, infos, data)
    return {"ok": True, "rows": len(spec["rows"]), "cols": max(len(r) for r in spec["rows"]),
            "note": "표를 양식 칸 모양으로 다시 만들었습니다(칸 사전의 cs·rs로 준 합친 칸만 합쳐짐). pid가 바뀌었으니 paras로 다시 확인하세요."}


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


PAGE_CTRL = re.compile(r"<hp:ctrl>\s*<hp:(header|footer|pageNum)[ >/]")
NUMBERING = re.compile(r"<hp:ctrl>\s*<hp:(newNum|pageHiding|pageNumCtrl)\b[^>]*?(?:/>|>.*?</hp:\1>)\s*</hp:ctrl>", re.S)


def _strip_numbering(seg):
    """양식 자리에 맞춰 둔 쪽 번호 새로 매기기·쪽 번호 감추기는 새 문서에서 엉뚱한 쪽에 걸리므로 지운다."""
    return NUMBERING.sub("", seg)


def _refresh_meta(data, sec_xml):
    """문서 정보의 제목과 미리보기 글을 새 내용으로(양식의 옛 제목이 남지 않게)."""
    import html as _h
    texts = [_h.unescape(re.sub(r"<[^>]+>", "", x)) for x in re.findall(r"<hp:t>(.*?)</hp:t>", sec_xml, re.S)]
    texts = [x.strip() for x in texts if x.strip()]
    title = next((x for x in texts if len(x) >= 6), texts[0] if texts else "")
    hx.scrub_meta(data)
    for k in [k for k in data if k.endswith("content.hpf")]:
        x = data[k].decode("utf-8")
        x = re.sub(r"(<opf:title>)(.*?)(</opf:title>)", lambda m: m.group(1) + _h.escape(title[:80]) + m.group(3), x, count=1, flags=re.S)
        data[k] = x.encode("utf-8")
    if "Preview/PrvText.txt" in data:
        _, enc = hx.decode_preview(data["Preview/PrvText.txt"])
        data["Preview/PrvText.txt"] = "\r\n".join(texts)[:1000].encode(enc)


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


def _each_line(seg, fn):
    """seg 안의 맨 바깥 문단(줄 나눔 \n으로 여러 개일 수 있음)마다 fn을 적용."""
    out, depth, st, last = [], 0, 0, 0
    for m in re.finditer(r"<hp:p[ >]|</hp:p>", seg):
        if m.group().startswith("<hp:p"):
            if depth == 0:
                st = m.start()
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                out.append(seg[last:st])
                out.append(fn(seg[st:m.end()]))
                last = m.end()
    out.append(seg[last:])
    return "".join(out)


def _apply_entry(P, t, top, members, entry, hdr=None, hedit=None, ctx=None):
    """블록 하나를 entry(글·안쪽 글·표·정렬·굵게·크기·keep·break)대로 고친 XML."""
    ctx = ctx or {}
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
    # 뒤쪽 문단부터 고쳐야 줄 나눔(\n)으로 문단이 늘어도 앞쪽 순번이 그대로다
    for k, v in sorted(edits, key=lambda kv: -idx[kv[0]]):
        ps = P.scan(seg)
        q = ps[idx[k]]
        sub = seg[q["start"]:q["end"]]
        has_obj = bool(re.search(r"<hp:(%s)[ >]" % SHAPES, sub))
        if not q["t"] and has_obj:
            raise ValueError(f"{k}는 표·상자를 품은 문단이라 글을 넣을 수 없습니다. 안쪽 문단 pid를 texts로 주세요")
        lines = str(v).split("\n") if not re.search(r"<hp:tbl[ >]", sub) and (q["t"] or not has_obj) else [str(v)]
        made = []
        for li, ln in enumerate(lines):   # 줄마다 같은 모양의 문단 하나씩(칸 안 두 줄 제목, 그림 글머리 항목 등)
            if plain and not has_obj:
                made.append(_set_plain(sub, ln))
            else:
                qq = dict(q, start=0, end=len(sub), t=[(x - q["start"], y - q["start"]) for x, y in q["t"]])
                made.append(P._set_in_section(sub, qq, ln))
        seg = seg[:q["start"]] + "".join(made) + seg[q["end"]:]
    if entry.get("table"):
        spec = entry["table"]
        rel = _table_in(seg)
        if not rel:   # 표 없는 블록(양식에 표가 없음): 기본 표 디자인을 이 문서 글꼴로 만들어 이 블록 자리에 넣는다
            if hedit is None:
                raise ValueError(f"{top['pid']} 블록에 표가 없습니다")
            ppm = re.search(r'paraPrIDRef="(\d+)"', seg[:seg.find(">")])
            cp = ctx.get("body_cp") or (re.search(r'charPrIDRef="(\d+)"', seg) or [None, "0"])[1]
            bpt = ctx.get("body_pt") or 12
            fpt = spec.get("font_pt") or min(12.0, max(10.0, bpt - 2))
            seg = default_table_para(hedit, cp, ppm.group(1) if ppm else "0", ctx.get("tw"), fpt)
            rel = _table_in(seg)
            tw = ctx.get("tw")
        else:
            fpt, tw = spec.get("font_pt"), None
        seg = seg[:rel[0]] + rebuild_table(seg[rel[0]:rel[1]], spec["rows"], spec.get("widths"), int(spec.get("header", 1)),
                                           hdr if hedit is None else hedit.h, spec.get("align"), hedit, spec.get("row_height"),
                                           ctx.get("body_pt", 0.0), tw, fpt, spec.get("bold")) + seg[rel[1]:]
    if hedit is not None and not re.search(r"<hp:(%s)[ >]" % SHAPES, seg):
        # 블록 정렬·굵게·크기(그 줄만): {"align": "r", "bold": true, "pt": 12}
        al = ALIGN_KEY.get(str(entry.get("align", "")).lower()[:1]) if entry.get("align") else None

        def fix_line(px):
            ppm = re.search(r'paraPrIDRef="(\d+)"', px[:px.find(">")])
            if al and ppm:
                px = _set_pp(px, hedit.variant(ppm.group(1), align=al))
            if entry.get("bold") is not None or entry.get("pt"):
                cps = re.findall(r'<hp:run charPrIDRef="(\d+)"><hp:t>', px)
                if cps:
                    px = _set_chars(px, hedit.char_variant(cps[-1], pt=float(entry["pt"]) if entry.get("pt") else None,
                                                           bold=entry.get("bold")))
            return px
        seg = _each_line(seg, fix_line)
    if entry.get("keep") and hedit is not None:   # 이 블록(여러 줄이면 모든 줄)을 다음 블록과 같은 쪽에(표 소개 줄 + 표)
        def keep_line(px):
            ppm = re.search(r'paraPrIDRef="(\d+)"', px[:px.find(">")])
            return _set_pp(px, hedit.variant(ppm.group(1), keep=True)) if ppm else px
        seg = _each_line(seg, keep_line)
    extra = ""
    if entry.get("cover"):   # 이 블록이 있는 쪽(표지)의 쪽 번호 감추기
        extra += '<hp:ctrl><hp:pageHiding hideHeader="0" hideFooter="0" hideMasterPage="0" hideBorder="0" hideFill="0" hidePageNum="1"/></hp:ctrl>'
    if entry.get("number_from"):   # 이 블록부터 쪽 번호를 n으로 새로 매기기(표지 다음 본문 첫 블록에)
        extra += f'<hp:ctrl><hp:newNum num="{int(entry["number_from"])}" numType="PAGE"/></hp:ctrl>'
    if extra:
        cpm = re.search(r'charPrIDRef="(\d+)"', seg)
        h_end = seg.find(">") + 1
        seg = seg[:h_end] + f'<hp:run charPrIDRef="{cpm.group(1) if cpm else 0}">{extra}</hp:run>' + seg[h_end:]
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
    bcp, bpt = _body_char(paras, data, hedit)
    # 본문 글자는 뼈대에서 글 줄로 가장 많이 쓴 블록의 글자 모양으로(양식에 본문이 거의 없을 때 제목 글자를 잡지 않게)
    from collections import Counter
    use = Counter(e["from"] for e in entries if e.get("text") and not e.get("table"))
    for src_pid, _n in use.most_common(3):
        tp = by[src_pid]
        sx = data[tp["sec"]].decode("utf-8")[tp["start"]:tp["end"]]
        cps = re.findall(r'<hp:run charPrIDRef="(\d+)"', sx)
        if cps and not re.search(r"<hp:(%s)[ >]" % SHAPES, sx):
            bcp, bpt = cps[-1], hedit.char_pt(cps[-1])
            break
    ctx = {"body_cp": bcp, "body_pt": bpt, "tw": _text_width(t0)}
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
            seg = _apply_entry(P, t, top, mem, e, hedit.h, hedit, ctx)
        except (ValueError, IndexError) as ex:
            return {"ok": False, "reason": f"{e['from']}: {ex}"}
        if e["from"] in seen:
            seg = _renumber_ids(seg, used, counter)
            seg = _strip_page_controls(seg)   # 같은 블록을 또 쓸 때 머리말이 겹치지 않게
        seen.add(e["from"])
        out.append(seg if (e.get("cover") or e.get("number_from")) else _strip_numbering(seg))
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
    ctrl = _strip_numbering(ctrl)   # 양식 표지용 쪽 번호 감추기·새로 매기기는 새 문서 1쪽에 걸리지 않게
    if ctrl:
        h_end = out[0].find(">") + 1
        out[0] = out[0][:h_end] + ctrl + out[0][h_end:]
    last = tops0[-1]
    new_t = t0[:first["start"]] + "".join(out) + t0[last["end"]:]
    data[target] = new_t.encode("utf-8")
    data["Contents/header.xml"] = hedit.result().encode("utf-8")   # 구역을 지우기 전에(구역 수 secCnt를 덮어쓰지 않게)
    if plan.get("drop_other_sections"):
        dropped, infos = _drop_sections(infos, data, [target])
        if dropped:
            notes.append(f"구역 {len(dropped)}개를 지웠습니다")
    infos, gone = _drop_unused_bindata(infos, data)
    if gone:
        notes.append(f"쓰지 않는 그림 {len(gone)}개를 지웠습니다")
    _refresh_meta(data, new_t)
    P.strip_lineseg(data)
    hx.save(path, infos, data)
    fb = os.path.join(os.path.dirname(os.path.abspath(path)), ".기록", "fit-base.json")
    if os.path.exists(fb):   # 뼈대를 새로 짰으니 지난 쪽 다듬기 기록은 맞지 않는다
        os.remove(fb)
    _, _, paras2 = P.model(path)
    return {"ok": True, "blocks": len(out), "paragraphs": len(paras2), "notes": notes,
            "note": "뼈대를 새로 짰습니다. pid가 모두 바뀌었으니 paras로 다시 보고 set으로 글을 채우세요."}


def cmd_keep(path, pids, on=True):
    """문단(pid들)에 '다음 문단과 함께'를 켠다(그 문단만, 문단 모양을 복제해서)."""
    P = _P()
    infos, data, paras = P.model(path)
    by = {p["pid"]: p for p in paras}
    hed = HeaderEdit(data["Contents/header.xml"].decode("utf-8"))
    done = []
    for n in hx.sections(data):
        t = data[n].decode("utf-8")
        for p in sorted((by[k] for k in pids if k in by and by[k]["sec"] == n), key=lambda x: -x["start"]):
            px = t[p["start"]:p["end"]]
            ppm = re.search(r'paraPrIDRef="(\d+)"', px[:px.find(">")])
            if ppm:
                px = _set_pp(px, hed.variant(ppm.group(1), keep=on))
                t = t[:p["start"]] + px + t[p["end"]:]
                done.append(p["pid"])
        data[n] = t.encode("utf-8")
    data["Contents/header.xml"] = hed.result().encode("utf-8")
    P.strip_lineseg(data)
    hx.save(path, infos, data)
    return {"ok": bool(done), "kept": done, "missing": [k for k in pids if k not in by]}
