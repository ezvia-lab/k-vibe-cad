"""도우미: model.py에서 `from 도우미 import *` 로 불러 쓰는 함수 모음.

글자 새기기, 나사·인서트 구멍, 안전한 모서리, 큰 물건 나누기, 윤곽(SVG·DXF) 세우기,
모형 벽 보강, 부품 겹침 확인. 어떤 함수도 build를 멈추지 않게, 실패하면 원래 모양을 돌려주고
`알림`에 이유를 남긴다. 규격 치수는 규격 사전에서만 읽고 지어내지 않는다.
"""
import json
import math
import shutil
import tempfile
import warnings
from pathlib import Path

from build123d import (Align, Box, Cone, Cylinder, Edge, GeomType, Location, Polygon, Pos, Rot, Shell, Solid, Text,
                       Compound, Face, Wire, Vector, Plane, export_stl, extrude, import_svg, RegularPolygon, fillet, chamfer,
                       offset, mirror)

ROOT = Path(__file__).resolve().parent
알림 = []  # build_hook이 화면과 info["알림"]에 옮기고 비운다
기본글꼴 = "C:/Windows/Fonts/malgun.ttf"
기본판 = (220, 220, 250)
사전없음 = "사전에 없음, 실물(제품 설명서) 치수를 물어보세요"


def _알려(글):
    if 글 not in 알림:
        알림.append(글)


# ---------------------------------------------------------------- 규격 사전
def _사전():
    """규격.json과 규격/*.json 전체를 합쳐 {이름: 값}으로 읽는다."""
    표 = {}
    파일 = [ROOT / "규격.json"] + sorted((ROOT / "규격").glob("*.json"))
    for 경로 in 파일:
        try:
            for 이름, 값 in json.loads(경로.read_text(encoding="utf-8")).items():
                if not 이름.startswith("_") and isinstance(값, dict):
                    표.setdefault(이름, 값)
        except Exception as 오류:
            _알려(f"규격 파일 {경로.name}을 읽지 못했습니다({오류}).")
    return 표


def _찾기(규격, 칸):
    """'M4' → 'M4 나사' 항목에서 칸 값을 찾는다. 없으면 None(알림 남김)."""
    표 = _사전()
    키 = next((k for k in 표 if k == 규격 or k.startswith(규격 + " ")), None)
    if 키 is None:
        _알려(f"'{규격}': {사전없음}.")
        return None
    값 = 표[키].get(칸)
    if not isinstance(값, (int, float)):
        _알려(f"'{규격}'의 '{칸}': {사전없음}.")
        return None
    return float(값)


def 통과구멍(규격):
    """나사가 지나가는 구멍 지름(mm). 없으면 None."""
    지름 = _찾기(규격, "통과 구멍")
    return None if 지름 is None else {"지름": 지름}


def 탭구멍(규격):
    """나사산을 직접 내는 밑구멍 지름(mm). 없으면 None."""
    지름 = _찾기(규격, "나사산 낼 구멍")
    return None if 지름 is None else {"지름": 지름}


def 인서트구멍(규격):
    """열 인서트 너트 구멍. 사전에 제품마다 달라 치수가 없어서 보통 None."""
    표 = _사전()
    값 = next((v for k, v in 표.items() if "인서트" in k and 규격 in k and "구멍 지름" in v), None)
    if 값 is None:
        _알려(f"'{규격}' 인서트 구멍: {사전없음}. 판매처 권장 구멍 지름을 알려 주세요.")
        return None
    return {"지름": float(값["구멍 지름"])}


def 너트자리(규격):
    """육각 너트가 들어갈 자리: 맞변(마주 보는 면 사이)과 두께. 없으면 None."""
    맞변, 두께 = _찾기(규격, "너트 맞변"), _찾기(규격, "너트 두께")
    return None if 맞변 is None or 두께 is None else {"맞변": 맞변, "두께": 두께}


# ---------------------------------------------------------------- 면 위에 공구 놓기
def _놓기(공구, 모양, 면, x, y):
    """공구는 원점에서 -Z 쪽이 물건 속이 되게 만든다. 면(위·아래·앞·뒤·왼쪽·오른쪽)의 가운데+(x,y)에 옮긴다."""
    b = 모양.bounding_box()
    cx, cy, cz = (b.min.X + b.max.X) / 2, (b.min.Y + b.max.Y) / 2, (b.min.Z + b.max.Z) / 2
    if 면 == "위":
        return Pos(cx + x, cy + y, b.max.Z) * 공구
    if 면 == "아래":
        return Pos(cx + x, cy + y, b.min.Z) * (Rot(180, 0, 0) * 공구)
    if 면 == "앞":
        return Pos(cx + x, b.min.Y, cz + y) * (Rot(90, 0, 0) * 공구)
    if 면 == "뒤":
        # 뒤에서 봤을 때 글자가 바로 서게(위가 +Z) 놓는다
        return Plane(origin=(cx + x, b.max.Y, cz + y), x_dir=(-1, 0, 0), z_dir=(0, 1, 0)).location * 공구
    if 면 == "왼쪽":
        return Plane(origin=(b.min.X, cy + x, cz + y), x_dir=(0, -1, 0), z_dir=(-1, 0, 0)).location * 공구
    if 면 == "오른쪽":
        return Plane(origin=(b.max.X, cy + x, cz + y), x_dir=(0, 1, 0), z_dir=(1, 0, 0)).location * 공구
    raise ValueError(f"면은 위·아래·앞·뒤·왼쪽·오른쪽 중 하나여야 합니다('{면}').")


def _축길이(모양, 면):
    s = 모양.bounding_box().size
    return s.Z if 면 in ("위", "아래") else s.X if 면 in ("왼쪽", "오른쪽") else s.Y


def _잘못됨(결과):
    """결과 모양이 깨졌거나 비었는지."""
    try:
        유효 = 결과.is_valid() if callable(결과.is_valid) else 결과.is_valid
        return (not 유효) or 결과.volume <= 0
    except Exception:
        return True


# ---------------------------------------------------------------- 글자
def 글자(모양, 문구, 크기=8, 깊이=0.6, 면="위", 위치=(0, 0), 돋움=False, 글꼴=None):
    """면에 글자를 새긴다(돋움=True면 튀어나오게). 실패하면 원래 모양."""
    try:
        if 크기 < 5:
            _알려(f"글자 크기 {크기}mm: 5mm보다 작으면 뭉개져 안 읽힐 수 있습니다.")
        if 깊이 < 0.4:
            _알려(f"글자 깊이 {깊이}mm: 0.4mm보다 얕으면 출력에서 안 보일 수 있습니다.")
        글꼴 = str(글꼴 or 기본글꼴)
        if Path(글꼴).exists():
            쓰기 = {"font_path": 글꼴}
        else:
            _알려(f"글꼴 파일 '{글꼴}'이 없어 기본 글꼴을 씁니다. 한글이 안 나올 수 있으니 글꼴 파일 경로를 확인하세요.")
            쓰기 = {"font": "Malgun Gothic"}
        평면 = Text(문구, font_size=크기, **쓰기)
        if 평면.area <= 0:
            _알려(f"'{문구}': 글꼴에 글자가 없어 새기지 못했습니다. 다른 글꼴을 쓰세요.")
            return 모양
        _알려("글꼴 사용권(상업 사용·재배포)은 사용자가 글꼴 제공처에서 직접 확인하세요.")
        if 돋움:
            공구 = Pos(0, 0, -0.01) * extrude(평면, 깊이 + 0.01)  # 면에서 바깥쪽
        else:
            공구 = Pos(0, 0, -깊이) * extrude(평면, 깊이 + 0.2)   # 면에서 안쪽(+살짝 밖)
        공구 = _놓기(공구, 모양, 면, 위치[0], 위치[1])
        결과 = (모양 + 공구) if 돋움 else (모양 - 공구)
        if _잘못됨(결과):
            _알려("글자를 넣었더니 모양이 깨져 글자 없이 둡니다.")
            return 모양
        return 결과
    except Exception as 오류:
        _알려(f"글자 새기기 실패({오류}). 글자 없이 둡니다.")
        return 모양


