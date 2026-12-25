"""한국형 text-to-cad: 만들기 → 의견 → 수정 → 확정 → 주문서.

  python kcad.py new 이름 "원하는 물건 설명"
  python kcad.py open 이름 파일.step        # 기존 캐드 파일(STEP·STL) 열기
  python kcad.py serve 이름                 # 전문가형: 화면에서 값 넣고 다시 만들기. 주소 끝에 /cad 를 붙이면 캐드 창(시범)
  python kcad.py check 이름                 # 출력하기 전 자동 점검
  python kcad.py build 이름                 # 새 버전(v1, v2 …) 생성. 3D 엔진을 10분간 켜 둬 두 번째부터 빠르다
  python kcad.py feedback 이름 "의견"       # 최신 버전에 의견 기록
  python kcad.py approve 이름 [버전]        # 확정
  python kcad.py revert 이름 v1             # 예전 버전의 model.py로 되돌리기(지금 것은 .bak로 남김)
  python kcad.py order 이름 [수량 재료 색]  # 확정본으로 주문 묶음(zip)
  python kcad.py diff 이름 [v1 v2]          # 두 버전에서 바뀐 점(기본: 마지막 두 버전)
  python kcad.py spec M4                    # 규격 치수 찾기. "spec 건축"처럼 분야 이름이면 그 분야 전체, "spec 목록"은 전체
  python kcad.py calc 길이 폭 두께 [kg] [양쪽]   # 막대가 버티는 무게·처짐 어림(둥근 봉은 폭 자리에 "봉", 두께 자리에 지름)
  python kcad.py cost 이름 [재료] [채움%]   # 출력 시간·재료 무게·재료비 어림
  python kcad.py orient 이름                # 어느 면을 바닥에 놓고 뽑을지 추천
  python kcad.py material [햇빛 물 …]       # 조건에 맞는 재료 고르기
  python kcad.py inspect 파일.stl [고치기]  # 받은 STL 점검(구멍난 곳·단위 의심)
  python kcad.py dxf 파일.dxf               # 건축 평면(DXF) 읽어 면적 알려 주기
  python kcad.py scale 축척 실제mm …        # 축소 모형 치수(얇은 벽은 1.2mm로 보강)
  python kcad.py site 대지 건축 연면적 [주차면적] [용도지역]   # 건폐율·용적률·주차 어림
  python kcad.py parking 60 40 [60도 확장형 …]   # 주차 대수 계산(평·㎡·꼭짓점·DXF도 됨, "500대"면 필요한 땅)
  python kcad.py parking 설계 이름 60 40 …  # 주차장 설계 모드: 배치도·3D 모형까지 만든다
  python kcad.py read 도면.dxf [단위]       # 도면(DXF·SVG) 읽기: 단위·크기·구멍·벽 레이어
  python kcad.py to3d 이름 도면.dxf [돌출|벽] [두께 3] [축척 100]   # 도면을 3D로(부품은 판, 건물 평면은 벽 모형)
  python kcad.py render 이름 [앞|비스듬히|밑 …] [색]   # 3D를 그림자까지 있는 사진(PNG)으로. 이름 자리에 파일.stl도 됨
  python kcad.py take 이름 파일 [높이 N] [단위 cm] [세우기|그대로] [받침] [반지름|높이격자]   # 다른 AI가 만든 OBJ·GLB·PLY·3MF·STL·숫자표(CSV)·zip을 받기
  python kcad.py export 이름 [3mf]          # 최신(확정본) 모양을 3MF로도 저장(단위 mm, 주문 묶음에 포함)
  python kcad.py sheet 이름 [방향 …] [색]   # 여러 방향 사진을 크기 글과 함께 한 장으로
  python kcad.py spin 이름 [장수] [색]      # 한 바퀴 도는 움직이는 사진(GIF)
  python kcad.py bom 이름 [수량] [재료]    # 물량표(구멍·무게·재료비 어림)를 화면과 엑셀 파일(csv)로
  python kcad.py bench 목록|번호 이름       # 한국어 주문 기준 시험 세트로 만든 물건이 맞는지 확인
  python kcad.py relief 이름 그림.png [가로 40] [높이 1.2] [자리 x,y] [밑면] [메달]   # 로고·글자 그림을 볼록하게 새기기
  python kcad.py set 이름 두께=5 가로=3인치 높이=+10 폭=80%   # 숫자만 바꿔 다시 만들고 바뀐 곳을 그림으로(틈=빡빡하게도 됨)
  python kcad.py variants 이름 가로=40,50,60 | 치수표.csv   # 크기별로 한꺼번에 만들기(STL·STEP·표)
  python kcad.py goal 이름 두께 여유=2|무게=50|높이=100 [적용]   # 목표에 맞는 치수를 거꾸로 찾기
  python kcad.py compare 이름 [v1 v2]       # 두 버전을 겹쳐 그려 바뀐 곳을 색으로 보여주기
  python kcad.py holes 이름 [번호|모두] [지름=5 | 막기 | 자리=10,20]   # 받은 STEP의 구멍 지름·자리 고치기
  python kcad.py laser 도면.dxf [고치기]    # 레이저·CNC 맡기기 전 열린 선·겹친 선·자를 길이 점검
  python kcad.py lasercut 이름 [높이 Z] [커프 0.1]   # 3D를 잘라 낸 단면을 레이저용 DXF로
  python kcad.py screw M10 30 [너트|볼트]    # 실제로 돌아가는 볼트·너트 만들기
  python kcad.py fittest 8                  # 내 프린터에 맞는 틈을 찾는 시험판(구멍 6개와 핀)
  python kcad.py explode 이름 [색]          # 부품이 여럿인 물건의 분해도(번호·부품 이름)
  python kcad.py text 이름 앞 "글자"          # 글자 새기기(돋움·크기·자리, 빼기)
  python kcad.py round 이름 위 2             # 모서리 둥글게
  python kcad.py hollow 이름 두께=2          # 속 비워 재료 아끼기(빼기)
  python kcad.py drill 이름 위 5 깊이=10     # 새 구멍 뚫기
  python kcad.py trim 이름 아래 2            # 한쪽 면을 평평하게 잘라 내기
  python kcad.py split 이름 220 220 250      # 출력판보다 큰 물건 나누기(핀 포함)
  python kcad.py copy 이름 새이름 좌우       # 거울 짝 만들기
  python kcad.py whatfits 이름               # 구멍에 맞는 나사 찾기
  python kcad.py tocode 파일.step 새이름     # 남이 만든 STEP을 치수로 고칠 수 있게 되살리기
  python kcad.py tune 100=99.6 구멍5=4.7     # 내 프린터 오차 적어 두기 → tune 이름
  python kcad.py plate 이름1 이름2:3         # 여러 물건을 출력판에 모아 놓기
  python kcad.py stalls 도면.dxf             # 받은 주차장 도면의 면수 세기
  python kcad.py planting 20 10 느티나무:6:둘레  # 식재 배치도
  python kcad.py machine 목록                # 펌프·임펠러·풀리·베어링집 등 기계 부품
  python kcad.py idea ["의견" | 내보내기]   # 도구에 바라는 점 적기 / 보낼 글 묶기
  python kcad.py review [일수]              # 사용 기록·의견을 모아 개선 후보 정리(주 1회)
  python kcad.py selftest                   # 고친 뒤 예제가 그대로 되는지 확인
"""
import ast
import base64
import datetime
import html
import json
import contextlib
import io
import math
import os
import re
import runpy
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import warnings
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:  # model.py에서 "from 도우미 import *"가 되도록
    sys.path.insert(0, str(ROOT))
PROJECTS = ROOT / "projects"
HOOKS = ("도우미", "명령_출력", "명령_건축", "명령_양식")  # build 끝에 덧붙는 일(부품·어림·치수 도면)
EXTRA_COMMANDS = ("명령_출력", "명령_건축", "명령_발전", "명령_주차", "명령_도면", "명령_그림", "명령_받기", "명령_내보내기", "명령_물량", "명령_기준", "명령_사진묶음", "명령_캐드", "명령_수정", "명령_심화", "명령_시제품", "명령_면수", "명령_되살리기", "명령_기계", "명령_대조")  # 명령을 더 가진 파일
PLA_DENSITY = 1.24  # g/cm3
WORKER = ROOT / ".worker.json"  # 켜 둔 3D 엔진의 주소(포트·암호)
IDLE = 600  # 초. 이만큼 일이 없으면 켜 둔 엔진이 스스로 꺼진다

TEMPLATE = '''from build123d import *

# 바꿀 수 있는 치수(mm). 의견이 오면 여기부터 고친다.
PARAMS = {"가로": 60, "세로": 40, "높이": 10}


def build():
    p = PARAMS
    return Box(p["가로"], p["세로"], p["높이"])
'''


# 가져온 캐드 파일용. 3D 엔진이 한글 경로를 못 읽어 임시 폴더에 복사해 연다.
OPEN_TEMPLATE = '''import shutil
import tempfile
from pathlib import Path

from build123d import *

# 배율: 1이면 원본 크기. 구멍 추가·자르기 같은 수정은 build() 안에 덧붙인다.
PARAMS = {"배율": 1.0}
SOURCE = Path(__file__).resolve().parent / "원본__EXT__"


def load():
    with tempfile.TemporaryDirectory() as tmp:
        copy = shutil.copy(SOURCE, Path(tmp) / "source__EXT__")
        if copy.suffix == ".stl":
            shapes = Mesher().read(copy)
            return shapes[0] if len(shapes) == 1 else Compound(children=shapes)
        return import_step(copy)


def build():
    return scale(load(), PARAMS["배율"])
'''


def safe(name):
    # 이름에 / \ .. C: 같은 게 있으면 폴더 밖에 쓸 수 있으니 막는다.
    if not name or name in (".", "..") or Path(name).name != name or ":" in name:
        sys.exit(f"사용할 수 없는 이름입니다: {name!r} (글자, 숫자, _만 사용 가능)")
    return name


def project(name):
    for base in (PROJECTS, ROOT / "examples"):
        path = base / safe(name)
        if path.is_dir():
            return path
    sys.exit(f"작업을 찾을 수 없습니다: {name} (먼저 new를 실행하세요)")


def versions(path):
    found = [d for d in (path / "versions").glob("v*") if (d / "info.json").exists()]
    return sorted(found, key=lambda d: int(d.name[1:]))


def note(path, text):
    stamp = datetime.datetime.now().strftime("%m-%d %H:%M")
    with open(path / "기록.md", "a", encoding="utf-8") as f:
        f.write(f"- {stamp} {text}\n")


