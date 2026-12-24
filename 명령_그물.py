"""남이 만든 삼각형 파일(STL·OBJ·GLB·3MF)을 직접 고친다.

캐드 모양(면·모서리)으로 바꾸면 삼각형 수천 개부터 느려지거나 멈추므로, 고칠 자리의 삼각형만 엔진에 넣어 자르고
나머지는 그대로 둔다. V는 언제나 (삼각형 수, 3, 3) 배열이고 단위는 mm.
"""
import ast
import contextlib
import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

띠 = 1e-3  # 고칠 자리를 고를 때 두는 여유(mm)


# ── 기초 ────────────────────────────────────────────────
def 묶기(V, 간격=1e-5):
    """같은 자리의 꼭짓점을 하나로 → (점, 삼각형 번호). 납작해진 삼각형은 버린다."""
    V = np.asarray(V, float)
    _, 처음, 번호 = np.unique(np.round(V.reshape(-1, 3) / 간격).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    T = 번호.reshape(-1, 3)
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 2] != T[:, 0])]
    return V.reshape(-1, 3)[처음], T


def 열린변(T):
    """짝(반대 방향)이 없는 변들. 닫힌 모양이면 빈 배열."""
    if not len(T):
        return np.zeros((0, 2), int)
    변 = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    n = int(T.max()) + 1
    앞, 뒤 = 변[:, 0] * n + 변[:, 1], 변[:, 1] * n + 변[:, 0]
    키, 앞수 = np.unique(앞, return_counts=True)
    뒤수 = dict(zip(*[x.tolist() for x in np.unique(뒤, return_counts=True)]))
    모자람 = np.array([c > 뒤수.get(k, 0) for k, c in zip(키.tolist(), 앞수.tolist())])
    키 = 키[모자람]
    return np.stack([키 // n, 키 % n], 1)


def 부피(V):
    return float(np.einsum("ij,ij->i", V[:, 0], np.cross(V[:, 1], V[:, 2])).sum() / 6)


def 법선(V, 길이도=False):
    n = np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0])
    L = np.linalg.norm(n, axis=1)
    n = n / np.maximum(L, 1e-30)[:, None]
    return (n, L / 2) if 길이도 else n


def 안인가(V, 점들):
    """닫힌 삼각형 덩어리 V 안에 있는지(입체각의 합). 살짝 벌어진 모양에서도 쓸 수 있다."""
    답 = []
    for q in np.atleast_2d(점들):
        a, b, c = (V[:, i] - q for i in range(3))
        la, lb, lc = (np.linalg.norm(x, axis=1) for x in (a, b, c))
        위 = np.einsum("ij,ij->i", a, np.cross(b, c))
        밑 = la * lb * lc + np.einsum("ij,ij->i", a, b) * lc + np.einsum("ij,ij->i", b, c) * la + np.einsum("ij,ij->i", c, a) * lb
        답.append(np.arctan2(위, 밑).sum() / (2 * np.pi) > 0.5)
    return np.array(답)


def 쏘기(V, 시작들, 방향):
    """시작점마다 방향으로 쏘아 만나는 [(거리들, 삼각형 번호들)] (가까운 순)."""
    축 = np.linalg.svd(np.asarray(방향, float).reshape(1, 3))[2]  # 방향에 수직인 두 축
    d = np.asarray(방향, float) / np.linalg.norm(방향)
    u, v = 축[1], 축[2]
    A = np.stack([V @ u, V @ v], -1)  # (N,3,2)
    h = V @ d
    lo, hi = A.min(1), A.max(1)
    나온 = []
    for s in np.atleast_2d(시작들):
        p = np.array([s @ u, s @ v]) + 1.3e-7
        k = np.flatnonzero(((lo <= p) & (hi >= p)).all(1))
        a, b, c = A[k, 0], A[k, 1], A[k, 2]
        def 옆(m, n):
            return (n[:, 0] - m[:, 0]) * (p[1] - m[:, 1]) - (n[:, 1] - m[:, 1]) * (p[0] - m[:, 0])
        w = np.stack([옆(b, c), 옆(c, a), 옆(a, b)], 1)
        합 = w.sum(1)
        맞 = (((w >= 0).all(1)) | ((w <= 0).all(1))) & (np.abs(합) > 1e-12)
        거리, k = (w[맞] / 합[맞][:, None] * h[k[맞]]).sum(1) - s @ d, k[맞]
        순 = np.argsort(거리)
        순 = 순[거리[순] > 1e-6]
        나온.append((거리[순], k[순]))
    return 나온


# ── 자르는 도구(평평한 면으로만 된 다면체) ─────────────────────
def 기둥(중심, 방향, 반지름, 길이, 각수=64):
    """중심에서 방향으로 길이만큼 뻗은 둥근 기둥 → (점, 면마다 꼭짓점 번호). 면은 모두 바깥을 본다."""
    d = np.asarray(방향, float) / np.linalg.norm(방향)
    u = np.cross(d, [1, 0, 0] if abs(d[0]) < 0.9 else [0, 1, 0])
    u /= np.linalg.norm(u)
    v = np.cross(d, u)
    t = np.arange(각수) * 2 * np.pi / 각수 + 0.0123  # 각이 받은 모양의 모서리와 딱 겹치지 않게 살짝 돌린다
    테 = np.asarray(중심, float) + 반지름 * (np.cos(t)[:, None] * u + np.sin(t)[:, None] * v)
    n = 각수
    면들 = [[i, (i + 1) % n, (i + 1) % n + n, i + n] for i in range(n)] + [list(range(n))[::-1], [i + n for i in range(n)]]
    return np.concatenate([테, 테 + d * 길이]), 면들


def 상자(낮은, 높은):
    a, b = np.asarray(낮은, float), np.asarray(높은, float)
    P = np.array([[(a, b)[i][0], (a, b)[j][1], (a, b)[k][2]] for k in (0, 1) for j in (0, 1) for i in (0, 1)])
    return P, [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]]


def _삼각형(P, 면들):
    return np.array([[P[f[0]], P[f[i]], P[f[i + 1]]] for f in 면들 for i in range(1, len(f) - 1)])


# ── 엔진으로 넘기기 ───────────────────────────────────────
def _면묶음(P, 면들):
    """평평한 면들을 모서리를 나눠 갖는 묶음으로."""
    from nanocct.BRep import BRep_Builder
    from nanocct.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeVertex, BRepBuilderAPI_MakeWire
    from nanocct.gp import gp_Dir, gp_Pln, gp_Pnt
    from nanocct.TopoDS import Edge, TopoDS_Compound
    꼭, 변, 답 = {}, {}, []

    def 점(i):
        if i not in 꼭:
            꼭[i] = BRepBuilderAPI_MakeVertex(gp_Pnt(*map(float, P[i]))).Vertex()
        return 꼭[i]

    짓, 묶 = BRep_Builder(), TopoDS_Compound()
    짓.MakeCompound(묶)
    for f in 면들:
        줄 = BRepBuilderAPI_MakeWire()
        for i, j in zip(f, f[1:] + f[:1]):
            k = (min(i, j), max(i, j))
            if k not in 변:
                변[k] = BRepBuilderAPI_MakeEdge(점(k[0]), 점(k[1])).Edge()
            줄.Add(변[k] if i < j else Edge(변[k].Reversed()))
        q = np.asarray(P)[f] - np.asarray(P)[f[0]]  # 아주 가는 삼각형도 되게 평면을 직접 준다
        n = np.cross(q[1:-1], q[2:]).sum(0)
        면 = BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(*map(float, P[f[0]])), gp_Dir(*map(float, n / np.linalg.norm(n)))), 줄.Wire()).Face()
        짓.Add(묶, 면)
        답.append(면)
    return 묶, 답