# ---------------------------------------------------------------- 구멍
def 구멍뚫기(모양, 규격, 종류="통과", 위치=[(0, 0)], 깊이=None, 면="위", 여유=0.3):
    """규격 나사 구멍을 위치마다 뚫는다. 종류: 통과·탭·인서트·너트·머리(볼트 머리 자리).
    위치는 면 가운데 기준 (x, y). 깊이를 안 주면 통과는 끝까지. 여유는 출력 때 줄어드는 몫(mm).
    사전에 없으면 원래 모양 + 알림."""
    try:
        육각 = False
        if 종류 == "통과":
            치수 = 통과구멍(규격)
            지름 = None if 치수 is None else 치수["지름"] + 여유
            깊이 = 깊이 or _축길이(모양, 면) + 1
        elif 종류 == "탭":
            치수 = 탭구멍(규격)
            지름 = None if 치수 is None else 치수["지름"]
            깊이 = 깊이 or 10
        elif 종류 == "인서트":
            치수 = 인서트구멍(규격)
            지름 = None if 치수 is None else 치수["지름"]
            깊이 = 깊이 or 6
        elif 종류 == "너트":
            치수 = 너트자리(규격)
            지름 = None if 치수 is None else 치수["맞변"] + 여유
            깊이 = 깊이 or (None if 치수 is None else 치수["두께"])
            육각 = True
        elif 종류 == "머리":
            머리 = _찾기(규격, "머리 지름(육각 구멍 볼트)")
            높이 = _찾기(규격, "머리 높이")
            지름 = None if 머리 is None or 높이 is None else 머리 + 여유
            깊이 = 깊이 or 높이
        else:
            _알려(f"구멍 종류 '{종류}'를 모릅니다(통과·탭·인서트·너트·머리).")
            return 모양
        if 지름 is None or not 깊이:
            return 모양  # 이유는 이미 알림에 있음
        결과 = 모양
        for x, y in 위치:
            if 육각:
                공구 = Pos(0, 0, -깊이) * extrude(RegularPolygon(지름 / math.sqrt(3), 6), 깊이 + 0.2)
            else:
                공구 = Pos(0, 0, -깊이 + (깊이 + 0.2) / 2) * Cylinder(지름 / 2, 깊이 + 0.2)
            결과 = 결과 - _놓기(공구, 모양, 면, x, y)
        if _잘못됨(결과):
            _알려(f"{규격} 구멍을 뚫었더니 모양이 깨져 뚫지 않고 둡니다.")
            return 모양
        return 결과
    except Exception as 오류:
        _알려(f"{규격} 구멍 뚫기 실패({오류}). 구멍 없이 둡니다.")
        return 모양


# ---------------------------------------------------------------- 모서리
def _다듬기(함수, 이름, 모양, 값, 모서리):
    """값을 절반씩 줄여 3번까지 다시 해 보고, 안 되면 원래 모양."""
    try:
        선택 = 모서리 if 모서리 is not None else 모양.edges()
        현재 = float(값)
        for 번 in range(4):
            try:
                결과 = 함수(선택, 현재)
                if not _잘못됨(결과):
                    if 번:
                        _알려(f"{이름} {값}mm가 안 돼서 {현재:g}mm로 줄였습니다.")
                    return 결과
            except Exception:
                pass
            현재 /= 2
        _알려(f"{이름}에 실패했습니다(값을 {값}mm에서 {값 / 8:g}mm까지 줄여도 실패). 원래 모양으로 둡니다.")
    except Exception as 오류:
        _알려(f"{이름} 실패({오류}). 원래 모양으로 둡니다.")
    return 모양


def 둥글게(모양, 반지름, 모서리=None):
    """모서리를 둥글린다. 모서리를 안 주면 전부."""
    return _다듬기(lambda e, r: fillet(e, r), "둥글게 처리", 모양, 반지름, 모서리)


def 깎기(모양, 길이, 모서리=None):
    """모서리를 비스듬히 깎는다."""
    return _다듬기(lambda e, r: chamfer(e, r), "모서리 깎기", 모양, 길이, 모서리)


# ---------------------------------------------------------------- 나누기
나누기핀 = []  # 마지막 나누기에서 만든 핀 목록(따로 뽑는 용)


def 나누기(모양, 판=기본판, 핀지름=5, 핀길이=10, 틈=0.3):
    """판보다 큰 축을 같은 길이로 잘라 조각 list를 돌려준다. 자른 면마다 핀 구멍 2개(양쪽)를 내고
    따로 뽑을 핀은 `나누기핀`에 쌓는다(핀 지름 그대로, 구멍은 지름+틈). 판에 들어가면 [모양]."""
    나누기핀.clear()
    try:
        b = 모양.bounding_box()
        최소 = [b.min.X, b.min.Y, b.min.Z]
        크기 = [b.size.X, b.size.Y, b.size.Z]
        개수 = [max(1, math.ceil(크기[i] / 판[i] - 1e-9)) for i in range(3)]
        if sum(n - 1 for n in 개수) == 0:
            return [모양]
        칸 = [크기[i] / 개수[i] for i in range(3)]
        한쪽 = 핀길이 / 2 + 0.5   # 구멍 깊이(핀 반쪽 + 여유)
        구멍지름 = 핀지름 + 틈

        def 칸상자(i, j, k):
            중심 = [최소[a] + 칸[a] * (n + 0.5) for a, n in enumerate((i, j, k))]
            return Pos(*중심) * Box(*칸)

        조각 = {}
        for i in range(개수[0]):
            for j in range(개수[1]):
                for k in range(개수[2]):
                    조각[(i, j, k)] = 모양 & 칸상자(i, j, k)
        # 이웃한 두 칸 사이마다 핀 구멍
        for 칸번호 in list(조각):
            for 축 in range(3):
                다음 = list(칸번호)
                다음[축] += 1
                다음 = tuple(다음)
                if 다음 not in 조각:
                    continue
                평면 = 최소[축] + 칸[축] * (칸번호[축] + 1)
                다른 = [a for a in range(3) if a != 축]
                긴 = max(다른, key=lambda a: 칸[a])
                짧 = next(a for a in 다른 if a != 긴)
                중심점 = []
                for 비율 in (0.25, 0.75):
                    p = [0.0, 0.0, 0.0]
                    p[축] = 평면
                    p[긴] = 최소[긴] + 칸[긴] * (칸번호[긴] + 비율)
                    p[짧] = 최소[짧] + 칸[짧] * (칸번호[짧] + 0.5)
                    중심점.append(p)
                for p in 중심점:
                    방향 = [0, 0, 0]
                    방향[축] = 1
                    회전 = {0: Rot(0, 90, 0), 1: Rot(-90, 0, 0), 2: Rot(0, 0, 0)}[축]
                    통 = Cylinder(구멍지름 / 2, 한쪽 * 2)  # 평면에 걸쳐 양쪽 한쪽씩
                    통 = Pos(*p) * (회전 * 통)
                    # 핀이 들어갈 만큼 양쪽에 재료가 있는지 확인
                    양쪽 = [(조각[칸번호] & 통).volume, (조각[다음] & 통).volume]
                    if min(양쪽) < 통.volume * 0.4:
                        _알려("나눈 면에 핀을 넣을 재료가 모자란 자리가 있어 그 핀은 뺐습니다.")
                        continue
                    조각[칸번호] = 조각[칸번호] - 통
                    조각[다음] = 조각[다음] - 통
                    나누기핀.append(Cylinder(핀지름 / 2, 핀길이))
        목록 = [v for v in 조각.values() if v.volume > 0.001]
        _알려(f"{len(목록)}조각으로 나눴습니다(핀 {len(나누기핀)}개, 핀 지름 {핀지름}mm·길이 {핀길이}mm, "
            f"구멍은 틈 {틈}mm). 핀은 따로 뽑아 끼우세요.")
        return 목록
    except Exception as 오류:
        _알려(f"나누기 실패({오류}). 나누지 않고 한 덩어리로 둡니다.")
        return [모양]


# ---------------------------------------------------------------- 윤곽
def 윤곽세우기(파일, 두께):
    """SVG·DXF의 닫힌 선(사각형·원·닫힌 폴리라인)을 두께만큼 세운다. 안쪽 도형은 구멍이 된다.
    SVG는 1단위=1mm로 읽는다. 실패하면 None."""
    try:
        경로 = Path(파일)
        종류 = 경로.suffix.lower()
        if 종류 == ".svg":
            with tempfile.TemporaryDirectory() as 임시:  # 엔진이 한글 경로를 못 읽음
                복사 = Path(임시) / "in.svg"
                shutil.copy(경로, 복사)
                면들 = [f for f in import_svg(str(복사)) if isinstance(f, Face)]
        elif 종류 == ".dxf":
            import ezdxf
            문서 = ezdxf.readfile(str(경로))
            면들 = []
            for e in 문서.modelspace():
                if e.dxftype() == "CIRCLE":
                    면들.append(Pos(e.dxf.center.x, e.dxf.center.y, 0) * Face(Wire.make_circle(e.dxf.radius, Plane.XY)))
                elif e.dxftype() == "LWPOLYLINE" and e.closed:
                    if any(abs(p[4]) > 1e-9 for p in e.get_points()):
                        _알려("DXF 폴리라인의 호(곡선)는 직선으로 근사하지 못해 건너뜁니다.")
                        continue
                    점 = [Vector(p[0], p[1], 0) for p in e.get_points()]
                    면들.append(Face(Wire.make_polygon(점, close=True)))
        else:
            _알려("윤곽은 .svg 또는 .dxf만 읽습니다.")
            return None
        if not 면들:
            _알려(f"{경로.name}: 닫힌 선을 못 찾았습니다(열린 선·곡선 경로는 못 읽습니다).")
            return None
        입체 = sorted(((f.area, extrude(f, 두께)) for f in 면들), key=lambda t: -t[0])
        결과 = None
        for 순서, (넓이, s) in enumerate(입체):
            점 = s.center() + Vector(0, 0, 0)
            안쪽 = sum(1 for _, t in 입체[:순서] if t.is_inside(점))
            if 안쪽 % 2 == 0:
                결과 = s if 결과 is None else 결과 + s
            else:
                결과 = 결과 - s
        return 결과
    except Exception as 오류:
        _알려(f"윤곽 세우기 실패({오류}).")
        return None


