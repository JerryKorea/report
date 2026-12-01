"""한컴오피스 한글(Windows)로 HWP/HWPX를 열어 실제 쪽수를 세고 PDF로 내보낸다.

kordoc·rhwp 미리보기는 줄바꿈과 쪽수가 실제 한글과 다를 때가 있어서,
최종 확인은 한글 프로그램 자체로 한다. 한글이 없는 PC에서는 조용히 건너뛴다.

사용법:
    python hwp_check.py <문서.hwpx|.hwp> [--pdf 출력.pdf] [--resave] [--images 폴더] [--to-hwpx 출력.hwpx]

    --pdf     PDF 경로 (생략하면 임시 폴더에 만든다. 작업 폴더에는 남기지 않는다)
    --resave  한글로 다시 저장해 조판 캐시·미리보기를 정상화
    --images  쪽마다 200dpi 그림(PNG)을 만든다(PyMuPDF가 있으면 한글이 만든 PDF에서 뽑는다: pip install pymupdf). 표 테두리·여백처럼 PDF 미리보기에서
              안 보이는 것을 잘라서 확대해 볼 때 쓴다.
    --to-hwpx 옛 형식(.hwp) 문서를 HWPX로 바꿔 저장한다. 사용자가 준 .hwp 양식을 바탕 문서로 쓸 때.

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
        return 0
    src = os.path.abspath(args[0])
    pdf = None
    resave = "--resave" in args
    if "--pdf" in args:
        pdf = os.path.abspath(args[args.index("--pdf") + 1])
    if pdf is None:  # 확인용 PDF는 작업 폴더에 남기지 않는다(확정 결과는 한글 파일 하나)
        import tempfile
        # 실행마다 다른 임시 폴더(여러 창에서 동시에 돌려도 서로의 PDF를 덮어쓰지 않게)
        pdf = os.path.join(tempfile.mkdtemp(prefix="school-gongmun-check-"), os.path.splitext(os.path.basename(src))[0] + ".pdf")
        os.makedirs(os.path.dirname(pdf), exist_ok=True)
    images_dir = os.path.abspath(args[args.index("--images") + 1]) if "--images" in args else None
    to_hwpx = os.path.abspath(args[args.index("--to-hwpx") + 1]) if "--to-hwpx" in args else None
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
        if to_hwpx:  # 옛 형식(.hwp)·다른 형식을 HWPX로 바꿔 바탕 양식으로 쓴다
            hwp.SaveAs(to_hwpx, "HWPX", "")
        if resave:
            tmp = src + ".resave"
            hwp.SaveAs(tmp, fmt, "")
        hwp.SaveAs(pdf, "PDF", "")
        if images_dir:
            os.makedirs(images_dir, exist_ok=True)
            base = os.path.splitext(os.path.basename(src))[0]
            # 한글이 만든 PDF에서 쪽 그림을 뽑는 것이 정확하다.
            # (한글의 CreatePageImage는 본문 전체가 큰 표 안에 든 양식에서 표를 빠뜨린다)
            try:
                import fitz  # PyMuPDF
                hwp.Clear(1)
                doc = fitz.open(pdf)
                # 한 장에 2쪽씩 찍는 양식(모아찍기)은 PDF가 가로 용지 한 장에 2쪽이다: 반씩 잘라 쪽마다 그림 하나
                clips = []
                for page in doc:
                    r = page.rect
                    if r.width > r.height and len(doc) < pages:
                        clips += [(page, fitz.Rect(0, 0, r.width / 2, r.height)), (page, fitz.Rect(r.width / 2, 0, r.width, r.height))]
                    else:
                        clips.append((page, None))
                for i, (page, clip) in enumerate(clips[:max(pages, len(doc))], 1):
                    out = os.path.join(images_dir, f"{base}_p{i}.png")
                    page.get_pixmap(dpi=200, clip=clip).save(out)
                    image_files.append(out)
                doc.close()
                pages_from_pdf = True
            except ImportError:
                pages_from_pdf = False
            for pg in ([] if pages_from_pdf else range(pages)):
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
    if to_hwpx and os.path.exists(to_hwpx):   # 옛 문서의 작성자·제목 등 문서 정보는 새 바탕에 남기지 않는다
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import hwpx_edit as hx
            infos_, data_ = hx.load(to_hwpx)
            hx.scrub_meta(data_, title="")
            hx.save(to_hwpx, infos_, data_)
        except Exception:
            pass
    result = {"ok": True, "pages": pages, "pdf": pdf}
    if images_dir:
        result["images"] = image_files
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
