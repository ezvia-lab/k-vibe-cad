"""남이 만든 삼각형 파일(STL·OBJ·GLB·3MF)을 직접 고친다.

캐드 모양(면·모서리)으로 바꾸면 삼각형 수천 개부터 느려지거나 멈추므로, 고칠 자리의 삼각형만 엔진에 넣어 자르고
나머지는 그대로 둔다. V는 언제나 (삼각형 수, 3, 3) 배열이고 단위는 mm.
"""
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
    from nanocct.gp import gp_Pnt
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
        면 = BRepBuilderAPI_MakeFace(줄.Wire(), True).Face()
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
    P0, 면들 = 도구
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