def cmd_new(name, request="", *_):
    path = PROJECTS / safe(name)
    if path.exists():
        sys.exit(f"이미 있는 작업입니다: {name}")
    path.mkdir(parents=True)
    (path / "model.py").write_text(TEMPLATE, encoding="utf-8")
    note(path, f"요청: {request}")
    print(f"파일을 만들었습니다: {path / 'model.py'}")


def cmd_open(name, source="", *rest):
    source = Path(source)
    if source.suffix.lower() in (".obj", ".glb", ".gltf", ".ply", ".3mf", ".csv", ".zip"):
        import 명령_받기  # 다른 AI가 만든 파일은 받기 명령이 맡는다
        return 명령_받기.cmd_take(name, str(source), *rest)
    ext = {".step": ".step", ".stp": ".step", ".stl": ".stl"}.get(source.suffix.lower())
    if not ext or not source.is_file():
        sys.exit("STEP(.step .stp)·STL, 또는 다른 AI가 만든 OBJ·GLB·PLY·3MF·숫자표(CSV)·zip 파일을 지정하세요. DWG·DXF는 아직 지원하지 않습니다.")
    path = PROJECTS / safe(name)
    if path.exists():
        sys.exit(f"이미 있는 작업입니다: {name}")
    path.mkdir(parents=True)
    shutil.copy(source, path / f"원본{ext}")
    (path / "model.py").write_text(OPEN_TEMPLATE.replace("__EXT__", ext), encoding="utf-8")
    note(path, f"가져온 파일: {source.name}")
    cmd_build(name)


def set_params(source, changes):
    """model.py의 PARAMS에서 바뀐 값만 갈아 끼운다(주석·줄 모양은 그대로)."""
    node = next((n.value for n in ast.parse(source).body if isinstance(n, ast.Assign)
                 and any(getattr(t, "id", "") == "PARAMS" for t in n.targets)), None)
    if not isinstance(node, ast.Dict):
        raise ValueError("model.py에 PARAMS = {...}가 없습니다.")
    lines = source.encode("utf-8").splitlines(keepends=True)
    start = [0]
    for line in lines:
        start.append(start[-1] + len(line))
    data, edits = b"".join(lines), []
    for key, value in zip(node.keys, node.values):
        name = ast.literal_eval(key)
        if name not in changes:
            continue
        old, new = ast.literal_eval(value), changes[name]
        if isinstance(old, str):
            ok = isinstance(new, str) and len(new) <= 100
        else:
            ok = type(new) in (int, float) and math.isfinite(new) and abs(new) <= 100000
        if not ok:
            raise ValueError(f"{name}: 사용할 수 없는 값입니다.")
        if new != old:
            edits.append((start[value.lineno - 1] + value.col_offset,
                          start[value.end_lineno - 1] + value.end_col_offset, repr(new).encode("utf-8")))
    for a, b, text in sorted(edits, reverse=True):
        data = data[:a] + text + data[b:]
    return data.decode("utf-8")


CAD_FILES = ("model.stl", "model.step", "도면.svg", "도면_KS.svg", "도면_실제크기.svg", "치수도면.svg", "도면.dxf", "배치도.svg", "배치도.dxf", "시험조각.stl")


def material_names():
    try:
        return list(json.loads((ROOT / "어림기준.json").read_text(encoding="utf-8"))["재료"])
    except Exception:
        return ["PLA", "PETG", "ABS"]


def cmd_serve(name, port="8770", *_):
    path, port = project(name), int(port)
    if not versions(path):
        cmd_build(name)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, body, kind="text/plain", save_as=""):
            self.send_response(code)
            self.send_header("Content-Type", kind if "/octet" in kind or "/zip" in kind else f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if save_as:
                self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(save_as))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") not in hosts:
                return self.reply(404, b"")
            route, out = urllib.parse.unquote(self.path.split("?")[0]), versions(path)[-1]
            if route == "/":
                return self.reply(200, (out / "preview.html").read_bytes(), "text/html")
            if route == "/cad":  # 캐드 창(시범): 이 PC에서만, 결제·업체 전송 없음
                info = json.loads((out / "info.json").read_text(encoding="utf-8"))
                page = render("캐드창.html", f"{name} {info['버전']}", info, out, {
                    "__FILES_JS__": json.dumps([f for f in CAD_FILES if (out / f).exists()], ensure_ascii=False),
                    "__MATS_JS__": json.dumps(material_names(), ensure_ascii=False)})
                return self.reply(200, page.encode("utf-8"), "text/html")
            if route.startswith("/file/"):  # 정해 둔 이름만 내준다
                want = route[6:]
                if want in CAD_FILES and (out / want).exists():
                    if want.endswith(".svg"):
                        return self.reply(200, (out / want).read_bytes(), "image/svg+xml")
                    return self.reply(200, (out / want).read_bytes(), "application/octet-stream", f"{name}_{out.name}_{want}")
                mark = path / "확정.txt"
                if want == "주문.zip" and mark.exists():
                    pack = path / f"주문_{name}_{safe(mark.read_text(encoding='utf-8').strip())}.zip"
                    if pack.exists():
                        return self.reply(200, pack.read_bytes(), "application/zip", pack.name)
            self.reply(404, b"")

        def do_POST(self):
            # 다른 웹사이트가 몰래 값을 바꾸지 못하게 주소·형식을 확인한다.
            origin = self.headers.get("Origin")
            if (self.headers.get("Host") not in hosts or self.path not in ("/build", "/order")
                    or self.headers.get("Content-Type") != "application/json"
                    or (origin and origin.removeprefix("http://") not in hosts)):
                return self.reply(403, b"")
            if self.path == "/order":
                return self.order()
            model = path / "model.py"
            before = model.read_text(encoding="utf-8")
            try:
                changes = json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 10000)))
                model.write_text(set_params(before, changes), encoding="utf-8")
                cmd_build(name)
                (path / "확정.txt").unlink(missing_ok=True)
                self.reply(200, b"ok")
            except (Exception, SystemExit) as error:
                model.write_text(before, encoding="utf-8")  # 실패하면 원래대로
                self.reply(400, f"이 값으로는 만들 수 없습니다. {error}".encode("utf-8"))

        def order(self):
            """주문 묶음(zip)을 이 PC에 만든다. 결제·업체 전송은 하지 않는다."""
            try:
                want = json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 2000)))
                count, material, color = want.get("수량"), want.get("재료"), want.get("색", "")
                if type(count) is not int or not 1 <= count <= 1000:
                    raise ValueError("수량은 1~1000 사이 숫자로 넣어 주세요.")
                if material not in material_names():
                    raise ValueError("재료를 목록에서 골라 주세요.")
                if not isinstance(color, str) or not re.fullmatch(r"[\w ]{0,20}", color):
                    raise ValueError("색은 20자 안쪽 글자·숫자로 적어 주세요.")
                cmd_approve(name)
                cmd_order(name, str(count), material, color.strip())
                pack = f"주문_{name}_{versions(path)[-1].name}.zip"
                self.reply(200, f"주문 묶음을 이 PC에 만들었습니다({pack}). 결제와 업체 전송은 하지 않았습니다.".encode("utf-8"))
            except (Exception, SystemExit) as error:
                self.reply(400, f"주문 묶음을 만들지 못했습니다. {error}".encode("utf-8"))

    print(f"전문가형 화면: http://127.0.0.1:{port}\n캐드 창(시범): http://127.0.0.1:{port}/cad  (끝내려면 Ctrl+C)", flush=True)
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


def _글폭(text, font):
    """글 한 줄의 폭 어림(그림 좌표). 한글은 글자 크기만큼, 숫자·영문은 0.62배, 점·괄호는 0.35배. 넉넉하게 잡는다."""
    return sum(font if ord(ch) > 0x2E7F else font * (0.35 if ch in ".,:;()·' " else 0.62) for ch in str(text))


def _치수글(value):
    """치수 숫자: 소수 한 자리까지, 끝의 .0은 뺀다(40.0 → 40, 12.5 → 12.5)."""
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _잇기(토막들):
    """짧은 토막 선(두 점)을 끝이 맞는 것끼리 이어 긴 선으로 만들고, 곧은 가운데 점은 뺀다. 도면 파일이 커지지 않게 한다."""
    key = lambda p: (round(p[0], 3), round(p[1], 3))
    토막들 = [t for t in {tuple(sorted((key(a), key(b)))) for a, b in 토막들} if t[0] != t[1]]
    이웃 = {}
    for i, (a, b) in enumerate(토막들):
        이웃.setdefault(a, []).append(i)
        이웃.setdefault(b, []).append(i)
    쓴, 줄들 = set(), []

    def 따라가기(점, i):
        줄 = [점]
        while True:
            쓴.add(i)
            점 = 토막들[i][1] if 토막들[i][0] == 점 else 토막들[i][0]
            줄.append(점)
            남은 = [j for j in 이웃[점] if j not in 쓴]
            if len(이웃[점]) != 2 or not 남은:
                return 줄
            i = 남은[0]

    갈래 = [p for p, v in 이웃.items() if len(v) != 2]  # 끝점·갈림점에서 먼저 시작하고, 남는 것은 닫힌 고리
    for 점 in 갈래 + list(이웃):
        for i in 이웃[점]:
            if i not in 쓴:
                줄들.append(따라가기(점, i))
    결과 = []
    for 줄 in 줄들:
        새 = [줄[0]]
        for j in range(1, len(줄) - 1):
            (x0, y0), (x1, y1), (x2, y2) = 새[-1], 줄[j], 줄[j + 1]
            길이 = ((x2 - x0) ** 2 + (y2 - y0) ** 2) ** 0.5
            if 길이 < 1e-9 or abs((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)) / 길이 > 0.004:
                새.append(줄[j])
        결과.append(새 + [줄[-1]])
    return 결과


def _빠른투영(shape, eye, up, c):
    """삼각형으로 바꿔 투영한다(오차 0.05mm 안). 나사산처럼 비틀린 면은 정확한 투영이 한 방향에 20초 넘게 걸린다."""
    from build123d import Compound, Vector
    from nanocct.BRepMesh import BRepMesh_IncrementalMesh
    from nanocct.gp import gp_Ax2, gp_Dir, gp_Pnt
    from nanocct.HLRAlgo import HLRAlgo_Projector
    from nanocct.HLRBRep import HLRBRep_PolyAlgo, HLRBRep_PolyHLRToShape
    BRepMesh_IncrementalMesh(shape.wrapped, 0.05, False, 0.3, True)
    x = Vector(*up).cross(Vector(*eye)).normalized()
    y = Vector(*eye).normalized().cross(x)
    cx, cy = c.dot(x), c.dot(y)  # 이 투영은 놓은 자리(원점)를 무시하고 방향만 쓰므로 가운데는 직접 뺀다
    algo = HLRBRep_PolyAlgo()
    algo.Load(shape.wrapped)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*eye), gp_Dir(x.X, x.Y, x.Z))))
    algo.Update()
    out = HLRBRep_PolyHLRToShape()
    out.Update(algo)
    result = []
    for names in (("VCompound", "Rg1LineVCompound", "OutLineVCompound"), ("HCompound", "OutLineHCompound")):
        토막 = []
        for n in names:
            part = getattr(out, n)()
            if part is not None and not part.IsNull():
                토막 += [tuple((p.X - cx, p.Y - cy) for p in (e.position_at(0), e.position_at(1))) for e in Compound(part).edges()]
        result.append(_잇기(토막))
    return result


