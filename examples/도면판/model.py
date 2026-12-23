"""도면 → 3D: 닫힌 윤곽을 판으로 세움(안쪽 도형은 구멍). 원본 도면: 원본.dxf

PARAMS를 고치고 build 하면 원본 도면을 다시 읽어 만든다.
"""
from pathlib import Path

from 명령_도면 import 도면돌출

SOURCE = Path(__file__).resolve().parent / "원본.dxf"

PARAMS = {
    "두께": 4.0,  # 출력 두께 mm
    "단위": "mm",  # 도면 단위 (파일에 적힘)
    "축척": 1,  # 1이면 실제 크기, 2면 절반 크기
}


def build():
    return 도면돌출(SOURCE, PARAMS["두께"], PARAMS["단위"], PARAMS["축척"])
