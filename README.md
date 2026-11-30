<div align="center">

# 학교 공문서 만들기 · school-gongmun

**몇 가지만 고르면 Claude가 내 자료로 학교 공문서를 시안으로 다듬고,<br>마음에 들면 한글(HWPX) 파일로 만들어 드립니다.**

계획안 · 공문(기안문 본문) · 가정통신문 · 회의록

### [▶ 공문서 만들기 시작하기](https://seungyeon980808-pixel.github.io/school-gongmun-plugin/)

<img src="docs/assets/page-start.png" width="640" alt="공문서 만들기 첫 화면: 추천 코스와 하나하나 고르기, 자료 폴더 연결">

</div>

## 이렇게 만들어집니다

<img src="docs/assets/draft-to-hwpx.png" alt="왼쪽은 번호가 붙은 HTML 시안과 피드백 창, 오른쪽은 확정 후 만든 학교 양식 한글 파일">

1. **폴더 연결.** 지난 문서, 받은 공문, 메모를 한 폴더에 모아 연결합니다. Claude가 이 자료부터 읽습니다.
2. **질문.** 일시·장소·대상·예산처럼 꼭 필요한 내용이 다 채워질 때까지 Claude가 하나씩 묻습니다.
   - 모르면 「○○로 둬」, 맡기고 싶으면 「알아서 해」라고 답하세요. 날짜·금액·인원·이름은 지어내지 않습니다.
3. **시안.** 브라우저에 블록마다 주황 번호가 붙은 시안이 열립니다. 고칠 부분을 눌러 그 자리에 적고 「피드백 보내기」를 누르면 Claude에게 바로 전달되고, 고친 시안 v2, v3…이 다시 열립니다.
   - 비어 있는 칸(○○)은 노랗게 칠해지고, 요일이 틀리면 먼저 잡아 줍니다.
4. **확정.** 시안에서 「이대로 확정」을 누르면 그때 학교 양식 그대로 한글(HWPX) 파일을 만들고, 한글에서 쪽수와 표 모양까지 확인합니다.

> [!IMPORTANT]
> 시안은 내용을 빠르게 확인하는 미리보기입니다. **실제 한글 파일과 글꼴·줄바꿈·쪽수가 다를 수 있습니다.** 최종 모양은 확정 뒤 한글 파일에서 확인해 주세요.

> [!NOTE]
> 지금은 **Windows 전용**입니다. Mac은 준비 중입니다.

## 시작하기 (3분)

