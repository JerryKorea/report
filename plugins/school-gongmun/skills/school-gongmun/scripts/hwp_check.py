"""한컴오피스 한글(Windows)로 HWP/HWPX를 열어 실제 쪽수를 세고 PDF로 내보낸다.

kordoc·rhwp 미리보기는 줄바꿈과 쪽수가 실제 한글과 다를 때가 있어서,
최종 확인은 한글 프로그램 자체로 한다. 한글이 없는 PC에서는 조용히 건너뛴다.

사용법:
    python hwp_check.py <문서.hwpx> [--pdf 출력.pdf] [--resave] [--images 폴더]

    --pdf     PDF 경로 (생략하면 문서 옆에 같은 이름.pdf)
    --resave  한글로 다시 저장해 조판 캐시·미리보기를 정상화
    --images  쪽마다 200dpi 그림(PNG)을 만든다. 표 테두리·여백처럼 PDF 미리보기에서
              안 보이는 것을 잘라서 확대해 볼 때 쓴다.

출력(JSON 한 줄): {"ok": true, "pages": 2, "pdf": "..."}
한글을 쓸 수 없으면: {"ok": false, "reason": "..."}
"""
import json
import os
import sys


def main():
    args = sys.argv[1:]
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    src = os.path.abspath(args[0])
    pdf = None
    resave = "--resave" in args
    if "--pdf" in args:
        pdf = os.path.abspath(args[args.index("--pdf") + 1])
    if pdf is None:
        pdf = os.path.splitext(src)[0] + ".pdf"
    images_dir = os.path.abspath(args[args.index("--images") + 1]) if "--images" in args else None
    image_files = []

    if os.name != "nt":
        print(json.dumps({"ok": False, "reason": "Windows가 아니어서 한글 검증을 건너뜀"}, ensure_ascii=False))
        return 0
    try:
        import win32com.client  # pywin32
    except ImportError:
        print(json.dumps({"ok": False, "reason": "pywin32 미설치 (pip install pywin32)"}, ensure_ascii=False))
        return 0
    try:
        hwp = win32com.client.gencache.EnsureDispatch("HWPFrame.HwpObject")
    except Exception as e:  # 한글 미설치
        print(json.dumps({"ok": False, "reason": f"한글 COM을 열 수 없음: {e}"}, ensure_ascii=False))
        return 0

    try:
        try:
            hwp.XHwpWindows.Item(0).Visible = False
        except Exception:
            pass
        # 파일 접근 보안 대화상자 억제(모듈이 등록되지 않은 PC에서는 무시됨)
        try:
            hwp.RegisterModule("FilePathCheckDLL", "FilePathCheckerModule")
        except Exception:
            pass
        fmt = "HWPX" if src.lower().endswith(".hwpx") else "HWP"
        if not hwp.Open(src, fmt, "forceopen:true"):
            raise RuntimeError("문서를 열지 못함")
        pages = hwp.PageCount
        if resave:
            tmp = src + ".resave"
            hwp.SaveAs(tmp, fmt, "")
        hwp.SaveAs(pdf, "PDF", "")
        if images_dir:
            os.makedirs(images_dir, exist_ok=True)
            base = os.path.splitext(os.path.basename(src))[0]
            for pg in range(pages):
                bmp = os.path.join(images_dir, f"{base}_p{pg + 1}.bmp")
                hwp.CreatePageImage(bmp, pg, 200, 24, "bmp")
                try:  # PNG로 바꿔 두면 Read 도구로 바로 볼 수 있다
                    from PIL import Image
                    Image.open(bmp).save(bmp[:-4] + ".png")
                    os.remove(bmp)
                    image_files.append(bmp[:-4] + ".png")
                except Exception:
                    image_files.append(bmp)
        hwp.Clear(1)
    finally:
        try:
            hwp.Quit()
        except Exception:
            pass
    if resave:
        os.replace(tmp, src)
    result = {"ok": True, "pages": pages, "pdf": pdf}
    if images_dir:
        result["images"] = image_files
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
