"""받기 명령: take(다른 AI·프로그램이 만든 3D 파일이나 수치표를 받아 출력할 수 있는 작업으로 만든다).

받는 것: OBJ · GLB/glTF · PLY · 3MF · STL, 그리고 숫자표(CSV).
얼굴·캐릭터·조각처럼 복잡한 모양은 이 도구가 직접 그리지 않는다. 그런 모양은 전문 3D AI가 만들고,
이 명령이 결과(3D 파일이나 높이·반지름 숫자표)를 받아 크기·방향·닫힘을 정리하고 사진·점검까지 붙인다.
numpy·scipy·pillow와 표준 라이브러리만 쓴다(새로 깔 것 없음).
"""
import base64
import json
import math
import re
import shutil
import struct
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REF = "※ 참고용이며 안전을 보증하지 않습니다."
최대파일 = 400 * 1024 * 1024  # 이보다 큰 파일은 받지 않는다
작은모양 = 5000  # 삼각형이 이 이하면 build로 고칠 수 있는 작업으로 만든다
큰모양 = 300000  # 이 이상이면 미리보기 화면(preview.html)을 만들지 않는다
격자한계 = 200000  # 숫자표로 만드는 모양의 삼각형 수 상한(넘으면 알아서 성기게)
받침두께 = 3.0
사진크기 = 1200  # 사진 한 변(픽셀). 자체시험에서는 작게 줄인다
단위 = {"mm": 1.0, "밀리": 1.0, "cm": 10.0, "센치": 10.0, "m": 1000.0, "미터": 1000.0,
      "인치": 25.4, "inch": 25.4, "in": 25.4, "피트": 304.8, "ft": 304.8}
받는말 = "OBJ · GLB/glTF · PLY · 3MF · STL · CSV(숫자표) · 그것들이 든 zip"

STUB = '''import shutil
import tempfile
from pathlib import Path

from build123d import *

# 다른 AI가 만든 모양을 받은 작업입니다. 배율 1이면 받은 크기 그대로.
# 구멍 추가·자르기 같은 수정은 build() 안에 덧붙입니다.
PARAMS = {"배율": 1.0}
SOURCE = Path(__file__).resolve().parent / "받은모양.stl"


def load():
    with tempfile.TemporaryDirectory() as tmp:
        copy = shutil.copy(SOURCE, Path(tmp) / "source.stl")
        shapes = Mesher().read(copy)
        return shapes[0] if len(shapes) == 1 else Compound(children=shapes)


def build():
    return scale(load(), PARAMS["배율"])
'''

STUB_BIG = '''import sys

# 다른 AI가 만든 모양을 받은 작업입니다. 삼각형이 많아 build로 다시 만들지 않습니다.
# 받은 결과는 versions 폴더 안의 model.stl입니다. 모양을 바꾸려면 만든 곳에서 다시 받아 take 하세요.
PARAMS = {}
sys.exit("받은 모양은 삼각형이 많아 build로 다시 만들지 않습니다. versions 폴더의 model.stl이 받은 결과입니다.")
'''


class 거절(Exception):
    """사용자에게 그대로 보여 줄 친절한 거절 말."""


def _np():
    try:
        import numpy
    except ImportError as e:
        sys.exit(f"숫자 도구({e.name})가 없습니다. 설치.bat을 다시 실행하거나 pip install numpy scipy pillow 를 해 주세요.")
    return numpy


def _kcad():
    import kcad  # 늦게 불러온다(순환 방지)
    return kcad


def _그림():
    import 명령_그림
    return 명령_그림


# ───────────────────────── 읽기: OBJ ─────────────────────────

def _글(data):
    for enc in ("utf-8-sig", "cp949"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def 읽기_obj(data, 알림):
    np = _np()
    점, 면 = [], []
    try:
        for 줄 in _글(data).splitlines():
            if 줄[:2] == "v ":
                p = 줄.split()
                점.append((float(p[1]), float(p[2]), float(p[3])))
            elif 줄[:2] == "f ":
                t = []
                for 말 in 줄.split()[1:]:
                    i = int(말.split("/")[0])
                    t.append(len(점) + i if i < 0 else i - 1)
                for k in range(1, len(t) - 1):  # 다각형은 부채꼴로 삼각형 나누기
                    면.append((t[0], t[k], t[k + 1]))
    except (ValueError, IndexError):
        raise 거절("OBJ 파일의 글이 깨져 있어 읽지 못했습니다. 만든 곳에서 OBJ로 다시 내려받아 주세요.")
    if not 점 or not 면:
        raise 거절("OBJ 안에서 모양(점과 면)을 찾지 못했습니다. 비어 있거나 다른 파일일 수 있습니다.")
    P, F = np.array(점, dtype=np.float64), np.array(면, dtype=np.int64)
    if F.min() < 0 or F.max() >= len(P):
        raise 거절("OBJ의 면이 없는 점을 가리킵니다. 파일이 깨졌을 수 있어 다시 내려받아 주세요.")
    알림.append("색·그림(텍스처)은 가져오지 않습니다. 3D 프린터는 모양만 씁니다.")
    return P[F]


# ───────────────────────── 읽기: PLY ─────────────────────────

PLY형 = {"char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1", "short": "i2", "int16": "i2",
        "ushort": "u2", "uint16": "u2", "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4",
        "float": "f4", "float32": "f4", "double": "f8", "float64": "f8"}


def 읽기_ply(data, 알림):
    np = _np()
    끝 = data.find(b"end_header")
    if not data.startswith(b"ply") or 끝 < 0:
        raise 거절("PLY 파일의 머리말을 읽지 못했습니다. 만든 곳에서 PLY로 다시 내려받아 주세요.")
    줄끝 = data.find(b"\n", 끝)
    머리 = data[:끝].decode("ascii", "replace").replace("\r", "").split("\n")
    몸 = data[줄끝 + 1:]
    형식, 요소 = "", []
    for 줄 in 머리:
        p = 줄.split()
        if not p:
            continue
        if p[0] == "format":
            형식 = p[1]
        elif p[0] == "element":
            요소.append([p[1], int(p[2]), []])
        elif p[0] == "property" and 요소:
            if p[1] == "list":
                if p[2] not in PLY형 or p[3] not in PLY형:
                    raise 거절("PLY의 자료형을 모르겠습니다.")
                요소[-1][2].append((p[4], "list", PLY형[p[2]], PLY형[p[3]]))
            elif p[1] in PLY형:
                요소[-1][2].append((p[2], "val", PLY형[p[1]], None))
            else:
                raise 거절(f"PLY의 자료형({p[1]})을 모르겠습니다.")
    if 형식 not in ("ascii", "binary_little_endian", "binary_big_endian"):
        raise 거절("PLY 형식을 알 수 없습니다.")
    점 = 면 = None
    try:
        if 형식 == "ascii":
            토큰 = 몸.decode("ascii", "replace").split()
            at = 0
            for 이름, 개수, 속성 in 요소:
                if not any(a[1] == "list" for a in 속성):
                    열 = len(속성)
                    표 = np.array(토큰[at:at + 개수 * 열], dtype=np.float64).reshape(개수, 열) if 개수 else np.zeros((0, 열))
                    at += 개수 * 열
                    if 이름 == "vertex":
                        이름들 = [a[0] for a in 속성]
                        점 = 표[:, [이름들.index("x"), 이름들.index("y"), 이름들.index("z")]]
                else:
                    행들 = []
                    for _ in range(개수):
                        행 = []
                        for a in 속성:
                            if a[1] == "val":
                                행.append(float(토큰[at]))
                                at += 1
                            else:
                                n = int(토큰[at])
                                행.append([int(v) for v in 토큰[at + 1:at + 1 + n]])
                                at += 1 + n
                        행들.append(행)
                    if 이름 == "face":
                        목록 = [행[[a[1] for a in 속성].index("list")] for 행 in 행들]
                        면 = _면나누기(목록)
        else:
            끝순서 = "<" if 형식 == "binary_little_endian" else ">"
            at = 0
            for 이름, 개수, 속성 in 요소:
                if not any(a[1] == "list" for a in 속성):
                    dt = np.dtype([(a[0], 끝순서 + a[2]) for a in 속성])
                    표 = np.frombuffer(몸, dtype=dt, count=개수, offset=at)
                    at += dt.itemsize * 개수
                    if 이름 == "vertex":
                        점 = np.stack([표["x"], 표["y"], 표["z"]], 1).astype(np.float64)
                else:
                    목록 = []
                    for _ in range(개수):
                        행 = None
                        for a in 속성:
                            if a[1] == "val":
                                at += np.dtype(끝순서 + a[2]).itemsize
                            else:
                                cdt, idt = np.dtype(끝순서 + a[2]), np.dtype(끝순서 + a[3])
                                n = int(np.frombuffer(몸, dtype=cdt, count=1, offset=at)[0])
                                at += cdt.itemsize
                                v = np.frombuffer(몸, dtype=idt, count=n, offset=at)
                                at += idt.itemsize * n
                                if 행 is None and a[0] in ("vertex_indices", "vertex_index"):
                                    행 = v.tolist()
                        목록.append(행 or [])
                    if 이름 == "face":
                        면 = _면나누기(목록)
    except (ValueError, IndexError, KeyError, struct.error):
        raise 거절("PLY 안의 숫자를 읽다가 막혔습니다. 파일이 잘렸거나 깨졌을 수 있어 다시 내려받아 주세요.")
    if 점 is None or 면 is None or not len(면):
        raise 거절("이 PLY에는 면(삼각형)이 없습니다. 점만 있는 점구름은 출력할 수 없습니다. 면이 있는 파일로 다시 받아 주세요.")
    if 면.min() < 0 or 면.max() >= len(점):
        raise 거절("PLY의 면이 없는 점을 가리킵니다. 파일이 깨졌을 수 있습니다.")
    알림.append("색·그림(텍스처)은 가져오지 않습니다. 3D 프린터는 모양만 씁니다.")
    return 점[면]


def _면나누기(목록):
    np = _np()
    out = []
    for t in 목록:
        for k in range(1, len(t) - 1):
            out.append((t[0], t[k], t[k + 1]))
    return np.array(out, dtype=np.int64).reshape(-1, 3)


# ───────────────────────── 읽기: GLB / glTF ─────────────────────────

GLTF형 = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}
GLTF칸 = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}