def views_of(shape):
    """정면·우측면·윗면 투영선. {이름: ([(보임|숨은, [(x, y)…])…], 가로, 세로)}. 좌표는 그 그림의 가운데가 (0, 0).
    도면 파일들이 같이 쓴다(투영은 오래 걸려 한 모양에 한 번만 하고 모양에 적어 둔다)."""
    box = shape.bounding_box()
    c, size = box.center(), box.size
    표 = tuple(round(v, 4) for v in (*box.min, *box.max))
    전 = getattr(shape, "_투영", None)
    if 전 and 전[0] is shape.wrapped and 전[1] == 표:
        return 전[2]
    far = max(size.X, size.Y, size.Z) * 10
    면종류 = [f.geom_type.name for f in shape.faces()]
    빠르게 = 면종류.count("BSPLINE") >= 4 or len(면종류) - 면종류.count("PLANE") > 120  # 비틀린 면이나 굽은 면(글자)이 많으면
    specs = [("정면", (0, -far, 0), (0, 0, 1), size.X, size.Z), ("우측면", (far, 0, 0), (0, 0, 1), size.Y, size.Z),
             ("윗면", (0, 0, far), (0, 1, 0), size.X, size.Y)]
    result = {}
    for label, eye, up, w, h in specs:
        if 빠르게:
            seen, hidden = _빠른투영(shape, eye, up, c)
            result[label] = ([("숨은", p) for p in hidden] + [("보임", p) for p in seen], w, h)
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            seen, hidden = shape.project_to_viewport((c.X + eye[0], c.Y + eye[1], c.Z + eye[2]), up, (c.X, c.Y, c.Z))
        lines = []
        for edges, kind in ((hidden, "숨은"), (seen, "보임")):
            for edge in edges:
                straight = getattr(edge.geom_type, "name", str(edge.geom_type)).upper() == "LINE"
                n = 1 if straight else 40
                lines.append((kind, [(q.X, q.Y) for q in (edge.position_at(i / n) for i in range(n + 1))]))
        result[label] = (lines, w, h)
    try:
        shape._투영 = (shape.wrapped, 표, result)
    except AttributeError:
        pass
    return result


def _sheet(views, size, title, real=False, must=()):
    """세 방향 그림 + 전체 치수(치수선·보조선·화살표) + 아래 글(제목·전체 크기·꼭 맞아야 하는 치수).
    돌려주는 것: (SVG 안쪽 글, 가로, 세로). 글자는 그림 칸 밖 여백에만 놓아 외곽선과 겹치지 않게 한다."""
    X, Y, Z = size
    font = 3.5 if real else max(X + Y, Y + Z, 1e-6) / 50  # 화면 도면은 900px 폭에서 약 14px
    arrow, off_h, off_v, eg, eo = 0.85 * font, 2.0 * font, 1.3 * font, 0.3 * font, 0.4 * font
    gap, pad = 2.0 * font, 1.2 * font
    ink, dim = "#17212b", "#c2410c"
    # 이름, 그림 가로·세로, 칸(열, 행), 치수(어느 쪽, 값)
    plan = [("윗면", X, Y, 0, 0, (("top", X), ("left", Y))),
            ("정면", X, Z, 0, 1, (("bottom", X), ("left", Z))),
            ("우측면", Y, Z, 1, 1, (("bottom", Y), ("right", Z)))]

    def short(v):  # 화살표 둘과 틈이 안 들어가면 화살표를 밖에서 안으로
        return v < 2 * arrow + 0.6 * font

    def beside(v):  # 가로 치수 숫자가 두 보조선 사이에 안 들어가는지
        return _글폭(_치수글(v), font) + 0.6 * font > v

    def need(label, w, h, dims):  # 그림 둘레에 필요한 여백(왼, 오른, 위, 아래)
        L = R = T = B = 0.0
        side_x = side_y = 0.0  # 가운데 맞춘 글·화살표가 그림 폭·높이를 넘는 만큼
        for side, v in dims:
            tw = _글폭(_치수글(v), font)
            out = arrow + 0.6 * font if short(v) else 0.0
            if side in ("top", "bottom"):
                side_x = max(side_x, out)
                if beside(v):  # 숫자가 그림 폭보다 넓으면 치수선 오른쪽 끝 옆에 쓴다
                    R = max(R, out + 0.3 * font + tw)
                if side == "top":
                    T = max(T, off_v + 1.45 * font)
                else:
                    B = max(B, off_h + eo)
            else:
                side_y = max(side_y, 0.7 * font - h / 2, out)
                if side == "left":
                    L = max(L, off_v + eo + 0.3 * font + tw)
                else:
                    R = max(R, off_v + eo + 0.3 * font + tw)
        T = max(T, side_y) + 1.6 * font  # 그림 이름 줄(짧은 세로 치수의 화살표보다 위)
        side_x = max(side_x, _글폭(label, font) / 2 - w / 2)
        return max(L, side_x), max(R, side_x), T, max(B, side_y)

    needs = {p[0]: need(p[0], p[1], p[2], p[5]) for p in plan}
    colL = [max(needs[p[0]][0] for p in plan if p[3] == k) for k in (0, 1)]
    colR = [max(needs[p[0]][1] for p in plan if p[3] == k) for k in (0, 1)]
    rowT = [max(needs[p[0]][2] for p in plan if p[4] == k) for k in (0, 1)]
    rowB = [max(needs[p[0]][3] for p in plan if p[4] == k) for k in (0, 1)]
    left0 = pad + colL[0]
    left1 = left0 + X + colR[0] + gap + colL[1]
    top0 = pad + rowT[0]
    top1 = top0 + Y + rowB[0] + gap + rowT[1]
    width = left1 + Y + colR[1] + pad
    height = top1 + Z + rowB[1] + pad

    parts, texts = [], []

    def arrowhead(x, y, dx, dy):  # 끝(x, y), 화살표가 가리키는 방향(dx, dy)
        bx, by, s = x - dx * arrow, y - dy * arrow, arrow / 3.2
        return f"M{x:.3f} {y:.3f}L{bx - dy * s:.3f} {by + dx * s:.3f}L{bx + dy * s:.3f} {by - dx * s:.3f}Z"

    def dimension(a, b, fixed, horizontal, value, text_at):
        """a~b 구간 치수선(horizontal이면 y=fixed, 아니면 x=fixed). text_at: (x, y, 정렬)."""
        out = arrow + 0.6 * font if short(value) else 0.0
        heads = [(a, 1), (b, -1)] if out else [(a, -1), (b, 1)]  # (끝, 화살 방향): 짧으면 밖에서 안으로
        lo, hi = a - out, b + out
        if horizontal:
            line = f"M{lo:.3f} {fixed:.3f}H{hi:.3f}"
            tips = "".join(arrowhead(t, fixed, sgn, 0) for t, sgn in heads)
        else:
            line = f"M{fixed:.3f} {lo:.3f}V{hi:.3f}"
            tips = "".join(arrowhead(fixed, t, 0, sgn) for t, sgn in heads)
        parts.append(f'<path d="{line}" stroke="{dim}" stroke-width="{font / 20:.3f}"/><path d="{tips}" fill="{dim}" stroke="none"/>')
        x, y, anchor = text_at
        texts.append(f'<text class="치수" x="{x:.3f}" y="{y:.3f}" text-anchor="{anchor}" fill="{dim}">{_치수글(value)}</text>')

    for label, w, h, col, row, dims in plan:
        x0 = left0 if col == 0 else left1
        y0 = top0 if row == 0 else top1
        x1, y1, cx, cy = x0 + w, y0 + h, x0 + w / 2, y0 + h / 2
        for kind, pts in views[label][0]:
            style = ' stroke-dasharray="1.5 1" stroke="#9aa5ad"' if kind == "숨은" else f' stroke="{ink}"'
            line = " ".join(f"{cx + px:.3f},{cy - py:.3f}" for px, py in pts)
            parts.append(f'<polyline points="{line}"{style}/>')
        ext = []  # 보조선
        top_used = max([0.0] + [arrow + 0.6 * font for side, v in dims if side in ("left", "right") and short(v)])
        for side, v in dims:
            out = arrow + 0.6 * font if short(v) else 0.0
            if side in ("top", "bottom"):
                d = y0 - off_v if side == "top" else y1 + off_h
                sgn = -1 if side == "top" else 1
                start = y0 - eg if side == "top" else y1 + eg
                ext.append(f"M{x0:.3f} {start:.3f}V{d + sgn * eo:.3f}M{x1:.3f} {start:.3f}V{d + sgn * eo:.3f}")
                at = (x1 + out + 0.3 * font, d + 0.35 * font, "start") if beside(v) else (cx, d - 0.35 * font, "middle")
                dimension(x0, x1, d, True, v, at)
                if side == "top":
                    top_used = max(top_used, off_v + 1.45 * font)
            elif side == "left":
                d = x0 - off_v
                ext.append(f"M{x0 - eg:.3f} {y0:.3f}H{d - eo:.3f}M{x0 - eg:.3f} {y1:.3f}H{d - eo:.3f}")
                dimension(y0, y1, d, False, v, (d - eo - 0.3 * font, cy + 0.35 * font, "end"))
            else:
                d = x1 + off_v
                ext.append(f"M{x1 + eg:.3f} {y0:.3f}H{d + eo:.3f}M{x1 + eg:.3f} {y1:.3f}H{d + eo:.3f}")
                dimension(y0, y1, d, False, v, (d + eo + 0.3 * font, cy + 0.35 * font, "start"))
        parts.append(f'<path d="{"".join(ext)}" stroke="{dim}" stroke-width="{font / 25:.3f}"/>')
        texts.append(f'<text class="그림이름" x="{cx:.3f}" y="{y0 - top_used - 0.5 * font:.3f}" text-anchor="middle" fill="{ink}">{label}</text>')

    # 아래 글: (실제 크기면 50mm 자) 제목·전체 크기·꼭 맞아야 하는 치수
    y = height
    if real:  # 인쇄물에서 이 선을 재 보면 크기가 맞게 뽑혔는지 알 수 있다
        y += 4
        ticks = "".join(f"M{pad + i * 10} {y - 2}v2" for i in range(6))
        parts.append(f'<path d="M{pad} {y}H{pad + 50}{ticks}" stroke="{ink}"/>')
        texts.append(f'<text x="{pad + 54}" y="{y}" fill="{ink}">이 선이 50mm면 실제 크기</text>')
        width = max(width, pad + 54 + _글폭("이 선이 50mm면 실제 크기", font) + pad)
        y += 2
    lines = [f"{title} · 단위 mm · " + ("인쇄: 실제 크기(100%) · " if real else "") + "참고용",
             f"전체 크기 가로 {_치수글(X)} × 세로 {_치수글(Y)} × 높이 {_치수글(Z)} mm"]
    for t in lines:
        y += 1.5 * font
        texts.append(f'<text x="{pad:.3f}" y="{y:.3f}" fill="{ink}">{html.escape(t)}</text>')
        width = max(width, pad * 2 + _글폭(t, font))
    if must:  # model.py의 중요 = [...] 값. 자리를 찾아 그리지 않고 목록으로만 적는다
        rows = ["꼭 맞아야 하는 치수 (model.py PARAMS 값)"] + [f"{k} = {_치수글(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v}" for k, v in must]
        box_w = max(_글폭(t, font) for t in rows) + 1.6 * font
        top = y + 0.8 * font
        parts.append(f'<rect class="중요" x="{pad:.3f}" y="{top:.3f}" width="{box_w:.3f}" height="{len(rows) * 1.5 * font + 0.8 * font:.3f}" '
                     f'stroke="{dim}" stroke-width="{font / 15:.3f}" fill="#fff7ed"/>')
        y = top + 0.2 * font
        for i, t in enumerate(rows):
            y += 1.5 * font
            texts.append(f'<text x="{pad + 0.8 * font:.3f}" y="{y:.3f}" fill="{dim if i else ink}">{html.escape(str(t))}</text>')
        y += 0.6 * font
        width = max(width, pad * 2 + box_w)
    height = y + pad
    body = (f'<g font-family="Malgun Gothic, sans-serif" font-size="{font:.3f}" fill="none" stroke-width="{font / 12:.3f}">'
            f'<rect width="{width:.3f}" height="{height:.3f}" fill="#fff"/>{"".join(parts)}<g stroke="none">{"".join(texts)}</g></g>')
    return body, width, height


