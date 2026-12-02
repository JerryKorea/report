"""내 양식 보관함: 사용자가 준 양식(HWP/HWPX)을 이름 붙여 저장해 두고 다음에도 그대로 쓴다.

보관 위치: **연결한 작업 폴더**\\양식\\<양식 이름>\\
    찾을 때는 연결한 폴더와 그 위 폴더(최대 3단계)의 `양식` 폴더를 모두 본다.
    그래서 상위 폴더(예: work)에 양식을 두면 그 아래 날짜별 폴더(1130_보물찾기 등)에서도 같은 양식을 쓴다.
    **작업 폴더(--folder)를 주지 않으면 아무것도 하지 않는다.**
    바탕.hwpx    — 양식 원본(HWP는 한글로 HWPX로 바꿔 저장). 원본 파일은 건드리지 않는다.
    양식.json    — 이름·종류·출처·글꼴 요약·고정 사항
    미리보기.png — 첫 쪽 그림(한글이 있을 때)
    본문.md      — 양식 안의 글(구성 확인용)

사용법:
    모든 명령에 --folder <연결한 작업 폴더> 가 필요하다.
    python forms.py list --folder <폴더>                    등록된 양식 목록(JSON)
    python forms.py add <파일> --folder <폴더> --name "이름" --type 종류   양식 등록 (종류: 계획서·결과보고서·중장기재무계획·계획안·공문·가정통신문·회의록·기타)
              [--root]                                     연결한 폴더의 상위 `양식` 폴더가 이미 있으면 거기에 저장
              [--fixed '{"학교명": "○○중학교"}']          양식에 붙일 고정 사항(선택)
    python forms.py show <이름> --folder <폴더>                          양식 정보(JSON)
    python forms.py fix <이름> '{"학교명": "…"}' --folder <폴더>          고정 사항 추가·수정(값을 ""로 주면 삭제)
    python forms.py copy <이름> <작업폴더>\시안 --folder <작업폴더>        작업본.hwpx와 고정.json(양식의 고정 사항)을 만든다
              이름에 "기본:계획안", "기본:공문", "기본:가정통신문", "기본:중장기재무계획"을 주면 플러그인 기본 양식으로 만든다
    python forms.py remove <이름> --folder <폴더>                        양식 삭제(보관함에서만)

출력은 모두 JSON 한 줄.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import tempfile
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TYPES = ("계획안", "계획서", "결과보고서", "중장기재무계획", "공문", "가정통신문", "회의록", "기타")


FOLDER = None


def libraries():
    """연결한 폴더와 그 위 폴더(최대 3단계)에 있는 `양식` 폴더들. 가까운 것부터."""
    out, d = [], FOLDER
    for _ in range(4):
        cand = os.path.join(d, "양식")
        if os.path.isdir(cand):
            out.append(cand)
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return out


def library(create=True, prefer_existing=False):
    """새 양식을 저장할 곳: 기본은 연결한 폴더\\양식. --root면 이미 있는 가장 가까운 상위 `양식` 폴더."""
    if prefer_existing and libraries():
        return libraries()[0]
    root = os.path.join(FOLDER, "양식")
    if create:
        os.makedirs(root, exist_ok=True)
    return root


def safe(name):
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "양식"


def out(obj, code=0):
    print(json.dumps(obj, ensure_ascii=False))
    return code


def load_meta(name):
    for lib in libraries():
        p = os.path.join(lib, safe(name), "양식.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f), p
    return None, ""


def run_py(script, *args):
    r = subprocess.run([sys.executable, os.path.join(HERE, script), *args], capture_output=True, text=True, encoding="utf-8")
    text = (r.stdout or "").strip()
    for cand in (text, (text.splitlines() or [""])[-1]):
        try:
            return json.loads(cand)
        except Exception:
            pass
    return {"ok": False, "reason": (r.stderr or r.stdout)[-300:]}


def cmd_add(path, name, kind, fixed, prefer_existing=False):
    src = os.path.abspath(path)
    if not os.path.exists(src):
        return out({"ok": False, "reason": "파일이 없습니다"}, 1)
    ext = os.path.splitext(src)[1].lower()
    if ext not in (".hwp", ".hwpx"):
        return out({"ok": False, "reason": "양식은 HWP·HWPX만 등록할 수 있습니다. PDF는 참고 자료로만 쓰세요."}, 1)
    d = os.path.join(library(prefer_existing=prefer_existing), safe(name))
    os.makedirs(d, exist_ok=True)
    base = os.path.join(d, "바탕.hwpx")
    notes = []
    if ext == ".hwpx":
        shutil.copyfile(src, base)
        chk = run_py("hwp_check.py", base, "--pdf", os.path.join(d, "미리보기.pdf"), "--images", d)
    else:
        chk = run_py("hwp_check.py", src, "--pdf", os.path.join(d, "미리보기.pdf"), "--to-hwpx", base, "--images", d)
        if not os.path.exists(base):
            return out({"ok": False, "reason": "HWP를 HWPX로 바꾸려면 한컴오피스 한글이 필요합니다: " + str(chk.get("reason", ""))}, 1)
    imgs = chk.get("images") or []
    if imgs:
        shutil.copyfile(imgs[0], os.path.join(d, "미리보기.png"))
        for p in imgs:
            if os.path.basename(p) != "미리보기.png":
                try:
                    os.remove(p)
                except OSError:
                    pass
    else:
        notes.append("한글이 없어 미리보기 그림은 만들지 않았습니다")
    # 글·글꼴 요약
    kd = shutil.which("kordoc")
    kcmd = [kd] if kd else ([shutil.which("npx"), "-y", "kordoc@4.7.2"] if shutil.which("npx") else None)
    try:
        if not kcmd:
            raise FileNotFoundError
        subprocess.run(kcmd + [base, "-o", os.path.join(d, "본문.md"), "--silent"], capture_output=True, timeout=180)
    except Exception:
        pass
    if not os.path.exists(os.path.join(d, "본문.md")):
        notes.append("kordoc(Node.js)이 없어 본문.md는 만들지 않았습니다")
    style = run_py("hwpx_edit.py", "style-report", base)
    fonts = []
    for c in sorted(style.get("chars", []), key=lambda c: -c.get("runs", 0))[:6]:
        fonts.append(f'{c["font"]} {c["pt"]:g}pt{" 굵게" if c.get("bold") else ""} — 예: {c["example"][:20]}')
    meta = {"name": name, "type": kind, "source": src, "registered": datetime.date.today().isoformat(),
            "pages": chk.get("pages"), "fonts": fonts, "fixed": fixed or {}}
    with open(os.path.join(d, "양식.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return out({"ok": True, "folder": d, "base": base, "preview": os.path.join(d, "미리보기.png") if imgs else None, **meta, "notes": notes})


def cmd_list():
    items, seen = [], set()
    for lib in libraries():
        for n in sorted(os.listdir(lib)):
            mp = os.path.join(lib, n, "양식.json")
            if n in seen or not os.path.exists(mp):
                continue
            seen.add(n)
            with open(mp, encoding="utf-8") as f:
                meta = json.load(f)
            items.append({"name": meta["name"], "type": meta.get("type"), "pages": meta.get("pages"),
                          "fixed": meta.get("fixed", {}), "folder": os.path.join(lib, n)})
    return out({"ok": True, "searched": libraries() or [os.path.join(FOLDER, "양식") + " (아직 없음)"], "forms": items})


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    global FOLDER
    folder = opt("--folder")
    if not folder or not os.path.isdir(folder):
        return out({"ok": False, "reason": "작업 폴더가 연결되지 않았습니다. 폴더를 먼저 연결해 주세요(--folder).",
                    "folder": folder}, 1)
    FOLDER = os.path.abspath(folder)
    cmd = a[0]
    if cmd == "list":
        return cmd_list()
    if cmd == "add":
        kind = opt("--type", "기타")
        if kind not in TYPES:
            kind = "기타"
        fixed = {("쪽수" if k == "분량" else k): v for k, v in json.loads(opt("--fixed", "{}")).items()}
        return cmd_add(a[1], opt("--name") or os.path.splitext(os.path.basename(a[1]))[0], kind, fixed, "--root" in a)
    meta, p = load_meta(a[1]) if len(a) > 1 else (None, "")
    if meta is None and cmd == "copy" and len(a) > 1:   # 기본 양식(플러그인 templates/계획안·공문·가정통신문)
        tpl = os.path.join(os.path.dirname(HERE), "templates", a[1].replace("기본:", "") + ".hwpx")
        if os.path.exists(tpl):
            tmp_dir = os.path.join(tempfile.gettempdir(), "gongmun-tpl")
            os.makedirs(tmp_dir, exist_ok=True)
            shutil.copyfile(tpl, os.path.join(tmp_dir, "바탕.hwpx"))
            meta, p = {"name": a[1], "type": a[1].replace("기본:", ""), "fixed": {}}, os.path.join(tmp_dir, "양식.json")
    if meta is None:
        return out({"ok": False, "reason": f"등록된 양식이 없습니다: {a[1] if len(a) > 1 else ''}"}, 1)
    d = os.path.dirname(p)
    if cmd == "show":
        return out({"ok": True, "folder": d, "base": os.path.join(d, "바탕.hwpx"), **meta})
    if cmd == "fix":
        for k, v in json.loads(a[2]).items():
            if v == "":
                meta["fixed"].pop(k, None)
            else:
                meta["fixed"][k] = v
        with open(p, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=1)
        return out({"ok": True, "fixed": meta["fixed"]})
    if cmd == "copy":
        dst_dir = os.path.abspath(a[2])
        os.makedirs(dst_dir, exist_ok=True)
        dst = os.path.join(dst_dir, "작업본.hwpx")
        if os.path.exists(dst):
            return out({"ok": False, "reason": "작업본.hwpx가 이미 있습니다(덮어쓰지 않음)", "path": dst}, 1)
        shutil.copyfile(os.path.join(d, "바탕.hwpx"), dst)
        try:   # 양식의 글을 기록해 둔다(확정 전 verify가 옛 글이 남았는지 비교)
            sys.path.insert(0, HERE)
            import paper
            import checks
            checks.save_base_texts(dst, [p_["text"] for p_ in paper.model(dst)[2]])
        except Exception:
            pass
        try:   # 양식 문서 정보의 작성자·옛 제목·미리보기 글은 새 문서에 남기지 않는다
            sys.path.insert(0, HERE)
            import hwpx_edit as hx
            infos_, data_ = hx.load(dst)
            hx.scrub_meta(data_, title="")
            hx.save(dst, infos_, data_)
        except Exception:
            pass
        fx = os.path.join(dst_dir, "고정.json")   # 양식에 붙은 고정 사항을 이 문서의 고정 사항으로
        cur = json.load(open(fx, encoding="utf-8-sig")) if os.path.exists(fx) else {}
        merged = {("쪽수" if k == "분량" else k): v for k, v in {**meta.get("fixed", {}), **cur}.items()}
        with open(fx, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=1)
        return out({"ok": True, "path": dst, "fixed": merged})
    if cmd == "remove":
        shutil.rmtree(d)
        return out({"ok": True, "removed": meta["name"]})
    return out({"ok": False, "reason": "알 수 없는 명령"}, 1)


if __name__ == "__main__":
    sys.exit(main())