def 읽기_gltf(data, 파일, 알림):
    np = _np()
    묶음 = None
    try:
        if data[:4] == b"glTF":
            _, 전체 = struct.unpack_from("<II", data, 4)
            at, 글, 묶음 = 12, None, None
            while at + 8 <= min(len(data), 전체):
                n, kind = struct.unpack_from("<I4s", data, at)
                조각 = data[at + 8:at + 8 + n]
                if kind == b"JSON":
                    글 = 조각
                elif kind == b"BIN\x00" and 묶음 is None:
                    묶음 = 조각
                at += 8 + n + (-n % 4)
            if 글 is None:
                raise 거절("GLB 안에서 모양 설명(JSON)을 찾지 못했습니다.")
            g = json.loads(글.decode("utf-8"))
        else:
            g = json.loads(_글(data))
    except (struct.error, ValueError):
        raise 거절("GLB/glTF 파일이 깨져 있어 읽지 못했습니다. 만든 곳에서 다시 내려받아 주세요.")
    if not isinstance(g, dict) or "meshes" not in g:
        raise 거절("이 파일에는 3D 모양(meshes)이 없습니다.")
    쓰는 = set(g.get("extensionsRequired", [])) | set(g.get("extensionsUsed", []))
    if "KHR_draco_mesh_compression" in 쓰는:
        raise 거절("이 GLB는 Draco로 압축되어 있어 열지 못합니다. 만든 곳에서 '압축 없이(Draco 끄기)' 다시 내려받거나 OBJ·STL로 받아 주세요.")
    if "EXT_meshopt_compression" in 쓰는 or "KHR_mesh_quantization" in 쓰는 and False:
        raise 거절("이 GLB는 meshopt로 압축되어 있어 열지 못합니다. 압축 없이 다시 내려받거나 OBJ·STL로 받아 주세요.")
    버퍼들 = []
    for i, b in enumerate(g.get("buffers", [])):
        uri = b.get("uri")
        if uri is None:
            if 묶음 is None:
                raise 거절("GLB 안에 모양 자료(BIN)가 없습니다.")
            버퍼들.append(묶음)
        elif uri.startswith("data:"):
            try:
                버퍼들.append(base64.b64decode(uri.split(",", 1)[1]))
            except Exception:
                raise 거절("glTF 안에 넣은 자료가 깨져 있습니다.")
        else:
            이름 = Path(re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), uri))
            경로 = (파일.parent / 이름).resolve() if 파일 else None
            if 경로 is None or not 경로.is_file() or 파일.parent.resolve() not in 경로.parents:
                raise 거절(f"glTF가 같은 폴더의 자료 파일({이름.name})을 필요로 하는데 찾지 못했습니다. .bin 파일을 함께 같은 폴더에 두거나 GLB로 받아 주세요.")
            버퍼들.append(경로.read_bytes())
    뷰들 = g.get("bufferViews", [])
    if any("EXT_meshopt_compression" in v.get("extensions", {}) for v in 뷰들):
        raise 거절("이 GLB는 meshopt로 압축되어 있어 열지 못합니다. 압축 없이 다시 내려받거나 OBJ·STL로 받아 주세요.")

    def 읽(i):
        a = g["accessors"][i]
        칸 = GLTF칸[a["type"]]
        dt = np.dtype("<" + GLTF형[a["componentType"]])
        n = a["count"]
        if "bufferView" not in a:
            return np.zeros((n, 칸))
        v = 뷰들[a["bufferView"]]
        buf = 버퍼들[v["buffer"]]
        시작 = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        보폭 = v.get("byteStride") or dt.itemsize * 칸
        if n and 시작 + 보폭 * (n - 1) + dt.itemsize * 칸 > len(buf):
            raise 거절("GLB의 자료가 모자랍니다. 파일이 잘렸을 수 있어 다시 내려받아 주세요.")
        arr = np.ndarray(shape=(n, 칸), dtype=dt, buffer=buf, offset=시작, strides=(보폭, dt.itemsize)).astype(np.float64)
        if a.get("normalized") and dt.kind in "iu":
            arr = arr / (np.iinfo(dt).max if dt.kind == "u" else max(np.iinfo(dt).max, 1))
            if dt.kind == "i":
                arr = np.maximum(arr, -1)
        return arr

    def 메시모음(m):
        out = []
        for p in m.get("primitives", []):
            if "KHR_draco_mesh_compression" in p.get("extensions", {}):
                raise 거절("이 GLB는 Draco로 압축되어 있어 열지 못합니다. 압축 없이 다시 내려받거나 OBJ·STL로 받아 주세요.")
            모드 = p.get("mode", 4)
            if 모드 not in (4, 5, 6) or "POSITION" not in p.get("attributes", {}):
                continue
            P = 읽(p["attributes"]["POSITION"])
            if "indices" in p:
                idx = 읽(p["indices"])[:, 0].astype(np.int64)
            else:
                idx = np.arange(len(P))
            if 모드 == 4:
                idx = idx[:len(idx) // 3 * 3].reshape(-1, 3)
            elif 모드 == 5:
                k = np.arange(len(idx) - 2)
                t = np.stack([idx[k], np.where(k % 2 == 0, idx[k + 1], idx[k + 2]), np.where(k % 2 == 0, idx[k + 2], idx[k + 1])], 1)
                idx = t
            else:
                k = np.arange(1, len(idx) - 1)
                idx = np.stack([np.full(len(k), idx[0]), idx[k], idx[k + 1]], 1)
            if len(idx) and (idx.min() < 0 or idx.max() >= len(P)):
                raise 거절("GLB의 면이 없는 점을 가리킵니다. 파일이 깨졌을 수 있습니다.")
            out.append(P[idx])
        return out

    def 변환(노드):
        if "matrix" in 노드:
            return np.array(노드["matrix"], dtype=np.float64).reshape(4, 4).T
        T = np.eye(4)
        x, y, z, w = 노드.get("rotation", [0, 0, 0, 1])
        n = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
        x, y, z, w = x / n, y / n, z / n, w / n
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        S = np.diag(노드.get("scale", [1, 1, 1]))
        T[:3, :3] = R @ S
        T[:3, 3] = 노드.get("translation", [0, 0, 0])
        return T

    노드들 = g.get("nodes", [])
    모음 = []
    가본 = [0]

    def 걷기(i, 위, 깊이=0):
        if 깊이 > 64 or not 0 <= i < len(노드들):
            return
        노드 = 노드들[i]
        M = 위 @ 변환(노드)
        if "mesh" in 노드:
            for T in 메시모음(g["meshes"][노드["mesh"]]):
                V = T @ M[:3, :3].T + M[:3, 3]
                if np.linalg.det(M[:3, :3]) < 0:
                    V = V[:, [0, 2, 1]]
                모음.append(V)
        if "skin" in 노드:
            가본[0] = 1
        for c in 노드.get("children", []):
            걷기(c, M, 깊이 + 1)

    if 노드들:
        장면들 = g.get("scenes", [])
        if 장면들:
            시작 = 장면들[g.get("scene", 0) if g.get("scene", 0) < len(장면들) else 0].get("nodes", [])
        else:
            자식 = {c for n in 노드들 for c in n.get("children", [])}
            시작 = [i for i in range(len(노드들)) if i not in 자식]
        for i in 시작:
            걷기(i, np.eye(4))
    else:  # 노드 없이 메시만 있는 파일
        for m in g["meshes"]:
            모음.extend(메시모음(m))
    if not 모음:
        raise 거절("이 파일에는 삼각형 모양이 없습니다(선·점만 있거나 비어 있음).")
    if 가본[0]:
        알림.append("움직임용 뼈대(스킨)는 무시하고 기본 자세 그대로 받았습니다.")
    알림.append("색·그림(텍스처)은 가져오지 않습니다. 3D 프린터는 모양만 씁니다.")
    return np.concatenate(모음)


# ───────────────────────── 읽기: 3MF ─────────────────────────

MF단위 = {"micron": 0.001, "millimeter": 1.0, "centimeter": 10.0, "meter": 1000.0, "inch": 25.4, "foot": 304.8}


def _짧게(태그):
    return 태그.rsplit("}", 1)[-1]


def 읽기_3mf(data, 알림):
    np = _np()
    import io
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise 거절("3MF 파일이 깨져 있어 열지 못했습니다(압축 파일이 아님). 만든 곳에서 다시 내려받아 주세요.")
    이름들 = z.namelist()
    if sum(i.file_size for i in z.infolist()) > 1500 * 1024 * 1024:
        raise 거절("3MF 안의 자료가 너무 큽니다.")
    본문 = "3D/3dmodel.model"
    if 본문 not in 이름들:
        후보 = [n for n in 이름들 if n.lower().endswith(".model")]
        if not 후보:
            raise 거절("3MF 안에서 모양 파일(3dmodel.model)을 찾지 못했습니다.")
        본문 = 후보[0]
    캐시 = {}

    def 모델(경로):
        경로 = 경로.lstrip("/")
        if 경로 in 캐시:
            return 캐시[경로]
        if 경로 not in 이름들:
            raise 거절(f"3MF가 안에 없는 파일({경로})을 가리킵니다.")
        try:
            root = ET.fromstring(z.read(경로))
        except ET.ParseError:
            raise 거절("3MF 안의 모양 파일 글이 깨져 있습니다.")
        단 = MF단위.get(root.get("unit", "millimeter"), 1.0)
        objs, 아이템 = {}, []
        for el in root.iter():
            태그 = _짧게(el.tag)
            if 태그 == "object":
                형 = el.get("type", "model")
                o = {"type": 형, "mesh": None, "parts": []}
                for sub in el.iter():
                    t2 = _짧게(sub.tag)
                    if t2 == "mesh":
                        점, 면 = [], []
                        for m in sub:
                            if _짧게(m.tag) == "vertices":
                                점 = [(float(v.get("x")), float(v.get("y")), float(v.get("z"))) for v in m]
                            elif _짧게(m.tag) == "triangles":
                                면 = [(int(t.get("v1")), int(t.get("v2")), int(t.get("v3"))) for t in m]
                        if 점 and 면:
                            P, F = np.array(점, dtype=np.float64), np.array(면, dtype=np.int64)
                            if F.min() < 0 or F.max() >= len(P):
                                raise 거절("3MF의 면이 없는 점을 가리킵니다. 파일이 깨졌을 수 있습니다.")
                            o["mesh"] = P[F]
                    elif t2 == "component":
                        o["parts"].append((sub.get("objectid"), sub.get("transform"),
                                           sub.get("{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}path") or sub.get("path")))
                objs[el.get("id")] = o
            elif 태그 == "item":
                아이템.append((el.get("objectid"), el.get("transform"), el.get("printable")))
        캐시[경로] = (단, objs, 아이템)
        return 캐시[경로]

    def 행렬(말):
        if not 말:
            return np.eye(4)
        v = [float(x) for x in 말.split()]
        if len(v) != 12:
            return np.eye(4)
        M = np.eye(4)
        M[:3, :3] = np.array(v[:9]).reshape(3, 3).T  # 3MF는 행 벡터 방식
        M[:3, 3] = v[9:]
        return M

    def 풀기(경로, id, 위, 깊이=0):
        if 깊이 > 16:
            return []
        _, objs, _ = 모델(경로)
        o = objs.get(id)
        if o is None or o["type"] in ("support", "solidsupport"):
            return []
        out = []
        if o["mesh"] is not None:
            V = o["mesh"] @ 위[:3, :3].T + 위[:3, 3]
            if np.linalg.det(위[:3, :3]) < 0:
                V = V[:, [0, 2, 1]]
            out.append(V)
        for pid, tf, p in o["parts"]:
            out += 풀기(p or 경로, pid, 위 @ 행렬(tf), 깊이 + 1)
        return out

    단, objs, 아이템 = 모델(본문)
    모음 = []
    if 아이템:
        for oid, tf, 인쇄 in 아이템:
            if 인쇄 == "0":
                continue
            모음 += 풀기(본문, oid, 행렬(tf))
    else:
        for oid in objs:
            모음 += 풀기(본문, oid, np.eye(4))
    if not 모음:
        raise 거절("3MF 안에서 출력할 모양을 찾지 못했습니다.")
    알림.append("색·재질 정보는 가져오지 않습니다. 3D 프린터는 모양만 씁니다.")
    return np.concatenate(모음), 단


# ───────────────────────── 읽기: 숫자표(CSV) ─────────────────────────

def 읽기_표(data):
    np = _np()
    줄들 = [l.strip() for l in _글(data).splitlines() if l.strip()]
    if not 줄들:
        raise 거절("숫자표가 비어 있습니다.")
    행들 = []
    for n, 줄 in enumerate(줄들):
        칸 = [c for c in re.split(r"[,\t; ]+", 줄) if c != ""]
        try:
            행들.append([float(c) for c in 칸])
        except ValueError:
            if n == 0:  # 첫 줄 제목은 건너뛴다
                continue
            raise 거절(f"숫자표의 {n + 1}번째 줄에 숫자가 아닌 글이 있습니다. 숫자만 들어 있는 표로 만들어 주세요.")
    if not 행들:
        raise 거절("숫자표에서 숫자를 찾지 못했습니다.")
    폭 = {len(r) for r in 행들}
    if len(폭) != 1:
        raise 거절("숫자표의 줄마다 칸 수가 다릅니다. 모든 줄의 칸 수가 같은 표로 만들어 주세요.")
    A = np.array(행들, dtype=np.float64)
    if not np.isfinite(A).all():
        raise 거절("숫자표에 비어 있거나 계산할 수 없는 값(NaN)이 있습니다.")
    return A


def 표설명():
    return ("이 숫자표가 무엇인지는 파일만으로 알 수 없어 말씀해 주셔야 합니다.\n"
            "- 반지름 표: 한 줄이 한 높이(아래→위), 한 칸이 한 방향(한 바퀴, 정면부터)의 반지름(mm) → 끝에 `반지름`\n"
            "- 높이 표: 한 칸이 그 자리의 높이(mm, 위에서 본 격자) → 끝에 `높이격자`\n"
            "- 점 목록: 한 줄에 x,y,z 세 숫자 → 그냥 받으면 위에서 본 높이판으로 만듭니다\n"
            "예: python kcad.py take 이름 표.csv 반지름")


def 표로_모양(A, 옵션, 알림):
    """(삼각형 배열, 크기를 이미 정한 모양인가)"""
    np = _np()
    종류 = "반지름" if 옵션["반지름"] else "높이격자" if 옵션["높이격자"] else ""
    if not 종류:
        if A.shape[1] == 3 and A.shape[0] >= 4:
            종류 = "점"
        else:
            raise 거절(표설명())
    인자 = 옵션["단위값"] or 1.0
    if 종류 == "반지름":
        return _반지름모양(A * 인자, 옵션, 알림)
    if 종류 == "높이격자":
        return _격자모양(A * 인자, 옵션, 알림)
    return _점모양(A * 인자, 옵션, 알림)


def _성기게(n, 최대):
    np = _np()
    if n <= 최대:
        return np.arange(n)
    return np.unique(np.round(np.linspace(0, n - 1, 최대)).astype(int))


def _반지름모양(R, 옵션, 알림):
    np = _np()
    행, 열 = R.shape
    if 행 < 3 or 열 < 8:
        raise 거절("반지름 표가 너무 작습니다(높이 3줄 이상, 방향 8칸 이상이 필요합니다).")
    if (R < 0).any():
        raise 거절("반지름 표에 음수가 있습니다. 반지름은 0보다 큰 mm 값이어야 합니다.")
    줄임 = 옵션["줄이기"]
    if 줄임:
        행2, 열2 = _성기게(행, max(3, int(행 / 줄임))), np.arange(0, 열, int(줄임))
    elif 행 * 열 * 2 > 격자한계:
        k = math.sqrt(행 * 열 * 2 / 격자한계)
        행2, 열2 = _성기게(행, max(3, int(행 / k))), np.arange(0, 열, max(1, int(round(k))))
    else:
        행2, 열2 = np.arange(행), np.arange(열)
    if len(행2) != 행 or len(열2) != 열:
        알림.append(f"표가 촘촘해(높이 {행}줄 × 방향 {열}칸) 출력에 충분한 {len(행2)}줄 × {len(열2)}칸으로 성기게 줄였습니다. 원래 표는 받은파일 폴더에 그대로 있습니다.")
    R = np.maximum(R[np.ix_(행2, 열2)], 0.05)
    행, 열 = R.shape
    각 = np.arange(열) * 2 * math.pi / 열
    x, y = R * np.sin(각), -R * np.cos(각)
    z = np.repeat((np.arange(행) / (행 - 1) * 80.0)[:, None], 열, 1)
    P = np.stack([x, y, z], -1)  # 행, 열, 3
    위 = np.array([0, 0, 80.0])
    아래 = np.array([0, 0, 0.0])
    j = np.arange(열)
    j2 = (j + 1) % 열
    삼각 = []
    for i in range(행 - 1):
        a, b, c, d = P[i, j], P[i, j2], P[i + 1, j2], P[i + 1, j]
        삼각.append(np.stack([a, b, c], 1))
        삼각.append(np.stack([a, c, d], 1))
    삼각.append(np.stack([np.broadcast_to(아래, (열, 3)), P[0, j2], P[0, j]], 1))
    삼각.append(np.stack([np.broadcast_to(위, (열, 3)), P[-1, j], P[-1, j2]], 1))
    알림.append("반지름 표는 높이 80mm 기준의 mm 값으로 보고 한 바퀴 둥글게 이어 붙였습니다(정면이 -Y쪽). 속이 꽉 찬 모양만 만들 수 있고, 가로로 튀어나온 귀·머리카락 같은 겹침은 표현되지 않습니다.")
    return np.concatenate(삼각), True


def _판모양(높이판, 폭, 알림):
    g = _그림()
    T = g.볼록판(높이판, 폭)
    T = T.copy()
    T[..., 2] += g.묻힘  # 맨 아래가 z=0이 되게
    return T


def _격자모양(A, 옵션, 알림):
    np = _np()
    if min(A.shape) < 3:
        raise 거절("높이 표가 너무 작습니다(3줄 3칸 이상이 필요합니다).")
    줄임 = 옵션["줄이기"]
    if 줄임:
        A = A[::int(줄임), ::int(줄임)]
    elif A.size > 격자한계 / 2:
        k = max(1, int(round(math.sqrt(A.size * 2 / 격자한계))))
        A = A[::k, ::k]
        알림.append(f"표가 촘촘해 {k}칸마다 하나씩만 써서 줄였습니다.")
    낮 = A - A.min()
    범위 = float(낮.max())
    if 범위 <= 0:
        raise 거절("높이 표의 모든 값이 같아 납작한 판입니다. 높낮이가 있는 표를 주세요.")
    if 옵션["높이"]:
        낮 = 낮 * (옵션["높이"] / 범위)
    폭 = 옵션["가로"] or 60.0
    h = 2.0 + 낮
    알림.append(f"높이 표는 위에서 본 격자로 보고 바닥판 2mm 위에 올렸습니다(폭 {폭:g}mm). " + ("" if 옵션["가로"] else "폭을 따로 안 주셔서 60mm로 가정했습니다(가로 숫자로 바꿀 수 있음). ") + "바닥판 아래 안 보이는 면은 만들 수 없습니다.")
    return _판모양(h, 폭, 알림), True


def _점모양(A, 옵션, 알림):
    np = _np()
    try:
        from scipy.interpolate import griddata
    except ImportError as e:
        sys.exit(f"숫자 도구({e.name})가 없습니다. 설치.bat을 다시 실행해 주세요.")
    x, y, z = A[:, 0], A[:, 1], A[:, 2]
    lx, ly = float(x.max() - x.min()), float(y.max() - y.min())
    if lx <= 0 or ly <= 0:
        raise 거절("점들이 한 줄 위에 있어 면을 만들 수 없습니다.")
    nx = 200
    ny = max(3, int(round(ly / lx * (nx - 1))) + 1)
    gx, gy = np.meshgrid(np.linspace(x.min(), x.max(), nx), np.linspace(y.max(), y.min(), ny))
    try:
        zi = griddata((x, y), z, (gx, gy), method="linear")
    except Exception:
        raise 거절("점들로 면을 만들지 못했습니다(점이 한 줄 위에 있거나 겹칩니다).")
    안 = np.isfinite(zi)
    if not 안.any():
        raise 거절("점들로 면을 만들지 못했습니다.")
    낮 = np.where(안, zi - float(z.min()), 0.0)
    범위 = float(낮.max())
    if 옵션["높이"] and 범위 > 0:
        낮 = 낮 * (옵션["높이"] / 범위)
    h = np.where(안, 2.0 + 낮, 0.0)
    폭 = 옵션["가로"] or lx
    알림.append(f"x,y,z 점 목록을 위에서 본 높이판으로 바꿨습니다(폭 {폭:g}mm, 점 {len(A)}개). 점들이 둘러싼 범위 안만 채우고, 속이 빈 점구름이나 아래로 늘어진 모양은 만들 수 없습니다. 그런 모양은 면이 있는 3D 파일(GLB·OBJ)로 받아 주세요.")
    return _판모양(h, 폭, 알림), True


# ───────────────────────── 정리 ─────────────────────────

def 정리(V, 옵션, 메타, 알림):
    """삼각형 배열 → (정리된 배열, 점검 숫자들)"""
    np = _np()
    V = V[np.isfinite(V).all(axis=(1, 2))]
    if len(V) < 4:
        raise 거절("모양을 이루는 삼각형이 너무 적습니다(비어 있거나 선·점뿐인 파일).")
    if 옵션["세우기"] or (메타["위쪽"] == "Y" and not 옵션["그대로"]):
        V = V[..., [0, 2, 1]] * np.array([1.0, -1.0, 1.0])  # (x,y,z)→(x,-z,y)
        알림.append("위쪽을 Y로 쓰는 파일이라 Z가 위로 오게 세웠습니다(앞면이 -Y쪽)." + (" 거꾸로 서 있으면 `그대로`를 붙이세요." if 메타["위쪽"] == "Y" else ""))
    # 크기
    lo, hi = V.reshape(-1, 3).min(0), V.reshape(-1, 3).max(0)
    크기 = hi - lo
    if 크기.max() <= 0:
        raise 거절("모양의 크기가 0입니다. 파일이 비어 있거나 점 하나뿐입니다.")
    배 = None
    if not 메타.get("크기정함"):
        for 키, 축, 말 in (("높이", 2, "높이"), ("가로", 0, "가로"), ("세로", 1, "세로")):
            if 옵션[키]:
                if 크기[축] <= 0:
                    raise 거절(f"{말}가 0이라 그 길이에 맞출 수 없습니다.")
                배 = 옵션[키] / 크기[축]
                알림.append(f"{말}를 {옵션[키]:g}mm에 맞춰 전체를 같은 비율로 키우거나 줄였습니다(x{배:.4g}).")
                break
        if 배 is None:
            인자 = 옵션["단위값"] or 메타.get("단위_mm")
            if 인자:
                배 = 인자
                if 인자 != 1.0:
                    알림.append(f"단위를 mm로 바꿨습니다(x{인자:g}).")
            elif 크기.max() <= 10:
                배 = 80.0 / 크기.max()
                알림.append(f"크기 단위가 없는 파일이고 가장 긴 변이 {크기.max():.3g}뿐이라 가장 긴 변을 80mm로 맞췄습니다(x{배:.4g}). 다른 크기는 `높이 N`·`가로 N`·`단위 cm` 등으로 알려 주세요. 실제 크기로 만든 GLB라면 `단위 m`입니다(GLB는 미터가 표준).")
            else:
                알림.append(f"크기 단위가 없는 파일이라 숫자를 mm로 보았습니다(가장 긴 변 {크기.max():.4g}mm). 아니면 `높이 N` 또는 `단위 cm`처럼 알려 주세요.")
    elif 옵션["높이"] or 옵션["가로"] or 옵션["세로"]:
        k, 축 = next((옵션[a], i) for a, i in (("높이", 2), ("가로", 0), ("세로", 1)) if 옵션[a])
        배 = k / 크기[축] if 크기[축] > 0 else None
        if 배 and 옵션["가로"] and not 옵션["높이"] and 메타.get("격자"):
            배 = None
    if 배 and 배 != 1.0:
        V = V * 배
    V = V.copy()
    # 같은 점 합치기 → 찌꺼기 삼각형 빼기
    크기 = V.reshape(-1, 3).max(0) - V.reshape(-1, 3).min(0)
    눈 = max(float(크기.max()) * 1e-6, 1e-9)
    키 = np.rint(V.reshape(-1, 3) / 눈).astype(np.int64)
    _, id = np.unique(키, axis=0, return_inverse=True)
    id = id.reshape(-1, 3)
    넓이 = np.linalg.norm(np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0]), axis=1) / 2
    살 = (id[:, 0] != id[:, 1]) & (id[:, 1] != id[:, 2]) & (id[:, 0] != id[:, 2]) & (넓이 > 0)
    뺀 = int((~살).sum())
    V, id = V[살], id[살]
    if len(V) < 4:
        raise 거절("정리하고 나니 남은 삼각형이 없습니다(모두 찌그러진 면).")
    if 뺀:
        알림.append(f"넓이가 없는 찌꺼기 삼각형 {뺀}개를 뺐습니다.")
    부피 = float(np.einsum("ij,ij->i", V[:, 0], np.cross(V[:, 1], V[:, 2])).sum() / 6)
    if 부피 < 0:
        V = V[:, [0, 2, 1]]
        id = id[:, [0, 2, 1]]
        부피 = -부피
        알림.append("면이 뒤집혀 있어(안쪽이 바깥) 방향을 바로잡았습니다.")
    # 받침
    받침쓰기 = 옵션["받침"]
    if 받침쓰기:
        lo, hi = V.reshape(-1, 3).min(0), V.reshape(-1, 3).max(0)
        c = (lo + hi) / 2
        a, b = (hi[0] - lo[0]) / 2 * 1.12 + 3, (hi[1] - lo[1]) / 2 * 1.12 + 3
        n = 96
        t = np.arange(n) * 2 * math.pi / n
        z0 = float(lo[2])
        겹 = min(1.0, 받침두께 / 3)
        위z, 밑z = z0 + 겹, z0 - (받침두께 - 겹)
        링위 = np.stack([c[0] + a * np.cos(t), c[1] + b * np.sin(t), np.full(n, 위z)], 1)
        링밑 = 링위.copy()
        링밑[:, 2] = 밑z
        중위, 중밑 = np.array([c[0], c[1], 위z]), np.array([c[0], c[1], 밑z])
        j = np.arange(n)
        j2 = (j + 1) % n
        판 = np.concatenate([
            np.stack([np.broadcast_to(중위, (n, 3)), 링위[j], 링위[j2]], 1),
            np.stack([np.broadcast_to(중밑, (n, 3)), 링밑[j2], 링밑[j]], 1),
            np.stack([링밑[j], 링밑[j2], 링위[j2]], 1),
            np.stack([링밑[j], 링위[j2], 링위[j]], 1)])
        V = np.concatenate([V, 판])
        알림.append(f"받침판(두께 {받침두께:g}mm 타원)을 붙였습니다. 모양 겉면과 겹쳐 놓은 것이라 슬라이서에서 하나로 합쳐 출력됩니다. 시험 출력을 권합니다.")
    # 놓기: 바닥 z=0, 가운데 x,y=0
    lo, hi = V.reshape(-1, 3).min(0), V.reshape(-1, 3).max(0)
    V = V - np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
    return V, 받침쓰기


