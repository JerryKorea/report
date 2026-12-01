"""설치 점검: 이 PC에서 school-gongmun이 쓰는 것들이 되는지 하나씩 확인한다.

    python doctor.py                       빠른 점검(파이썬·꾸러미·한글 등록·kordoc)
    python doctor.py --full                한글을 실제로 띄워 기본 양식을 PDF로 그려 본다(30초~1분)
    python doctor.py --practice <폴더>     <폴더>\\연습문서에 개인정보 없는 연습 문서를 만들고 검사까지 해 본다

결과(JSON): {"ok", "items": [{"name", "ok", "detail", "fix"}], "mode", "practice"}
- ok가 false인 항목은 fix(사용자에게 그대로 안내할 해결 방법)를 본다.
- 한글이 없어도 문서 만들기는 되지만, 쪽 그림·쪽수 확인·쪽 다듬기(fit)는 못 한다(검토 화면은 kordoc 그림).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)


def item(name, ok, detail="", fix=""):
    return {"name": name, "ok": bool(ok), "detail": detail, "fix": "" if ok else fix}


def check_python():
    v = sys.version_info
    return item("파이썬", v >= (3, 9), f"{v.major}.{v.minor}.{v.micro} ({sys.executable})",
                "파이썬 3.9 이상이 필요합니다: winget install -e --id Python.Python.3.12")


def check_module(mod, pip_name, why):
    try:
        __import__(mod)
        return item(pip_name, True, why)
    except ImportError:
        return item(pip_name, False, why, f'"{sys.executable}" -m pip install {pip_name}')


def check_hangul_registered():
    if os.name != "nt":
        return item("한컴오피스 한글", False, "Windows가 아닙니다", "한글 자동화는 Windows에서만 됩니다(문서 만들기는 됨, 쪽 확인은 안 됨).")
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"HWPFrame.HwpObject"))
        return item("한컴오피스 한글", True, "자동화 등록 확인(HWPFrame.HwpObject)")
    except OSError:
        return item("한컴오피스 한글", False, "자동화 등록을 찾지 못함",
                    "한컴오피스 한글(2018 이상)이 설치돼 있어야 쪽 그림·쪽수 확인·쪽 다듬기가 됩니다. 없으면 문서는 만들 수 있지만 쪽 확인은 사람이 한글에서 합니다.")
    except Exception as e:  # noqa: BLE001
        return item("한컴오피스 한글", False, str(e)[:120], "한글 설치 상태를 확인하세요.")


def check_security_module():
    """한글 자동화 보안 모듈이 등록돼 있는지 확인만 한다(등록은 하지 않는다).
    없으면 한글이 문서를 열 때마다 「접근 허용」 창을 띄울 수 있다."""
    if os.name != "nt":
        return item("한글 자동화 보안 모듈", True, "Windows가 아니라 해당 없음")
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\HNC\HwpAutomation\Modules") as k:
            path, _ = winreg.QueryValueEx(k, "FilePathCheckerModule")
        if os.path.exists(path):
            return item("한글 자동화 보안 모듈", True, "등록돼 있음")
    except OSError:
        pass
    # 확인만 하고 실패로 치지는 않는다(창에서 허용을 누르면 진행되므로)
    return {"name": "한글 자동화 보안 모듈", "ok": True, "warn": True,
            "detail": "등록 안 됨: 한글이 문서를 열 때 「접근 허용」 창을 띄울 수 있음",
            "fix": ("시안·확정 때 한글이 「접근 허용」 창을 띄우면 「모두 허용」을 누르면 그 작업 동안 다시 묻지 않습니다. "
                    "창을 아예 없애려면 사용자가 직접 한컴 개발자 센터(https://developer.hancom.com/hwpautomation)의 "
                    r"자동화 보안 승인 모듈을 받아 HKCU\Software\HNC\HwpAutomation\Modules에 "
                    "FilePathCheckerModule 값으로 등록합니다(README 안내). 이 스킬은 보안 설정을 대신 바꾸지 않습니다.")}


def check_kordoc():
    kd = shutil.which("kordoc")
    if kd:
        return item("kordoc", True, kd)
    npx = shutil.which("npx")
    if npx:
        return item("kordoc", True, "kordoc 명령은 없지만 npx로 받아 씁니다(처음 한 번 30초쯤 걸림)")
    return item("kordoc", False, "kordoc·npx 모두 없음",
                "Node.js가 필요합니다: winget install -e --id OpenJS.NodeJS.LTS (한글이 있으면 kordoc 없이도 대부분 됩니다)")


def check_library(folder=None):
    if not folder:
        return item("양식 보관함", True, "작업 폴더를 주지 않아 건너뜀(--folder <작업 폴더>로 확인)")
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, "forms.py"), "list", "--folder", folder], capture_output=True, timeout=60,
                           encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        d = json.loads(r.stdout or "{}")
        n = len(d.get("forms", []))
        return item("양식 보관함", d.get("ok", False), f"등록된 양식 {n}개 ({', '.join(d.get('searched', []))})" if d.get("ok") else (r.stderr or r.stdout)[-200:],
                    "forms.py list가 실패했습니다. 오류 내용을 그대로 알려 주세요.")
    except Exception as e:  # noqa: BLE001
        return item("양식 보관함", False, str(e)[:160], "forms.py list가 실패했습니다.")


def run_json(args, timeout=300):
    r = subprocess.run([sys.executable] + args, capture_output=True, timeout=timeout, encoding="utf-8", errors="replace",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    try:
        return json.loads(r.stdout[r.stdout.find("{"):]) if "{" in r.stdout else {"ok": False, "reason": (r.stderr or r.stdout)[-300:]}
    except json.JSONDecodeError:
        return {"ok": False, "reason": (r.stderr or r.stdout)[-300:]}


def check_hangul_render():
    tmp = tempfile.mkdtemp(prefix="school-gongmun-doctor-")
    src = os.path.join(tmp, "점검.hwpx")
    shutil.copyfile(os.path.join(SKILL, "templates", "계획안.hwpx"), src)
    d = run_json([os.path.join(HERE, "hwp_check.py"), src], timeout=240)
    ok = bool(d.get("ok")) and (d.get("pages") or 0) >= 1
    return item("한글 자동화(실제 그리기)", ok, f"기본 양식 {d.get('pages')}쪽을 PDF로 그림" if ok else str(d.get("reason", d))[:200],
                "한글을 모두 닫고 다시 해 보세요. 그래도 안 되면 한글을 한 번 직접 열어 첫 실행 안내(보안·업데이트 창)를 닫은 뒤 다시 합니다. "
                "보안 설정을 낮추지는 마세요.")


PRACTICE = {
    "제목": "2027학년도 연습용 독서 동아리 운영 계획(안)",
}


def practice(folder):
    """기본 계획안 양식으로 연습 문서를 만들고 검사한다(학교 자료·개인정보 없음)."""
    work = os.path.join(os.path.abspath(folder), "연습문서")
    sian = os.path.join(work, "시안")
    if os.path.exists(os.path.join(sian, "작업본.hwpx")):
        return {"ok": False, "reason": f"이미 연습 문서가 있습니다(덮어쓰지 않음): {sian}"}
    c = run_json([os.path.join(HERE, "forms.py"), "copy", "기본:계획안", sian, "--folder", os.path.abspath(folder)])
    if not c.get("ok"):
        return {"ok": False, "step": "작업본 만들기", "reason": c.get("reason", c)}
    wp = c["path"]
    paras = run_json([os.path.join(HERE, "paper.py"), "paras", wp])
    first = next((p for p in paras.get("paras", []) if p.get("text", "").strip()), None)
    if first:
        run_json([os.path.join(HERE, "paper.py"), "set", wp, json.dumps({first["pid"]: PRACTICE["제목"]}, ensure_ascii=False)])
    v = run_json([os.path.join(HERE, "paper.py"), "verify", wp])
    res = {"ok": True, "work_copy": wp,
           "verify": {"ran": "ok" in v, "note": "연습 문서는 기본 양식 글을 거의 그대로 두어 「옛 글 남음」·○○ 빈칸이 나오는 것이 정상입니다(검사가 작동한다는 확인)."}}
    try:
        import win32com.client  # noqa: F401
        h = run_json([os.path.join(HERE, "hwp_check.py"), wp, "--images", os.path.join(work, "_확인")], timeout=240)
        res["pages"] = h.get("pages")
        res["images"] = h.get("images", [])[:3]
    except ImportError:
        res["pages"] = None
    res["note"] = ("연습 문서를 만들었습니다. 「시안 띄워 줘」라고 하면 이 작업본으로 검토 화면을 열어 볼 수 있습니다. "
                   "연습 문서는 지워도 됩니다.")
    return res


def main():
    a = sys.argv[1:]
    if "--help" in a or "-h" in a:
        print(__doc__)
        return 0
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    items = [check_python(),
             check_module("win32com.client", "pywin32", "한글 자동화(쪽 그림·쪽수·쪽 다듬기)"),
             check_module("fitz", "pymupdf", "PDF를 쪽 그림으로"),
             check_hangul_registered(),
             check_security_module(),
             check_kordoc(),
             check_library(a[a.index("--folder") + 1] if "--folder" in a else None)]
    full = "--full" in a
    if full and all(i["ok"] for i in items[1:4]):
        items.append(check_hangul_render())
    res = {"ok": all(i["ok"] for i in items if i["name"] not in ("kordoc",)), "mode": "full" if full else "quick", "items": items}
    if "--practice" in a:
        res["practice"] = practice(a[a.index("--practice") + 1])
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