def _읽기(면):
    """삼각형으로 나뉜 엔진 면 → (n,3,3)."""
    from nanocct.BRep import BRep_Tool
    from nanocct.TopAbs import TopAbs_REVERSED
    from nanocct.TopLoc import TopLoc_Location
    곳 = TopLoc_Location()
    그 = BRep_Tool.Triangulation_s(면, 곳)
    if 그 is None:
        return np.zeros((0, 3, 3))
    옮 = 곳.Transformation()
    점 = [그.Node(i + 1).Transformed(옮) for i in range(그.NbNodes())]
    점 = np.array([(p.X(), p.Y(), p.Z()) for p in 점])
    세 = np.array([그.Triangle(i + 1).Get() for i in range(그.NbTriangles())]) - 1
    if 면.Orientation() == TopAbs_REVERSED:
        세 = 세[:, ::-1]
    return 점[세]


def _쪼개기(조각V, P, 면들):
    """조각 삼각형과 도구 면을 서로 자른다 → [(삼각형들, 조각에서 온 것인가, 도구에서 온 것인가)]"""
    from nanocct.BRepAlgoAPI import BRepAlgoAPI_BuilderAlgo
    from nanocct.BRepMesh import BRepMesh_IncrementalMesh
    from nanocct.NCollection import NCollection_List
    from nanocct.TopoDS import Face, TopoDS_Shape
    점, T = 묶기(조각V)
    묶1, 면1 = _면묶음(점, T.tolist())
    묶2, 면2 = _면묶음(P, 면들)
    넣 = NCollection_List[TopoDS_Shape]()
    넣.Append(묶1)
    넣.Append(묶2)
    일 = BRepAlgoAPI_BuilderAlgo()
    일.SetArguments(넣)
    일.SetRunParallel(True)
    일.SetNonDestructive(True)
    일.Build()
    if not 일.IsDone() or 일.HasErrors():
        raise ValueError("이 자리는 자르지 못했습니다.")
    BRepMesh_IncrementalMesh(일.Shape(), 0.1, False, 0.5, True)
    모음 = {}  # 결과 면 → [면, 조각?, 도구?, 뒤집힘]
    for 쪽, 원 in ((0, 면1), (1, 면2)):
        for f in 원:
            나온 = list(일.Modified(f)) or ([] if 일.IsDeleted(f) else [f])
            for g in 나온:
                for 이미 in 모음.setdefault(hash(g), []):
                    if 이미[0].IsSame(g):
                        이미[1 + 쪽] = True
                        break
                else:
                    모음[hash(g)].append([g, 쪽 == 0, 쪽 == 1, f])
    답 = []
    for 묶 in 모음.values():
        for g, 가, 나, f in 묶:
            v = _읽기(Face(g))
            if not len(v):
                continue
            원 = _읽기방향(f)
            n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]).sum(0)
            답.append((v if n @ 원 > 0 else v[:, ::-1], 가, 나))
    # 원래 꼭짓점에 아주 가까운 점은 원래 자리로(나머지 삼각형과 딱 붙게)
    from scipy.spatial import cKDTree
    나무 = cKDTree(np.concatenate([점, P]))
    기준 = np.concatenate([점, P])
    고친 = []
    for v, 가, 나 in 답:
        거, 번 = 나무.query(v.reshape(-1, 3), distance_upper_bound=2e-5)
        w = v.reshape(-1, 3).copy()
        w[거 < 2e-5] = 기준[번[거 < 2e-5]]
        고친.append((w.reshape(-1, 3, 3), 가, 나))
    return 고친


def _읽기방향(f):
    """평평한 엔진 면의 바깥 방향."""
    from nanocct.BRepAdaptor import BRepAdaptor_Surface
    from nanocct.TopAbs import TopAbs_REVERSED
    d = BRepAdaptor_Surface(f).Plane()
    n = d.Axis().Direction()
    부 = (1 if d.Direct() else -1) * (-1 if f.Orientation() == TopAbs_REVERSED else 1)
    return 부 * np.array([n.X(), n.Y(), n.Z()])


def _닿는(V, 상자들):
    """V 가운데 상자(낮은, 높은)들 중 하나라도 겹치는 삼각형."""
    lo, hi = V.min(1) - 띠, V.max(1) + 띠
    낮, 높 = 상자들
    답 = np.zeros(len(V), bool)
    k = np.flatnonzero(((lo <= 높.max(0)) & (hi >= 낮.min(0))).all(1))
    for i in range(0, len(k), 2000):
        q = k[i:i + 2000]
        답[q] = ((lo[q][:, None] <= 높[None]) & (hi[q][:, None] >= 낮[None])).all(2).any(1)
    return 답


def 합치기(V, 도구, 빼기=True):
    """도구 모양만큼 깎거나(빼기) 붙인다. 깨끗하게 안 되면 도구를 0.01mm 안쪽으로 비켜 다시, 그래도 안 되면 ValueError."""
    P0, 면들 = 도구[0], [[int(i) for i in f] for f in 도구[1]]
    벌어짐 = len(열린변(묶기(V)[1]))
    rng = np.random.default_rng(7)
    까닭 = ""
    for 번 in range(4):
        P = P0 + (rng.uniform(-0.01, 0.01, 3) if 번 else 0)
        try:
            답 = _한번합치기(V, P, 면들, 빼기)
        except Exception as e:
            까닭 = str(e)
            continue
        if len(열린변(묶기(답)[1])) <= 벌어짐:
            return 답
        까닭 = "이음매가 벌어집니다."
    raise ValueError(f"이 자리는 깨끗하게 고쳐지지 않아 그대로 두었습니다({까닭}).")


def _한번합치기(V, P, 면들, 빼기):
    TV = _삼각형(P, 면들)
    낮, 높 = (np.array([g([P[i] for i in f], axis=0) for f in 면들]) for g in (np.min, np.max))
    닿음 = _닿는(V, (낮, 높))
    나머지 = V[~닿음]
    c = 나머지.mean(1)
    속후보 = np.flatnonzero(((c > P.min(0)) & (c < P.max(0))).all(1))
    if len(속후보):  # 도구 속에 통째로 들어간 삼각형은 깎이거나 묻힌다
        나머지 = np.delete(나머지, 속후보[안인가(TV, c[속후보])], 0)
    if not 닿음.any():
        겉 = [(TV, False, True)]
    else:
        겉 = _쪼개기(V[닿음], P, 면들)
    모음 = [나머지]
    for v, 가, 나 in 겉:
        n, 넓 = 법선(v, True)
        q = v[넓.argmax()].mean(0)
        if 가 and 나:  # 두 겉면이 딱 겹친 곳: 도구 면 방향과 견준다
            k = 넓.argmax()
            같은쪽 = _겹친방향(TV, q, n[k])
            if 같은쪽 != 빼기:
                모음.append(v)
        elif 가:
            if not 안인가(TV, q)[0]:
                모음.append(v)
        elif bool(안인가(V, q)[0]) == 빼기:
            모음.append(v[:, ::-1] if 빼기 else v)
    return np.concatenate(모음)