# ---------------------------------------------------------------- 모형 치수
def 모형치수(실제mm, 축척, 최소=1.2):
    """실제 치수를 축척(100 또는 1/100)으로 줄인 값. 최소보다 얇아지면 최소로 올리고 알린다."""
    비율 = 축척 if 축척 < 1 else 1 / 축척
    값 = 실제mm * 비율
    if 값 < 최소:
        _알려(f"실제 {실제mm:g}mm → 1:{round(1 / 비율):g} 모형 {값:.2f}mm → {최소:g}mm로 보강(출력에 필요한 최소 두께).")
        return 최소
    return 값


# ---------------------------------------------------------------- 주차 배치
def 주차배치(대지가로, 대지세로, 칸폭=None, 칸길이=None, 차로=6000, 가로지르는차로=2):
    """네모 대지(실제 mm)에 직각 주차 칸을 채운 배치. model.py의 plan()이 이것을 돌려주면 build 때 배치도가 나온다.
    칸 치수는 규격 사전 '주차칸 일반형'에서 읽는다. 차로 6000은 흔한 값(현행 조문 확인). 왼쪽 아래가 (0, 0)."""
    칸폭 = 칸폭 or _찾기("주차칸", "일반형 폭")
    칸길이 = 칸길이 or _찾기("주차칸", "일반형 길이")
    결과 = {"종류": "주차장", "대지": (대지가로, 대지세로), "칸폭": 칸폭, "칸길이": 칸길이, "차로": 차로,
          "묶음": [], "차로들": [], "줄수": 0, "한줄칸수": 0, "대수": 0}
    if 칸폭 and 칸길이:
        모듈 = 2 * 칸길이 + 차로  # 줄 + 차로 + 줄

        def 짜기(차로먼저):  # 아래부터 쌓는다. 모든 줄은 차로 하나와 맞닿는다
            줄, 가로차로, y = [], [], 0
            if 차로먼저:  # 차로, (줄·줄·차로)…, 맨 위 한 줄
                가로차로.append(0)
                y = 차로
                while y + 모듈 + 칸길이 <= 대지세로:
                    줄 += [y, y + 칸길이]
                    가로차로.append(y + 2 * 칸길이)
                    y += 모듈
                if y + 칸길이 <= 대지세로:
                    줄.append(y)
            else:  # (줄·차로·줄)…, 남으면 줄·차로
                while y + 모듈 <= 대지세로:
                    줄 += [y, y + 칸길이 + 차로]
                    가로차로.append(y + 칸길이)
                    y += 모듈
                if y + 칸길이 + 차로 <= 대지세로:
                    줄.append(y)
                    가로차로.append(y + 칸길이)
            return 줄, 가로차로

        줄, 가로차로 = max(짜기(True), 짜기(False), key=lambda 안: len(안[0]))  # 줄이 많은 쪽, 같으면 차로 먼저
        구간수 = 가로지르는차로 + 1
        구간길이 = (대지가로 - (구간수 + 1) * 차로) / 구간수
        칸수 = int(구간길이 // 칸폭) if 구간길이 > 0 else 0
        if not 줄 or 칸수 < 1:
            _알려(f"주차 배치: 대지 {대지가로 / 1000:g}m × {대지세로 / 1000:g}m가 작아 칸을 놓지 못했습니다(0대).")
        else:
            여유 = (구간길이 - 칸수 * 칸폭) / 2
            시작 = [차로 + i * (구간길이 + 차로) for i in range(구간수)]
            결과["차로들"] = [(0, y, 대지가로, 차로) for y in 가로차로]
            결과["차로들"] += [(x - 차로, 0, 차로, 대지세로) for x in 시작 + [대지가로]]
            결과["묶음"] = [(x + 여유, 아래, 칸폭, 칸길이, 칸수) for 아래 in 줄 for x in 시작]
            결과.update({"줄수": len(줄), "한줄칸수": 구간수 * 칸수, "대수": len(줄) * 구간수 * 칸수})
    결과["제목"] = f"주차장 배치도 (참고용) — 약 {결과['대수']:,}대"
    결과["설명"] = (f"대지 {대지가로 / 1000:g}m × {대지세로 / 1000:g}m (약 {대지가로 * 대지세로 / 1e6:,.0f}㎡) · "
                + (f"주차칸 {칸폭 / 1000:g}×{칸길이 / 1000:g}m · " if 칸폭 and 칸길이 else "")
                + f"차로 {차로 / 1000:g}m · {결과['줄수']}줄 × 한 줄 {결과['한줄칸수']}칸")
    return 결과


# ---------------------------------------------------------------- 주차 설계(형식·칸 종류·다각형 대지)
주차형식 = {90: "직각", 0: "평행", 60: "60도 대향", 45: "45도 대향"}  # 각도 → 규격 사전 '주차장 차로 너비'의 이름
칸종류 = ("일반형", "확장형", "경형", "장애인 전용")


def _가로구간(윤곽, y):
    """높이 y의 수평선이 다각형 안을 지나는 x 구간들."""
    xs = sorted(x1 + (y - y1) * (x2 - x1) / (y2 - y1)
                for (x1, y1), (x2, y2) in zip(윤곽, 윤곽[1:] + 윤곽[:1]) if (y1 > y) != (y2 > y))
    return [(xs[i], xs[i + 1]) for i in range(0, len(xs) - 1, 2)]


def _구간곱(가, 나):
    return [(max(a, c), min(b, d)) for a, b in 가 for c, d in 나 if min(b, d) > max(a, c)]


def _띠구간(윤곽, y0, y1, 틈=0.5):
    """y0~y1 띠 전체가 다각형 안에 드는 x 구간들(꼭짓점 높이마다 잘라 본다)."""
    높이 = [y0 + 틈, y1 - 틈] + [h for _, y in 윤곽 if y0 < y < y1 for h in (y - 틈, y + 틈) if y0 < h < y1]
    구간 = _가로구간(윤곽, 높이[0])
    for y in 높이[1:]:
        구간 = _구간곱(구간, _가로구간(윤곽, y))
    return 구간


def _점안(점, 윤곽):
    x, y = 점
    안 = False
    for (x1, y1), (x2, y2) in zip(윤곽, 윤곽[1:] + 윤곽[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            안 = not 안
    return 안


def _가로지름(p, q, r, s):
    """선분 pq와 rs가 서로 엇갈려 지나는지(끝점 맞닿음 제외)."""
    방향 = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2, d3, d4 = 방향(r, s, p), 방향(r, s, q), 방향(p, q, r), 방향(p, q, s)
    return d1 * d2 < 0 and d3 * d4 < 0


def 칸이안에(꼭짓점, 윤곽, 여유=1.0):
    """네 꼭짓점 칸(볼록 사각형)이 다각형 안에 모두 드는지. 경계에 맞닿은 것은 안으로 친다."""
    cx, cy = sum(p[0] for p in 꼭짓점) / 4, sum(p[1] for p in 꼭짓점) / 4
    줄인 = [(x + (cx - x) * 여유 / max(math.hypot(cx - x, cy - y), 1e-9), y + (cy - y) * 여유 / max(math.hypot(cx - x, cy - y), 1e-9)) for x, y in 꼭짓점]
    if not all(_점안(p, 윤곽) for p in 줄인):
        return False
    x0, x1 = min(p[0] for p in 줄인), max(p[0] for p in 줄인)
    y0, y1 = min(p[1] for p in 줄인), max(p[1] for p in 줄인)
    for a, b in zip(윤곽, 윤곽[1:] + 윤곽[:1]):
        if max(a[0], b[0]) < x0 or min(a[0], b[0]) > x1 or max(a[1], b[1]) < y0 or min(a[1], b[1]) > y1:
            continue
        if _점안(a, 줄인) or any(_가로지름(a, b, p, q) for p, q in zip(줄인, 줄인[1:] + 줄인[:1])):
            return False
    return True


def 다각형넓이(윤곽):
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(윤곽, 윤곽[1:] + 윤곽[:1]))) / 2


def 대지윤곽(파일, 단위=None):
    """DXF에서 가장 넓은 닫힌 선을 대지 윤곽 [(x, y) mm]으로 읽는다. 왼쪽 아래를 (0, 0)으로 옮긴다. 못 읽으면 None."""
    try:
        import ezdxf
        경로 = Path(파일)
        with tempfile.TemporaryDirectory() as 임시:  # 한글 경로 대비
            shutil.copy(경로, Path(임시) / "x.dxf")
            doc = ezdxf.readfile(str(Path(임시) / "x.dxf"))
        배율 = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "인치": 25.4, "피트": 304.8}.get(단위) if 단위 else None
        배율 = 배율 or {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}.get(doc.header.get("$INSUNITS", 0))
        닫힌 = []
        for e in doc.modelspace():
            if e.dxftype() == "LWPOLYLINE" and e.closed:
                닫힌.append([(p[0], p[1]) for p in e.get_points()])
            elif e.dxftype() == "POLYLINE" and e.is_closed:
                닫힌.append([(v.dxf.location[0], v.dxf.location[1]) for v in e.vertices])
        닫힌 = [점 for 점 in 닫힌 if len(점) >= 3 and 다각형넓이(점) > 0]
        if not 닫힌:
            _알려(f"대지 윤곽: {경로.name}에 닫힌 선이 없습니다. 캐드에서 대지 경계를 닫힌 폴리선으로 그려 주세요.")
            return None
        점들 = max(닫힌, key=다각형넓이)
        if 배율 is None:
            크기 = max(max(p[0] for p in 점들) - min(p[0] for p in 점들), max(p[1] for p in 점들) - min(p[1] for p in 점들))
            배율 = 1000.0 if 크기 < 5000 else 1.0
            _알려(f"대지 윤곽: {경로.name}에 단위가 없어 {'m' if 배율 == 1000 else 'mm'}로 봤습니다. 다르면 단위를 알려 주세요.")
        x0, y0 = min(p[0] for p in 점들), min(p[1] for p in 점들)
        return [((x - x0) * 배율, (y - y0) * 배율) for x, y in 점들]
    except Exception as 오류:
        _알려(f"대지 윤곽: DXF를 읽지 못했습니다({type(오류).__name__}).")
        return None