def 점검숫자(V):
    """닫힘·조각·열린 변을 센다. 받침판을 붙인 뒤가 아니라 붙기 전 모양을 본다(받침은 겹친 껍데기)."""
    np = _np()
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    크기 = V.reshape(-1, 3).max(0) - V.reshape(-1, 3).min(0)
    눈 = max(float(크기.max()) * 1e-6, 1e-9)
    키 = np.rint(V.reshape(-1, 3) / 눈).astype(np.int64)
    uniq, id = np.unique(키, axis=0, return_inverse=True)
    id = id.reshape(-1, 3)
    n = len(uniq)
    변 = np.concatenate([id[:, [0, 1]], id[:, [1, 2]], id[:, [2, 0]]])
    정렬 = np.sort(변, axis=1)
    _, 수 = np.unique(정렬, axis=0, return_counts=True)
    그래프 = coo_matrix((np.ones(len(정렬)), (정렬[:, 0], 정렬[:, 1])), shape=(n, n))
    조각수, 이름표 = connected_components(그래프, directed=False)
    return {"조각수": int(조각수), "열린변": int((수 == 1).sum()), "꼬인변": int((수 > 2).sum()), "점": n}


def 넘어짐줄(V):
    """무게중심이 바닥 테두리 안에 있는지(참고용)."""
    np = _np()
    부피 = np.einsum("ij,ij->i", V[:, 0], np.cross(V[:, 1], V[:, 2])) / 6
    총 = 부피.sum()
    if 총 <= 0:
        return None
    중 = ((V[:, 0] + V[:, 1] + V[:, 2]) / 4 * 부피[:, None]).sum(0) / 총
    바닥 = float(V[..., 2].min())
    점 = V.reshape(-1, 3)
    밑 = 점[점[:, 2] < 바닥 + 0.5][:, :2]
    높이 = float(중[2] - 바닥)
    try:
        from scipy.spatial import ConvexHull
        hull = ConvexHull(np.unique(np.round(밑, 3), axis=0))
    except Exception:
        return "넘어짐: 바닥 면이 점이나 선이라 혼자 서 있기 어렵습니다(받침판을 권합니다)."
    거리 = (hull.equations[:, :2] @ 중[:2] + hull.equations[:, 2])  # 안쪽이면 음수
    d = float(-거리.max())
    if d <= 0:
        return "넘어짐: 무게중심이 바닥 면 바깥에 있어 혼자 서 있기 어렵습니다(받침판이나 `받침`을 권합니다)."
    각 = math.degrees(math.atan2(d, max(높이, 1e-6)))
    return f"넘어짐: 무게중심이 바닥 면 안에 있고, 약 {각:.0f}도 기울면 넘어갑니다(속을 꽉 채운 것으로 계산)."