def _겹친방향(TV, q, n):
    m = 법선(TV)
    거 = np.abs(np.einsum("ij,ij->i", TV[:, 0] - q, m)) + (1 - np.abs(m @ n)) * 10
    return bool(m[거.argmin()] @ n > 0)


# ───────── 받은 모양(STL·OBJ·GLB) 고치기: 아래 일들을 덧붙인일 목록 순서대로 되풀이한다 ─────────
면축 = {"위": ((0, 0, 1), (0, 1, 0)), "아래": ((0, 0, -1), (0, 1, 0)), "앞": ((0, -1, 0), (0, 0, 1)),
      "뒤": ((0, 1, 0), (0, 0, 1)), "왼쪽": ((-1, 0, 0), (0, 0, 1)), "오른쪽": ((1, 0, 0), (0, 0, 1))}
글자크기들 = (40, 32, 26, 21, 17, 14, 12, 10, 8.5, 7, 6, 5)


def _틀(면):
    """면을 바깥에서 볼 때의 오른쪽·위쪽·바깥쪽 방향."""
    d, 위 = (np.array(x, float) for x in 면축[면])
    return np.cross(위, d), 위, d


def 용접(V):
    """아주 가까운 점을 한 점으로 모으고 납작해진 삼각형을 버린다."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    P, T = np.unique(np.round(np.asarray(V, float).reshape(-1, 3), 7), axis=0, return_inverse=True)
    T = T.reshape(-1, 3)
    짝 = cKDTree(P).query_pairs(2e-5, output_type="ndarray")
    if len(짝):
        표 = connected_components(coo_matrix((np.ones(len(짝)), (짝[:, 0], 짝[:, 1])), shape=(len(P),) * 2), directed=False)[1]
        T = np.unique(표, return_index=True)[1][표][T]
    return P[T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 2] != T[:, 0])]]


def 격자쏘기(V, u, v, d, us, vs):
    """us×vs 격자의 모든 점에서 d 방향으로 쏜다 → (칸번호, 높이, 삼각형 번호, 부호). 부호 +는 d 쪽을 보는 면."""
    U, W, H = V @ u, V @ v, V @ d
    i0, i1 = np.searchsorted(us, U.min(1)), np.searchsorted(us, U.max(1), side="right")
    j0, j1 = np.searchsorted(vs, W.min(1)), np.searchsorted(vs, W.max(1), side="right")
    폭j = j1 - j0
    n = (i1 - i0) * 폭j
    t = np.repeat(np.arange(len(V)), n)
    k = np.arange(len(t)) - np.repeat(np.cumsum(n) - n, n)
    i, j = i0[t] + k // np.maximum(폭j[t], 1), j0[t] + k % np.maximum(폭j[t], 1)
    x, y = us[i] - U[t, 0], vs[j] - W[t, 0]
    ax, ay = (U[:, 1] - U[:, 0])[t], (W[:, 1] - W[:, 0])[t]
    bx, by = (U[:, 2] - U[:, 0])[t], (W[:, 2] - W[:, 0])[t]
    det = ax * by - ay * bx
    with np.errstate(divide="ignore", invalid="ignore"):
        a, b = (x * by - y * bx) / det, (ax * y - ay * x) / det
        안 = (det != 0) & (a >= 0) & (b >= 0) & (a + b <= 1)
    t, a, b = t[안], a[안], b[안]
    높이 = H[t, 0] + a * (H[t, 1] - H[t, 0]) + b * (H[t, 2] - H[t, 0])
    return i[안] * len(vs) + j[안], 높이, t, np.sign(det[안])


def _높이판(V, 면, 칸=300):
    """면 쪽에서 내려다본 높이판과 그 자리 살 두께. 닿는 데가 없으면 높이가 -inf."""
    u, v, d = _틀(면)
    낮, 높 = np.array([(V @ u).min(), (V @ v).min()]), np.array([(V @ u).max(), (V @ v).max()])
    s = max(0.25, (높 - 낮).max() / 칸)
    us, vs = (np.arange(낮[k] + s * 0.4937, 높[k], s) for k in (0, 1))
    칸들, h, _, 부호 = 격자쏘기(V, u, v, d, us, vs)
    위 = np.full(len(us) * len(vs), -np.inf)
    밑 = 위.copy()
    np.maximum.at(위, 칸들[부호 > 0], h[부호 > 0])
    np.maximum.at(밑, 칸들[부호 < 0], h[부호 < 0])
    모양 = (len(us), len(vs))
    with np.errstate(invalid="ignore"):
        두께 = np.where(np.isfinite(위) & np.isfinite(밑), 위 - 밑, 0)
    return us, vs, 위.reshape(모양), 두께.reshape(모양), s, (낮 + 높) / 2


def _글자틀(문구):
    """글자 높이 10mm·두께 1mm인 닫힌 글자 덩어리 (점, 면들)."""
    from build123d import Align, Text, extrude

    from 도우미 import 기본글꼴
    from pathlib import Path
    글꼴 = {"font_path": 기본글꼴} if 기본글꼴 and Path(기본글꼴).exists() else {"font": "Malgun Gothic"}
    점, 면 = extrude(Text(문구, 10, align=(Align.CENTER, Align.CENTER), **글꼴), 1).tessellate(0.06, 0.5)
    P = np.array([(p.X, p.Y, p.Z) for p in 점])
    W = 용접(P[np.array(면)])
    if 부피(W) < 0:
        W = W[:, ::-1]
    P, T = 묶기(W)
    P = P - [(P[:, 0].min() + P[:, 0].max()) / 2, (P[:, 1].min() + P[:, 1].max()) / 2, 0]
    return P, T


def _잘게(P, T, 길이):
    """긴 변을 반씩 나눠 모든 변을 길이 아래로(이음매는 그대로 붙어 있다)."""
    P, T = np.asarray(P, float), np.asarray(T, int)
    for _ in range(12):
        E = np.sort(np.stack([T, np.roll(T, -1, 1)], 2), axis=2)  # 변 k: k → k+1
        긴 = np.linalg.norm(P[E[..., 0]] - P[E[..., 1]], axis=2) > 길이
        if not 긴.any():
            break
        변, 번 = np.unique(E[긴], axis=0, return_inverse=True)
        M = np.full(T.shape, -1)
        M[긴] = len(P) + 번.ravel()
        P = np.concatenate([P, P[변].mean(1)])
        새 = []
        for (a, b, c), (d, e, f) in zip(T.tolist(), M.tolist()):
            둘레 = [x for x in (a, d, b, e, c, f) if x >= 0]
            if len(둘레) == 6:
                새 += [(a, d, f), (d, b, e), (f, e, c), (d, e, f)]
            elif len(둘레) == 3:
                새.append((a, b, c))
            else:
                k = 둘레.index(next(m for m in (d, e, f) if m >= 0))
                둘레 = 둘레[k:] + 둘레[:k]  # 새 점에서 부채꼴로
                새 += [(둘레[0], 둘레[i], 둘레[i + 1]) for i in range(1, len(둘레) - 1)]
        T = np.array(새)
        n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        if (np.linalg.norm(n, axis=1) < 1e-9).any():  # 부채꼴이 납작해지는 드문 경우
            raise ValueError("글자를 곡면에 맞추지 못했습니다")
    return P, T


def 글자(V, 문구, 면="앞", 크기=None, 깊이=0.6, 돋움=False, 자리=(0, 0), 알림=None):
    from scipy.ndimage import map_coordinates, maximum_filter, minimum_filter
    알림 = [] if 알림 is None else 알림
    P, T = _글자틀(문구)
    폭 = P[:, :2].max(0) - P[:, :2].min(0)
    us, vs, 위, 두께, s, 가운데 = _높이판(V, 면)
    원한 = 가운데 + np.array(자리, float)
    멀기 = np.hypot(us[:, None] - 원한[0], vs[None] - 원한[1])
    필요살 = 0.8 if 돋움 else 깊이 + 0.8
    with np.errstate(invalid="ignore"):
        꺾임 = maximum_filter(위, 3, mode="constant", cval=np.inf) - minimum_filter(위, 3, mode="constant", cval=-np.inf)
    꺾임 = np.where(np.isfinite(꺾임), 꺾임, np.inf)

    def 찾기(굽은, 크기들):
        for 큰 in 크기들:
            창 = tuple(int(np.ceil(w * 큰 / 10 / s)) + 2 for w in 폭)
            if 창[0] >= len(us) or 창[1] >= len(vs):
                continue
            꼭 = maximum_filter(위, 창, mode="constant", cval=np.inf)
            낮 = minimum_filter(위, 창, mode="constant", cval=-np.inf)
            살 = minimum_filter(두께, 창, mode="constant", cval=0)
            with np.errstate(invalid="ignore"):
                차 = 꼭 - 낮
                됨 = np.isfinite(차) & (살 >= 필요살)
                됨 &= maximum_filter(꺾임, 창) <= 3 * s if 굽은 else (차 <= 0.4) & (살 >= 필요살 + 차)
            if 됨.any():
                i, j = np.unravel_index(np.argmin(np.where(됨, 멀기, np.inf)), 됨.shape)
                return 큰, i, j, 꼭[i, j], 낮[i, j], 살[i, j]

    고름, 크기들 = None, [float(크기)] if 크기 else list(글자크기들)
    평, 굽 = 찾기(False, 크기들), 찾기(True, 크기들)
    if 평 and 굽 and (굽[0] > 평[0] * 1.5 or 멀기[굽[1], 굽[2]] < 멀기[평[1], 평[2]] - 5):
        평 = None  # 곡면이라도 훨씬 크게, 또는 원하는 자리에 훨씬 가깝게 들어간다
    고름 = 평 or 굽
    if not 고름:
        raise ValueError(f"{면}쪽에 '{문구}'{' ' + format(float(크기), 'g') + 'mm로' if 크기 else ''} 새길 만한 자리가 없습니다. 다른 면이나 짧은 글자로 해 보세요.")
    큰, i, j, 꼭, 낮, 살 = 고름
    if 멀기[i, j] > 3:
        알림.append(f"글자가 들어갈 자리를 찾아 가운데에서 {멀기[i, j]:.0f}mm 옮겼습니다.")
    if not 크기:
        알림.append(f"글자 크기는 {큰:g}mm로 맞췄습니다.")
    u, v, d = _틀(면)
    P = P * [큰 / 10, 큰 / 10, 1]
    속 = min(0.5, 살 / 2)
    if 평:
        아래, 끝 = (낮 - 속, 꼭 + 깊이) if 돋움 else (낮 - 깊이, 꼭 + 1)
        h = 아래 + P[:, 2] * (끝 - 아래)
    else:
        알림.append("곡면을 따라 글자를 넣었습니다. 사진으로 모양을 확인하세요.")
        P, T = _잘게(P, T, max(1.2, 큰 / 8))
        판 = np.where(np.isfinite(위), 위, 낮)
        겉 = map_coordinates(판, [(us[i] + P[:, 0] - us[0]) / s, (vs[j] + P[:, 1] - vs[0]) / s], order=1, mode="nearest")
        h = 겉 + np.where(P[:, 2] > 0.5, 깊이 if 돋움 else 1, -속 if 돋움 else -깊이)
        중간 = (P[:, 2] > 1e-6) & (P[:, 2] < 1 - 1e-6)
        h[중간] = (겉 + (-속 if 돋움 else -깊이) + P[:, 2] * (깊이 + (속 if 돋움 else 1)))[중간]
    Q = (us[i] + P[:, :1]) * u + (vs[j] + P[:, 1:2]) * v + h[:, None] * d
    return 합치기(V, (Q, T), not 돋움)


class 구멍(tuple):
    """(면, 지름, 가로자리, 세로자리, 깊이) + 관통·축·높이·열림·턱."""


_구멍면 = {2: ("윗면", "밑면", "윗면"), 1: ("앞면", "앞면", "뒷면"), 0: ("옆면", "왼쪽면", "오른쪽면")}


def 구멍찾기(V):
    """삼각형 덩어리에서 X·Y·Z 방향으로 뚫린 둥근 구멍을 찾는다."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    P, T = 묶기(V)
    n, _ = 법선(P[T], True)
    E = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    주인 = np.tile(np.arange(len(T)), 3)
    순 = np.lexsort((E[:, 1], E[:, 0]))
    E, 주인 = E[순], 주인[순]
    같 = (E[1:] == E[:-1]).all(1)
    a, b = 주인[:-1][같], 주인[1:][같]
    굽음 = (n[a] * n[b]).sum(1) > 0.64
    결과 = []
    for 축 in (2, 1, 0):
        x, y = [k for k in range(3) if k != 축]
        벽 = np.abs(n[:, 축]) < 0.02
        골 = 벽[a] & 벽[b] & 굽음
        표 = connected_components(coo_matrix((np.ones(골.sum()), (a[골], b[골])), shape=(len(T),) * 2), directed=False)[1]
        수 = np.bincount(표)
        for c in np.flatnonzero(수 >= 10):
            안 = np.flatnonzero(표 == c)
            Q = P[np.unique(T[안])]
            q, h = Q[:, [x, y]], Q[:, 축]
            중 = q.mean(0)
            A = np.c_[2 * (q - 중), np.ones(len(q))]
            해, *_ = np.linalg.lstsq(A, ((q - 중) ** 2).sum(1), rcond=None)
            o, r = 해[:2] + 중, np.sqrt(max(해[2] + (해[:2] ** 2).sum(), 0))
            거 = np.hypot(*(q - o).T)
            if r < 0.4 or np.abs(거 - r).max() > max(0.02 * r, 0.05):
                continue
            가 = P[T[안]].mean(1)[:, [x, y]]
            if (n[안][:, [x, y]] * (o - 가)).sum(1).mean() <= 0:
                continue  # 기둥(바깥쪽을 보는 벽)
            각 = np.arctan2(*(q - o).T[::-1])
            줄 = np.unique(np.round(각, 3))
            if len(줄) < 6 or np.diff(np.r_[줄, 줄[0] + 2 * np.pi]).max() > np.radians(75):
                continue
            lo, hi = h.min(), h.max()
            if hi - lo < 0.3:
                continue
            점 = np.zeros((2, 3))
            점[:, [x, y]] = o
            점[:, 축] = lo - 0.05, hi + 0.05
            밖 = ~np.asarray(안인가(V, 점), bool)
            if not 밖.any():
                continue
            칸 = np.searchsorted(줄, np.round(각, 3))
            높턱, 낮턱 = np.full(len(줄), -np.inf), np.full(len(줄), np.inf)
            np.maximum.at(높턱, 칸, h)
            np.minimum.at(낮턱, 칸, h)
            하나 = 구멍((_구멍면[축][0 if 밖.all() else 1 if 밖[0] else 2], round(2 * r, 2), float(o[0]), float(o[1]), float(hi - lo)))
            하나.관통, 하나.축, 하나.높이, 하나.열림 = bool(밖.all()), 축, (float(lo), float(hi)), tuple(map(bool, 밖))
            하나.턱 = float(낮턱.max()), float(높턱.min())
            결과.append(하나)
    return sorted(결과, key=lambda h: (-h.축, h[0], round(h[2], 1), round(h[3], 1), h.높이))


