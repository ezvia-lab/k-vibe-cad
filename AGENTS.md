# 작업 방법 (AI 도우미용)

사용자는 비개발자다. 한국어로, 짧게 묻고 답한다.

0. 아래의 `python`은 `.venv\Scripts\python`으로 실행한다(설치는 README).

1. 무엇을·어디에 쓰는지·대략 크기를 확인한다. 모르면 흔한 치수를 제안하고 진행한다.
2. `python kcad.py new 이름 "요청"` → `projects/이름/model.py`를 build123d로 작성한다. 바꿀 치수는 모두 `PARAMS`에 한글 이름으로 둔다.
3. `python kcad.py build 이름` → `preview.html`을 보여 주고 "어디를 고칠까요?"라고 묻는다.
4. 의견이 오면 `feedback`으로 기록하고, model.py를 고쳐 다시 `build` 한다. 확정할 때까지 반복한다.
5. "확정"이라고 하면 `approve` → `order`. 업체 전송은 사람이 한다.

규칙: 벽 두께 1.2mm 이상, 끼워 맞춤 틈 0.3mm, 조각수는 1개. 남의 캐릭터·상표 모양은 만들지 않는다. 하중·안전이 걸린 부품은 시험 출력이 필요하다고 알린다.