def drawing(shape, title, real=False, must=(), views=None):
    """정면·측면·윗면 도면(SVG)과 종이 크기(mm). 실선은 보이는 선, 점선은 가려진 선.
    각 그림에 전체 치수(정면: 가로·높이, 우측면: 세로·높이, 윗면: 가로·세로)를 치수선으로 적고,
    must(중요 치수 [(이름, 값)])는 아래 '꼭 맞아야 하는 치수' 칸에 목록으로 적는다.
    real=True면 1mm를 1mm로 그린다. 종이에 뽑아 실물에 대 보는 용도라 50mm 자를 함께 넣는다.
    """
    s = shape.bounding_box().size
    body, width, height = _sheet(views or views_of(shape), (s.X, s.Y, s.Z), title, real, must)
    scale = f'width="{width:.1f}mm" height="{height:.1f}mm"' if real else 'width="900"'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.3f} {height:.3f}" {scale}>{body}</svg>'), (width, height)


A4_PAGE, PAGE_MARGIN, PAGE_OVERLAP, PAGE_MAX = (210, 297), 5, 10, 12  # A4(mm), 인쇄 안 되는 가장자리, 겹침, 최대 장수


def paper_tiles(body, width, height, title):
    """1:1 도면을 A4 여러 장으로 나눈다. (장수, 열, 행, 가로방향인지, [SVG…]). 장수가 PAGE_MAX를 넘으면 SVG 없이 장수만."""
    best = None
    for pw, ph in (A4_PAGE, A4_PAGE[::-1]):  # 세로·가로 방향 중 적게 드는 쪽
        aw, ah = pw - 2 * PAGE_MARGIN, ph - 2 * PAGE_MARGIN
        sx, sy = aw - PAGE_OVERLAP, ah - PAGE_OVERLAP
        cols = 1 if width <= aw else math.ceil((width - aw) / sx) + 1
        rows = 1 if height <= ah else math.ceil((height - ah) / sy) + 1
        if best is None or cols * rows < best[0]:
            best = (cols * rows, pw, ph, cols, rows)
    total, pw, ph, cols, rows = best
    landscape = pw > ph
    if total > PAGE_MAX:
        return total, cols, rows, landscape, []
    aw, ah = pw - 2 * PAGE_MARGIN, ph - 2 * PAGE_MARGIN
    sx, sy = aw - PAGE_OVERLAP, ah - PAGE_OVERLAP
    full_w, full_h = (cols - 1) * sx + aw, (rows - 1) * sy + ah
    blue, marks = "#2563eb", []

    def cross(x, y):  # 맞춤 십자: 겹치는 두 장에 똑같이 찍힌다
        return (f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.5" fill="none" stroke="{blue}" stroke-width="0.25"/>'
                f'<path d="M{x - 4:.2f} {y:.2f}h8M{x:.2f} {y - 4:.2f}v8" stroke="{blue}" stroke-width="0.25"/>')
    for i in range(1, cols):  # 세로 이음매(겹침 띠)
        x = i * sx
        marks.append(f'<rect x="{x}" y="0" width="{PAGE_OVERLAP}" height="{full_h}" fill="{blue}" fill-opacity="0.07"/>')
        marks += [cross(x + PAGE_OVERLAP / 2, j * sy + f) for j in range(rows) for f in (25, ah / 2, ah - 25)]
    for j in range(1, rows):  # 가로 이음매
        y = j * sy
        marks.append(f'<rect x="0" y="{y}" width="{full_w}" height="{PAGE_OVERLAP}" fill="{blue}" fill-opacity="0.07"/>')
        marks += [cross(i * sx + f, y + PAGE_OVERLAP / 2) for i in range(cols) for f in (25, aw / 2, aw - 25)]
    pages = []
    for j in range(rows):
        for i in range(cols):
            n = j * cols + i + 1
            tag = f"{n}/{total}, 가로 {i + 1}열 세로 {j + 1}행"
            note = f"{tag} · {title} · 실제 크기(100%) · 파란 띠 10mm를 겹쳐 십자를 맞춰 붙이기"
            lw = _글폭(note, 2.6) + 4
            pages.append(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {pw} {ph}" width="{pw}mm" height="{ph}mm">'
                f'<rect width="{pw}" height="{ph}" fill="#fff"/>'
                f'<svg x="{PAGE_MARGIN}" y="{PAGE_MARGIN}" width="{aw}" height="{ah}" viewBox="{i * sx} {j * sy} {aw} {ah}">{body}{"".join(marks)}</svg>'
                f'<rect x="{PAGE_MARGIN}" y="{PAGE_MARGIN}" width="{aw}" height="{ah}" fill="none" stroke="#9aa5ad" stroke-width="0.2" stroke-dasharray="2 2"/>'
                f'<g font-family="Malgun Gothic, sans-serif" font-size="2.6"><rect x="{PAGE_MARGIN + 1}" y="{PAGE_MARGIN + 1}" width="{min(lw, aw - 2):.1f}" height="9" fill="#fff" fill-opacity="0.85"/>'
                f'<text class="쪽" x="{PAGE_MARGIN + 2}" y="{PAGE_MARGIN + 4.2}" fill="{blue}">{html.escape(note)}</text>'
                f'<path d="M{PAGE_MARGIN + 2} {PAGE_MARGIN + 7.5}h20M{PAGE_MARGIN + 2} {PAGE_MARGIN + 6.5}v2M{PAGE_MARGIN + 22} {PAGE_MARGIN + 6.5}v2" stroke="#17212b" stroke-width="0.25"/>'
                f'<text x="{PAGE_MARGIN + 24}" y="{PAGE_MARGIN + 8.4}" fill="#17212b">← 이 선이 20mm면 100%</text></g></svg>')
    return total, cols, rows, landscape, pages


def test_piece(shape, spec):
    """꼭 맞아야 하는 자리(구멍·끼움)만 잘라 낸 작은 조각. 전체를 뽑기 전에 이것부터 뽑아 맞춰 본다."""
    from build123d import Box, Compound, Pos
    cut = shape & (Pos(*spec["가운데"]) * Box(*spec["크기"]))
    solids = [s for part in (cut if isinstance(cut, (list, tuple)) else [cut]) if part is not None for s in part.solids()]
    if not solids:
        return None
    return solids[0] if len(solids) == 1 else Compound(solids)


def changes(old, new):
    """앞 버전과 달라진 점(치수·크기·무게)."""
    found = []
    a, b = old.get("치수", {}), new.get("치수", {})
    for key, value in b.items():
        if key not in a:
            found.append(f"{key}: 새로 생김({value})")
        elif a[key] != value:
            found.append(f"{key}: {a[key]} → {value}")
    found += [f"{key}: 없어짐" for key in a if key not in b]
    if old["크기_mm"] != new["크기_mm"]:
        found.append(f"전체 크기: {' x '.join(map(str, old['크기_mm']))} → {' x '.join(map(str, new['크기_mm']))} mm")
    gap = new["최대무게_g"] - old["최대무게_g"]
    if abs(gap) >= 0.1:
        found.append(f"무게(최대): {old['최대무게_g']} → {new['최대무게_g']} g ({gap:+.1f})")
    if old["조각수"] != new["조각수"]:
        found.append(f"조각수: {old['조각수']} → {new['조각수']}")
    return found or ["치수·크기·무게가 앞 버전과 같습니다."]


def web_link(where):
    """연결.json에 웹 주소가 있으면 어디서 눌렀는지 표시를 붙여 돌려준다. 비어 있으면 빈 글(=개발 중 안내만 보인다)."""
    try:
        url = str(json.loads((ROOT / "연결.json").read_text(encoding="utf-8")).get("웹주소", "")).strip()
    except (OSError, ValueError, AttributeError):
        return ""
    if not url.startswith("https://"):
        return ""
    return url + ("&" if "?" in url else "?") + f"utm_source=kcad&utm_medium=tool&utm_campaign={where}"