def _칸치수(각도):
    """{종류: (폭, 길이)} — 규격 사전에서만 읽는다. 평행은 일반형·경형만 표에 있다."""
    표 = "평행 주차칸" if 각도 == 0 else "주차칸"
    치수 = {}
    for 종류 in (("일반형", "경형") if 각도 == 0 else 칸종류):
        폭, 길이 = _찾기(표, f"{종류} 폭"), _찾기(표, f"{종류} 길이")
        if 폭 and 길이:
            치수[종류] = (폭, 길이)
    return 치수


def _줄쌓기(세로, 깊이, 차로, 차로먼저):
    """아래부터 [(줄 아래 y, 차로가 '아래'/'위')], [차로 y]. 모든 줄은 차로 하나와 맞닿는다(주차배치와 같은 순서)."""
    줄, 차로y, y = [], [], 0
    모듈 = 2 * 깊이 + 차로
    if 차로먼저:
        차로y.append(0)
        y = 차로
        while y + 모듈 + 깊이 <= 세로:
            줄 += [(y, "아래"), (y + 깊이, "위")]
            차로y.append(y + 2 * 깊이)
            y += 모듈
        if y + 깊이 <= 세로:
            줄.append((y, "아래"))
    else:
        while y + 모듈 <= 세로:
            줄 += [(y, "위"), (y + 깊이 + 차로, "아래")]
            차로y.append(y + 깊이)
            y += 모듈
        if y + 깊이 + 차로 <= 세로:
            줄.append((y, "위"))
            차로y.append(y + 깊이)
    return 줄, 차로y


def _채우기(윤곽, 가로, 세로, 각도, 치수, 비율, 차로, 구간수, 차로먼저):
    """한 방향(줄이 x를 따라 놓임)으로 칸을 채운다."""
    θ = math.radians(각도)
    sn, cs = math.sin(θ), math.cos(θ)
    쓰는 = [t for t in 칸종류 if t in 치수 and (t == "일반형" or 비율.get(t, 0) > 0)]
    if 각도 == 90:
        깊이칸, 간격 = (lambda w, l: l), (lambda w, l: w)
    elif 각도 == 0:
        깊이칸, 간격 = (lambda w, l: w), (lambda w, l: l)
    else:
        깊이칸, 간격 = (lambda w, l: l * sn + w * cs), (lambda w, l: w / sn)
    깊이 = max(깊이칸(*치수[t]) for t in 쓰는)
    줄, 차로y = _줄쌓기(세로, 깊이, 차로, 차로먼저)
    구간길이 = (가로 - (구간수 + 1) * 차로) / 구간수
    if not 줄 or 구간길이 <= 0:
        return None
    시작 = [차로 + i * (구간길이 + 차로) for i in range(구간수)]
    수 = {t: 0 for t in 칸종류}
    칸들, 줄칸수 = [], []

    def 고르기():
        총 = sum(수.values()) + 1
        for t in ("장애인 전용", "확장형", "경형"):
            if t in 쓰는 and t != "일반형" and 수[t] < math.ceil(비율[t] / 100 * 총 - 1e-9):
                return t
        return "일반형"

    def 놓기(x, 종류, 아래, 위쪽):  # x = 칸 왼쪽 끝(사선은 칸의 맨 왼쪽 점)
        w, l = 치수[종류]
        if 각도 == 90:
            점 = [(x, 0), (x + w, 0), (x + w, l), (x, l)]
        elif 각도 == 0:
            점 = [(x, 0), (x + l, 0), (x + l, w), (x, w)]
        else:
            p0 = x + w * sn
            점 = [(p0, 0), (p0 + l * cs, l * sn), (p0 + l * cs - w * sn, l * sn + w * cs), (p0 - w * sn, w * cs)]
        return [(px, 아래 + 깊이 - py if 위쪽 else 아래 + py) for px, py in 점]

    def 폭(종류):  # 줄 방향으로 차지하는 길이(사선은 첫 칸 기준 전체 길이)
        w, l = 치수[종류]
        return w if 각도 == 90 else l if 각도 == 0 else w * sn + l * cs

    for 아래, 차로쪽 in 줄:
        띠 = (아래 - 차로, 아래 + 깊이) if 차로쪽 == "아래" else (아래, 아래 + 깊이 + 차로)
        구간들 = _띠구간(윤곽, max(띠[0], 0), min(띠[1], 세로))
        한줄 = 0
        for a, b in [(max(a, s) + 1, min(b, s + 구간길이) - 1) for s in 시작 for a, b in 구간들]:
            if b - a <= 0:
                continue
            놓인, x, 끝 = [], a, a  # x = 다음 칸이 시작할 자리(사선은 앞 칸과 맞닿는 간격으로 민다)
            while True:
                원함 = 고르기()
                후보 = [원함] + [t for t in sorted(쓰는, key=폭) if t != 원함]
                if 원함 != "일반형":
                    후보 = [원함, "일반형"] + [t for t in 후보[1:] if t != "일반형"]
                골라 = None
                for t in 후보:
                    w, l = 치수[t]
                    왼 = x if not 놓인 or 각도 in (0, 90) else 놓인[-1][1] + w / sn - w * sn
                    if 왼 + 폭(t) <= b:
                        골라 = (t, 왼)
                        break
                if not 골라:
                    break
                t, 왼 = 골라
                w, l = 치수[t]
                p0 = 왼 + (w * sn if 각도 not in (0, 90) else 0)  # 사선 칸의 차로 쪽 기준점
                놓인.append((t, p0 if 각도 not in (0, 90) else 왼))
                수[t] += 1
                x = 왼 + 간격(w, l)
                끝 = 왼 + 폭(t)
            여유 = (b - 끝) / 2
            for t, 기준 in 놓인:
                왼 = 기준 - 치수[t][0] * sn if 각도 not in (0, 90) else 기준
                칸들.append((t, 놓기(왼 + 여유, t, 아래, 차로쪽 == "위")))
            한줄 += len(놓인)
        if 한줄:
            줄칸수.append(한줄)
    차로들 = [(0, y, 가로, 차로) for y in 차로y] + [(x - 차로, 0, 차로, 세로) for x in 시작 + [가로]]
    return {"칸들": 칸들, "차로들": 차로들, "줄수": len(줄칸수), "한줄칸수": max(줄칸수 or [0]), "대수": len(칸들),
            "종류별": {t: n for t, n in 수.items() if n}, "깊이": 깊이}