def _축기둥(축, 자리, r, lo, hi, 각수=64):
    점, d = np.zeros(3), np.zeros(3)
    점[[k for k in range(3) if k != 축]] = 자리
    점[축], d[축] = lo, 1
    return 기둥(점, d, r, hi - lo, 각수)


def _비었나(V, 축, 자리, r, 높이들):
    """그 높이들에서 반지름 r 고리가 모두 빈 곳인가."""
    각 = np.linspace(0, 2 * np.pi, 12, endpoint=False)
    점 = np.zeros((len(높이들), 12, 3))
    x, y = [k for k in range(3) if k != 축]
    점[..., x], 점[..., y] = 자리[0] + r * np.cos(각), 자리[1] + r * np.sin(각)
    점[..., 축] = np.array(높이들)[:, None]
    return not np.asarray(안인가(V, 점.reshape(-1, 3)), bool).any()


def 구멍바꾸기(V, 축, 자리, 지름, 높이, 새지름=None, 새자리=None):
    후보 = [h for h in 구멍찾기(V) if h.축 == 축 and abs(h[1] - 지름) < 0.3 and np.hypot(h[2] - 자리[0], h[3] - 자리[1]) < 0.3
          and abs(h.높이[0] - 높이[0]) + abs(h.높이[1] - 높이[1]) < 2]
    if not 후보:
        raise ValueError("고치려던 구멍을 찾지 못했습니다. `holes 이름`으로 번호를 다시 확인해 주세요.")
    h = 후보[0]
    r, (lo, hi), o = h[1] / 2, h.높이, (h[2], h[3])
    새r = r if 새지름 is None else 새지름 / 2
    새o = tuple(새자리) if 새자리 is not None else o
    if 새자리 is not None or 새r < r - 0.01:
        바닥 = h.턱[0] + 0.01 if h.열림[0] else lo - 0.02
        끝 = h.턱[1] - 0.01 if h.열림[1] else hi + 0.02
        V = 합치기(V, _축기둥(축, o, (r + 0.03) / np.cos(np.pi / 64), 바닥, 끝), False)
    if 새r <= 0:
        return V
    끝들 = []
    for 열, 끝, 쪽 in ((h.열림[0], lo, -1), (h.열림[1], hi, 1)):
        늘 = next((e for e in (5, 2, 1, 0.3) if _비었나(V, 축, 새o, 새r, [끝 + 쪽 * e * f for f in (0.1, 0.4, 0.7, 1)])), 0.03) if 열 else -0.01
        끝들.append(끝 + 쪽 * 늘)
    return 합치기(V, _축기둥(축, 새o, 새r, *끝들), True)


