"""HWPX 구조 편집 도구 — kordoc patch_document가 못 하는 일을 한다.

patch_document는 글자만 바꿀 수 있고 블록(문단·표·행)을 더하거나 지우지 못한다.
이 스크립트는 HWPX(zip) 안의 Contents/section*.xml을 직접 고쳐서 아래 일을 한다.
서식(글꼴·테두리·음영)은 건드리지 않는다.

사용법 (입력과 출력은 같은 경로여도 된다):

  python hwpx_edit.py scrub-meta <파일.hwpx> [--title "새 제목"]   파일 속성의 옛 작성자·제목·주제·키워드 지우기(그 파일을 바로 고침)
  python hwpx_edit.py replace   <in> <out> <바꿀목록.json>
      글자 바꾸기. JSON은 {"원래 문자열": "새 문자열"}. 미리보기 텍스트(Preview/PrvText.txt)도 함께 바꾼다.
      키는 '○○○○'처럼 여러 곳에 있는 자리표시자 대신 줄 전체를 쓴다(모든 곳이 바뀌므로).

  python hwpx_edit.py delete-rows <in> <out> --anchor "표 안의 글자" [--dash | --rows 3,4]
      anchor 글자가 들어 있는 표에서 행을 지운다.
        --dash      모든 칸이 '-' 또는 빈칸인 행을 지운다(머리행은 남김)
        --rows 3,4  0부터 센 행 번호로 지운다
      행 수(rowCnt)·셀 주소(rowAddr)·표 높이를 함께 맞춘다. 세로로 병합된 행은 건드리지 않는다.

  python hwpx_edit.py delete-table <in> <out> --anchor "표 안의 글자"
      anchor가 들어 있는 (가장 안쪽) 표를 지운다. 표만 담은 문단이면 문단째 지운다.

  python hwpx_edit.py delete-para <in> <out> --anchor "문단 글자" [--all]
      anchor가 들어 있는 (가장 안쪽) 문단을 지운다. --all이면 일치하는 문단을 모두 지운다.
      빈 줄을 지우려면 --empty 로 내용 없는 문단을 지운다(표 셀의 유일한 문단은 남김).
      --empty --cells-only 는 표 셀 안의 빈 줄만 지운다(본문 간격 줄은 남김). 셀이 괜히 높아 보일 때 쓴다.

  python hwpx_edit.py match-style <in> <out> --anchor "고칠 문단 글자" --like "본보기 문단 글자" [--all]
      바탕 문서의 다른 용도 문단(예: 파란 굵은 설문 문항)에 글을 넣어 모양이 튈 때,
      그 문단의 문단 모양·글자 모양을 본보기 문단과 똑같이 맞춘다.

  python hwpx_edit.py page-break-before <in> <out> --anchor "제목 글자"
      anchor가 들어 있는 (가장 바깥) 문단 앞에서 쪽을 나눈다. 제목만 쪽 아래에 홀로 남을 때 쓴다.

  python hwpx_edit.py style-report <in>
      본문에 쓰인 글자 모양(크기·글꼴·굵기)과 문단 모양(줄간격·정렬)을 예시 글과 함께 보여 준다.
      "왜 어색하지?"를 진단할 때 먼저 쓴다. 본문만 작아지고 제목 상자는 그대로인 식의 불균형이 보인다.

  python hwpx_edit.py set-style <in> <out> [--char 11,33 --pt 12 --font "맑은 고딕" --bold|--no-bold]
                                           [--para 25,31 --line 150 --align CENTER|LEFT|JUSTIFY]
      style-report에 나온 id의 글자 모양·문단 모양을 바꾼다. 같은 id를 쓰는 모든 곳이 함께 바뀐다.

  python hwpx_edit.py fit-rows <in> <out> --anchor "표 안의 글자" [--min 1900] [--pad 200,170]
      표 행의 최소 높이를 낮춰 행이 글 양에 맞게 줄어들게 하고, 셀 안쪽 여백(좌우,위아래)을 준다.
      글을 줄였는데 표 행이 그대로 높을 때 쓴다(단위 1/7200인치, 1900≈6.7mm). 제목 상자 표에는 쓰지 않는다.

  python hwpx_edit.py col-width <in> <out> --anchor "표 안의 글자" --from 2 --to 3 --amount 700
      표의 열 너비를 옮긴다(0부터 센 열 번호). 머리글이 "확/인"처럼 한 글자씩 꺾일 때 쓴다.

  python hwpx_edit.py scale-boxes <in> <out> --ratio 0.86
      제목 상자(Ⅰ 목 적, 1 운영 개요처럼 한 줄짜리 짧은 표)의 높이를 비율대로 줄이거나 늘린다.
      본문 글자를 줄였으면 제목 상자도 같은 비율로 맞춰야 어색하지 않다(제목 글자는 set-style로).

  python hwpx_edit.py table-borders <in> <out> --anchor "표 안의 글자" [--outer 0.4 --inner 0.12] [--no-header]
      표 테두리를 공문서 관행대로 다시 그린다: 바깥 테두리 굵게, 머리행 아래 이중선, 안쪽 가로·세로선 가늘게.
      셀마다 위아래가 이중선·굵은 선이라 행 사이가 두 줄로 겹쳐 보이는 표를 고칠 때 쓴다. 셀 배경색은 그대로 둔다.

  python hwpx_edit.py no-page-break <in> <out>
      강제 쪽 나눔(pageBreak="1")을 모두 없앤다. 내용이 줄었는데 빈 쪽이 생길 때 쓴다.

  python hwpx_edit.py text <in>
      본문 글자를 문단 단위로 출력한다(확인용).

결과는 JSON 한 줄로 출력한다. 마친 뒤에는 parse_document나 hwp_check.py로 확인한다.
"""
import json
import os
import re
import sys
import zipfile
from xml.sax.saxutils import escape

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