def render(template, title, info, out, extra=None):
    """화면 틀(viewer.html·캐드창.html)의 빈자리를 채운다."""
    web = web_link("preview")
    fill = {  # HTML 자리는 html.escape, 스크립트 자리는 JSON(</script> 끊김 방지)
        "__TITLE__": html.escape(title),
        "__TITLE_JS__": json.dumps(title).replace("<", "\\u003c"),
        "__SUMMARY__": html.escape(f"최대 {info['최대무게_g']} g(PLA로 속을 꽉 채웠을 때)"),
        "__INFO_JS__": json.dumps(info, ensure_ascii=False).replace("<", "\\u003c"),
        "__CHECKS__": "".join(f"<li>{html.escape(t)}</li>" for t in info["점검"]),
        "__CHANGES__": "".join(f"<li>{html.escape(t)}</li>" for t in info["바뀐점"]),
        "__NOTICE__": html.escape(REFERENCE_ONLY),
        "__WEB__": f'<a class="chip" href="{html.escape(web)}" target="_blank" rel="noopener">웹에서 고치고 출력 맡기기</a>' if web
        else '<span class="chip" title="웹 화면에서 치수를 고치고 출력을 맡기는 기능을 만들고 있습니다. 준비되면 이 자리가 링크로 바뀝니다.">웹에서 고치고 출력 맡기기 · 개발 중</span>',
        "__MATERIALS__": "".join(f"<li>{html.escape(t)}</li>" for t in MATERIALS),
        "__STL__": base64.b64encode((out / "model.stl").read_bytes()).decode(),
        **(extra or {}),
    }
    page = (ROOT / template).read_text(encoding="utf-8")
    return re.sub("|".join(sorted(fill, key=len, reverse=True)), lambda m: fill[m.group()], page)  # 한 번에 치환


def cmd_build(name, *_):
    try:
        from build123d import export_step, export_stl
    except ImportError:
        sys.exit("build123d가 없습니다. README의 '설치' 안내에 따라 설치한 뒤 .venv\\Scripts\\python으로 실행하세요.")

    path = project(name)
    with contextlib.suppress(Exception):  # 켜 둔 엔진이 앞 물건의 알림을 들고 있지 않게
        __import__("도우미").알림.clear()
    글 = (path / "model.py").read_text(encoding="utf-8")
    if "명령_그물.캐드로" in 글 or "받은 모양은 삼각형이" in 글:  # 받은 STL·GLB는 삼각형 그대로 고친다
        import 명령_그물
        return 명령_그물.짓기(path)
    if (path / "원본.stl").exists():  # 삼각형이 많은 STL은 캐드 모양으로 바꾸면 도면 그리다 멈춘다
        import 명령_그물
        if 명령_그물.무거운가(path, 글):
            return 명령_그물.짓기(path)
    try:
        module = runpy.run_path(str(path / "model.py"))
        shape = module["build"]()
    except Exception as e:  # 영어 오류 대신 몇째 줄을 어떻게 고칠지 한국어로
        from 명령_심화 import 쉬운오류
        sys.exit(쉬운오류(e, path))
    if not hasattr(shape, "volume"):
        sys.exit("build()가 모양을 돌려주지 않았습니다. 함수 끝에 return 모양 이 있는지 보세요.")
    valid = shape.is_valid() if callable(shape.is_valid) else shape.is_valid  # 버전마다 다름
    if not valid or shape.volume <= 0:
        sys.exit("모양이 깨졌습니다. model.py를 고치세요.")

    done = versions(path)
    number = int(done[-1].name[1:]) + 1 if done else 1
    out = path / "versions" / f"v{number}"
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(path / "model.py", out / "model.py")
    # 3D 엔진이 한글 경로에 저장하지 못해 임시 폴더에 만든 뒤 옮긴다.
    fine = module.get("정밀도")  # STL 정밀도(mm). 얼굴처럼 굽은 면이 많으면 0.05쯤. 없으면 가장 곱게
    fine = {"tolerance": float(fine), "angular_tolerance": min(0.3, float(fine) * 10)} if fine else {}
    with tempfile.TemporaryDirectory() as tmp:
        for filename, export, option in (("model.stl", export_stl, fine), ("model.step", export_step, {})):
            export(shape, str(Path(tmp) / filename), **option)
            shutil.move(str(Path(tmp) / filename), str(out / filename))

    size = shape.bounding_box().size
    info = {
        "버전": f"v{number}",
        "크기_mm": [round(size.X, 1), round(size.Y, 1), round(size.Z, 1)],
        "부피_cm3": round(shape.volume / 1000, 1),
        "최대무게_g": round(shape.volume / 1000 * PLA_DENSITY, 1),
        "조각수": len(shape.solids()),
        "치수": module.get("PARAMS", {}),
    }
    info["점검"] = diagnose(out / "model.stl", module)
    before = json.loads((done[-1] / "info.json").read_text(encoding="utf-8")) if done else None
    info["바뀐점"] = changes(before, info) if before else ["첫 버전입니다."]

    extra = []  # 끝에 알릴 말
    if "TEST" in module:  # 꼭 맞아야 하는 자리만 잘라 낸 시험 조각
        piece = test_piece(shape, module["TEST"])
        if piece is None:
            extra.append("시험 조각: TEST로 정한 자리에 모양이 없습니다. '가운데'와 '크기'를 확인하세요.")
        else:
            with tempfile.TemporaryDirectory() as tmp:
                export_stl(piece, str(Path(tmp) / "piece.stl"), **fine)
                shutil.move(str(Path(tmp) / "piece.stl"), str(out / "시험조각.stl"))
            s = piece.bounding_box().size
            info["시험조각"] = {"크기_mm": [round(s.X, 1), round(s.Y, 1), round(s.Z, 1)],
                             "최대무게_g": round(piece.volume / 1000 * PLA_DENSITY, 1)}
            extra.append(f"시험 조각: {out / '시험조각.stl'} ({' x '.join(map(str, info['시험조각']['크기_mm']))} mm, "
                         f"최대 {info['시험조각']['최대무게_g']} g). 전체를 뽑기 전에 이것부터 뽑아 맞춰 보세요.")

    title = f"{name} v{number}"
    names, par = module.get("중요") or [], module.get("PARAMS") or {}
    must = [(str(k), par[k]) for k in ([names] if isinstance(names, str) else names) if k in par]  # 꼭 맞아야 하는 치수
    views, s = views_of(shape), shape.bounding_box().size  # 투영은 한 번만 해서 두 도면이 같이 쓴다
    (out / "도면.svg").write_text(drawing(shape, title, must=must, views=views)[0], encoding="utf-8")
    paper, sheet = drawing(shape, title, real=True, must=must, views=views)
    (out / "도면_실제크기.svg").write_text(paper, encoding="utf-8")
    info["종이도면_mm"] = [round(sheet[0]), round(sheet[1])]
    for old_page in out.glob("도면_실제크기_*.svg"):  # 같은 버전을 다시 만들 때 남은 장 지우기
        old_page.unlink()
    fits = min(sheet) <= 200 and max(sheet) <= 287  # A4에서 여백 5mm씩 뺀 크기
    if fits:
        how = "A4 한 장에 들어갑니다"
    else:
        body, w, h = _sheet(views, (s.X, s.Y, s.Z), title, True, must)
        total, cols, rows, landscape, pages = paper_tiles(body, w, h, title)
        info["종이도면_장수"] = total
        if pages:
            for n, page in enumerate(pages, 1):
                (out / f"도면_실제크기_{n}.svg").write_text(page, encoding="utf-8")
            how = (f"A4보다 커서 A4 {total}장(가로 {cols}열 × 세로 {rows}행{', A4 가로 방향' if landscape else ''})으로도 나눴습니다: "
                   f"도면_실제크기_1.svg ~ _{total}.svg. 파란 띠(10mm)를 겹쳐 십자를 맞춰 붙이세요")
        else:
            how = (f"A4로 나누면 {total}장이 들어 종이로 뽑기엔 너무 큽니다(나눈 장은 만들지 않았습니다). "
                   f"치수는 {out / '도면.dxf'}를 캐드에서 열어 보세요")
    extra.append(f"실제 크기 도면: {out / '도면_실제크기.svg'} ({info['종이도면_mm'][0]} x {info['종이도면_mm'][1]} mm, "
                 + how + ")." + (" 인쇄할 때 '실제 크기(100%)'를 고르세요." if info.get("종이도면_장수", 1) <= PAGE_MAX else ""))
    for hook in HOOKS:  # 하나가 실패해도 build는 끝까지 간다
        try:
            extra += __import__(hook).build_hook(out, shape, module, info) or []
        except Exception as e:
            extra.append(f"({hook} 건너뜀: {type(e).__name__}: {e})")
    (out / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

    page = render("viewer.html", title, info, out)
    (out / "preview.html").write_text(page, encoding="utf-8")

    note(path, f"v{number} 생성 {info['크기_mm']}")
    if info["조각수"] > 1:
        print(pieces_line(info["조각수"], callable(module.get("parts")), "주의: "))
    if before:
        print(f"{before['버전']}과 바뀐 점: " + " / ".join(info["바뀐점"]))
    print("\n".join(extra))
    print(f"v{number}: {out / 'preview.html'}")
    print(f"웹에서 고치고 출력 맡기기: {web_link('build') or '개발 중입니다(준비되면 이 자리에 주소가 나옵니다)'}")


def cmd_diff(name, a="", b="", *_):
    """두 버전에서 바뀐 점. 버전을 안 적으면 마지막 두 버전."""
    path = project(name)
    names = [d.name for d in versions(path)]
    if len(names) < 2:
        sys.exit("비교하려면 버전이 2개 이상 있어야 합니다.")
    a, b = (a, b) if a and b else names[-2:]
    if a not in names or b not in names:
        sys.exit(f"버전을 찾을 수 없습니다. 있는 버전: {', '.join(names)}")
    old, new = (json.loads((path / "versions" / v / "info.json").read_text(encoding="utf-8")) for v in (a, b))
    print(f"{a} → {b} 바뀐 점")
    print("\n".join("- " + t for t in changes(old, new)))
    head = lambda t: t.split(":")[0]  # "여유(어림)", "넘어짐" 같은 줄 머리로 짝짓는다
    before = {head(t): t for t in old.get("점검", [])}
    moved = [t for t in new.get("점검", []) if before.get(head(t)) != t]
    for t in moved:
        print(f"- 점검 바뀜: {before.get(head(t), '(전에는 없던 줄)')}\n    → {t}")


def spec_tables():
    """규격 사전을 분야별로 읽는다. 규격.json은 '부품', 규격/ 폴더는 파일 이름이 분야 이름."""
    files = [("부품", ROOT / "규격.json")] + [(p.stem, p) for p in sorted((ROOT / "규격").glob("*.json"))]
    tables, guides = {}, {}
    for field, path in files:
        table = json.loads(path.read_text(encoding="utf-8"))
        guides[field] = table.pop("_안내", "")
        tables[field] = table
    return tables, guides


def cmd_spec(*words):
    """나사·건전지·전자 부품·가구·건축 자재 같은 흔한 규격 치수를 찾는다. 분야 이름을 넣으면 그 분야 전체."""
    word = " ".join(words) or "목록"
    tables, guides = spec_tables()
    counts = ", ".join(f"{f}({len(t)})" for f, t in tables.items())
    if word in ("목록", "전체"):
        for field, table in tables.items():
            print(f"[{field}] " + ", ".join(table))
        print(f"\n분야: {counts}. 한 분야만 보려면 `spec 분야이름`, 하나만 찾으려면 `spec M4`.")
        return
    pyeong = re.fullmatch(r"\s*(\d+(?:\.\d+)?)?\s*평\s*", word)
    if pyeong:  # 넓이 단위 평: 1평 = 400/121㎡
        print(f"{float(pyeong[1]):g}평 = {float(pyeong[1]) * 400 / 121:,.2f}㎡ (1평 = 400/121㎡ ≈ 3.3058㎡)" if pyeong[1]
              else "1평 = 400/121㎡ ≈ 3.3058㎡, 1㎡ ≈ 0.3025평. 넓이를 바꾸려면 `spec 30평`처럼 숫자를 붙이세요.")
        if not pyeong[1]:
            return
    squash = lambda s: s.replace(" ", "").lower()
    key, parts = squash(word), [w.lower() for w in word.split()]
    found = [(f, k, v) for f, t in tables.items() for k, v in t.items() if f == word or key in squash(k) or key == squash(str(v.get("별칭", "")))]
    if not found:  # 붙여 쓴 말로 안 나오면 낱말이 모두 들어간 것을 찾는다 (예: 베어링 608)
        found = [(f, k, v) for f, t in tables.items() for k, v in t.items() if all(p in squash(k) for p in parts)]
    if not found and pyeong:
        return
    if not found:
        print(f"'{word}'은(는) 사전에 없습니다. 실물을 재서 알려 주세요.\n분야: {counts}. `spec 분야이름` 또는 `spec 목록`으로 있는 것을 볼 수 있습니다.")
        return
    for field, name, values in found:
        print(f"{name}: " + ", ".join(f"{k} {v}" + ("" if k in ("메모", "별칭") else "mm") for k, v in values.items()))
    for field in dict.fromkeys(f for f, _, _ in found):
        if guides[field]:
            print(f"[{field}] {guides[field]}")


def ask_worker(name):
    """켜 둔 엔진에 build를 맡긴다. 엔진이 없거나 대답이 없으면 None."""
    try:
        info = json.loads(WORKER.read_text(encoding="utf-8"))
        with socket.create_connection(("127.0.0.1", info["port"]), timeout=2) as conn:
            conn.settimeout(300)
            conn.sendall(json.dumps({"token": info["token"], "name": name}).encode("utf-8") + b"\n")
            return json.loads(conn.makefile("rb").readline())
    except (OSError, ValueError, KeyError):
        return None


def fast_build(name):
    """3D 엔진을 켜는 데 4초쯤 걸린다. 엔진을 따로 켜 두고 거기서 만들어 두 번째부터는 1초 안에 끝낸다."""
    reply = ask_worker(name)
    if reply is None:
        with contextlib.suppress(OSError):  # 옛 엔진이 끝나는 중이면 파일이 잠겨 있을 수 있다
            WORKER.unlink(missing_ok=True)
        child = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "worker", "-"], cwd=tempfile.gettempdir(),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), start_new_session=os.name != "nt")
        wait = time.time() + 60
        while reply is None and child.poll() is None and time.time() < wait:
            time.sleep(0.2)
            reply = WORKER.exists() and ask_worker(name) or None
    if reply is None:
        return False  # 엔진을 켜 두지 못했다. 예전처럼 이 자리에서 만든다
    print(reply["out"], end="")
    sys.exit(reply["error"] or 0)