def 새구멍(V, 면, 지름, 깊이=0, 자리=(0, 0)):
    """면 가운데에서 자리만큼 옮긴 곳에 구멍. 깊이 0이면 끝까지."""
    u, v, d = _틀(면)
    A, B, H = V @ u, V @ v, V @ d
    x, y = (A.min() + A.max()) / 2 + 자리[0], (B.min() + B.max()) / 2 + 자리[1]
    _, h, _, 부호 = 격자쏘기(V, u, v, d, np.array([x + 1.3e-4]), np.array([y + 1.7e-4]))
    if not len(h):
        raise ValueError("그 자리에는 뚫을 살이 없습니다. 자리를 바꿔 주세요.")
    위 = h[부호 > 0].max()
    바닥 = 위 - 깊이 if 깊이 else H.min() - 1
    return 합치기(V, 기둥(x * u + y * v + 바닥 * d, d, 지름 / 2, H.max() + 1 - 바닥), True)


def 깎기(V, 면, 두께):
    _, _, d = _틀(면)
    낮, 높 = V.reshape(-1, 3).min(0) - 5, V.reshape(-1, 3).max(0) + 5
    k = int(np.abs(d).argmax())
    if 두께 >= 높[k] - 낮[k] - 10.5:
        raise ValueError("깎는 두께가 물건 크기보다 큽니다.")
    if d[k] > 0:
        낮[k] = 높[k] - 5 - 두께
    else:
        높[k] = 낮[k] + 5 + 두께
    return 합치기(V, 상자(낮, 높), True)


def _그물껍질(f, 원점, s):
    """f>0인 덩어리의 겉면(바깥쪽을 보는 삼각형)."""
    안 = f > 0
    모양 = np.array(f.shape)
    합, 수 = np.zeros((f.size, 3)), np.zeros(f.size)
    네모 = []
    for a in range(3):
        b, c = (a + 1) % 3, (a + 2) % 3
        앞, 뒤 = [slice(None)] * 3, [slice(None)] * 3
        앞[a], 뒤[a] = slice(None, -1), slice(1, None)
        IJK = np.argwhere(안[tuple(앞)] != 안[tuple(뒤)])
        다음 = IJK.copy()
        다음[:, a] += 1
        f0, f1 = f[tuple(IJK.T)], f[tuple(다음.T)]
        점 = IJK.astype(float)
        점[:, a] += f0 / (f0 - f1)
        넷 = []
        for db, dc in ((-1, -1), (0, -1), (0, 0), (-1, 0)):
            칸 = IJK.copy()
            칸[:, b] += db
            칸[:, c] += dc
            번 = np.ravel_multi_index(tuple(칸.T), 모양)
            np.add.at(합, 번, 점)
            np.add.at(수, 번, 1)
            넷.append(번)
        넷 = np.stack(넷, 1)
        네모.append(np.where((f0 > 0)[:, None], 넷, 넷[:, ::-1]))
    네모 = np.concatenate(네모)
    점 = 원점 + s * 합 / np.maximum(수, 1)[:, None]
    return 점[np.concatenate([네모[:, [0, 1, 2]], 네모[:, [0, 2, 3]]])]


