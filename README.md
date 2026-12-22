# k-text-to-cad · 말로 만드는 3D 프린트

한국말로 설명하면 AI가 3D 모양을 만들고, 의견을 받아 고친 뒤, 확정본을 출력 업체에 보낼 묶음으로 만듭니다.

**설명 → 만들기 → 보기 → 의견 → 수정(반복) → 확정 → 견적 요청**

## 설치

    python -m venv .venv
    .venv\Scripts\python -m pip install build123d

## 쓰는 법

이 폴더에서 Claude Code나 Codex를 열고 "휴대폰 거치대 만들어줘"라고 말합니다.
직접 명령은 `kcad.py` 맨 위 설명을 보세요.

## 출처

[earthtojake/text-to-cad](https://github.com/earthtojake/text-to-cad)(MIT)에서 아이디어를 얻었고, 3D 엔진은 [build123d](https://github.com/gumyr/build123d)를 씁니다.