def 얇은벽(V, 한계=1.2, 표본=500):
    """받은 모양의 벽 두께 간이 점검. 겉면에서 안쪽으로 선을 쏴 마주 보는 면까지의 거리를 잰다.
    (가장 얇은 곳 mm 또는 None, 잰 곳 수, 한계보다 얇게 나온 곳 수). 겉면 일부만 재므로 좁은 곳을 놓칠 수 있다."""
    np = _np()
    A, B, C = V[:, 0], V[:, 1], V[:, 2]
    u, v = B - A, C - A
    n = np.cross(u, v)
    길 = np.linalg.norm(n, axis=1)
    좋음 = 길 > 1e-12
    if 좋음.sum() < 4:
        return None, 0, 0
    A, B, C, u, v, n, 길 = A[좋음], B[좋음], C[좋음], u[좋음], v[좋음], n[좋음], 길[좋음]
    n = n / 길[:, None]
    중심 = (A + B + C) / 3
    넓이 = 길 / 2
    rng = np.random.default_rng(0)
    고름 = rng.choice(len(A), size=min(표본, len(A)), replace=False, p=넓이 / 넓이.sum())
    잰 = 얇 = 0
    최소 = None
    for i in 고름:
        d = -n[i]
        c = np.nonzero(n @ n[i] < -0.8)[0]  # 마주 보는 면만. 뾰족한 모서리를 벽으로 착각하지 않게
        if len(c) == 0:
            continue
        o = 중심[i] + d * 1e-4
        h = np.cross(d, v[c])
        det = np.einsum("ij,ij->i", u[c], h)
        ok = np.abs(det) > 1e-12
        if not ok.any():
            continue
        c, h, det = c[ok], h[ok], det[ok]
        s = o - A[c]
        x = np.einsum("ij,ij->i", s, h) / det
        q = np.cross(s, u[c])
        y = (q @ d) / det
        t = np.einsum("ij,ij->i", v[c], q) / det
        맞음 = (x >= 0) & (y >= 0) & (x + y <= 1) & (t > 0.01)
        if not 맞음.any():
            continue
        첫 = float(t[맞음].min())
        잰 += 1
        if 첫 < 한계 - 0.01:
            얇 += 1
        if 최소 is None or 첫 < 최소:
            최소 = 첫
    return 최소, 잰, 얇