def 주차설계(대지, 각도=90, 확장형=0, 경형=0, 장애인=0, 차로=None, 출입구=2, 가로지르는차로=None, 방향="자동"):
    """주차 칸 채우기(참고용). 대지 = (가로, 세로) mm 또는 다각형 [(x, y), …] mm.
    각도 90=직각, 0=평행, 60·45=사선(대향). 확장형·경형·장애인은 대수에 대한 %(장애인은 '장애인 전용' 칸).
    칸 치수·차로 너비는 규격 사전(주차장법 시행규칙 제3조·제6조, 현행 조문 확인)에서만 읽는다.
    차로=None이면 법 최소 너비, 출입구 1이면 '출입구 1개' 너비. 가로지르는차로=None이면 줄 길이 100m마다 하나.
    방향 '자동'은 줄을 가로·세로로 놓아 보고 많이 들어가는 쪽. 결과는 주차배치()와 같은 키 + 칸들·종류별·윤곽."""
    다각형 = not (isinstance(대지, (tuple, list)) and len(대지) == 2 and all(isinstance(v, (int, float)) for v in 대지))
    if 다각형:
        점들 = [(float(x), float(y)) for x, y in 대지]
        if len(점들) > 1 and 점들[0] == 점들[-1]:
            점들 = 점들[:-1]
        x0, y0 = min(p[0] for p in 점들), min(p[1] for p in 점들)
        윤곽 = [(x - x0, y - y0) for x, y in 점들]
    else:
        윤곽 = [(0.0, 0.0), (float(대지[0]), 0.0), (float(대지[0]), float(대지[1])), (0.0, float(대지[1]))]
    가로, 세로 = max(p[0] for p in 윤곽), max(p[1] for p in 윤곽)
    넓이 = 다각형넓이(윤곽) if len(윤곽) >= 3 else 0
    각도 = int(각도)
    형식 = 주차형식.get(각도)
    결과 = {"종류": "주차장", "대지": (가로, 세로), "윤곽": 윤곽 if 다각형 else None, "넓이": 넓이, "방식": 형식 or f"{각도}도",
          "각도": 각도, "출입구": 출입구, "묶음": [], "칸들": [], "차로들": [], "줄수": 0, "한줄칸수": 0, "대수": 0, "종류별": {},
          "칸": {}, "칸폭": None, "칸길이": None, "차로": 차로, "줄방향": None, "가로지르는차로": 가로지르는차로}
    비율 = {"확장형": 확장형 or 0, "경형": 경형 or 0, "장애인 전용": 장애인 or 0}
    if 형식 is None:
        _알려(f"주차 설계: {각도}도 주차는 아직 지원하지 않음(직각 90·평행 0·60·45만).")
    elif 넓이 <= 0:
        _알려("주차 설계: 대지 윤곽이 올바르지 않습니다(점 3개 이상, 넓이가 있어야 함).")
    elif sum(비율.values()) > 100:
        _알려("주차 설계: 칸 종류 비율 합이 100%를 넘습니다. 비율을 줄여 주세요.")
    else:
        치수 = _칸치수(각도)
        for t in ("확장형", "장애인 전용"):
            if 비율[t] > 0 and t not in 치수:
                _알려(f"주차 설계: 평행 주차의 {t} 칸 치수는 법 표에 없어 아직 지원하지 않음. {t} 없이 셌습니다.")
                비율[t] = 0
        법차로 = _찾기("주차장 차로 너비", f"{형식} 출입구 {'1개' if 출입구 == 1 else '2개 이상'}")
        if not 차로:
            차로 = 법차로
        elif 법차로 and 차로 < 법차로:
            _알려(f"주차 설계: 차로 {차로 / 1000:g}m는 법 최소 너비 {법차로 / 1000:g}m보다 좁습니다(현행 조문 확인).")
        if "일반형" in 치수 and 차로:
            결과.update({"칸": 치수, "칸폭": 치수["일반형"][0], "칸길이": 치수["일반형"][1], "차로": 차로})
            안들 = []
            for 줄방향 in (("가로", "세로") if 방향 == "자동" else (방향,)):
                뒤집기 = 줄방향 == "세로"
                판 = [(y, x) for x, y in 윤곽] if 뒤집기 else 윤곽
                길이 = 세로 if 뒤집기 else 가로
                구간수 = (int(가로지르는차로) if 가로지르는차로 is not None else max(0, round(길이 / 100000) - 1)) + 1
                for 차로먼저 in (True, False):
                    안 = _채우기(판, 길이, 가로 if 뒤집기 else 세로, 각도, 치수, 비율, 차로, 구간수, 차로먼저)
                    if 안:
                        if 뒤집기:
                            안["칸들"] = [(t, [(y, x) for x, y in 점]) for t, 점 in 안["칸들"]]
                            안["차로들"] = [(y, x, h, w) for x, y, w, h in 안["차로들"]]
                        안.update({"줄방향": 줄방향, "가로지르는차로": 구간수 - 1})
                        안들.append(안)
            if 안들:
                최선 = max(안들, key=lambda 안: 안["대수"])  # 같으면 앞의 것(가로, 차로 먼저)
                if 다각형:  # 안전 확인: 대지 밖으로 나간 칸은 뺀다
                    남은 = [(t, 점) for t, 점 in 최선["칸들"] if 칸이안에(점, 윤곽)]
                    if len(남은) < len(최선["칸들"]):
                        최선["칸들"] = 남은
                        최선["종류별"] = {t: n for t in 칸종류 if (n := sum(1 for s, _ in 남은 if s == t))}
                        최선["대수"] = len(남은)
                결과.update({k: v for k, v in 최선.items() if k != "깊이"})
        else:
            _알려("주차 설계: 규격 사전에서 칸 치수나 차로 너비를 찾지 못했습니다.")
        if 결과["대수"] == 0 and 형식:
            _알려(f"주차 설계: 대지 {가로 / 1000:g}m × {세로 / 1000:g}m가 작아 칸을 놓지 못했습니다(0대).")
        for t in ("확장형", "경형", "장애인 전용"):
            if 비율[t] > 0 and 결과["대수"] and 결과["종류별"].get(t, 0) < math.ceil(비율[t] / 100 * 결과["대수"] - 1e-9):
                _알려(f"주차 설계: {t}이 {결과['종류별'].get(t, 0)}대로 목표 {비율[t]:g}%보다 적습니다(자리가 모자람).")
    종류말 = " · ".join(f"{t} {n:,}" for t, n in 결과["종류별"].items())
    결과["제목"] = f"주차장 배치도 (참고용) — {결과['방식']} 주차 약 {결과['대수']:,}대"
    결과["설명"] = (f"대지 {가로 / 1000:g}m × {세로 / 1000:g}m{' 안 다각형' if 다각형 else ''} (약 {넓이 / 1e6:,.0f}㎡) · "
                + (f"차로 {결과['차로'] / 1000:g}m · " if 결과["차로"] else "")
                + f"{결과['줄수']}줄 · {종류말 or '0대'}")
    return 결과


# ---------------------------------------------------------------- 겹침 확인
def 겹침확인(부품들, 틈=0.3):
    """{"이름": 모양}에서 서로 파고든 쌍(겹친 부피)과 틈이 모자란 쌍(거리) 문장 list. 문제없으면 []."""
    결과 = []
    이름들 = list(부품들)
    for i, a in enumerate(이름들):
        for b in 이름들[i + 1:]:
            try:
                겹침 = (부품들[a] & 부품들[b])
                부피 = 겹침.volume if 겹침 is not None else 0
                if 부피 > 0.01:
                    결과.append(f"'{a}'와 '{b}'가 {부피:.1f} mm³ 파고들었습니다.")
                    continue
                거리 = 부품들[a].distance_to(부품들[b])
                if 거리 < 틈:
                    결과.append(f"'{a}'와 '{b}' 사이 틈이 {거리:.2f}mm로 {틈}mm보다 모자랍니다(끼워 맞춤이면 출력 뒤 안 움직일 수 있음).")
            except Exception as 오류:
                결과.append(f"'{a}'와 '{b}' 겹침을 확인하지 못했습니다({오류}).")
    return 결과


# ---------------------------------------------------------------- 돌아가는 나사산
나사간격 = {5: 0.8, 6: 1.0, 8: 1.25, 10: 1.5, 12: 1.75, 14: 2.0, 16: 2.0, 20: 2.5, 24: 3.0, 30: 3.5}  # 보통 나사 지름 → 피치(mm)


def _나사치수(규격, 피치):
    """'M8'·'M10x1.25'·숫자(지름) → (지름, 피치)."""
    글 = str(규격).strip().upper().replace("×", "X").lstrip("M")
    지름, _, 뒤 = 글.partition("X")
    지름 = float(지름)
    피치 = float(피치 or 뒤 or 나사간격.get(지름) or 0)
    if not 피치:  # 병뚜껑처럼 규격에 없는 굵기는 출력하기 좋은 굵은 산으로
        피치 = min(4.0, max(1.5, round(지름 / 10) / 2 + 1))
        _알려(f"지름 {지름:g}mm 나사산 간격을 {피치:g}mm로 정했습니다(보통 나사 표에 없는 굵기).")
    return 지름, 피치