# ---------------------------------------------------------------- zip 입출력
def load(path):
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        data = {i.filename: z.read(i.filename) for i in infos}
    return infos, data


def save(path, infos, data):
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w") as z:
        for info in infos:
            # mimetype은 압축하지 않아야 한글이 정상적으로 연다
            method = zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED
            z.writestr(info, data[info.filename], compress_type=method)
    import time
    for i in range(6):   # 한글·검토 화면이 잠깐 파일을 잡고 있으면 조금 기다렸다 다시
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == 5:
                raise
            time.sleep(1.5)


def scrub_meta(data, title=None):
    """문서 정보에서 원래 작성자·저장한 사람·주제·설명·키워드·날짜 글을 지우고 제목을 바꾼다(양식의 개인정보가 새 문서에 남지 않게)."""
    import html as _h
    for k in [k for k in data if k.endswith("content.hpf")]:
        x = data[k].decode("utf-8")
        for name in ("creator", "lastsaveby", "subject", "description", "keyword", "date"):
            x = re.sub(r'(<opf:meta name="%s"[^>]*?)(?:/>|>.*?</opf:meta>)' % name,
                       lambda m: m.group(1).replace(' xml:space="preserve"', "") + "/>", x, flags=re.S)
        if title is not None:
            x = re.sub(r"<opf:title>.*?</opf:title>|<opf:title/>", "<opf:title>" + _h.escape(title[:80]) + "</opf:title>", x, count=1, flags=re.S)
        data[k] = x.encode("utf-8")
    if title is not None and "Preview/PrvText.txt" in data and not title:
        _, enc = decode_preview(data["Preview/PrvText.txt"])
        data["Preview/PrvText.txt"] = "".encode(enc)


def sections(data):
    return sorted(n for n in data if re.match(r"Contents/section\d+\.xml$", n))


