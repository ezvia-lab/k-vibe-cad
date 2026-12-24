from pathlib import Path

from build123d import *

# 현관 호수판(예: 1203호): 판 + 돋움 글자 + 나사 구멍 두 개 (mm). 글자만 "글자"에 바꿔 쓴다.
PARAMS = {"글자": "1203호", "가로": 130, "세로": 55, "두께": 4, "모서리": 6, "글자크기": 26, "글자높이": 1.4, "나사지름": 4}
FONT = Path("C:/Windows/Fonts/malgunbd.ttf")


def build():
    p = PARAMS
    plate = extrude(RectangleRounded(p["가로"], p["세로"], p["모서리"]), p["두께"])
    for x in (-p["가로"] / 2 + 9, p["가로"] / 2 - 9):
        plate -= Pos(x, 0, 0) * Cylinder(p["나사지름"] / 2, p["두께"] * 3)
    font = {"font_path": str(FONT)} if FONT.exists() else {"font": "Malgun Gothic", "font_style": FontStyle.BOLD}
    text = Text(p["글자"], font_size=p["글자크기"], **font)
    return plate + Pos(0, 0, p["두께"]) * extrude(text, p["글자높이"])