def cmd_worker(*_):
    """엔진을 켜 둔 채 build 요청을 기다린다. 일이 없거나 kcad.py가 바뀌면 스스로 꺼진다."""
    import build123d  # noqa: F401  (미리 켜 두는 것이 목적)
    def tool_stamp():  # kcad.py뿐 아니라 도우미·명령 파일이 바뀌어도 옛 엔진을 끝낸다
        files = [ROOT / "kcad.py", ROOT / "도우미.py", *ROOT.glob("명령_*.py")]
        return max((f.stat().st_mtime for f in files if f.exists()), default=0)
    stamp, token = tool_stamp(), secrets.token_hex(16)
    server = socket.create_server(("127.0.0.1", 0))  # 이 PC 안에서만 받는다
    server.settimeout(IDLE)
    WORKER.write_text(json.dumps({"port": server.getsockname()[1], "token": token}), encoding="utf-8")
    try:
        while True:
            conn, _ = server.accept()
            with conn:
                if tool_stamp() != stamp:
                    break  # 도구가 바뀌었으면 옛 엔진은 끝낸다
                conn.settimeout(5)
                ask = json.loads(conn.makefile("rb").readline(10000))
                if not secrets.compare_digest(str(ask.get("token")), token):
                    continue
                out, error = io.StringIO(), None
                try:
                    with contextlib.redirect_stdout(out):
                        cmd_build(ask["name"])
                except SystemExit as stop:
                    error = str(stop.code or "") or None
                except Exception as problem:  # model.py 안의 오류
                    error = f"model.py 오류: {type(problem).__name__}: {problem}"
                conn.sendall(json.dumps({"out": out.getvalue(), "error": error}).encode("utf-8") + b"\n")
    except (OSError, ValueError):
        pass  # 10분 동안 일이 없었거나 요청이 깨졌다
    finally:
        with contextlib.suppress(OSError):
            if token in WORKER.read_text(encoding="utf-8"):
                WORKER.unlink()


def read_stl(stl):
    data = stl.read_bytes()
    return [struct.unpack_from("<12f", data, 84 + i * 50) for i in range(struct.unpack_from("<I", data, 80)[0])]


def cross(u, v):
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


def dot(u, v):
    return u[0] * v[0] + u[1] * v[1] + u[2] * v[2]


def thinnest(stl, limit=1.2, samples=600):
    """limit보다 얇은 곳 중 가장 얇은 두께 mm(없으면 None). 자리까지 알려면 thin_spot."""
    spot = thin_spot(stl, limit, samples * 4)
    return spot[0] if spot else None


def thin_spot(stl, limit=1.2, samples=2400):
    """벽 겉에서 안쪽으로 선을 쏴 마주 보는 면까지 잰다. 가장 얇은 곳의 (두께, (x, y, z)) 또는 None.
    넓은 면일수록 여러 점에서 재는 간이 점검이라, 좁은 곳을 놓칠 수 있다."""
    import numpy as np
    f = np.array([row[3:12] for row in read_stl(stl)], float).reshape(-1, 3, 3)
    n = np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0])
    size = np.linalg.norm(n, axis=1)
    f, n, size = f[size > 1e-9], n[size > 1e-9], size[size > 1e-9]
    n = n / size[:, None]
    # 삼각형마다 가운데 1점 + 넓이에 비례한 점들(같은 모양이면 늘 같은 자리)
    pick = np.linspace(0, len(f) - 1, min(len(f), samples)).astype(int)
    where = np.concatenate([pick, np.searchsorted(np.cumsum(size), (np.arange(samples) + 0.5) / samples * size.sum()).clip(0, len(f) - 1)])
    r = np.random.default_rng(7).random((len(where), 2))
    r[:len(pick)] = (4 / 9, 0.5)  # 무게중심
    a = np.sqrt(r[:, 0])
    w = np.stack([1 - a, a * (1 - r[:, 1]), a * r[:, 1]], 1)
    p = (f[where] * w[:, :, None]).sum(1)
    low, high = f.min(1), f.max(1)
    best = None
    for o, d in zip(p, -n[where]):
        o2 = o + d * 1e-4
        reach = o2 + d * limit
        near = ((low <= np.maximum(o2, reach) + 1e-6) & (high >= np.minimum(o2, reach) - 1e-6)).all(1)
        near &= n @ d > 0.8  # 마주 보는 면만. 뾰족한 모서리를 벽으로 착각하지 않게
        t = f[near]
        if not len(t):
            continue
        u, v = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        h = np.cross(d, v)
        det = (u * h).sum(1)
        ok = np.abs(det) > 1e-9
        s = o2 - t[ok][:, 0]
        q = np.cross(s, u[ok])
        x, y = (s * h[ok]).sum(1) / det[ok], (q @ d) / det[ok]
        far = (v[ok] * q).sum(1) / det[ok]
        far = far[(x >= 0) & (y >= 0) & (x + y <= 1) & (far > 0) & (far < limit - 0.01)]
        if len(far) and (best is None or far.min() < best[0]):
            best = float(far.min()), tuple(float(c) for c in o)
    return best


def overhang(stl):
    """받침 없이 뽑기 어려운 면(수직에서 45도 넘게 매달림, 바닥 면 제외)의 넓이 mm2."""
    faces = read_stl(stl)
    floor = min(z for f in faces for z in f[5::3])
    total = 0.0
    for f in faces:
        a, b, c = f[3:6], f[6:9], f[9:12]
        u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        length = math.hypot(*n)
        if length and n[2] / length < -0.72 and max(a[2], b[2], c[2]) > floor + 0.1:
            total += length / 2
    return total


REFERENCE_ONLY = "※ 참고용 간이 점검입니다. 안전을 보증하지 않습니다. 사람이나 무거운 물건을 받치는 부품은 반드시 시험 출력으로 확인하세요."
# 버티는 힘 계산에 쓰는 낮춰 잡은 가정값(MPa). 재료 시험값이 아니다.
ALLOWED = {"PLA": 10, "PETG": 8, "ABS": 6}
# 휘는 정도 계산에 쓰는 낮춰 잡은 가정값(MPa). 출력물은 원재료보다 무르다고 보았다.
STIFF = {"PLA": 2300, "PETG": 1500, "ABS": 1600}
MATERIALS = [
    "PLA: 단단하지만 충격에 깨지기 쉽고 열에 약함(약 55℃부터 물러짐). 실내 소품용.",
    "PETG: 조금 덜 단단하지만 질김(약 70℃). 걸이·생활 부품용.",
    "ABS: 열에 강함(약 90℃). 출력이 까다로워 업체에 맡기는 것을 권장.",
]


def hull(points):
    """바닥에 닿는 점들의 바깥 테두리(반시계 방향)."""
    points = sorted(set(points))
    if len(points) < 3:
        return points
    def half(seq):
        out = []
        for p in seq:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) <= (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]):
                out.pop()
            out.append(p)
        return out[:-1]
    return half(points) + half(points[::-1])