def 속비우기(V, 두께=2, 물빠짐=3, 알림=None):
    from scipy.ndimage import distance_transform_edt, label
    알림 = [] if 알림 is None else 알림
    낮, 높 = V.reshape(-1, 3).min(0), V.reshape(-1, 3).max(0)
    s = max(0.4, ((높 - 낮).prod() / 6e6) ** (1 / 3))
    if 두께 < 2 * s:
        raise ValueError(f"물건이 커서 벽 {두께:g}mm로는 속을 고르게 비울 수 없습니다. 벽을 {np.ceil(20 * s) / 10:g}mm 이상으로 해 주세요.")
    원점 = 낮 - s * np.array([1.4937, 1.4861, 1.4913])
    모양 = np.ceil((높 - 원점) / s).astype(int) + 2
    xs, ys, zs = (원점[k] + s * np.arange(모양[k]) for k in range(3))
    칸, h, _, 부호 = 격자쏘기(V, *np.eye(3), xs, ys)
    셈 = np.zeros((len(xs) * len(ys), len(zs) + 1), np.int16)
    np.add.at(셈, (칸, np.searchsorted(zs, h)), -부호.astype(np.int16))
    안 = (np.cumsum(셈, axis=1)[:, :-1] > 0).reshape(모양)
    f = distance_transform_edt(안, sampling=s) - s / 2 - 두께
    표, 개 = label(f > 0)
    크 = np.bincount(표.ravel(), minlength=개 + 1) * s ** 3
    크[0] = 0
    남 = 크 > 50
    if not 남.any():
        raise ValueError(f"벽을 {두께:g}mm 남기면 비울 속이 거의 없습니다. 벽을 얇게 하거나 그대로 뽑으세요.")
    f = np.where((f > 0) & ~남[표], -s / 2, f)
    속 = _그물껍질(f, 원점, s)
    V = np.concatenate([V, 속[:, ::-1]])
    if 물빠짐:
        빈 = f > 0
        r = 물빠짐 / 2
        표, 개 = label(빈)
        for c in range(1, 개 + 1):
            이 = 표 == c
            for k in np.flatnonzero(이.any((0, 1)))[1:]:
                넓 = distance_transform_edt(이[:, :, k], sampling=s)
                if 넓.max() > r + 0.3:
                    i, j = np.unravel_index(넓.argmax(), 넓.shape)
                    V = 합치기(V, 기둥(np.array([xs[i] + 1.1e-3, ys[j] + 1.7e-3, 낮[2] - 1]), np.array([0, 0, 1.0]), r, zs[k] + 0.3 * s - 낮[2] + 1), True)
                    break
            else:
                알림.append("빈 속 한 곳은 좁아서 물 빠짐 구멍을 못 냈습니다.")
    알림.append(f"속을 비웠습니다: 벽 {두께:g}mm(±{max(0.3, s):.1f}mm 어림)" + (f", 바닥에 물 빠짐 구멍 {물빠짐:g}mm." if 물빠짐 else "."))
    return V


def _한일(V, 일, 비, 알림):
    """덧붙인일 한 줄을 한다. 비 = 지금 배율 ÷ 그 일을 시킨 때 배율(자리·찾는 값만 따라간다)."""
    무엇 = 일["일"]
    자리 = tuple(비 * x for x in 일.get("자리", (0, 0)))
    if 무엇 == "글자":
        return 글자(V, 일["문구"], 일.get("면", "앞"), 일.get("크기"), 일.get("깊이", 0.6), 일.get("돋움", False), 자리, 알림)
    if 무엇 == "구멍바꾸기":
        새 = 일.get("새자리")
        return 구멍바꾸기(V, 일["축"], 자리, 일["지름"] * 비, [비 * x for x in 일["높이"]], 일.get("새지름"), 새 and [비 * x for x in 새])
    if 무엇 == "새구멍":
        return 새구멍(V, 일["면"], 일["지름"], 일.get("깊이", 0), 자리)
    if 무엇 == "깎기":
        return 깎기(V, 일["면"], 일["두께"])
    if 무엇 == "속비우기":
        return 속비우기(V, 일.get("두께", 2), 일.get("물빠짐", 3), 알림)
    raise ValueError(f"받은 3D 파일(삼각형 모양)에는 '{무엇}'을 할 수 없습니다. 글자·구멍·깎기·속비우기·나누기·크기 바꾸기는 됩니다.")


# ---------------------------------------------------------------- 받은 모양을 고칠 수 있는 물건(작업 폴더)으로
도면한계 = 1500  # 받은 STL이 이보다 많으면 정면·우측면 도면을 그리지 않는다(9천 개면 6분이 넘게 멈췄다)
많은삼각형 = 5000  # 이보다 많으면 캐드 모양으로 바꾸지 않고 삼각형 그대로 다룬다
_남길이름 = ("PRINTER", "SPLIT", "LOAD", "MOUNT", "ARM", "TEST", "중요", "도면정보", "원하는크기")
_틀글 = '''# 남이 만든 3D 파일(STL·OBJ·GLB…)을 받아 고치는 작업입니다. 삼각형 모양 그대로 고칩니다.
# 크기는 배율로, 글자·구멍·깎기·속 비우기는 아래 목록으로 남습니다. 받은 원본은 바뀌지 않습니다.
PARAMS = {{"배율": {배율!r}}}
SOURCE = {파일!r}
{줄들}
# --- 덧붙인 일: text·round·hollow 명령이 넣은 줄 ---
덧붙인일 = {목록}


def build():
    import 명령_그물
    return 명령_그물.캐드로(__file__)
'''


def _값(source, 이름, 기본=None):
    """model.py 맨 바깥의 '이름 = 값'을 돌리지 않고 읽는다."""
    답 = 기본
    for n in ast.parse(source).body:
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == 이름:
            with contextlib.suppress(ValueError):
                답 = ast.literal_eval(n.value)
    return 답


def 그물판인가(source):
    return "명령_그물.캐드로" in source or "받은 모양은 삼각형이" in source


def _받은파일(path):
    return next((path / f for f in ("받은모양.stl", "원본.stl") if (path / f).exists()), None)


def 그물인가(path, source=None):
    """받은 삼각형 파일이고, 사람이 build()를 따로 고쳐 쓰지 않은 작업이면 True."""
    source = (path / "model.py").read_text(encoding="utf-8") if source is None else source
    if _받은파일(path) is None:
        return False
    if 그물판인가(source):
        return True
    함수들 = [n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)]
    if {f.name for f in 함수들} - {"load", "build"}:
        return False
    쓴말 = {x.id for f in 함수들 if f.name == "build" for x in ast.walk(f) if isinstance(x, ast.Name)}
    return bool(쓴말) and 쓴말 <= {"scale", "load", "PARAMS", "덧붙이기", "_덧붙이기전", "덧붙인일"}


def 무거운가(path, source=None):
    """open으로 받은 STL이 도면을 그리기에 삼각형이 너무 많으면 True(그때는 삼각형 그대로 고친다)."""
    파일 = _받은파일(path)
    if 파일 is None or not 그물인가(path, source):
        return False
    import 명령_출력
    return len(명령_출력.삼각형읽기(파일)) > 도면한계


def 그물model(source, path):
    """받은 파일의 model.py를 삼각형 그대로 고치는 틀로 바꾼 글."""
    if "명령_그물.캐드로" in source:
        return source
    목록 = _값(source, "덧붙인일", [])
    남길 = [(k, _값(source, k)) for k in _남길이름]
    return _틀글.format(배율=(_값(source, "PARAMS", {}) or {}).get("배율", 1.0), 파일=_받은파일(path).name,
                     줄들="".join(f"{k} = {v!r}\n" for k, v in 남길 if v is not None),
                     목록="[\n" + "".join(f"    {한!r},\n" for 한 in 목록) + "]" if 목록 else "[]")