def _비튼기둥(밖, 산높이, 피치, 길이):
    """나사는 가로로 자른 모양이 돌면서 올라가는 기둥이다. 그 단면을 두 바퀴씩 비틀어 올린 도막을 꿰매 하나로 만든다
    (골을 깎는 방식은 길이에 따라 자주 깨지고, 한 번에 길게 비틀면 느리다)."""
    뿌리 = 밖 - 산높이

    def 점(r, 바퀴):
        return Vector(r * math.cos(2 * math.pi * 바퀴), r * math.sin(2 * math.pi * 바퀴))

    def 비탈(u0, u1, r0, r1, n=12):
        return Edge.make_spline([점(r0 + (r1 - r0) * i / n, u0 + (u1 - u0) * i / n) for i in range(n + 1)])

    def 호(r, u0, u1):
        return Edge.make_three_point_arc(점(r, u0), 점(r, (u0 + u1) / 2), 점(r, u1))

    # 골 바닥과 산 꼭대기는 피치의 14%씩 납작하고, 그 사이는 약 30도 비탈
    단면 = Face(Wire([호(뿌리, -0.07, 0.07), 비탈(0.07, 0.43, 뿌리, 밖), 호(밖, 0.43, 0.57), 비탈(0.57, 0.93, 밖, 뿌리)]))

    def 도막(높이):
        면들 = Solid.extrude_linear_with_rotation(단면, (0, 0, 0), (0, 0, 높이), 360 * 높이 / 피치).faces()
        평면 = sorted((f for f in 면들 if f.geom_type == GeomType.PLANE), key=lambda f: f.center().Z)
        return [f for f in 면들 if f.geom_type != GeomType.PLANE], 평면[0], 평면[-1]

    한칸 = 2 * 피치
    수 = max(0, math.ceil(길이 / 한칸 - 1e-9) - 1)
    옆, 밑, 위 = 도막(길이 - 수 * 한칸)
    올림 = Pos(0, 0, 수 * 한칸)
    면들 = [올림 * f for f in 옆] + [올림 * 위]
    if 수:
        옆, 밑, _ = 도막(한칸)
        면들 += [Pos(0, 0, i * 한칸) * f for i in range(수) for f in 옆]
    return Solid(Shell(면들 + [밑]))


def 나사산(규격, 길이, 피치=None, 안쪽=False, 틈=0.2):
    """진짜로 돌아가는 오른나사 기둥(바닥이 z=0, 위로 길이만큼). 안쪽=True면 물건에서 뺄 '암나사 자리'로 틈만큼 크게 만든다.

    규격: "M8", "M10x1.25", 또는 지름 숫자(병뚜껑용 40 같은 값, 이때 피치를 같이 준다). 틈은 한쪽 면 기준.
    세워서(축이 위로) 뽑아야 산이 깨끗하다. M6보다 가늘면 산이 뭉개지니 인서트 너트를 권한다."""
    지름, 피치 = _나사치수(규격, 피치)
    if 지름 < 6:
        _알려(f"지름 {지름:g}mm 나사산: 6mm보다 가늘면 출력에서 산이 뭉개질 수 있습니다. 인서트 너트를 권합니다.")
    밖 = 지름 / 2 + (틈 if 안쪽 else 0.0)
    산높이 = 0.6134 * 피치
    몸 = _비튼기둥(밖, 산높이, 피치, 길이)
    if not 안쪽 and 길이 > 3 * 피치:  # 처음 물리기 쉽게 끝을 비스듬히
        둥근자리 = (Align.CENTER, Align.CENTER, Align.MIN)
        몸 = 몸 & (Cylinder(밖 + 0.01, 길이 - 산높이, align=둥근자리)
                 + Pos(0, 0, 길이 - 산높이) * Cone(밖 + 0.01, 밖 - 산높이, 산높이, align=둥근자리))
    if _잘못됨(몸) or len(몸.solids()) != 1 or not 0.9 < 몸.volume / (math.pi * (밖 - 산높이 / 2) ** 2 * 길이) < 1.1:
        raise ValueError(f"지름 {지름:g}mm, 간격 {피치:g}mm 나사산을 만들지 못했습니다. 길이나 간격을 조금 바꿔 보세요.")
    return 몸


def 나사구멍(모양, 규격, 위치=(0, 0), 깊이=None, 면="위", 피치=None, 틈=0.2):
    """면에 진짜 나사산이 있는 구멍을 판다(깊이를 안 주면 관통). 실패하면 원래 모양."""
    try:
        관통 = 깊이 is None
        깊 = _축길이(모양, 면) if 관통 else 깊이
        지름, 간격 = _나사치수(규격, 피치)
        둥근자리 = (Align.CENTER, Align.CENTER, Align.MIN)
        공구 = Pos(0, 0, -깊) * 나사산(지름, 깊, 간격, 안쪽=True, 틈=틈)
        넓힘 = 0.6 * 간격  # 입구를 비스듬히 넓혀 볼트가 쉽게 들어가게
        밖 = 지름 / 2 + 틈
        공구 = 공구 + Pos(0, 0, -넓힘) * Cone(밖 - 넓힘, 밖, 넓힘, align=둥근자리)
        결과 = 모양 - _놓기(공구, 모양, 면, *위치)
        if _잘못됨(결과):
            raise ValueError("구멍을 판 모양이 깨졌습니다")
        return 결과
    except Exception as 오류:
        _알려(f"나사산 구멍 {규격} 실패({오류}). 원래 모양을 그대로 씁니다.")
        return 모양


# ---------------------------------------------------------------- 구멍 고치기
def 구멍고치기(모양, 고칠것):
    """받은 파일의 구멍을 막거나 지름·자리를 바꾼다. holes 명령이 model.py에 적어 주는 목록을 그대로 쓴다.

    고칠것: [{"면": "윗면", "자리": (u, v), "지름": 5.0, "새지름": 6.0 | 0(막기), "새자리": (u, v)}]"""
    from 명령_건축 import HOLE_ENDS, HOLE_FACES, holes_of
    축 = {}
    for 이름, 두축, 긴축 in HOLE_FACES:
        for 면 in (이름, *HOLE_ENDS[긴축]):
            축[면] = 긴축
    자세 = {"z": lambda u, v, t: Pos(u, v, t), "y": lambda u, v, t: Pos(u, t, v) * Rot(90, 0, 0),
          "x": lambda u, v, t: Pos(t, u, v) * Rot(0, 90, 0)}

    def 기둥(긴축, u, v, 반지름, 아래, 위):
        return 자세[긴축](u, v, (아래 + 위) / 2) * Cylinder(반지름, 위 - 아래)

    for 일 in 고칠것:
        말 = f"{일['면']} ({일['자리'][0]:g}, {일['자리'][1]:g}) 지름 {일['지름']:g}mm 구멍"
        try:
            맞음 = [h for h in holes_of(모양) if h[0] == 일["면"] and abs(h[1] - 일["지름"]) < 0.06
                  and abs(h[2] - 일["자리"][0]) < 0.06 and abs(h[3] - 일["자리"][1]) < 0.06]
            if not 맞음:
                _알려(f"{말}을 찾지 못해 고치지 못했습니다(다른 치수가 바뀌어 자리가 옮겨졌을 수 있습니다).")
                continue
            긴축, 새지름 = 축[일["면"]], 일.get("새지름", 일["지름"])
            u, v = 일.get("새자리", 일["자리"])
            옮김 = (u, v) != tuple(일["자리"])
            새것 = 모양
            for h in 맞음:
                아래, 위 = h.구간
                if not h.온전:
                    _알려(f"{말}: 굽은 면에 뚫린 구멍이라 메운 끝이 매끈하지 않을 수 있습니다. 그림으로 확인하세요.")
                if 새지름 == 0 or 옮김 or 새지름 < h[1]:
                    새것 = 새것 + 기둥(긴축, h[2], h[3], h[1] / 2 + 0.01, 아래, 위)
                if 새지름:
                    끝 = (0.01 if h.관통 or h[0] in (HOLE_ENDS[긴축][0],) else 0, 0.01 if h.관통 or h[0] == HOLE_ENDS[긴축][1] else 0)
                    새것 = 새것 - 기둥(긴축, u, v, 새지름 / 2, 아래 - 끝[0], 위 + 끝[1])
            if _잘못됨(새것):
                raise ValueError("모양이 깨집니다")
            모양 = 새것
        except Exception as 오류:
            _알려(f"{말} 고치기 실패({오류}). 그 구멍은 그대로 둡니다.")
    return 모양