def decode_preview(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16"), "utf-16"
    return raw.decode("utf-8", "ignore"), "utf-8"


# ---------------------------------------------------------------- XML 위치 계산
def element_span(t, pos, tag, outermost=False):
    """pos를 감싸는 가장 안쪽(outermost=True면 가장 바깥) <hp:tag ...>...</hp:tag>의 (start, end)."""
    pat = re.compile(r"<hp:%s[ >/]|</hp:%s>" % (tag, tag))
    stack = []
    for m in pat.finditer(t, 0, pos):
        if m.group().startswith("</"):
            stack.pop()
        else:
            stack.append(m.start())
    if not stack:
        return None
    start = stack[0] if outermost else stack[-1]
    depth = 0
    for m in pat.finditer(t, start):
        if m.group().startswith("</"):
            depth -= 1
            if depth == 0:
                return start, m.end()
        else:
            depth += 1
    return None


def find_anchor(t, anchor, inside=None):
    """anchor가 처음 나오는 위치. inside='tbl'이면 표 안에 있는 첫 위치만 찾는다."""
    key = escape(anchor)
    i = t.find(key)
    while i >= 0 and inside and element_span(t, i, inside) is None:
        i = t.find(key, i + 1)
    return i


def texts(s):
    return re.findall(r"<hp:t>([^<]*)</hp:t>", s)


def top_rows(tbl):
    """표 바로 아래 행들(중첩 표의 행 제외)의 (start, end) 목록."""
    rows, depth = [], 0
    for m in re.finditer(r"<hp:tbl[ >]|</hp:tbl>|<hp:tr>|</hp:tr>", tbl):
        g = m.group()
        if g.startswith("<hp:tbl"):
            depth += 1
        elif g == "</hp:tbl>":
            depth -= 1
        elif g == "<hp:tr>" and depth == 1:
            start = m.start()
        elif g == "</hp:tr>" and depth == 1:
            rows.append((start, m.end()))
    return rows


# ---------------------------------------------------------------- 명령
def cmd_replace(src, dst, table):
    repl = json.load(open(table, encoding="utf-8-sig"))
    infos, data = load(src)
    found = {k: 0 for k in repl}
    for n in sections(data):
        t = data[n].decode("utf-8")
        for old, new in repl.items():
            found[old] += t.count(escape(old))
            t = t.replace(escape(old), escape(new))
        data[n] = t.encode("utf-8")
    if "Preview/PrvText.txt" in data:
        t, enc = decode_preview(data["Preview/PrvText.txt"])
        for old, new in repl.items():
            t = t.replace(old, new)
        data["Preview/PrvText.txt"] = t.encode(enc)
    save(dst, infos, data)
    return {"replaced": {k: v for k, v in found.items() if v},
            "not_found": [k for k, v in found.items() if not v]}


def cmd_delete_rows(src, dst, anchor, dash, rows_arg):
    infos, data = load(src)
    for n in sections(data):
        t = data[n].decode("utf-8")
        i = find_anchor(t, anchor, inside="tbl")
        if i < 0:
            continue
        ts, te = element_span(t, i, "tbl")
        tbl = t[ts:te]
        rows = top_rows(tbl)
        if dash:
            targets = []
            for k, (a, b) in enumerate(rows[1:], start=1):
                tx = [s.strip() for s in texts(tbl[a:b])]
                if tx and all(s in ("-", "") for s in tx) and "-" in tx:
                    targets.append(k)
        else:
            targets = [int(x) for x in rows_arg.split(",")]
        if not targets:
            return {"ok": False, "reason": "지울 행을 찾지 못함"}
        # 세로 병합이 걸린 행은 건드리지 않는다
        for m in re.finditer(r'<hp:cellAddr colAddr="\d+" rowAddr="(\d+)"/>\s*<hp:cellSpan colSpan="\d+" rowSpan="(\d+)"/>', tbl):
            r0, span = int(m.group(1)), int(m.group(2))
            if span > 1 and any(r0 <= k < r0 + span for k in targets):
                return {"ok": False, "reason": f"{r0}행이 세로로 병합되어 있어 지우지 않음"}
        removed_h = 0
        for k in sorted(targets, reverse=True):
            a, b = rows[k]
            h = re.search(r'<hp:cellSz width="\d+" height="(\d+)"', tbl[a:b])
            removed_h += int(h.group(1)) if h else 0
            tbl = tbl[:a] + tbl[b:]

        def fix_addr(m):
            r = int(m.group(2))
            r -= sum(1 for k in targets if k < r)
            return '<hp:cellAddr colAddr="%s" rowAddr="%d"/>' % (m.group(1), r)

        tbl = re.sub(r'<hp:cellAddr colAddr="(\d+)" rowAddr="(\d+)"/>', fix_addr, tbl)
        rc = int(re.search(r'rowCnt="(\d+)"', tbl).group(1))
        tbl = re.sub(r'rowCnt="\d+"', 'rowCnt="%d"' % (rc - len(targets)), tbl, count=1)
        head_end = tbl.find("<hp:tr>")
        m = re.search(r'(<hp:sz [^>]*?height=")(\d+)', tbl[:head_end])
        if m and removed_h:
            tbl = tbl[:m.start(2)] + str(max(int(m.group(2)) - removed_h, 0)) + tbl[m.end(2):]
        data[n] = (t[:ts] + tbl + t[te:]).encode("utf-8")
        save(dst, infos, data)
        return {"ok": True, "deleted_rows": targets, "rowCnt": f"{rc} -> {rc - len(targets)}"}
    return {"ok": False, "reason": "anchor 글자를 찾지 못함"}


def cmd_delete_table(src, dst, anchor):
    infos, data = load(src)
    for n in sections(data):
        t = data[n].decode("utf-8")
        i = find_anchor(t, anchor, inside="tbl")
        if i < 0:
            continue
        ts, te = element_span(t, i, "tbl")
        ps, pe = element_span(t, ts, "p")
        outside = texts(t[ps:ts] + t[te:pe])
        if any(s.strip() for s in outside):
            t = t[:ts] + t[te:]
            what = "표만 지움(같은 문단에 다른 글자가 있음)"
        else:
            t = t[:ps] + t[pe:]
            what = "표와 그 문단을 지움"
        data[n] = t.encode("utf-8")
        save(dst, infos, data)
        return {"ok": True, "result": what}
    return {"ok": False, "reason": "anchor 글자를 찾지 못함"}


def cmd_delete_para(src, dst, anchor, all_, empty, cells_only=False):
    infos, data = load(src)
    count = 0
    for n in sections(data):
        t = data[n].decode("utf-8")
        if empty:
            # 내용 없는(글자·표·그림 없는) 문단 중, 같은 부모 안에 형제 문단이 있는 것만 지운다
            out, changed = t, True
            while changed:
                changed = False
                for m in re.finditer(r"<hp:p [^>]*>((?:(?!<hp:p[ >]|</hp:p>).)*)</hp:p>", out, re.S):
                    body = m.group(1)
                    if texts(body) and any(s.strip() for s in texts(body)):
                        continue
                    if re.search(r"<hp:(tbl|pic|ctrl|rect|container|equation)", body):
                        continue
                    if cells_only and element_span(out, m.start(), "tc") is None:
                        continue
                    prev_close = out.rfind("</hp:p>", 0, m.start())
                    nxt_open = out.find("<hp:p ", m.end())
                    sib_before = prev_close != -1 and out[prev_close:m.start()].strip() == "</hp:p>"
                    sib_after = nxt_open != -1 and out[m.end():nxt_open].strip() == ""
                    if sib_before or sib_after:
                        out = out[:m.start()] + out[m.end():]
                        count += 1
                        changed = True
                        break
            data[n] = out.encode("utf-8")
            continue
        while True:
            i = find_anchor(t, anchor)
            if i < 0:
                break
            ps, pe = element_span(t, i, "p")
            t = t[:ps] + t[pe:]
            count += 1
            if not all_:
                break
        data[n] = t.encode("utf-8")
        if count and not all_:
            break
    if not count:
        return {"ok": False, "reason": "지울 문단을 찾지 못함"}
    save(dst, infos, data)
    return {"ok": True, "deleted_paragraphs": count}


def para_style(t, ps, pe):
    head = re.match(r"<hp:p [^>]*>", t[ps:pe]).group()
    para = re.search(r'paraPrIDRef="(\d+)"', head).group(1)
    char = re.search(r'<hp:run charPrIDRef="(\d+)"', t[ps:pe])
    return para, (char.group(1) if char else None)


def cmd_match_style(src, dst, anchor, like, all_):
    infos, data = load(src)
    done = 0
    for n in sections(data):
        t = data[n].decode("utf-8")
        j = find_anchor(t, like)
        if j < 0:
            continue
        para_id, char_id = para_style(t, *element_span(t, j, "p"))
        start = 0
        while True:
            i = t.find(escape(anchor), start)
            if i < 0:
                break
            ps, pe = element_span(t, i, "p")
            seg = t[ps:pe]
            # 중첩 문단(표 안 문단)은 건드리지 않도록 이 문단 머리와 바로 딸린 run만 바꾼다
            head = re.match(r"<hp:p [^>]*>", seg).group()
            new_head = re.sub(r'paraPrIDRef="\d+"', 'paraPrIDRef="%s"' % para_id, head)
            body = seg[len(head):]
            if char_id is not None and "<hp:tbl" not in body:
                body = re.sub(r'<hp:run charPrIDRef="\d+"', '<hp:run charPrIDRef="%s"' % char_id, body)
            t = t[:ps] + new_head + body + t[pe:]
            done += 1
            start = ps + len(new_head) + len(body)
            if not all_:
                break
        data[n] = t.encode("utf-8")
    if not done:
        return {"ok": False, "reason": "anchor 또는 like 글자를 찾지 못함"}
    save(dst, infos, data)
    return {"ok": True, "restyled_paragraphs": done}


def cmd_page_break_before(src, dst, anchor):
    infos, data = load(src)
    for n in sections(data):
        t = data[n].decode("utf-8")
        i = find_anchor(t, anchor)
        if i < 0:
            continue
        ps, _ = element_span(t, i, "p", outermost=True)
        head = re.match(r"<hp:p [^>]*>", t[ps:]).group()
        new = re.sub(r'pageBreak="\d"', 'pageBreak="1"', head) if "pageBreak=" in head else head.replace("<hp:p ", '<hp:p pageBreak="1" ', 1)
        data[n] = (t[:ps] + new + t[ps + len(head):]).encode("utf-8")
        save(dst, infos, data)
        return {"ok": True}
    return {"ok": False, "reason": "anchor 글자를 찾지 못함"}


def _header(data):
    return data["Contents/header.xml"].decode("utf-8")


def _font_tables(h):
    out = {}
    for m in re.finditer(r'<hh:fontface lang="(\w+)"[^>]*>(.*?)</hh:fontface>', h, re.S):
        out[m.group(1)] = {int(i): f for i, f in re.findall(r'<hh:font id="(\d+)" face="([^"]+)"', m.group(2))}
    return out


def _item(h, tag, i):
    return re.search(r'<hh:%s id="%d"[ >].*?</hh:%s>' % (tag, i, tag), h, re.S)


def cmd_style_report(src):
    _, data = load(src)
    h = _header(data)
    fonts = _font_tables(h).get("HANGUL", {})
    chars, paras = {}, {}
    for n in sections(data):
        t = data[n].decode("utf-8")
        for m in re.finditer(r'<hp:run charPrIDRef="(\d+)"[^>]*>(.*?)</hp:run>', t, re.S):
            tx = "".join(texts(m.group(2))).strip()
            if tx:
                c = chars.setdefault(int(m.group(1)), [0, tx])
                c[0] += 1
        for m in re.finditer(r'<hp:p [^>]*paraPrIDRef="(\d+)"[^>]*>', t):
            body_end = t.find("</hp:p>", m.end())
            tx = "".join(texts(t[m.end():body_end]))[:20].strip()
            pr = paras.setdefault(int(m.group(1)), [0, tx])
            pr[0] += 1
            if not pr[1] and tx:
                pr[1] = tx
    rows = []
    for cid, (cnt, ex) in sorted(chars.items()):
        c = _item(h, "charPr", cid).group()
        size = int(re.search(r'height="(\d+)"', c).group(1)) / 100
        fid = int(re.search(r'<hh:fontRef hangul="(\d+)"', c).group(1))
        rows.append({"char": cid, "pt": size, "font": fonts.get(fid, fid), "bold": "<hh:bold" in c, "runs": cnt, "example": ex[:24]})
    prow = []
    for pid, (cnt, ex) in sorted(paras.items()):
        p = _item(h, "paraPr", pid).group()
        ls = re.search(r'<hh:lineSpacing type="(\w+)" value="(\d+)"', p)
        al = re.search(r'<hh:align horizontal="(\w+)"', p)
        line = None
        if ls:
            line = ls.group(2) + ("%" if ls.group(1) == "PERCENT" else " " + ls.group(1))
        prow.append({"para": pid, "line": line, "align": al.group(1) if al else None, "paragraphs": cnt, "example": ex})
    print(json.dumps({"chars": rows, "paras": prow}, ensure_ascii=False, indent=1))
    return None


def cmd_set_style(src, dst, char_ids, pt, font, bold, para_ids, line, align):
    infos, data = load(src)
    h = _header(data)
    done = []
    if char_ids:
        ftab = _font_tables(h)
        if font and not any(f == font for f in ftab.get("HANGUL", {}).values()):
            return {"ok": False, "reason": "문서에 '%s' 글꼴이 등록되어 있지 않음(style-report로 쓰인 글꼴 확인)" % font}
        for cid in [int(x) for x in char_ids.split(",")]:
            m = _item(h, "charPr", cid)
            c = m.group()
            if pt:
                c = re.sub(r'height="\d+"', 'height="%d"' % round(float(pt) * 100), c, count=1)
            if font:
                def ref(mm):
                    attrs = re.findall(r'(\w+)="(\d+)"', mm.group(1))
                    langs = {"hangul": "HANGUL", "latin": "LATIN", "hanja": "HANJA", "japanese": "JAPANESE",
                             "other": "OTHER", "symbol": "SYMBOL", "user": "USER"}
                    new = []
                    for k, v in attrs:
                        ids = [i for i, f in ftab.get(langs.get(k, ""), {}).items() if f == font]
                        new.append('%s="%s"' % (k, ids[0] if ids else v))
                    return "<hh:fontRef " + " ".join(new) + "/>"
                c = re.sub(r"<hh:fontRef ([^/]*)/>", ref, c, count=1)
            if bold is True and "<hh:bold" not in c:
                c = re.sub(r"(<hh:underline)", r"<hh:bold/>\1", c, count=1)
            if bold is False:
                c = c.replace("<hh:bold/>", "")
            h = h[:m.start()] + c + h[m.end():]
            done.append("char %d" % cid)
    if para_ids:
        for pid in [int(x) for x in para_ids.split(",")]:
            m = _item(h, "paraPr", pid)
            p = m.group()
            if line:
                p = re.sub(r'(<hh:lineSpacing type="PERCENT" value=")\d+', r"\g<1>%d" % int(line), p)
            if align:
                p = re.sub(r'<hh:align horizontal="\w+"', '<hh:align horizontal="%s"' % align.upper(), p, count=1)
            h = h[:m.start()] + p + h[m.end():]
            done.append("para %d" % pid)
    data["Contents/header.xml"] = h.encode("utf-8")
    save(dst, infos, data)
    return {"ok": True, "changed": done}


def _with_table(src, dst, anchor, fn):
    infos, data = load(src)
    for n in sections(data):
        t = data[n].decode("utf-8")
        i = find_anchor(t, anchor, inside="tbl")
        if i < 0:
            continue
        ts, te = element_span(t, i, "tbl")
        tbl, info = fn(t[ts:te])
        data[n] = (t[:ts] + tbl + t[te:]).encode("utf-8")
        save(dst, infos, data)
        out = {"ok": True}
        out.update(info)
        return out
    return {"ok": False, "reason": "anchor 글자를 찾지 못함"}


def cmd_fit_rows(src, dst, anchor, min_h, pad):
    lr, tb = (int(x) for x in pad.split(","))

    def fn(tbl):
        n = len(re.findall(r"<hp:cellSz ", tbl))
        tbl = re.sub(r'(<hp:cellSz width="\d+" height=")(\d+)', lambda m: m.group(1) + str(min(int(m.group(2)), min_h)), tbl)
        tbl = re.sub(r"<hp:inMargin [^>]*/>", '<hp:inMargin left="%d" right="%d" top="%d" bottom="%d"/>' % (lr, lr, tb, tb), tbl, count=1)
        return tbl, {"cells": n}
    return _with_table(src, dst, anchor, fn)


def cmd_col_width(src, dst, anchor, frm, to, amount):
    def fn(tbl):
        moved = [0]

        def cell(m):
            c = m.group(0)
            col = int(re.search(r'<hp:cellAddr colAddr="(\d+)"', c).group(1))
            span = int(re.search(r'colSpan="(\d+)"', c).group(1))
            if span == 1 and col in (frm, to):
                d = -amount if col == frm else amount
                c = re.sub(r'<hp:cellSz width="(\d+)"', lambda w: '<hp:cellSz width="%d"' % (int(w.group(1)) + d), c, count=1)
                moved[0] += 1
            return c
        tbl = re.sub(r"<hp:tc[ >].*?</hp:tc>", cell, tbl, flags=re.S)
        return tbl, {"cells_changed": moved[0]}
    return _with_table(src, dst, anchor, fn)


def cmd_scale_boxes(src, dst, ratio):
    infos, data = load(src)
    count = 0
    for n in sections(data):
        t = data[n].decode("utf-8")
        out, pos = [], 0
        for m in re.finditer(r"<hp:tbl [^>]*>", t):
            if m.start() < pos:
                continue
            span = element_span(t, m.end(), "tbl")
            if not span:
                continue
            ts, te = span
            tbl = t[ts:te]
            is_box = ('rowCnt="1"' in m.group() and tbl.count("<hp:tbl ") == 1
                      and len("".join(texts(tbl)).strip()) <= 30)
            if is_box:
                tbl = re.sub(r'(<hp:cellSz width="\d+" height=")(\d+)', lambda w: w.group(1) + str(int(int(w.group(2)) * ratio)), tbl)
                tbl = re.sub(r'(<hp:sz [^>]*?height=")(\d+)', lambda w: w.group(1) + str(int(int(w.group(2)) * ratio)), tbl, count=1)
                count += 1
            out.append(t[pos:ts] + tbl)
            pos = te
        out.append(t[pos:])
        data[n] = "".join(out).encode("utf-8")
    save(dst, infos, data)
    return {"ok": True, "boxes": count}


def cmd_table_borders(src, dst, anchor, outer, inner, header):
    infos, data = load(src)
    h = _header(data)
    ids = [int(x) for x in re.findall(r'<hh:borderFill id="(\d+)"', h)]
    next_id = max(ids) + 1
    made = {}
    new_defs = []

    def line(kind):
        if kind == "outer":
            return 'type="SOLID" width="%s mm"' % outer
        if kind == "double":
            return 'type="DOUBLE_SLIM" width="0.5 mm"'
        return 'type="SOLID" width="%s mm"' % inner

    def border_id(base_id, sides):
        nonlocal next_id
        key = (base_id,) + sides
        if key in made:
            return made[key]
        base = _item(h, "borderFill", base_id).group()
        nb = re.sub(r'<hh:borderFill id="\d+"', '<hh:borderFill id="%d"' % next_id, base, count=1)
        for side, kind in zip(("left", "right", "top", "bottom"), sides):
            nb = re.sub(r'<hh:%sBorder [^>]*/>' % side, '<hh:%sBorder %s color="#000000"/>' % (side, line(kind)), nb, count=1)
        new_defs.append(nb)
        made[key] = next_id
        next_id += 1
        return made[key]

    for n in sections(data):
        t = data[n].decode("utf-8")
        i = find_anchor(t, anchor, inside="tbl")
        if i < 0:
            continue
        ts, te = element_span(t, i, "tbl")
        tbl = t[ts:te]
        R = int(re.search(r'rowCnt="(\d+)"', tbl).group(1))
        C = int(re.search(r'colCnt="(\d+)"', tbl).group(1))
        cells = [0]

        def cell(m):
            c = m.group(0)
            if c.count("<hp:tc") > 1:      # 중첩 표가 든 셀은 건드리지 않음
                return c
            col = int(re.search(r'<hp:cellAddr colAddr="(\d+)"', c).group(1))
            row = int(re.search(r'rowAddr="(\d+)"', c).group(1))
            cs = int(re.search(r'colSpan="(\d+)"', c).group(1))
            rs = int(re.search(r'rowSpan="(\d+)"', c).group(1))
            top = "outer" if row == 0 else ("double" if header and row == 1 else "inner")
            bottom = "outer" if row + rs >= R else ("double" if header and row == 0 else "inner")
            left = "outer" if col == 0 else "inner"
            right = "outer" if col + cs >= C else "inner"
            base = int(re.search(r'borderFillIDRef="(\d+)"', c).group(1))
            nid = border_id(base, (left, right, top, bottom))
            cells[0] += 1
            return re.sub(r'borderFillIDRef="\d+"', 'borderFillIDRef="%d"' % nid, c, count=1)

        tbl = re.sub(r"<hp:tc [^>]*>.*?</hp:tc>", cell, tbl, flags=re.S)
        data[n] = (t[:ts] + tbl + t[te:]).encode("utf-8")
        h = h.replace("</hh:borderFills>", "".join(new_defs) + "</hh:borderFills>", 1)
        cnt = len(re.findall(r'<hh:borderFill id="', h))
        h = re.sub(r'<hh:borderFills itemCnt="\d+"', '<hh:borderFills itemCnt="%d"' % cnt, h, count=1)
        data["Contents/header.xml"] = h.encode("utf-8")
        save(dst, infos, data)
        return {"ok": True, "cells": cells[0], "new_border_styles": len(new_defs)}
    return {"ok": False, "reason": "anchor 글자를 찾지 못함"}


def cmd_no_page_break(src, dst):
    infos, data = load(src)
    count = 0
    for n in sections(data):
        t = data[n].decode("utf-8")
        count += t.count('pageBreak="1"')
        data[n] = t.replace('pageBreak="1"', 'pageBreak="0"').encode("utf-8")
    save(dst, infos, data)
    return {"ok": True, "removed_page_breaks": count}


def cmd_text(src):
    _, data = load(src)
    out = []
    for n in sections(data):
        t = data[n].decode("utf-8")
        for m in re.finditer(r"<hp:p [^>]*>((?:(?!<hp:p[ >]).)*?)</hp:p>", t, re.S):
            s = "".join(texts(m.group(1)))
            out.append(s)
    print("\n".join(out))
    return None


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help") or "--help" in a or "-h" in a:
        print(__doc__)
        return 0

    def opt(name, default=None):
        return a[a.index(name) + 1] if name in a else default

    cmd = a[0]
    if cmd == "replace":
        res = cmd_replace(a[1], a[2], a[3])
    elif cmd == "delete-rows":
        res = cmd_delete_rows(a[1], a[2], opt("--anchor"), "--dash" in a, opt("--rows"))
    elif cmd == "delete-table":
        res = cmd_delete_table(a[1], a[2], opt("--anchor"))
    elif cmd == "delete-para":
        res = cmd_delete_para(a[1], a[2], opt("--anchor", ""), "--all" in a, "--empty" in a, "--cells-only" in a)
    elif cmd == "page-break-before":
        res = cmd_page_break_before(a[1], a[2], opt("--anchor"))
    elif cmd == "match-style":
        res = cmd_match_style(a[1], a[2], opt("--anchor"), opt("--like"), "--all" in a)
    elif cmd == "style-report":
        res = cmd_style_report(a[1])
    elif cmd == "set-style":
        b = True if "--bold" in a else (False if "--no-bold" in a else None)
        res = cmd_set_style(a[1], a[2], opt("--char"), opt("--pt"), opt("--font"), b, opt("--para"), opt("--line"), opt("--align"))
    elif cmd == "fit-rows":
        res = cmd_fit_rows(a[1], a[2], opt("--anchor"), int(opt("--min", "1900")), opt("--pad", "200,170"))
    elif cmd == "col-width":
        res = cmd_col_width(a[1], a[2], opt("--anchor"), int(opt("--from")), int(opt("--to")), int(opt("--amount")))
    elif cmd == "scale-boxes":
        res = cmd_scale_boxes(a[1], a[2], float(opt("--ratio")))
    elif cmd == "table-borders":
        res = cmd_table_borders(a[1], a[2], opt("--anchor"), opt("--outer", "0.4"), opt("--inner", "0.12"), "--no-header" not in a)
    elif cmd == "no-page-break":
        res = cmd_no_page_break(a[1], a[2])
    elif cmd == "text":
        res = cmd_text(a[1])
    elif cmd == "scrub-meta":   # 파일 속성(작성자·제목·주제·키워드·날짜 글) 지우기, 제목은 --title로
        infos, data = load(a[1])
        scrub_meta(data, title=opt("--title", ""))
        save(a[1], infos, data)
        res = {"ok": True, "path": a[1]}
    else:
        print(__doc__)
        return 0
    if res is not None:
        print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
