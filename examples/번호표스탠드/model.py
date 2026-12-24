from pathlib import Path

from build123d import *

# 테이블 번호표 스탠드: 앞면에 번호가 돋움으로 새겨지고, 위 홈에 메뉴 카드를 꽂는다 (mm).
PARAMS = {"번호": "12", "가로": 60, "깊이": 36, "높이": 36, "홈두께": 2.8, "홈깊이": 12, "기울기": 12, "글자크기": 22, "글자높이": 1.2}
FONT = Path("C:/Windows/Fonts/malgunbd.ttf")


def build():
    p = PARAMS
    at = (Align.CENTER, Align.CENTER, Align.MIN)
    block = Box(p["가로"], p["깊이"], p["높이"], align=at)
    slot = Pos(0, 0, p["높이"]) * Rot(p["기울기"], 0, 0) * Box(p["가로"] - 10, p["홈두께"], p["홈깊이"] * 2, align=(Align.CENTER, Align.CENTER, Align.CENTER))
    block -= slot
    font = {"font_path": str(FONT)} if FONT.exists() else {"font": "Malgun Gothic", "font_style": FontStyle.BOLD}
    text = Text(p["번호"], font_size=p["글자크기"], **font)
    label = Pos(0, -p["깊이"] / 2, (p["높이"] - p["홈깊이"]) / 2) * Rot(90, 0, 0) * extrude(text, p["글자높이"])
    return block + label