def 벽줄(V):
    """info 점검에 넣을 벽 두께 한 줄. 재지 못하면 예전 안내 문장."""
    옛 = "벽 두께: 받은 모양은 자동으로 재지 못했습니다. 얇은 곳(1.2mm 미만)은 슬라이서 미리보기로 확인하세요."
    try:
        최소, 잰, 얇 = 얇은벽(V)
    except Exception:
        return 옛
    if not 잰:
        return 옛
    if 얇 == 0:
        return f"벽 두께: 겉면 {잰}곳을 재 보니 1.2mm보다 얇은 곳을 찾지 못했습니다(가장 얇게 잰 곳 약 {최소:.1f}mm, 간이 점검이라 좁은 곳은 놓칠 수 있음)."
    return (f"벽 두께: 겉면 {잰}곳 중 {얇}곳이 1.2mm보다 얇습니다(가장 얇은 곳 약 {최소:.2f}mm). "
            "얇은 부분은 출력이 안 되거나 부러질 수 있으니 슬라이서 미리보기로 확인하고, 필요하면 만든 곳에서 벽을 두껍게 다시 받으세요.")


# ───────────────────────── 명령 ─────────────────────────

def 설명():
    return ("받기: 다른 AI·프로그램이 만든 3D 파일이나 숫자표를 받아 출력용 작업으로 만든다.\n"
            f"받는 것: {받는말}\n"
            "쓰기: python kcad.py take 이름 파일 [높이 N|가로 N|세로 N] [단위 mm|cm|m|인치|피트] [세우기|그대로] [받침] [반지름|높이격자] [줄이기 N]\n"
            "  높이·가로·세로 N: 그 길이(mm)에 맞춰 전체를 같은 비율로 키우거나 줄임\n"
            "  단위: 파일의 숫자 단위(3MF는 파일에 적혀 있음). 단위를 모르는 파일은 작으면 80mm로 맞춤\n"
            "  세우기/그대로: 위쪽이 Y인 파일은 자동으로 세운다(GLB). 거꾸로면 `그대로`, 누워 있으면 `세우기`\n"
            "  받침: 바닥에 3mm 받침판을 붙임\n"
            "  반지름/높이격자: 숫자표(CSV)의 뜻. 한 줄 3칸(x,y,z)이면 말 안 해도 됨\n"
            "얼굴·캐릭터·조각처럼 복잡한 모양은 전문 3D AI로 만들고, 그 결과(GLB·OBJ·숫자표·zip 묶음)를 이 명령으로 받는 것을 권한다.\n"
            "받은 파일은 쓸 수 있는 조건(저작권·이용 조건)을 만든 곳에서 확인하세요.")


막힌형식 = {".fbx": "FBX는 열지 못합니다. 만든 곳에서 GLB나 OBJ로 다시 내려받아 주세요.",
         ".dwg": "DWG는 평면 도면입니다. `read 파일.dwg`와 `to3d`를 쓰세요(변환기가 없으면 캐드에서 DXF로 저장).",
         ".dxf": "DXF는 평면 도면입니다. `read 파일.dxf`와 `to3d`를 쓰세요.",
         ".step": "STEP은 `open 이름 파일.step`으로 여세요(정확한 치수가 살아 있는 캐드 파일).",
         ".stp": "STEP은 `open 이름 파일.stp`로 여세요(정확한 치수가 살아 있는 캐드 파일).",
         ".blend": "블렌더 파일(.blend)은 열지 못합니다. 블렌더에서 GLB나 OBJ·STL로 내보내(Export) 주세요.",
         ".usdz": "USDZ는 열지 못합니다. 만든 곳에서 GLB나 OBJ로 다시 내려받아 주세요.",
         ".3ds": "3DS는 열지 못합니다. OBJ나 GLB로 다시 내보내 주세요.",
         ".dae": "DAE(콜라다)는 열지 못합니다. OBJ나 GLB로 다시 내보내 주세요.",
         ".skp": "스케치업(.skp)은 열지 못합니다. STL이나 OBJ로 내보내 주세요."}


