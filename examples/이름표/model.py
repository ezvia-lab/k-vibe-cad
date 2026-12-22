from pathlib import Path

from build123d import *

# 이름표: 둥근 판 + 고리 구멍 + 돋움 글자(맑은 고딕 굵게) (mm)
PARAMS = {"글자": "홍길동", "가로": 80, "세로": 30, "두께": 3, "모서리": 4,
          "고리구멍": 5, "글자크기": 14, "글자높이": 1.2}
FONT = Path("C:/Windows/Fonts/malgunbd.ttf")


def build():
    p = PARAMS
    plate = extrude(RectangleRounded(p["가로"], p["세로"], p["모서리"]), p["두께"])
    hole_x = -p["가로"] / 2 + p["고리구멍"] / 2 + 4
    plate -= Pos(hole_x, 0, 0) * Cylinder(p["고리구멍"] / 2, p["두께"] * 3)
    font = {"font_path": str(FONT)} if FONT.exists() else {"font": "Malgun Gothic", "font_style": FontStyle.BOLD}
    text = Text(p["글자"], font_size=p["글자크기"], **font)
    return plate + Pos(p["고리구멍"], 0, p["두께"]) * extrude(text, p["글자높이"])