# ---------------------------------------------------------------- 말로 덧붙인 일(text·round·hollow 명령이 model.py에 적는다)
def 글자붙이기(모양, 문구, 면="앞", 크기=None, 깊이=0.6, 돋움=False, 자리=None):
    """평평한 자리를 스스로 찾아 글자를 넣는다. 크기·자리를 안 주면 들어가는 가장 큰 크기로. 안 되면 ValueError."""
    글꼴 = {"font_path": 기본글꼴} if Path(기본글꼴).exists() else {"font": "Malgun Gothic"}
    b = 모양.bounding_box()
    폭, 높 = {"위": (b.size.X, b.size.Y), "아래": (b.size.X, b.size.Y), "앞": (b.size.X, b.size.Z), "뒤": (b.size.X, b.size.Z),
            "왼쪽": (b.size.Y, b.size.Z), "오른쪽": (b.size.Y, b.size.Z)}.get(면) or _놓기(None, 모양, 면, 0, 0)
    기준 = Text(문구, font_size=10, **글꼴).bounding_box().size  # 크기 10일 때 글자 네모
    if 기준.X <= 0:
        raise ValueError(f"'{문구}'은(는) 글꼴에 없는 글자라 넣지 못합니다.")
    속 = 0.4 if 돋움 else 깊이 + 0.8  # 새길 때는 글자 뒤에 벽 0.8mm가 남아야 한다

    def 들어감(크, x, y):
        w, h = 기준.X * 크 / 10 + 1, 기준.Y * 크 / 10 + 1
        if abs(x) + w / 2 > 폭 / 2 or abs(y) + h / 2 > 높 / 2:
            return False
        칸 = _놓기(Pos(0, 0, -속 / 2) * Box(w, h, 속), 모양, 면, x, y)
        겹 = 모양 & 칸
        return 겹 is not None and sum(g.volume for g in 겹.solids()) >= 0.99 * 칸.volume

    최대 = min(높 * 0.5 / (기준.Y / 10), 폭 * 0.8 / (기준.X / 10), 40)
    크기들 = [크기] if 크기 else [k for k in (40, 32, 26, 21, 17, 14, 12, 10, 8.5, 7, 6, 5) if k <= 최대]
    자리들 = [자리] if 자리 else [(폭 * i / 8, 높 * j / 8) for i, j in
                             sorted(((i, j) for i in range(-3, 4) for j in range(-3, 4)), key=lambda v: v[0] ** 2 + v[1] ** 2)]
    찾음 = next(((k, xy) for k in 크기들 for xy in 자리들 if 들어감(k, *xy)), None)
    if not 찾음:
        raise ValueError(f"{면.removesuffix("쪽")}쪽 면에 '{문구}'을(를) 넣을 평평하고 두꺼운 자리가 없습니다(필요한 두께 {속:g}mm"
                         + (f", 글자 크기 {크기:g}mm" if 크기 else ", 글자 크기 5mm 이상") + "). 다른 면이나 짧은 글로 해 보세요.")
    크, 자 = 찾음
    if not 크기 or not 자리:
        _알려(f"글자 '{문구}': {면.removesuffix("쪽")}쪽 면에 크기 {크:g}mm, 자리 ({자[0]:.1f}, {자[1]:.1f})로 넣었습니다.")
    결과 = 글자(모양, 문구, 크, 깊이, 면, 자, 돋움)
    if abs(결과.volume - 모양.volume) < 1e-6:
        raise ValueError(f"'{문구}' 글자가 들어가지 않았습니다.")
    return 결과


def _바깥모서리(모양, 어디):
    """둥글릴 바깥 모서리. 위·아래는 그 높이 평면의 바깥 윤곽, 세로는 밖으로 튀어나온 세로 직선."""
    b = 모양.bounding_box()
    고른 = []
    for 이름, z in (("위", b.max.Z), ("아래", b.min.Z)):
        if 어디 in (이름, "모두"):
            for f in 모양.faces():
                fb = f.bounding_box()
                if f.geom_type == GeomType.PLANE and abs(fb.min.Z - z) < 1e-3 and abs(fb.max.Z - z) < 1e-3:
                    고른 += list(f.outer_wire().edges())
    if 어디 in ("세로", "모두"):
        for e in 모양.edges():
            t = e.tangent_at(0.5) if e.geom_type == GeomType.LINE else None
            if t is None or abs(abs(t.Z) - 1) > 1e-6:
                continue
            m = e.position_at(0.5)
            안 = sum(모양.is_inside(Vector(m.X + 0.05 * math.cos(a), m.Y + 0.05 * math.sin(a), m.Z))
                    for a in (math.pi * (2 * i + 1) / 16 for i in range(16)))
            if 0 < 안 < 7:  # 8이면 이미 매끈하게 이어진 곳, 넘으면 안으로 파인 모서리
                고른.append(e)
    return 고른


def 모서리둥글게(모양, 어디="세로", 반지름=2):
    """바깥 모서리를 둥글린다. 그 반지름이 안 되면 가능한 가장 큰 값으로 줄이고 알린다. 아예 안 되면 ValueError."""
    모서리 = _바깥모서리(모양, 어디)
    if not 모서리:
        raise ValueError(f"둥글릴 {어디} 모서리를 찾지 못했습니다(이미 둥글거나 평평한 면이 없습니다).")

    def 해보기(r):
        try:
            결과 = 모양.fillet(r, 모서리)
            return None if _잘못됨(결과) else 결과
        except Exception:
            return None

    결과 = 해보기(반지름)
    if 결과 is not None:
        return 결과
    낮, 높, 좋은 = 0.0, 반지름, None
    for _ in range(7):
        가운데 = (낮 + 높) / 2
        한 = 해보기(가운데)
        if 한 is None:
            높 = 가운데
        else:
            낮, 좋은 = 가운데, 한
    if 좋은 is None or 낮 < 0.2:
        raise ValueError(f"{어디} 모서리는 둥글릴 수 없습니다(벽이 너무 얇거나 모양이 복잡합니다).")
    _알려(f"{어디} 모서리 반지름 {반지름:g}mm는 벽 두께에 걸려 안 돼서 가능한 가장 큰 {math.floor(낮 * 100) / 100:g}mm로 했습니다.")
    return 좋은


def _구멍빼고속(모양, 두께):
    """구멍을 막은 모양의 속을 구한 뒤 구멍 둘레에 벽을 남긴다. 안 되면 빈 목록."""
    from 명령_건축 import holes_of
    try:
        구멍 = holes_of(모양)
        if not 구멍:
            return []
        막음 = 구멍고치기(모양, [{"면": h[0], "자리": (h[2], h[3]), "지름": h[1], "새지름": 0} for h in 구멍])
        속 = offset(막음, amount=-두께)
        살 = 막음 - 모양  # 구멍 자리
        for s in 살.solids():
            b = s.bounding_box()
            for f in s.faces():
                if f.geom_type != GeomType.CYLINDER:
                    continue
                a = f.axis_of_rotation
                끝 = [(Vector(*p) - a.position).dot(a.direction) for p in
                     [(x, y, z) for x in (b.min.X, b.max.X) for y in (b.min.Y, b.max.Y) for z in (b.min.Z, b.max.Z)]]
                낮, 높 = min(끝) - 두께, max(끝) + 두께
                속 = 속 - Plane(origin=a.position + a.direction * ((낮 + 높) / 2), z_dir=a.direction) * Cylinder(f.radius + 두께, 높 - 낮)
                break
        return [s for s in 속.solids() if s.volume > 1]
    except Exception:
        return []


def 속비우기(모양, 두께=2, 물빠짐=3):
    """겉모양은 두고 속을 비운다. 물빠짐은 바닥 구멍 지름(0이면 없음). 안 되면 ValueError."""
    try:
        속 = [s for s in offset(모양, amount=-두께).solids() if s.volume > 1]
    except Exception:
        속 = []
    속2 = _구멍빼고속(모양, 두께)  # 구멍이 있으면 앞의 계산이 속 일부를 빠뜨리는 일이 있어 더 많이 비는 쪽을 쓴다
    if sum(s.volume for s in 속2) > 1.02 * sum(s.volume for s in 속):
        속 = 속2
    if not 속:
        raise ValueError(f"벽 {두께:g}mm를 남기면 비울 속이 없습니다. 더 얇게(1.2mm 이상) 하거나 그대로 두세요.")
    결과 = 모양
    바닥 = 모양.bounding_box().min.Z
    속.sort(key=lambda s: -s.volume)
    구멍수 = 0
    for n, s in enumerate(속):
        결과 = 결과 - s
        if not 물빠짐:
            continue
        b = s.bounding_box()
        가운데 = ((b.min.X + b.max.X) / 2, (b.min.Y + b.max.Y) / 2)
        z = b.min.Z + 0.2
        후보 = sorted(((가운데[0] + b.size.X * i / 10, 가운데[1] + b.size.Y * j / 10) for i in range(-4, 5) for j in range(-4, 5)),
                    key=lambda v: -math.dist(v, 가운데))
        됨 = [v for v in 후보 if s.is_inside(Vector(*v, z))]
        둘 = ([됨[0], max(됨, key=lambda v: math.dist(v, 됨[0]))] if n == 0 else 됨[-1:]) if 됨 else []
        if len(둘) == 2 and math.dist(*둘) < 2 * 물빠짐:
            둘 = 됨[-1:]
        for x, y in 둘:
            결과 = 결과 - Pos(x, y, (바닥 - 1 + z) / 2) * Cylinder(물빠짐 / 2, z - 바닥 + 1)
            구멍수 += 1
    if _잘못됨(결과) or 결과.volume >= 모양.volume:
        raise ValueError(f"벽 {두께:g}mm로 속을 비우면 모양이 깨집니다. 두께를 바꿔 보세요.")
    _알려(f"속을 비워 재료 부피가 {모양.volume / 1000:.1f}→{결과.volume / 1000:.1f}㎤로 줄었습니다(벽 {두께:g}mm"
         + (f", 바닥 물빠짐 구멍 {구멍수}개" if 구멍수 else ", 물빠짐 구멍 없음: 레진 출력이면 액체가 갇힙니다") + ").")
    return 결과


_면방향 = {"위": (2, 1), "아래": (2, -1), "앞": (1, -1), "뒤": (1, 1), "왼쪽": (0, -1), "오른쪽": (0, 1)}