def tipping(stl, load=None):
    """무게중심이 바닥 테두리 안에 있는지 보고, 몇 도 기울면 넘어가는지 계산한다."""
    faces = read_stl(stl)
    floor = min(z for f in faces for z in f[5::3])
    volume, center = 0.0, [0.0, 0.0, 0.0]
    for f in faces:
        a, b, c = f[3:6], f[6:9], f[9:12]
        v = dot(a, cross(b, c)) / 6
        volume += v
        for i in range(3):
            center[i] += v * (a[i] + b[i] + c[i]) / 4
    if volume <= 0:
        return None
    center = [x / volume for x in center]
    what = "물건만 놓았을 때"
    mass = volume / 1000 * PLA_DENSITY  # g. 속을 꽉 채운 PLA로 본 무게
    if load:
        own, extra = mass, load["kg"] * 1000
        center = [(center[i] * own + load["위치"][i] * extra) / (own + extra) for i in range(3)]
        what = f"{load.get('이름', '물건')} {extra:.0f}g을 올렸을 때"
        mass = own + extra
    edge = hull([(round(f[i], 2), round(f[i + 1], 2)) for f in faces for i in (3, 6, 9) if f[i + 2] <= floor + 0.05])
    if len(edge) < 3:
        return "넘어짐: 바닥에 닿는 면이 거의 없어 혼자 서기 어렵습니다."
    margin = min(((b[0] - a[0]) * (center[1] - a[1]) - (b[1] - a[1]) * (center[0] - a[0])) / math.dist(a, b)
                 for a, b in zip(edge, edge[1:] + edge[:1]))
    if margin <= 0:
        return f"넘어짐: {what} 무게중심이 바닥 밖이라 넘어집니다."
    angle = math.degrees(math.atan2(margin, max(center[2] - floor, 0.001)))
    verdict = "쉽게 넘어질 수 있습니다" if angle < 10 else "보통입니다" if angle < 25 else "안정적인 편입니다"
    # 맨 위를 옆으로 미는 힘 × 높이 = 무게 × (무게중심에서 바닥 테두리까지 거리) 일 때 넘어가기 시작한다
    top = max(z for f in faces for z in f[5::3]) - floor
    push = mass * margin / max(top, 0.001)
    return (f"넘어짐: {what} 약 {angle:.0f}도 기울면 넘어갑니다({verdict}). 무게중심 높이 약 {center[2] - floor:.0f}mm, "
            f"맨 위를 옆으로 약 {push:.0f}g의 힘으로 밀면 넘어가기 시작합니다(속을 꽉 채운 PLA 기준 어림).")


def holding_limit(arm):
    """막대가 견딜 무게 어림 {재료: kg}. holding()과 goal 명령이 같은 식을 쓴다."""
    z = math.pi * arm["지름"] ** 3 / 32 if "지름" in arm else arm["폭"] * arm["두께"] ** 2 / 6
    return {m: s * z * (4 if arm.get("받침") == "양쪽" else 1) / arm["길이"] / 9.8 for m, s in ALLOWED.items()}


def holding(arm):
    """막대(판 또는 둥근 봉)에 무게가 걸린다고 보고 견딜 무게·처짐·여유를 어림한다(보 공식).

    arm: 길이, 그리고 판이면 폭·두께, 둥근 봉이면 지름. "받침": "양쪽"이면 양 끝을 받치고 가운데에 무게,
    없으면 한쪽만 고정하고 끝에 무게. "kg"을 적으면 그 무게에서의 여유와 처짐도 낸다.
    """
    name, length = arm.get("이름", "팔"), arm["길이"]
    if "지름" in arm:
        size, word, power = arm["지름"], "지름을", 3
        inertia = math.pi * size ** 4 / 64
    else:
        size, word, power = arm["두께"], "두께를", 2
        inertia = arm["폭"] * size ** 3 / 12
    both = arm.get("받침") == "양쪽"
    bend = 48 if both else 3
    where = "가운데(양쪽 받침)" if both else "끝"
    limit = holding_limit(arm)  # kg

    def sag(m, kg):  # mm
        return kg * 9.8 * length ** 3 / (bend * STIFF[m] * inertia)

    found = [f"버티는 힘(어림): {name} {where}에 {', '.join(f'{m} {v:.1f}kg' for m, v in limit.items())} 안팎. "
             "층 방향·속 채움·나사·벽 상태에 따라 훨씬 약할 수 있습니다."]
    kg = arm.get("kg")
    if kg:
        line = f"여유(어림): {kg:g}kg을 걸면 " + ", ".join(f"{m} {v / kg:.1f}배(처짐 {sag(m, kg):.1f}mm)" for m, v in limit.items()) + ". 2배 이상을 권장합니다."
        need = [f"{m} {size * (2 * kg / v) ** (1 / power):.1f}mm" for m, v in limit.items() if v < 2 * kg]
        if need:
            line += f" 2배가 되려면 {word} {', '.join(need)} 이상으로 하세요."
        found.append(line)
    else:
        found.append("휘는 정도(어림): 위 무게를 걸면 " + ", ".join(f"{m} {sag(m, v):.1f}mm" for m, v in limit.items())
                     + " 처집니다. 걸 무게를 알려 주시면 여유(몇 배 버티는지)도 계산합니다.")
    found.append("오래 걸어 둘 때: 플라스틱은 시간이 지나면 서서히 늘어집니다. 계속 걸어 둘 무게는 위 값의 절반 이하로 잡고, "
                 "더운 곳(차 안·창가)에는 PLA를 피하세요.")
    return found


def cmd_calc(length, width, thick, kg="", support="", *_):
    """모델 없이 막대 하나만 빨리 계산한다. 둥근 봉은 폭 자리에 "봉", 두께 자리에 지름."""
    arm = {"이름": "막대", "길이": float(length), "받침": support}
    arm.update({"지름": float(thick)} if width == "봉" else {"폭": float(width), "두께": float(thick)})
    if kg:
        arm["kg"] = float(kg)
    print("\n".join("- " + t for t in holding(arm)))
    print(REFERENCE_ONLY)


def diagnose(stl, module):
    found = []
    if len(read_stl(stl)) > 40000:
        found.append("벽 두께: 모양이 복잡해 이 화면에서는 생략했습니다(AI에게 점검을 요청하세요).")
    else:
        found.append(wall_line(stl))
    if module.get("MOUNT"):  # 벽·자석·끼움·접착처럼 혼자 서지 않는 물건
        found.append(f"넘어짐: 혼자 세워 두는 물건이 아니라서({module['MOUNT']}) 계산하지 않았습니다.")
    else:
        line = tipping(stl, module.get("LOAD"))
        if line:
            found.append(line)
    if "ARM" not in module:
        found.append("버티는 힘: 힘을 받는 부분이 정해지지 않아 계산하지 않았습니다.")
        load = module.get("LOAD")
        if module.get("MOUNT") and isinstance(load, dict) and load.get("kg"):
            found.append(f"걸 무게: {load.get('이름', '물건')} {load['kg']:g}kg은 버티는 힘 계산에 쓰지 않았습니다. "
                         "무게를 받치는 부분을 ARM으로 정하면 계산합니다.")
        return found
    arm, notes = arm_values(module["ARM"], module.get("PARAMS", {}))
    return found + notes + (holding(arm) if arm else [])


def arm_values(arm, params):
    """ARM 값 가운데 PARAMS 이름("두께")으로 적은 것을 지금 PARAMS 숫자로 바꾼다. 쓴 치수 한 줄과 어긋난 곳 알림을 같이 돌려준다."""
    arm, notes = dict(arm), []
    numbers = [v for v in params.values() if isinstance(v, (int, float))]
    for key in ("길이", "폭", "두께", "지름", "kg"):
        value = arm.get(key)
        if isinstance(value, str):
            if not isinstance(params.get(value), (int, float)):
                return None, [f"버티는 힘: ARM의 {key} 값 '{value}'을(를) PARAMS에서 찾지 못해 계산하지 않았습니다."]
            arm[key] = params[value]
        elif (key != "kg" and isinstance(value, (int, float)) and isinstance(params.get(key), (int, float))
              and params[key] != value and value not in numbers):
            notes.append(f"확인: ARM의 {key} {value:g}mm가 PARAMS {key} {params[key]:g}mm와 다릅니다. "
                         f"ARM에 \"{key}\": \"{key}\"처럼 적으면 PARAMS를 따라갑니다.")
    used = "·".join(f"{k} {arm[k]:g}" for k in ("길이", "폭", "두께", "지름") if isinstance(arm.get(k), (int, float)))
    notes.append(f"버티는 힘 계산 기준: {used}mm" + (f", {arm['kg']:g}kg" if arm.get("kg") else "") + ".")
    return arm, notes


def pieces_line(count, parted, lead=""):
    """조각이 여러 개일 때 알림. 부품(parts)으로 나눈 물건이면 그대로 두어도 된다고 알린다."""
    if parted:
        return f"모델이 {count}개 조각입니다. 부품을 따로 만드는 물건이라 괜찮습니다(부품_이름.stl로 하나씩 출력)."
    return f"{lead}모델이 {count}개 조각으로 나뉘어 있습니다. 한 덩어리여야 하면 붙는 곳을 확인하세요."


def printer_bed(word):
    """프린터 이름으로 규격 사전(프린터)에서 출력 범위를 찾는다. 못 찾으면 (None, 알림)."""
    table = spec_tables()[0].get("프린터", {})
    squash = lambda s: s.replace(" ", "").replace("-", "").lower()
    key = squash(word)
    names = {k: [squash(k)] + [squash(a) for a in ([v["별칭"]] if isinstance(v.get("별칭"), str) else v.get("별칭", []))]
             for k, v in table.items()}  # "별칭": 같은 프린터의 다른 이름(예: X1 Carbon)
    hits = ([k for k, ns in names.items() if key in ns] or [k for k, ns in names.items() if any(n.endswith(key) for n in ns)]
            or [k for k, ns in names.items() if any(key in n for n in ns)])
    if len(hits) != 1:
        why = f"여러 개({', '.join(hits)})라" if hits else "규격 사전에 없어"
        return None, f"프린터 '{word}'이(가) {why} 일반 가정용 기준으로 봤습니다. `spec 프린터`로 이름을 확인하세요."
    size = table[hits[0]]
    return (hits[0], (size["가로"], size["세로"], size["높이"])), ""


def model_printer(model):
    """model.py의 PRINTER = "이름"을 읽는다(실행하지 않고 글자만 본다)."""
    with contextlib.suppress(Exception):
        for node in ast.parse(model.read_text(encoding="utf-8")).body:
            if (isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "PRINTER" for t in node.targets)
                    and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)):
                return node.value.value.strip()
    return ""


def place_word(point, low, high):
    """모델 안의 자리를 말로 바꾼다(예: 오른쪽·앞·위)."""
    words = []
    for value, a, b, names in zip(point, low, high, (("왼쪽", "오른쪽"), ("앞", "뒤"), ("아래", "위"))):
        part = (value - a) / (b - a) if b > a else 0.5
        if part < 0.34 or part > 0.66:
            words.append(names[part > 0.5])
    return "·".join(words) or "가운데"


