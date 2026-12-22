# k-text-to-cad · 말로 만드는 3D 프린트

한국말로 설명하면 AI가 3D 모양을 만들고, 의견을 받아 고친 뒤, 확정본을 출력 업체에 보낼 묶음으로 만듭니다.

**설명 → 만들기 → 보기 → 의견 → 수정(반복) → 확정 → 견적 요청**

## 설치

    python -m venv .venv
    .venv\Scripts\python -m pip install build123d

## 설계도를 받으면

AI가 `check`로 자동 점검하고(조각·크기·받침 필요한 면), 설계 지침으로 검토해 고칠 점을 제안한 뒤, 고른 것만 고칩니다.

## 두 가지 방식

- **AI형**: 말로 요청하고, 미리보기를 보며 의견을 주면 AI가 고칩니다.
- **전문가형**: `.venv\Scripts\python kcad.py serve 휴대폰거치대` 후 http://127.0.0.1:8770 에서 치수를 직접 넣어 다시 만듭니다.
- **기존 파일 고치기**: `.venv\Scripts\python kcad.py open 이름 파일.step` (STEP·STL. DWG·DXF는 아직 안 됨)

## 쓰는 법

이 폴더에서 Claude Code나 Codex를 열고 "휴대폰 거치대 만들어줘"라고 말합니다.
직접 명령은 `kcad.py` 맨 위 설명을 보세요.

## 출처

[earthtojake/text-to-cad](https://github.com/earthtojake/text-to-cad)(MIT)에서 아이디어를 얻었고, 3D 엔진은 [build123d](https://github.com/gumyr/build123d)를 씁니다.

## 배포

배포: 주식회사 이지비아2020 · MIT 라이선스

아이디어 참고: earthtojake/text-to-cad (MIT)