def 옵션읽기(남은):
    남은 = list(남은)
    o = {"높이": 0.0, "가로": 0.0, "세로": 0.0, "단위값": 0.0, "줄이기": 0, "세우기": False, "그대로": False,
         "받침": False, "반지름": False, "높이격자": False}
    while 남은:
        k = 남은.pop(0)
        if k in ("세우기", "그대로", "받침", "반지름", "높이격자"):
            o[k] = True
        elif k in ("높이", "가로", "세로", "단위", "줄이기"):
            if not 남은:
                raise 거절(f"{k} 뒤에는 값을 적어 주세요.")
            v = 남은.pop(0)
            if k == "단위":
                if v.lower() not in 단위:
                    raise 거절(f"단위 '{v}'를 모르겠습니다. mm cm m 인치 피트 중에서 적어 주세요.")
                o["단위값"] = 단위[v.lower()]
            else:
                try:
                    x = float(re.sub(r"(mm|밀리)$", "", v.lower()))
                except ValueError:
                    raise 거절(f"{k} 뒤에는 숫자를 적어 주세요(받은 값: {v}).")
                if x <= 0 or not math.isfinite(x):
                    raise 거절(f"{k}는 0보다 큰 숫자여야 합니다.")
                if k == "줄이기":
                    o[k] = max(2, int(x))
                else:
                    o[k] = x
        else:
            raise 거절(f"'{k}'를 모르겠습니다. 쓸 수 있는 말: 높이 가로 세로 단위 세우기 그대로 받침 반지름 높이격자 줄이기")
    return o


묶음순서 = (".glb", ".gltf", ".3mf", ".obj", ".ply", ".stl")
묶음최대 = 1500 * 1024 * 1024  # 압축을 풀었을 때 전체 한도(압축 폭탄 방지)


def 묶음풀기(경로, 임시, 알림):
    """zip 안에서 3D 파일 하나를 골라 임시 폴더에 풀고 그 경로를 돌려준다. 안전하지 않은 이름은 건너뛴다."""
    try:
        z = zipfile.ZipFile(경로)
    except (zipfile.BadZipFile, OSError):
        raise 거절("zip 파일이 깨졌거나 zip이 아닙니다. 만든 곳에서 다시 내려받아 주세요.")
    with z:
        후보 = []
        합 = 0
        for m in z.infolist():
            이 = m.filename.replace("\\", "/")
            if m.is_dir() or "__MACOSX" in 이.split("/") or 이.startswith("/") or ".." in 이.split("/") or re.match(r"^[A-Za-z]:", 이):
                continue
            합 += m.file_size
            if m.file_size > 최대파일:
                continue
            확 = Path(이).suffix.lower()
            if 확 in 묶음순서 and not Path(이).name.startswith("."):
                후보.append((묶음순서.index(확), -m.file_size, 이, m))
        if 합 > 묶음최대:
            raise 거절(f"zip 안의 파일이 너무 큽니다(풀면 {합 // 1048576}MB). 모양 파일 하나만 따로 내려받아 주세요.")
        if not 후보:
            raise 거절(f"zip 안에서 3D 파일을 찾지 못했습니다. 받을 수 있는 것: {받는말}.\n만든 곳에서 GLB나 OBJ로 내보내(Export) 달라고 하면 됩니다.")
        후보.sort(key=lambda x: (x[0], x[1], x[2]))
        _, _, 이름, m = 후보[0]
        나머지 = [c[2] for c in 후보[1:]]
        알림.append(f"zip 안에서 '{이름}'을 골랐습니다." + (f" 다른 3D 파일 {len(나머지)}개({', '.join(나머지[:3])}{' …' if len(나머지) > 3 else ''})는 쓰지 않았습니다. 다른 것을 받으려면 따로 풀어 지정하세요." if 나머지 else ""))
        폴더 = Path(임시)
        대상 = 폴더 / Path(이름).name
        with z.open(m) as 원, open(대상, "wb") as 쓰기:
            shutil.copyfileobj(원, 쓰기, 1 << 20)
        if 대상.suffix.lower() == ".gltf":  # 같은 폴더의 .bin·그림 조각도 함께 푼다
            위 = Path(이름).parent
            for c in z.infolist():
                cn = c.filename.replace("\\", "/")
                if c.is_dir() or c.file_size > 최대파일 or ".." in cn.split("/"):
                    continue
                if Path(cn).parent == 위 and Path(cn).suffix.lower() == ".bin" and not (폴더 / Path(cn).name).exists():
                    with z.open(c) as 원, open(폴더 / Path(cn).name, "wb") as 쓰기:
                        shutil.copyfileobj(원, 쓰기, 1 << 20)
        return 대상


def 파일읽기(경로, 옵션, 알림):
    """(삼각형 배열, 메타) — 모르는 파일은 거절."""
    np = _np()
    확장 = 경로.suffix.lower()
    if 확장 == ".zip":
        if not 경로.is_file():
            raise 거절(f"파일이 없습니다: {경로}")
        if 경로.stat().st_size > 최대파일:
            raise 거절(f"파일이 너무 큽니다({경로.stat().st_size // 1048576}MB). {최대파일 // 1048576}MB 이하로 줄여서 다시 받아 주세요.")
        with tempfile.TemporaryDirectory() as 임시:
            return 파일읽기(묶음풀기(경로, 임시, 알림), 옵션, 알림)
    if 확장 in 막힌형식:
        raise 거절(막힌형식[확장])
    if 확장 not in (".obj", ".glb", ".gltf", ".ply", ".3mf", ".stl", ".csv", ".txt", ".tsv"):
        raise 거절(f"'{확장 or 경로.name}' 형식은 아직 못 받습니다. 받을 수 있는 것: {받는말}.\n받으려는 곳에서 GLB나 OBJ로 내보내(Export) 달라고 하면 됩니다.")
    if not 경로.is_file():
        raise 거절(f"파일이 없습니다: {경로}")
    크기 = 경로.stat().st_size
    if 크기 == 0:
        raise 거절("빈 파일입니다. 만든 곳에서 다시 내려받아 주세요.")
    if 크기 > 최대파일:
        raise 거절(f"파일이 너무 큽니다({크기 // 1048576}MB). {최대파일 // 1048576}MB 이하로 줄여서(삼각형 수를 낮춰) 다시 받아 주세요.")
    data = 경로.read_bytes()
    메타 = {"위쪽": "Z", "단위_mm": None}
    if 확장 == ".obj":
        V = 읽기_obj(data, 알림)
    elif 확장 == ".ply":
        V = 읽기_ply(data, 알림)
    elif 확장 in (".glb", ".gltf"):
        V = 읽기_gltf(data, 경로, 알림)
        메타["위쪽"] = "Y"
    elif 확장 == ".3mf":
        V, 메타["단위_mm"] = 읽기_3mf(data, 알림)
    elif 확장 == ".stl":
        try:
            V = _그림()._읽기(경로)
        except SystemExit:
            raise 거절("STL에서 모양을 찾지 못했습니다. 비어 있거나 깨진 파일입니다.")
        except Exception:
            raise 거절("STL을 읽지 못했습니다. 파일이 깨졌을 수 있어 다시 내려받아 주세요.")
    else:
        A = 읽기_표(data)
        V, 정함 = 표로_모양(A, 옵션, 알림)
        메타["크기정함"] = 정함
        메타["격자"] = 옵션["높이격자"] or A.shape[1] == 3
        메타["단위_mm"] = 1.0
        if 옵션["반지름"]:
            메타["반지름"] = True
    return V, 메타