def 그물모양(path, source=None, 고르기=lambda 일: True):
    """(삼각형 V, 알림들). 앞에서 해 둔 단계는 .그물 폴더에서 꺼내 쓴다."""
    from 명령_출력 import 삼각형읽기
    source = (path / "model.py").read_text(encoding="utf-8") if source is None else source
    source = 그물model(source, path)
    파일 = path / _값(source, "SOURCE", "받은모양.stl")
    배율 = float(_값(source, "PARAMS", {}).get("배율", 1.0))
    일들 = [한 for 한 in _값(source, "덧붙인일", []) if 고르기(한)]
    if not 배율 > 0:
        raise ValueError("배율은 0보다 커야 합니다.")
    둘곳, 바탕 = path / ".그물", hashlib.md5(파일.read_bytes()).hexdigest() + repr(배율)
    이름 = lambda k: 둘곳 / (hashlib.md5((바탕 + repr(일들[:k])).encode()).hexdigest()[:16] + ".npz")
    V, 알림, 시작 = None, [], 0
    for k in range(len(일들), -1, -1):
        with contextlib.suppress(Exception):
            담긴 = np.load(이름(k), allow_pickle=False)
            V, 알림, 시작 = 담긴["V"], [str(x) for x in 담긴["n"]], k
            break
    if V is None:
        V = 용접(np.asarray(삼각형읽기(파일), float).reshape(-1, 3, 3)) * 배율
        if 부피(V) < 0:
            V = V[:, ::-1]
    for k, 한 in enumerate(일들[시작:], 시작 + 1):
        V = 용접(_한일(V, 한, 배율 / 한.get("배율", 배율), 알림))
        둘곳.mkdir(exist_ok=True)
        np.savez(이름(k), V=V, n=np.array(알림, dtype=str))
    for 옛 in sorted(둘곳.glob("*.npz"), key=lambda p: p.stat().st_mtime)[:-6]:
        옛.unlink()
    return V, 알림


def 캐드로(파일):
    """삼각형 모양을 캐드 모양으로(도면·단면 명령용). 삼각형이 많으면 까닭을 말하고 멈춘다."""
    from build123d import Compound, Mesher

    from 명령_받기 import _그림
    V, _ = 그물모양(Path(파일).resolve().parent)
    if len(V) > 많은삼각형:
        sys.exit(f"받은 모양의 삼각형이 {len(V):,}개라 이 명령에 필요한 캐드 모양으로 바꾸지 않습니다. "
                 "글자(text)·구멍(holes·drill)·깎기(trim)·속비우기(hollow)·나누기(split)·크기(set 높이=100)는 됩니다.")
    with tempfile.TemporaryDirectory() as t:
        _그림()._쓰기(V, Path(t) / "a.stl")
        모양들 = Mesher().read(str(Path(t) / "a.stl"))
    return 모양들[0] if len(모양들) == 1 else Compound(children=모양들)


# ---------------------------------------------------------------- 출력판보다 크면 핀 구멍을 내어 나누기
_핀구멍, _핀깊이 = 4.3, 8.2


def _핀자리(V, 축, 값, 칸들):
    """자르는 면(축=값)에서 핀 두 개가 들어갈 살 많은 자리. 칸들 = 다른 두 축의 (낮은, 높은)."""
    from scipy.ndimage import distance_transform_edt
    a, b = [i for i in range(3) if i != 축]
    눈금 = max(0.8, max(hi - lo for lo, hi in 칸들) / 160)
    us, vs = (np.arange(lo + 눈금 / 2 + 1e-4, hi, 눈금) for lo, hi in 칸들)
    if len(us) < 3 or len(vs) < 3:
        return []
    E = np.eye(3)
    칸, 높이, _, 부호 = 격자쏘기(V, E[a], E[b], E[축], us, vs)
    칸, 높이, 부호 = map(np.asarray, (칸, 높이, 부호))
    속 = np.ones(len(us) * len(vs), bool)
    for 띄움 in (-_핀깊이 - 1.2, -4, 0.01, 4, _핀깊이 + 1.2):
        위 = 높이 > 값 + 띄움
        속 &= np.bincount(칸[위], 부호[위], len(속)) > 0.5
    먼 = distance_transform_edt(np.pad(속.reshape(len(us), len(vs)), 1))[1:-1, 1:-1] * 눈금
    ij = np.argwhere(먼 >= _핀구멍 / 2 + 1.2)
    if not len(ij):
        return []
    점 = np.c_[us[ij[:, 0]], vs[ij[:, 1]]]
    가운데 = 점.mean(0)
    첫 = 점[np.argmax(((점 - 가운데) ** 2).sum(1))]
    둘 = 점[np.argmax(((점 - 첫) ** 2).sum(1))]
    답 = [첫] + ([둘] if np.hypot(*(둘 - 첫)) >= 10 else [])
    return [np.insert(p, 축, 값) for p in 답]


def 나누기(V, 판, 알림):
    """판보다 큰 모양을 고르게 잘라 (조각들, 핀 수). 자른 면마다 핀 구멍 두 개."""
    lo, hi = V.reshape(-1, 3).min(0), V.reshape(-1, 3).max(0)
    몇 = [max(1, math.ceil((h - l) / p - 1e-6)) for l, h, p in zip(lo, hi, 판)]
    # 자르는 면이 모양의 평평한 면이나 꼭짓점과 딱 겹치면 어긋나므로 아주 조금 비킨다
    선 = [[l + (h - l) * k / n + (0.0137 if 0 < k < n else 0) for k in range(n + 1)] for l, h, n in zip(lo, hi, 몇)]
    핀들, 못한 = [], 0
    for 축 in range(3):
        a, b = [i for i in range(3) if i != 축]
        for 값 in 선[축][1:-1]:
            for i in range(몇[a]):
                for j in range(몇[b]):
                    자리 = _핀자리(V, 축, 값, [선[a][i:i + 2], 선[b][j:j + 2]])
                    핀들 += [(축, p) for p in 자리]
                    못한 += not 자리
    for 축, p in 핀들:
        d = np.eye(3)[축]
        V = 합치기(V, 기둥(p - d * _핀깊이, d, _핀구멍 / 2, 2 * _핀깊이, 32), 빼기=True)
    조각들, 멀리 = [V], (hi - lo).max() + 50
    for 축 in range(3):
        새 = []
        for 한 in 조각들:
            남은 = 한
            for 값 in 선[축][1:-1]:
                아래 = 상자(lo - 멀리, np.where(np.arange(3) == 축, 값, hi + 멀리))
                위 = 상자(np.where(np.arange(3) == 축, 값, lo - 멀리), hi + 멀리)
                if 남은.reshape(-1, 3)[:, 축].min() >= 값 or not len(남은):
                    continue
                if 남은.reshape(-1, 3)[:, 축].max() <= 값:
                    break
                새.append(용접(합치기(남은, 위, 빼기=True)))
                남은 = 용접(합치기(남은, 아래, 빼기=True))
            새.append(남은)
        조각들 = [한 for 한 in 새 if len(한)]
    if 못한:
        알림.append(f"자른 면 {못한}곳은 얇아서 맞춤 핀 구멍을 내지 못했습니다. 그 면은 접착제로 붙이세요.")
    return 조각들, len(핀들)