1. **[공문서 만들기 페이지](https://seungyeon980808-pixel.github.io/school-gongmun-plugin/)** 를 엽니다.
2. 추천 코스(약 1분) 또는 하나하나 고르기(약 3분)를 고르고, 자료 폴더를 연결한 뒤 차례대로 답합니다.
3. 완성된 프롬프트를 복사해 **Claude 데스크톱 앱 → Code 탭**에서 그 폴더를 열고 붙여 넣습니다.

처음이어도 괜찮습니다. 플러그인이 없으면 Claude가 필요한 프로그램과 플러그인을 설치합니다. 설치가 끝나면 Claude Code를 다시 시작하고 「요청.md대로 이어서 해 줘」라고만 말하면 됩니다.

<details>
<summary><b>완성 화면 미리 보기</b></summary>
<br>
<img src="docs/assets/page-done.png" width="560" alt="프롬프트 완성 화면: 복사 버튼, 붙여 넣는 곳, 진행 순서, 시안 주의 문구">
</details>

## 지켜 주는 것

- **「행정업무운영 편람」 표기**: `2026. 11. 16.(월) 14:00`, `금611,000원(금육십일만일천원)`, `붙임 … 끝.`
- **학교 양식 그대로**: 선생님이 전에 쓴 문서를 바탕으로 고쳐서 글꼴, 제목 상자, 로고, 표 모양을 살립니다.
- **결재 전 점검**: 요일, 예산 합계, 지난 문서에서 남은 흔적(예전 날짜·이름·행사명), 빈 쪽, 표 테두리.
- **쪽수 맞추기**: 「2쪽으로」라고 하면 내용부터 줄이고, 글자를 줄여야 하면 본문·표·제목을 같은 비율로 줄입니다.

## 준비물

| 필요한 것 | 쓰는 곳 |
|---|---|
| [Claude 데스크톱 앱](https://claude.ai/download)의 Code 탭 (또는 Claude Code 터미널) | 프롬프트를 붙여 넣고 폴더를 여는 곳 · claude.ai 웹 채팅에서는 폴더를 열 수 없어 안 됩니다 |
| Node.js LTS | HWPX를 읽고 쓰는 도구(kordoc) |
| Python 3 | 시안 띄우기·피드백 받기, 한글 파일 다듬기 |
| (선택) 한컴오피스 한글 + `pip install pywin32 pillow` | 실제 쪽수 확인·PDF 변환 |

페이지에서 만든 프롬프트를 쓰면 위 프로그램은 Claude가 설치합니다.

<details>
<summary><b>플러그인을 직접 설치하려면</b></summary>

Claude Code 입력창에 차례로 붙여 넣고 다시 시작합니다.
```
/plugin marketplace add seungyeon980808-pixel/school-gongmun-plugin
/plugin install school-gongmun@school-gongmun
```
그다음 문서를 만들 폴더에서 바로 말해도 됩니다.
- 「다음 주 월요일 점심시간에 하는 교복데이 계획안 만들어줘. 예산은 30만 원 정도」
- 「작년 사과데이 계획 참고해서 올해 수정안 만들어줘」
- 「제5회 대의원회 개최 공문 써줘. 12월 3일 15시 20분, 시청각실」
- 「배움터지킴이 만족도 조사 가정통신문 만들어줘」
- 「오늘 교과협의회 메모 정리해서 협의록으로 만들어줘」
</details>

<details>
<summary><b>Mac에서 시험해 보려면</b></summary>

`plugins/school-gongmun/.mcp.json`의 `"command": "cmd", "args": ["/c", "npx", …]`를 `"command": "npx", "args": […]`로 바꿔야 합니다. 한글 쪽수 확인(hwp_check)은 Windows에서만 됩니다.
</details>

## 알아 두세요

- 만든 문서는 **초안**입니다. 결재 전에 꼭 한글에서 열어 확인하세요.
- 기안문의 두문(수신·경유)과 결문(발신명의·결재)은 K-에듀파인에서 붙습니다.
- **개인정보**: 공문서 만들기 페이지는 폴더와 파일 이름만 읽고 아무것도 보내지 않습니다. 하지만 **Claude가 읽는 파일 내용은 AI 서비스(Anthropic)로 전송됩니다.** 학생 이름·연락처·학폭/교권 사안처럼 민감한 자료는 폴더에 넣지 말고, 학교·교육청의 생성형 AI 사용 지침을 따라 주세요.
- **사용 환경**: Claude 유료 요금제(Pro 이상)가 필요합니다. 인터넷이 막힌 업무망 PC나 프로그램 설치가 막힌 PC에서는 동작하지 않을 수 있어, 개인 PC나 인터넷이 되는 PC를 권합니다.

## 우리 학교 규칙 더하기

- 학교마다 다른 관행(장 구성, 예산 과목명, 글꼴 등)은 작업 폴더의 `우리학교.md`에 적어 두면 Claude가 따릅니다.
- 여러 학교에 공통으로 필요한 규칙은 [`references/`](plugins/school-gongmun/skills/school-gongmun/references/)에 PR로 보내 주세요. 이슈로 남겨 주셔도 좋습니다.

<details>
<summary><b>폴더 구조</b></summary>

```
docs/                     공문서 만들기 페이지 (GitHub Pages)
plugins/school-gongmun/
├─ .mcp.json              kordoc(HWPX 읽기·쓰기) 도구 연결
└─ skills/school-gongmun/
   ├─ SKILL.md            작업 순서: 폴더 → 질문 → 시안 → 확정 → 한글 파일
   ├─ references/         편람 표기 규칙, 문서별 작성법, 질문 목록
   ├─ templates/          계획안·공문·가정통신문 기본 양식(익명화)
   └─ scripts/            draft.py(HTML 시안·피드백), hwpx_edit.py(한글 파일 다듬기), hwp_check.py(쪽수 확인)
```
</details>

## 라이선스

MIT · [변경 내역](CHANGELOG.md)