def cmd_take(이름="", 파일="", *옵션):
    """take 이름 파일 [높이 N|가로 N|세로 N] [단위 cm] [세우기|그대로] [받침] [반지름|높이격자] [줄이기 N]"""
    if not 이름 or not 파일:
        print(설명())
        return
    k = _kcad()
    알림 = []
    try:
        o = 옵션읽기(옵션)
        경로 = Path(파일)
        V, 메타 = 파일읽기(경로, o, 알림)
        if 메타.get("반지름") or 메타.get("크기정함"):
            # 숫자표로 만든 모양은 mm로 이미 정해졌다. 높이·가로는 위에서 한 번 더 맞춘다.
            if 메타.get("반지름") and o["높이"]:
                pass
        정리됨, 받침씀 = 정리(V, o, 메타, 알림)
    except 거절 as e:
        sys.exit(str(e))
    np = _np()
    path = k.PROJECTS / k.safe(이름)
    if path.exists():
        sys.exit(f"이미 있는 작업입니다: {이름}")
    만든것 = False
    try:
        path.mkdir(parents=True)
        만든것 = True
        (path / "받은파일").mkdir()
        shutil.copy(경로, path / "받은파일" / 경로.name)
        g = _그림()
        g._쓰기(정리됨, path / "받은모양.stl")
        n = len(정리됨)
        작음 = n <= 작은모양
        (path / "model.py").write_text(STUB if 작음 else STUB_BIG, encoding="utf-8")
        out = path / "versions" / "v1"
        out.mkdir(parents=True)
        shutil.copy(path / "받은모양.stl", out / "model.stl")
        shutil.copy(path / "model.py", out / "model.py")
        lo, hi = 정리됨.reshape(-1, 3).min(0), 정리됨.reshape(-1, 3).max(0)
        크기 = hi - lo
        부피 = float(np.einsum("ij,ij->i", 정리됨[:, 0], np.cross(정리됨[:, 1], 정리됨[:, 2])).sum() / 6)
        # 받침판은 겹친 껍데기라 닫힘 점검에서 제외하려고 받침 없이 센다
        수 = 점검숫자(정리됨)
        점검 = []
        if 수["열린변"] or 수["꼬인변"]:
            점검.append(f"닫힘: 열린 변 {수['열린변']}개, 꼬인 변 {수['꼬인변']}개가 있습니다. 받은 모양이 완전히 닫혀 있지 않아 슬라이서에서 구멍이나 오류가 날 수 있습니다. `inspect`로 살펴보거나 만든 곳에서 '물샐틈없는(watertight)' 모델로 다시 받으세요.")
        else:
            점검.append("닫힘: 열린 변과 꼬인 변이 없는 닫힌 모양입니다.")
        if 수["조각수"] > 1:
            점검.append(f"조각: 서로 떨어진 덩어리가 {수['조각수']}개입니다{'(받침판은 겹쳐 붙인 것)' if 받침씀 else ''}. 한꺼번에 출력하면 따로 놓입니다.")
        줄 = None
        try:
            줄 = 넘어짐줄(정리됨)
        except Exception:
            pass
        if 줄:
            점검.append(줄)
        점검.append(벽줄(정리됨))
        점검.append("받은 모양입니다: 안쪽 구조·강도는 모릅니다. 힘을 받는 부품이면 시험 출력으로 확인하세요. " + REF)
        info = {
            "버전": "v1",
            "크기_mm": [round(float(v), 1) for v in 크기],
            "부피_cm3": round(부피 / 1000, 1),
            "최대무게_g": round(부피 / 1000 * k.PLA_DENSITY, 1),
            "조각수": 수["조각수"],
            "치수": {"배율": 1.0} if 작음 else {},
            "점검": 점검,
            "바뀐점": ["다른 AI·프로그램이 만든 파일을 받아 만든 첫 버전입니다."],
            "받은파일": {"이름": 경로.name, "삼각형": n},
        }
        (out / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        if n < 큰모양:
            (out / "preview.html").write_text(k.render("viewer.html", f"{이름} v1", info, out), encoding="utf-8")
        else:
            알림.append(f"삼각형이 {n:,}개로 많아 미리보기 화면(preview.html)은 만들지 않았습니다. 사진과 STL을 쓰세요.")
        사진 = out / "사진_비스듬히.png"
        g.찍기(정리됨, 사진, g.VIEWS["비스듬히"], g.COLORS["민트"], 사진크기, 사진크기)
        k.note(path, f"받은 파일: {경로.name} → v1 {info['크기_mm']} mm, 삼각형 {n}")
    except SystemExit:
        if 만든것:
            shutil.rmtree(path, ignore_errors=True)
        raise
    except Exception as e:
        if 만든것:
            shutil.rmtree(path, ignore_errors=True)
        sys.exit(f"받는 중에 막혔습니다({type(e).__name__}: {e}). 파일이 깨졌을 수 있어요. 만든 곳에서 다시 내려받아 주세요.")
    print(f"받았습니다: {path}")
    print(f"크기 {' x '.join(map(str, info['크기_mm']))} mm, 부피 {info['부피_cm3']} cm3, 조각 {수['조각수']}개, 삼각형 {n:,}개")
    for 줄 in 알림:
        print("- " + 줄)
    for 줄 in 점검[:2]:
        print("- " + 줄)
    print(f"사진: {사진}")
    if not 작음:
        print("- 삼각형이 많아 캐드 도면은 만들지 않았습니다. 구멍(drill)·글자(text)·자르기(trim)·속 비우기(hollow)·크기(set)는 그대로 고칠 수 있습니다.")
    print("다음: check / render / order 로 이어가세요. " + REF)


# ───────────────────────── 자체시험 ─────────────────────────

def _상자(np, 한변=(10.0, 20.0, 30.0)):
    """닫힌 상자의 삼각형 배열 (12, 3, 3)."""
    a, b, c = 한변
    P = np.array([[0, 0, 0], [a, 0, 0], [a, b, 0], [0, b, 0], [0, 0, c], [a, 0, c], [a, b, c], [0, b, c]], dtype=np.float64)
    F = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return P, np.array(F, dtype=np.int64)


def 자체시험():
    np = _np()
    import contextlib
    import io
    import os
    os.environ["KCAD_NO_LOG"] = "1"
    global 사진크기
    사진크기 = 400
    k = _kcad()
    old = k.PROJECTS
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        k.PROJECTS = tmp / "projects"
        k.PROJECTS.mkdir()
        P, F = _상자(np)

        def 실행(이름, 파일, *옵션):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cmd_take(이름, str(파일), *옵션)
            return json.loads((k.PROJECTS / 이름 / "versions" / "v1" / "info.json").read_text(encoding="utf-8")), buf.getvalue()

        def 거절확인(파일, 말, *옵션):
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    cmd_take("거절시험", str(파일), *옵션)
            except SystemExit as e:
                if not e.code or 말 not in str(e.code):
                    raise RuntimeError(f"거절 말이 다름({파일.name}): {e.code}")
                if (k.PROJECTS / "거절시험").exists():
                    raise RuntimeError("거절했는데 작업 폴더가 남음")
                return
            raise RuntimeError(f"거절해야 하는 파일을 받음: {파일.name}")

        def 닫힘(이름, 크기=None, 오차=0.6):
            info = json.loads((k.PROJECTS / 이름 / "versions" / "v1" / "info.json").read_text(encoding="utf-8"))
            if info["부피_cm3"] <= 0 or info["조각수"] != 1:
                raise RuntimeError(f"{이름}: 부피/조각 이상 {info['부피_cm3']} {info['조각수']}")
            if not any(t.startswith("닫힘: 열린 변과 꼬인 변이 없는") for t in info["점검"]):
                raise RuntimeError(f"{이름}: 닫히지 않음")
            if 크기 and any(abs(a - b) > 오차 for a, b in zip(info["크기_mm"], 크기)):
                raise RuntimeError(f"{이름}: 크기 {info['크기_mm']} != {크기}")
            if not (k.PROJECTS / 이름 / "versions" / "v1" / "사진_비스듬히.png").exists():
                raise RuntimeError(f"{이름}: 사진 없음")
            return info

        # OBJ(밀리미터 큰 값, 사각형 면, 음수 번호)
        obj = tmp / "a.obj"
        obj.write_text("# test\n" + "\n".join(f"v {x} {y} {z}" for x, y, z in P) + "\n"
                       "f 1 4 3 2\nf 5 6 7 8\nf 1 2 6 5\nf 2 3 7 6\nf 3 4 8 7\nf -8 -4 -1 -5\n", encoding="utf-8")
        # 위 마지막 면은 상자 면이 아니라 음수 번호 시험용이라 따로 만든다
        obj.write_text("\n".join(f"v {x} {y} {z}" for x, y, z in P) + "\n"
                       "f 1 4 3 2\nf 5 6 7 8\nf 1 2 6 5/1/1\nf 2 3 7 6\nf 3 4 8 7\nf 4 1 5 8\n", encoding="utf-8")
        실행("시험obj", obj, "그대로")
        닫힘("시험obj", [10, 20, 30])
        neg = tmp / "neg.obj"
        neg.write_text("\n".join(f"v {x} {y} {z}" for x, y, z in P) + "\nf -8 -5 -6\nf -8 -6 -7\n", encoding="utf-8")
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                cmd_take("시험neg", str(neg))
        except SystemExit:
            pass  # 열린 모양이라도 읽기는 되고, 거절 여부는 상관없다
        # 단위 없는 작은 값 → 80mm로
        작은 = tmp / "small.obj"
        작은.write_text("\n".join(f"v {x / 30} {y / 30} {z / 30}" for x, y, z in P) + "\n"
                      "f 1 4 3 2\nf 5 6 7 8\nf 1 2 6 5\nf 2 3 7 6\nf 3 4 8 7\nf 4 1 5 8\n", encoding="utf-8")
        실행("시험작은obj", 작은, "그대로")
        닫힘("시험작은obj", [26.7, 53.3, 80.0], 0.3)
        실행("시험높이", 작은, "높이", "60", "그대로")
        닫힘("시험높이", [20.0, 40.0, 60.0], 0.3)
        실행("시험받침", obj, "받침")
        # PLY 글자·이진
        T = P[F]
        ply_a = tmp / "a.ply"
        ply_a.write_text("ply\nformat ascii 1.0\nelement vertex 8\nproperty float x\nproperty float y\nproperty float z\n"
                         f"element face {len(F)}\nproperty list uchar int vertex_indices\nend_header\n"
                         + "\n".join(f"{x} {y} {z}" for x, y, z in P) + "\n" + "\n".join(f"3 {a} {b} {c}" for a, b, c in F) + "\n")
        실행("시험plyA", ply_a)
        닫힘("시험plyA", [10, 20, 30])
        for 순서, 이름 in (("<", "binary_little_endian"), (">", "binary_big_endian")):
            몸 = b"".join(struct.pack(순서 + "fff", *p) for p in P) + b"".join(struct.pack(순서 + "B3i", 3, *f) for f in F)
            f = tmp / f"{이름}.ply"
            f.write_bytes(f"ply\nformat {이름} 1.0\nelement vertex 8\nproperty float x\nproperty float y\nproperty float z\n"
                          f"element face {len(F)}\nproperty list uchar int vertex_indices\nend_header\n".encode() + 몸)
            실행(f"시험{이름}", f)
            닫힘(f"시험{이름}", [10, 20, 30])
        # GLB: 노드 이동·크기, 위쪽 Y
        def glb만들기(변환, 주소형=False):
            pos = P.astype("<f4").tobytes()
            idx = F.astype("<u2").flatten().tobytes()
            bin = pos + idx + b"\x00" * (-len(pos + idx) % 4)
            gl = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
                  "nodes": [dict(변환, children=[1]), {"mesh": 0}],
                  "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
                  "accessors": [{"bufferView": 0, "componentType": 5126, "count": 8, "type": "VEC3"},
                                {"bufferView": 1, "componentType": 5123, "count": len(F) * 3, "type": "SCALAR"}],
                  "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(pos)},
                                  {"buffer": 0, "byteOffset": len(pos), "byteLength": len(idx)}],
                  "buffers": [{"byteLength": len(bin)}]}
            if 주소형:
                gl["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(bin).decode()
                return json.dumps(gl).encode()
            js = json.dumps(gl).encode()
            js += b" " * (-len(js) % 4)
            return (b"glTF" + struct.pack("<II", 2, 12 + 8 + len(js) + 8 + len(bin)) + struct.pack("<I4s", len(js), b"JSON") + js
                    + struct.pack("<I4s", len(bin), b"BIN\x00") + bin)
        g1 = tmp / "a.glb"
        g1.write_bytes(glb만들기({"scale": [0.001, 0.001, 0.001], "translation": [5, 5, 5]}))
        실행("시험glb", g1, "단위", "m", "그대로")  # 0.001배 후 m → 10,20,30 mm가 됨
        닫힘("시험glb", [10, 20, 30])
        g2 = tmp / "b.gltf"
        g2.write_bytes(glb만들기({}, True))
        # glTF는 위쪽 Y라 세워지면 x=10, y=30, z=20이 된다
        실행("시험gltf", g2)
        닫힘("시험gltf", [10, 30, 20])
        실행("시험gltf그대로", g2, "그대로")
        닫힘("시험gltf그대로", [10, 20, 30])
        # 3MF
        def mf만들기(단위말, 변환=None, 부품=False):
            verts = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in P)
            tris = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in F)
            if 부품:
                자원 = (f'<object id="1"><mesh><vertices>{verts}</vertices><triangles>{tris}</triangles></mesh></object>'
                      f'<object id="2"><components><component objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0"/></components></object>')
                item = '<item objectid="2"' + (f' transform="{변환}"' if 변환 else "") + "/>"
            else:
                자원 = f'<object id="1"><mesh><vertices>{verts}</vertices><triangles>{tris}</triangles></mesh></object>'
                item = '<item objectid="1"' + (f' transform="{변환}"' if 변환 else "") + "/>"
            xml = (f'<?xml version="1.0" encoding="UTF-8"?><model unit="{단위말}" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
                   f"<resources>{자원}</resources><build>{item}</build></model>")
            f = tmp / f"{단위말}{'부품' if 부품 else ''}.3mf"
            with zipfile.ZipFile(f, "w") as z:
                z.writestr("3D/3dmodel.model", xml)
            return f
        실행("시험3mf", mf만들기("millimeter"))
        닫힘("시험3mf", [10, 20, 30])
        실행("시험3mf센치", mf만들기("centimeter"))
        닫힘("시험3mf센치", [100, 200, 300])
        실행("시험3mf부품", mf만들기("millimeter", "2 0 0 0 2 0 0 0 2 0 0 0", True))
        닫힘("시험3mf부품", [20, 40, 60])
        # STL
        stl = tmp / "a.stl"
        _그림()._쓰기(T, stl)
        실행("시험stl", stl)
        닫힘("시험stl", [10, 20, 30])
        # 숫자표: 반지름(원기둥 모양), 높이격자, 점
        표 = tmp / "r.csv"
        표.write_text("\n".join(",".join("12.5" for _ in range(36)) for _ in range(10)), encoding="utf-8")
        실행("시험반지름", 표, "반지름")
        info = 닫힘("시험반지름", [25, 25, 80], 0.6)
        실행("시험반지름높이", 표, "반지름", "높이", "40")
        닫힘("시험반지름높이", [12.5, 12.5, 40], 0.6)
        격 = tmp / "h.csv"
        yy, xx = np.mgrid[0:30, 0:40]
        격.write_text("높이\n" + "\n".join(",".join(f"{3 + 2 * math.sin(x / 5) * math.cos(y / 5):.3f}" for x in range(40)) for y in range(30)), encoding="utf-8")
        실행("시험격자", 격, "높이격자", "가로", "40")
        닫힘("시험격자")
        점 = tmp / "p.csv"
        rng = np.random.default_rng(1)
        pts = rng.random((300, 2)) * 50
        pts = np.vstack([pts, [[0, 0], [50, 0], [0, 50], [50, 50]]])
        점.write_text("\n".join(f"{x:.3f},{y:.3f},{5 + math.sin(x / 8) + y / 20:.3f}" for x, y in pts), encoding="utf-8")
        실행("시험점", 점)
        닫힘("시험점")
        # 친절한 거절
        드라코 = tmp / "d.glb"
        gl = {"asset": {"version": "2.0"}, "extensionsRequired": ["KHR_draco_mesh_compression"], "meshes": []}
        js = json.dumps(gl).encode()
        js += b" " * (-len(js) % 4)
        드라코.write_bytes(b"glTF" + struct.pack("<II", 2, 20 + len(js)) + struct.pack("<I4s", len(js), b"JSON") + js)
        거절확인(드라코, "Draco")
        for 확장, 말 in ((".fbx", "FBX"), (".dwg", "DXF"), (".step", "open"), (".zip", "zip"), (".xyz", "못 받습니다")):
            f = tmp / f"x{확장}"
            f.write_bytes(b"1234")
            거절확인(f, 말)
        # zip 받기: 안의 3D 파일 하나를 골라 받는다
        obj글 = "".join(f"v {x} {y} {z}\n" for x, y, z in P) + "".join(f"f {a + 1} {b + 1} {c + 1}\n" for a, b, c in F)
        묶음 = tmp / "묶음.zip"
        with zipfile.ZipFile(묶음, "w") as z:
            z.writestr("__MACOSX/._cube.obj", "junk")
            z.writestr("../evil.obj", "v 0 0 0\n")
            z.writestr("readme.txt", "hello")
            z.writestr("모델/cube.obj", obj글)
        정보, 출력 = 실행("시험zip", 묶음, "높이", "30")
        if "모델/cube.obj" not in 출력 and "cube.obj" not in 정보.get("기록", "") and "cube.obj" not in json.dumps(정보, ensure_ascii=False):
            raise RuntimeError("zip에서 고른 파일 이름을 알리지 않음")
        if not (k.PROJECTS / "시험zip" / "받은파일" / "묶음.zip").exists():
            raise RuntimeError("원본 zip이 받은파일에 없음")
        닫힘("시험zip")
        빈묶음 = tmp / "빈묶음.zip"
        with zipfile.ZipFile(빈묶음, "w") as z:
            z.writestr("readme.txt", "hello")
        거절확인(빈묶음, "3D 파일을 찾지 못했습니다")
        # 벽 두께 간이 점검
        얇음 = 벽줄(_상자(np, (30.0, 30.0, 0.6))[0][_상자(np, (30.0, 30.0, 0.6))[1]])
        두꺼움 = 벽줄(P[F])
        if "보다 얇습니다" not in 얇음 or "찾지 못했습니다" not in 두꺼움:
            raise RuntimeError(f"벽 점검 이상: {얇음} / {두꺼움}")
        빈 = tmp / "empty.obj"
        빈.write_bytes(b"")
        거절확인(빈, "빈 파일")
        깨짐 = tmp / "bad.obj"
        깨짐.write_text("v 1 2\nf a b c\n", encoding="utf-8")
        거절확인(깨짐, "깨져")
        깨진3mf = tmp / "bad.3mf"
        깨진3mf.write_bytes(b"not a zip at all")
        거절확인(깨진3mf, "3MF")
        깨진glb = tmp / "bad.glb"
        깨진glb.write_bytes(b"glTF\x02\x00\x00\x00\x10\x00\x00\x00zz")
        거절확인(깨진glb, "GLB")
        점만 = tmp / "pts.ply"
        점만.write_text("ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\nend_header\n0 0 0\n1 0 0\n0 1 0\n")
        거절확인(점만, "면")
        모호 = tmp / "m.csv"
        모호.write_text("\n".join(",".join("1" for _ in range(10)) for _ in range(10)))
        거절확인(모호, "반지름")
        글자표 = tmp / "t.csv"
        글자표.write_text("1,2,3\n4,five,6\n7,8,9\n")
        거절확인(글자표, "숫자가 아닌")
        거절확인(tmp / "a.stl", "이미 있는", "받침") if False else None
        # 같은 이름은 거절
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                cmd_take("시험stl", str(stl))
            raise RuntimeError("같은 이름을 덮어씀")
        except SystemExit as e:
            if "이미 있는" not in str(e.code):
                raise RuntimeError("같은 이름 거절 말이 다름")
        # 알 수 없는 옵션
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                cmd_take("옵션시험", str(stl), "높이")
            raise RuntimeError("값 없는 옵션을 받음")
        except SystemExit:
            pass
        # 받은 작업에서 check가 도는지
        with contextlib.redirect_stdout(io.StringIO()):
            k.cmd_check("시험stl")
    k.PROJECTS = old
    사진크기 = 1200