def wall_line(stl):
    spot = thin_spot(stl)
    if spot is None:
        return "벽 두께: 1.2mm보다 얇은 곳을 찾지 못했습니다."
    points = [f[i:i + 3] for f in read_stl(stl) for i in (3, 6, 9)]
    low, high = [min(c) for c in zip(*points)], [max(c) for c in zip(*points)]
    at = ", ".join(f"{v:.1f}" for v in spot[1])
    return (f"벽 두께: 약 {spot[0]:.1f}mm인 곳이 있습니다(1.2mm 이상 권장). "
            f"가장 얇은 자리: {place_word(spot[1], low, high)} (x, y, z = {at}).")


def cmd_check(name, *printer):
    path = project(name)
    done = versions(path)
    if not done:
        sys.exit("먼저 build를 실행하세요.")
    info = json.loads((done[-1] / "info.json").read_text(encoding="utf-8"))
    size, area = info["크기_mm"], overhang(done[-1] / "model.stl")
    found = []
    if info["조각수"] > 1:
        found.append(pieces_line(info["조각수"], any(done[-1].glob("부품_*.stl"))))
    if "점검" not in info:
        sys.exit("점검 내용이 없는 옛 버전입니다. build를 다시 실행하세요.")
    for line in info["점검"]:
        found.append(wall_line(done[-1] / "model.stl") if "이 화면에서는 생략" in line else line)
    word = " ".join(printer).strip() or model_printer(done[-1] / "model.py")  # check 이름 A1 mini, 또는 model.py의 PRINTER
    bed, why = printer_bed(word) if word else (None, "")
    if why:
        found.append(why)
    if bed:
        box = "×".join(f"{v:g}" for v in bed[1])
        over = any(s > limit for s, limit in zip(sorted(size), sorted(bed[1])))
        found.append(f"{bed[0]} 출력 범위({box}mm)" + ("를 넘습니다. 나눠서 출력하거나 업체에 확인하세요." if over else " 안에 들어갑니다."))
    elif any(s > limit for s, limit in zip(sorted(size), (220, 220, 250))):
        found.append("일반 가정용 프린터의 출력 범위(220×220×250mm)를 넘습니다. 나눠서 출력하거나 업체에 확인하세요.")
    if area > 100:
        found.append(f"받침이 필요할 수 있는 면의 넓이는 약 {area / 100:.1f} cm2입니다.")
    try:
        found += __import__("명령_인쇄성").줄들(done[-1] / "model.stl")  # 닫힌 모양·바닥 닿는 면·공중 평면
    except Exception as e:  # 보강 점검이 막혀도 기본 점검은 그대로 낸다
        found.append(f"출력 가능성 보강 점검을 건너뛰었습니다({type(e).__name__}).")
    try:
        found += __import__("명령_인쇄성").크기_일치(done[-1] / "model.py", size)  # 말한 크기와 실제 크기
    except Exception:
        pass
    print(f"{done[-1].name} 점검 ({' x '.join(map(str, size))} mm)")
    print("\n".join("- " + t for t in found))
    print("재료 안내")
    print("\n".join("- " + t for t in MATERIALS))
    print(REFERENCE_ONLY)
    print("틈과 힘이 가해지는 방향은 자동으로 확인할 수 없습니다. AI가 설계지침.md에 따라 확인하도록 하세요.")


def cmd_feedback(name, text="", *_):
    path = project(name)
    done = versions(path)
    if not done or not text:
        sys.exit("의견을 남기려면 만든 버전이 있어야 합니다. 의견도 입력해 주세요.")
    note(path, f"{done[-1].name} 의견: {text}")
    (path / "확정.txt").unlink(missing_ok=True)  # 새 의견이 오면 확정 해제
    print(f"{done[-1].name}에 의견을 기록했습니다. model.py를 고친 뒤 build를 실행하세요.")


def cmd_revert(name, version="", *_):
    """예전 버전의 model.py로 되돌린다. 지금 model.py는 .bak 파일로 남긴다."""
    path = project(name)
    names = [d.name for d in versions(path)]
    have = f"있는 버전: {', '.join(names) or '없음(먼저 build를 실행하세요)'}"
    if not version:
        sys.exit(f"되돌릴 버전을 적어 주세요(예: revert {name} v1). {have}")
    version = version if version.startswith("v") else f"v{version}"
    source = path / "versions" / version / "model.py"
    if version not in names or not source.exists():
        sys.exit(f"버전을 찾을 수 없습니다: {version}. {have}")
    current = path / "model.py"
    if current.exists() and current.read_bytes() == source.read_bytes():
        print(f"지금 model.py가 이미 {version}과 같습니다. 바꾼 것이 없습니다.")
        return
    kept = ""
    if current.exists():
        kept = f"model_되돌리기전_{datetime.datetime.now():%m%d-%H%M%S}.bak"
        shutil.copy(current, path / kept)
    shutil.copy(source, current)
    note(path, f"{version}의 model.py로 되돌림" + (f"(전 것: {kept})" if kept else ""))
    print(f"{version}의 model.py로 되돌렸습니다." + (f" 전 것은 {kept}로 남겼습니다." if kept else "")
          + " build를 실행하면 새 버전으로 만들어집니다.")


def cmd_approve(name, version="", *_):
    path = project(name)
    names = [d.name for d in versions(path)]
    version = version or (names[-1] if names else "")
    if version not in names:
        sys.exit(f"버전을 찾을 수 없습니다: {version}")
    (path / "확정.txt").write_text(version, encoding="utf-8")
    note(path, f"{version} 확정")
    print(f"{version} 확정")


def cmd_order(name, count="1", material="PLA", color="", *_):
    path = project(name)
    mark = path / "확정.txt"
    if not mark.exists():
        sys.exit("아직 확정하지 않았습니다. 먼저 approve를 실행하세요.")
    out = path / "versions" / safe(mark.read_text(encoding="utf-8").strip())
    info = json.loads((out / "info.json").read_text(encoding="utf-8"))
    sheet = (
        f"[3D 프린트 견적 요청]\n물건: {name} ({info['버전']})\n"
        f"크기: {' x '.join(map(str, info['크기_mm']))} mm ({' x '.join(f'{v / 25.4:.2f}' for v in info['크기_mm'])} inch)\n부피: {info['부피_cm3']} cm3\n"
    )
    try:  # 재료·수량·무게·시간·방향 어림
        sheet += "\n".join(__import__("명령_출력").주문서(name, count, material, color)) + "\n납기: (직접 적어 주세요)\n"
    except Exception:
        sheet += "재질: (PLA / PETG / ABS)\n색상:\n수량:\n납기: (직접 적어 주세요)\n"
    files = [f for f in ("model.stl", "model.3mf", "model.step", "도면.svg", "도면_KS.svg", "도면_실제크기.svg", "치수도면.svg", "도면.dxf", "배치도.svg", "배치도.dxf", "시험조각.stl")
             if (out / f).exists()]
    files += sorted(f.name for f in out.glob("*.stl") if f.name.startswith(("부품_", "조각_", "핀")))
    laid = None
    with contextlib.suppress(Exception):  # 바닥에 눕힌 그대로 뽑으면 되는 파일(방향을 업체가 다시 고르지 않게)
        o = __import__("명령_출력")
        tris = o.삼각형읽기(out / "model.stl")
        best = o._추천(o.방향평가(tris), info.get("힘방향", ""))
        if not o._힘필요(info) and best["방향"] != "-Z":
            with tempfile.TemporaryDirectory() as tmp:
                o.바이너리쓰기(o.눕히기(tris, best["방향"]), Path(tmp) / "laid.stl")
                laid = (Path(tmp) / "laid.stl").read_bytes()
    if laid:
        sheet += "출력용_눕힘.stl: 위 출력 방향대로 바닥에 눕혀 둔 파일입니다. 돌리지 말고 그대로 뽑으시면 됩니다(크기·모양은 model.stl과 같음, 둘 중 하나만 출력).\n"
    sheet += f"첨부: {', '.join(files + (['출력용_눕힘.stl'] if laid else []))}\n"
    if "시험조각.stl" in files:
        sheet += "요청: 시험조각.stl을 먼저 1개 뽑아 맞는지 확인한 뒤 본품을 진행해 주세요.\n"
    target = path / f"주문_{name}_{info['버전']}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(out / f, f)
        if laid:
            z.writestr("출력용_눕힘.stl", laid)
        z.writestr("견적요청서.txt", sheet)
    note(path, f"{info['버전']} 주문 묶음 생성")
    print(f"{target}\n자동으로 발송되지 않으니 업체에 직접 보내세요. 업체 목록: vendors.json")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    commands = {k[4:]: v for k, v in globals().items() if k.startswith("cmd_")}
    for extra_file in EXTRA_COMMANDS:  # 파일 하나가 깨져도 나머지 명령은 돌아간다
        try:
            commands.update({k[4:]: v for k, v in vars(__import__(extra_file)).items() if k.startswith("cmd_")})
        except Exception as e:
            print(f"({extra_file} 불러오기 실패: {type(e).__name__}: {e})", file=sys.stderr)
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    command, args = sys.argv[1], sys.argv[2:]

    def run():
        if command == "build" and args and not os.environ.get("KCAD_SLOW"):
            fast_build(args[0])
        if any(str(a).strip().strip('"').lower().endswith(".dwg") for a in args):  # DWG는 여기서 한 번만 DXF로 바꿔 넘긴다
            바꾼값 = __import__("명령_대조").dwg바꾸기(command, args)
            if 바꾼값 is None:
                return
            args[:] = 바꾼값
        try:
            commands[command](*args)
        except TypeError as e:  # 이름 같은 필수 값을 빼먹음
            if "positional argument" not in str(e) or e.__traceback__.tb_next:  # 명령 안에서 난 오류는 그대로 알린다
                raise
            sys.exit(__doc__)

    started, result, error, seen = time.time(), "성공", "", io.StringIO()
    try:
        if command == "spec":  # 사전에 없던 이름을 남겨 다음에 채운다
            with contextlib.redirect_stdout(seen):
                run()
        else:
            run()
    except SystemExit as e:
        if e.code not in (None, 0):
            result, error = "실패", "값 빠짐" if e.code is __doc__ else str(e.code)[:200]
        raise
    except KeyboardInterrupt:  # serve를 사람이 끈 것
        raise
    except BaseException as e:
        result, error = "실패", f"{type(e).__name__}: {e}"
        raise
    finally:
        if seen.getvalue():
            print(seen.getvalue(), end="")
            result = seen.getvalue() if result == "성공" else result
        if command not in ("worker", "selftest"):
            with contextlib.suppress(Exception):
                __import__("명령_발전").기록(command, args, result, time.time() - started, error)