def 새구멍(모양, 면, 지름, 깊이=0, 자리=(0, 0)):
    """면 가운데에서 자리(그 면을 마주 보고 오른쪽, 위)만큼 떨어진 곳에 구멍을 뚫는다. 깊이 0 = 관통."""
    축, 쪽 = _면방향[면]
    b = 모양.bounding_box()
    낮은, 높은 = [b.min.X, b.min.Y, b.min.Z], [b.max.X, b.max.Y, b.max.Z]
    점 = [(a + c) / 2 for a, c in zip(낮은, 높은)]
    x, y = 자리
    가로축, 부호 = {"위": (0, 1), "아래": (0, 1), "앞": (0, 1), "뒤": (0, -1), "왼쪽": (1, -1), "오른쪽": (1, 1)}[면]
    세로축, 세로부호 = {"위": (1, 1), "아래": (1, -1)}.get(면, (2, 1))
    점[가로축] += 부호 * x
    점[세로축] += 세로부호 * y
    방향 = [0.0, 0.0, 0.0]
    방향[축] = -쪽  # 물건 안쪽으로
    길이 = 높은[축] - 낮은[축]
    점[축] = (높은 if 쪽 > 0 else 낮은)[축] + 쪽
    심 = Plane(origin=tuple(점), z_dir=tuple(방향)) * Pos(0, 0, (길이 + 2) / 2) * Cylinder(지름 / 2, 길이 + 2)
    만남 = 모양 & 심
    if not 만남 or not getattr(만남, "volume", sum(getattr(m, "volume", 0) for m in 만남) if isinstance(만남, list) else 0) > 1e-6:
        raise ValueError(f"{면}쪽 그 자리에는 뚫을 살이 없습니다. 자리를 바꿔 주세요.")
    if 깊이:
        m = 만남.bounding_box() if hasattr(만남, "bounding_box") else Compound(children=list(만남)).bounding_box()
        겉 = (m.max if 쪽 > 0 else m.min).to_tuple()[축] if hasattr(m.max, "to_tuple") else tuple(m.max if 쪽 > 0 else m.min)[축]
        끝 = abs((높은 if 쪽 > 0 else 낮은)[축] - 겉) + 깊이 + 1
        심 = Plane(origin=tuple(점), z_dir=tuple(방향)) * Pos(0, 0, 끝 / 2) * Cylinder(지름 / 2, 끝)
    return 모양 - 심


def 면깎기(모양, 면, 두께):
    """한쪽 면에서 두께만큼 평평하게 잘라 낸다."""
    축, 쪽 = _면방향[면]
    b = 모양.bounding_box()
    낮은, 높은 = [b.min.X, b.min.Y, b.min.Z], [b.max.X, b.max.Y, b.max.Z]
    if 두께 >= 높은[축] - 낮은[축]:
        raise ValueError(f"그쪽 길이가 {높은[축] - 낮은[축]:.1f}mm라 {두께:g}mm를 깎으면 남는 것이 없습니다.")
    크기, 점 = [c - a + 2 for a, c in zip(낮은, 높은)], [(a + c) / 2 for a, c in zip(낮은, 높은)]
    크기[축] = 두께 + 1
    점[축] = 높은[축] - 두께 + 크기[축] / 2 if 쪽 > 0 else 낮은[축] + 두께 - 크기[축] / 2
    return 모양 - Pos(*점) * Box(*크기)


덧붙이기일 = {"글자": 글자붙이기, "둥글게": 모서리둥글게, "속비우기": 속비우기, "새구멍": 새구멍, "깎기": 면깎기}


def 덧붙이기(모양, 일들):
    """[{"일": "글자", "문구": …}, …]을 차례로 한다. 하나라도 안 되면 ValueError(명령이 원래대로 되돌린다)."""
    for 일 in 일들:
        일 = dict(일)
        일.pop("배율", None)
        모양 = 덧붙이기일[일.pop("일")](모양, **일)
    return 모양


def 뒤집은짝(파일, 값들, 방향="좌우"):
    """다른 model.py의 모양을 거울처럼 뒤집어 짝을 만든다(값들 = 새 PARAMS). {"build", "parts", "설정"}을 돌려준다."""
    import ast
    파일 = Path(파일)
    나무 = ast.parse(파일.read_text(encoding="utf-8"))
    for 줄 in 나무.body:
        if isinstance(줄, ast.Assign) and getattr(줄.targets[0], "id", "") == "PARAMS":
            줄.value = ast.copy_location(ast.parse(repr(dict(값들)), mode="eval").body, 줄.value)
            ast.fix_missing_locations(줄)
    원본 = {"__file__": str(파일), "__name__": "뒤집은짝"}
    exec(compile(나무, str(파일), "exec"), 원본)
    평면, 축 = (Plane.YZ, 0) if 방향 == "좌우" else (Plane.XZ, 1)

    def 점뒤집기(점):
        return tuple(-v if n == 축 else v for n, v in enumerate(점))

    설정 = {k: 원본[k] for k in ("TEST", "LOAD", "MOUNT", "ARM", "SPLIT", "중요", "원하는크기", "힘방향", "도면정보", "정밀도",
                             "조각수") if k in 원본}
    for 이름, 칸 in (("TEST", "가운데"), ("LOAD", "위치")):
        if isinstance(설정.get(이름), dict) and 칸 in 설정[이름]:
            설정[이름] = {**설정[이름], 칸: 점뒤집기(설정[이름][칸])}
    return {"build": lambda: mirror(원본["build"](), 평면),
            "parts": lambda: {k: mirror(v, 평면) for k, v in dict(원본["parts"]()).items()},
            "설정": 설정}


# ---------------------------------------------------------------- build 연결
def _내보내기(모양, 목적):
    """영문 임시 폴더에 쓰고 한글 경로로 옮긴다."""
    with tempfile.TemporaryDirectory() as 임시:
        export_stl(모양, str(Path(임시) / "x.stl"))
        shutil.move(str(Path(임시) / "x.stl"), str(목적))


def _mm(판):
    return "×".join(f"{v:g}" for v in 판)


def _출력판(분할, 프린터):
    """나눌 판 크기와 이름. SPLIT에 크기를 적었으면 그것, 아니면 PRINTER의 출력 범위, 둘 다 없으면 기본판(알림)."""
    if isinstance(분할, (tuple, list)):
        return tuple(분할), ""
    if 프린터:
        try:
            import kcad  # 프린터 표는 kcad.printer_bed 한 곳에서 찾는다(늦게 불러와 순환 방지)
            찾음, 이유 = kcad.printer_bed(str(프린터))
        except Exception as 오류:
            찾음, 이유 = None, f"프린터 크기를 읽지 못했습니다({type(오류).__name__})."
        if 찾음:
            return tuple(찾음[1]), f"{찾음[0]} "
        _알려(f"{이유} 나누기도 흔한 출력판 {_mm(기본판)}mm로 했습니다.")
    else:
        _알려(f"PRINTER가 없어 흔한 출력판 {_mm(기본판)}mm로 봤습니다. model.py에 PRINTER = \"A1 mini\"처럼 적으면 그 크기로 나눕니다.")
    return 기본판, ""


def build_hook(out, shape, module, info):
    """kcad build 끝에 불린다. 부품별 STL·나눈 조각·겹침 결과를 만들고 알림 줄(list)을 돌려준다."""
    줄 = []
    try:
        out = Path(out)
        부품함수 = module.get("parts")
        부품들 = {}
        if callable(부품함수):
            try:
                부품들 = dict(부품함수())
            except Exception as 오류:
                _알려(f"parts() 실행 실패({오류}). 부품별 파일은 건너뜁니다.")
        for 이름, 부품 in 부품들.items():
            try:
                _내보내기(부품, out / f"부품_{이름}.stl")
            except Exception as 오류:
                _알려(f"부품 '{이름}' 저장 실패({오류}).")
        if 부품들:
            줄.append(f"부품 {len(부품들)}개를 부품_이름.stl로 저장했습니다.")
            문제 = 겹침확인(부품들)
            줄 += 문제 or ["부품끼리 겹치거나 틈이 모자란 곳이 없습니다."]
            info["겹침"] = 문제

        분할 = module.get("SPLIT")
        if 분할:
            판, 판이름 = _출력판(분할, module.get("PRINTER"))
            크기 = shape.bounding_box().size
            if any(c > p for c, p in zip((크기.X, 크기.Y, 크기.Z), 판)):
                조각 = 나누기(shape, 판)
                for n, 한 in enumerate(조각, 1):
                    _내보내기(한, out / f"조각_{n}.stl")
                if 나누기핀:
                    _내보내기(나누기핀[0], out / "핀.stl")
                줄.append(f"{판이름}출력판 {_mm(판)}mm보다 커서 {len(조각)}조각(조각_1.stl…)과 핀.stl(핀 {len(나누기핀)}개 뽑기)을 냈습니다.")
                info["조각파일"] = len(조각)
            else:
                줄.append(f"SPLIT이 켜져 있지만 물건이 {판이름}출력판 {_mm(판)}mm에 들어가 나누지 않았습니다.")
    except Exception as 오류:
        _알려(f"도우미 build_hook 실패({오류}).")
    줄 += list(알림)
    if 알림:
        info["알림"] = list(알림)
    알림.clear()
    return 줄