# ---------------------------------------------------------------- 새 버전 만들기(kcad build가 부른다)
def 짓기(name):
    import kcad
    import 명령_받기 as 받기
    path = kcad.project(name) if isinstance(name, str) else name
    source = (path / "model.py").read_text(encoding="utf-8")
    if _받은파일(path) is None:
        sys.exit("받은 원본 파일(받은모양.stl)이 없어 다시 만들 수 없습니다. take로 다시 받아 주세요.")
    글 = 그물model(source, path)
    try:
        V, 알림 = 그물모양(path, 글)
    except ValueError as e:
        sys.exit(str(e))
    if 글 != source:
        (path / "model.py").write_text(글, encoding="utf-8", newline="\n")
    알림, g = list(알림), 받기._그림()
    앞 = kcad.versions(path)
    번 = int(앞[-1].name[1:]) + 1 if 앞 else 1
    out = path / "versions" / f"v{번}"
    out.mkdir(parents=True, exist_ok=True)
    g._쓰기(V, out / "model.stl")
    (out / "model.py").write_text(글, encoding="utf-8", newline="\n")
    크기, 양, 수 = np.ptp(V.reshape(-1, 3), axis=0), abs(부피(V)), 받기.점검숫자(V)
    점검 = [f"닫힘: 열린 변 {수['열린변']}개, 꼬인 변 {수['꼬인변']}개가 있습니다. 슬라이서에서 오류가 날 수 있으니 `inspect`로 살펴보세요."
          if 수["열린변"] or 수["꼬인변"] else "닫힘: 열린 변과 꼬인 변이 없는 닫힌 모양입니다."]
    if 수["조각수"] > 1:
        점검.append(f"조각: 서로 떨어진 덩어리가 {수['조각수']}개입니다. 한꺼번에 출력하면 따로 놓입니다.")
    with contextlib.suppress(Exception):
        점검 += [줄 for 줄 in [받기.넘어짐줄(V)] if 줄]
    점검 += [받기.벽줄(V), "받은 모양입니다: 처음 안쪽 구조·강도는 모릅니다. 힘을 받는 부품이면 시험 출력으로 확인하세요. " + 받기.REF]
    info = {"버전": f"v{번}", "크기_mm": [round(float(v), 1) for v in 크기], "부피_cm3": round(양 / 1000, 1),
            "최대무게_g": round(양 / 1000 * kcad.PLA_DENSITY, 1), "조각수": 수["조각수"], "치수": _값(글, "PARAMS", {}),
            "점검": 점검, "바뀐점": [], "받은파일": {"이름": _받은파일(path).name, "삼각형": len(V)}}
    분할 = _값(글, "SPLIT")
    if 분할:
        import 도우미
        판, 판이름 = 도우미._출력판(분할, _값(글, "PRINTER"))
        판말 = " x ".join(f"{v:g}" for v in 판)
        if any(c > p + 1e-6 for c, p in zip(크기, 판)):
            조각들, 핀수 = 나누기(V, 판, 알림)
            for n, 한 in enumerate(조각들, 1):
                g._쓰기(한 - [0, 0, 한[..., 2].min()], out / f"조각_{n}.stl")
            핀말 = ""
            if 핀수:
                P, 면들 = 기둥(np.zeros(3), np.array([0, 0, 1.0]), 2.0, 16, 48)
                g._쓰기(_삼각형(np.asarray(P, float), 면들), out / "핀.stl")
                핀말 = f"과 핀.stl(핀 {핀수}개 뽑기)"
            알림.append(f"{판이름}출력판 {판말}mm보다 커서 {len(조각들)}조각(조각_1.stl…){핀말}을 냈습니다.")
            info["조각파일"] = len(조각들)
        else:
            알림.append(f"출력판 {판말}mm에 들어가 나누지 않았습니다.")
    if 앞:
        with contextlib.suppress(Exception):
            info["바뀐점"] = kcad.changes(json.loads((앞[-1] / "info.json").read_text(encoding="utf-8")), info)
    쪽 = out / "preview.html"
    if len(V) < 받기.큰모양:
        쪽.write_text(kcad.render("viewer.html", f"{path.name} v{번}", info, out), encoding="utf-8")
    사진 = out / "사진_비스듬히.png"
    g.찍기(V, 사진, g.VIEWS["비스듬히"], g.COLORS["민트"], 받기.사진크기, 받기.사진크기)
    (out / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    kcad.note(path, f"v{번} 만듦: {info['크기_mm']} mm (받은 모양 고치기)")
    print(f"v{번}: {쪽 if 쪽.exists() else 사진}")
    print(f"크기 {' x '.join(map(str, info['크기_mm']))} mm, 부피 {info['부피_cm3']} cm3, 조각 {수['조각수']}개")
    for 줄 in 알림 + 점검[:-2]:
        print("- " + 줄)
    print("- 받은 삼각형 모양이라 치수 도면은 만들지 않았습니다. 사진과 미리보기로 확인하세요. " + 받기.REF)


def 자체시험():
    """삼각형 상자(남이 준 STL처럼)를 뚫고·옮기고·깎고·비워도 닫힌 모양인지 본다."""
    import tempfile
    import kcad
    with tempfile.TemporaryDirectory() as 곳:  # open으로 받은 STL: 많으면 삼각형 그대로, 적으면 도면까지
        곳 = Path(곳)
        (곳 / "model.py").write_text(kcad.OPEN_TEMPLATE.replace("__EXT__", ".stl"), encoding="utf-8")
        for 수, 답 in ((도면한계 + 1, True), (12, False)):
            (곳 / "원본.stl").write_bytes(bytes(80) + int(수).to_bytes(4, "little") + (np.arange(12, dtype="<f4").tobytes() + b"\0\0") * 수)
            assert 무거운가(곳) is 답, f"받은 STL 삼각형 {수}개의 길이 잘못 골라졌습니다"
    P, 면들 = 상자((0, 0, 0), (60, 40, 30))
    V = np.array([[P[i] for i in (f[0], f[k], f[k + 1])] for f in 면들 for k in range(1, len(f) - 1)], float)

    def 확인(이름, V, 바랄, 오차=0.01):
        T = 묶기(V)[1]
        assert not len(열린변(T)), f"{이름}: 틈이 생겼습니다"
        assert abs(부피(V) - 바랄) < 바랄 * 오차, f"{이름}: 부피 {부피(V):.0f} (바란 값 {바랄:.0f})"
    확인("상자", V, 72000)
    뚫음 = 새구멍(V, "위", 8, 0, (10, 0))
    확인("새 구멍", 뚫음, 72000 - np.pi * 16 * 30)
    h = [h for h in 구멍찾기(뚫음) if abs(h[1] - 8) < 0.1]
    assert len(h) == 1, "새로 낸 구멍을 찾지 못했습니다"
    h = h[0]
    확인("구멍 넓히기", 구멍바꾸기(뚫음, h.축, (h[2], h[3]), h[1], h.높이, 새지름=12), 72000 - np.pi * 36 * 30)
    확인("구멍 막기", 구멍바꾸기(뚫음, h.축, (h[2], h[3]), h[1], h.높이, 새지름=0), 72000)
    확인("면 깎기", 깎기(V, "위", 5), 60000)
    빈것 = 속비우기(V, 2, 3)
    확인("속 비우기", 빈것, 72000 - 56 * 36 * 26, 0.12)
