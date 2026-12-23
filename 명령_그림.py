"""그림 명령: render(3D 파일을 그대로 사진으로), relief(그림을 물건 겉면에 볼록하게).

AI가 그리는 그림이 아니라 STL의 실제 모양을 찍는다. numpy·scipy·pillow만 쓴다(build123d와 함께 깔린다).
"""
import sys
import tempfile
from pathlib import Path

STL = [("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]
# 보는 방향: (좌우 각도, 내려다보는 각도). 0도 = 정면(-Y 쪽), 90도 = 오른쪽(+X 쪽)
VIEWS = {"비스듬히": (35, 28), "앞": (0, 0), "오른쪽": (90, 0), "뒤": (180, 0), "왼쪽": (-90, 0),
         "위": (0, 90), "밑": (0, -90), "뒤비스듬히": (215, 28), "밑비스듬히": (25, -55)}
COLORS = {"민트": (62, 200, 180), "흰색": (232, 232, 228), "회색": (150, 156, 162), "검정": (58, 60, 66),
          "빨강": (214, 70, 62), "주황": (238, 140, 52), "노랑": (240, 200, 70), "초록": (84, 170, 92),
          "파랑": (66, 126, 214), "분홍": (240, 150, 176), "나무색": (196, 152, 104)}
눈금 = 0.2  # mm. 볼록 그림의 촘촘함
묻힘 = 0.4  # mm. 물건 속으로 들어가 붙는 깊이
최소높이 = 0.02  # mm. 이보다 낮으면 바닥으로 본다


def _np():
    try:
        import numpy
        import scipy.ndimage
        from PIL import Image
    except ImportError as e:
        sys.exit(f"그림 도구({e.name})가 없습니다. 설치.bat을 다시 실행하거나 pip install pillow scipy 를 해 주세요.")
    return numpy, scipy.ndimage, Image


def _읽기(파일):
    """STL → (n, 3, 3) 배열."""
    np, _, _ = _np()
    data = Path(파일).read_bytes()
    if len(data) >= 84 and len(data) == 84 + 50 * int.from_bytes(data[80:84], "little"):
        return np.frombuffer(data, dtype=np.dtype(STL), offset=84)["v"].astype(np.float64)
    from 명령_출력 import 삼각형읽기
    tris = 삼각형읽기(파일)
    if not tris:
        sys.exit("STL에서 모양을 찾지 못했습니다.")
    return np.array(tris, dtype=np.float64)


def _쓰기(V, 파일):
    np, _, _ = _np()
    n = np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0])
    길이 = np.linalg.norm(n, axis=1, keepdims=True)
    out = np.zeros(len(V), dtype=np.dtype(STL))
    out["n"], out["v"] = n / np.where(길이 == 0, 1, 길이), V
    Path(파일).write_bytes(b"kcad".ljust(80, b" ") + len(V).to_bytes(4, "little") + out.tobytes())


def _칠하기(P, W, H):
    """화면 좌표 삼각형(x, y, 가까울수록 큰 z) → (깊이판, 삼각형 번호판). 빈 곳은 -inf, -1."""
    np, _, _ = _np()
    깊이, 번호 = np.full(W * H, -np.inf), np.full(W * H, -1, dtype=np.int64)
    a, b, c = P[:, 0], P[:, 1], P[:, 2]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    x0 = np.clip(np.floor(P[..., 0].min(1)), 0, W - 1).astype(np.int64)
    x1 = np.clip(np.ceil(P[..., 0].max(1)), 0, W - 1).astype(np.int64)
    y0 = np.clip(np.floor(P[..., 1].min(1)), 0, H - 1).astype(np.int64)
    y1 = np.clip(np.ceil(P[..., 1].max(1)), 0, H - 1).astype(np.int64)
    쓸것 = np.abs(det) > 1e-9

    def 넣기(t, px, py):  # t: 삼각형 번호, px·py: 살펴볼 점
        A, B, C, d = a[t], b[t], c[t], det[t]
        u = ((px - A[:, 0]) * (C[:, 1] - A[:, 1]) - (py - A[:, 1]) * (C[:, 0] - A[:, 0])) / d
        v = ((B[:, 0] - A[:, 0]) * (py - A[:, 1]) - (B[:, 1] - A[:, 1]) * (px - A[:, 0])) / d
        ok = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        if not ok.any():
            return
        t, u, v = t[ok], u[ok], v[ok]
        pix = (py[ok] * W + px[ok]).astype(np.int64)
        z = a[t, 2] + u * (b[t, 2] - a[t, 2]) + v * (c[t, 2] - a[t, 2])
        o = np.lexsort((-z, pix))
        pix, z, t = pix[o], z[o], t[o]
        첫 = np.r_[True, pix[1:] != pix[:-1]]
        pix, z, t = pix[첫], z[첫], t[첫]
        앞 = z > 깊이[pix]
        깊이[pix[앞]], 번호[pix[앞]] = z[앞], t[앞]

    def 펼치기(처음, 개수):  # 묶음마다 처음, 처음+1, … 을 이어 붙인다 → (묶음 번호, 값)
        누구 = np.repeat(np.arange(len(개수)), 개수)
        return 누구, 처음[누구] + np.arange(len(누구)) - np.repeat(np.cumsum(개수) - 개수, 개수)

    def 나누기(개수, 한도):  # 합이 한도 안팎이 되게 끊는 자리
        합 = np.cumsum(개수)
        return np.unique(np.r_[0, np.searchsorted(합, np.arange(한도, 합[-1], 한도)) + 1, len(개수)]) if len(개수) else [0]

    # 가로줄마다 삼각형이 지나는 구간만 본다(길쭉한 삼각형의 빈 곳을 건너뛴다)
    고른 = np.nonzero(쓸것)[0]
    줄자리 = 나누기(y1[고른] - y0[고른] + 1, 1_000_000)
    for i, j in zip(줄자리[:-1], 줄자리[1:]):
        t = 고른[i:j]
        누구, py = 펼치기(y0[t], y1[t] - y0[t] + 1)
        t = t[누구]
        A, AB, AC, d = a[t], b[t] - a[t], c[t] - a[t], det[t]
        dy = py - A[:, 1]
        ku, kv = AC[:, 1] / d, -AB[:, 1] / d
        mu, mv = -dy * AC[:, 0] / d - ku * A[:, 0], AB[:, 0] * dy / d - kv * A[:, 0]
        왼, 오른 = x0[t].astype(np.float64), x1[t].astype(np.float64)
        for k, m in ((ku, mu), (kv, mv), (-ku - kv, 1 - mu - mv)):  # k·x + m >= 0
            with np.errstate(divide="ignore", invalid="ignore"):
                x = -m / k
            왼 = np.where(k > 1e-12, np.maximum(왼, np.floor(x)), 왼)
            오른 = np.where(k < -1e-12, np.minimum(오른, np.ceil(x)), 오른)
        있음 = 오른 >= 왼
        t, py, 왼 = t[있음], py[있음], 왼[있음].astype(np.int64)
        개수 = 오른[있음].astype(np.int64) - 왼 + 1
        점자리 = 나누기(개수, 2_000_000)
        for m, n in zip(점자리[:-1], 점자리[1:]):
            누구, px = 펼치기(왼[m:n], 개수[m:n])
            넣기(t[m:n][누구], px, py[m:n][누구])
    return 깊이.reshape(H, W), 번호.reshape(H, W)


def _축(좌우, 위아래):
    """카메라의 (오른쪽, 위, 보는 이 쪽) 방향."""
    np, _, _ = _np()
    a, e = np.radians(좌우), np.radians(위아래)
    오른 = np.array([np.cos(a), np.sin(a), 0.0])
    쪽 = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)])
    return np.stack([오른, np.cross(쪽, 오른), 쪽])


def 찍기(V, 파일, 보는=(35, 28), 색=(62, 200, 180), 가로=1200, 세로=1200):
    """삼각형 배열을 사진(PNG)으로. 그림자·모서리 어둠까지 실제 모양에서 계산한다."""
    np, ndi, Image = _np()
    S = 2
    W, H = 가로 * S, 세로 * S
    M = _축(*보는)
    가운데 = (V.reshape(-1, 3).min(0) + V.reshape(-1, 3).max(0)) / 2
    V = V - 가운데
    바닥 = V[..., 2].min()
    Q = V @ M.T
    mn, mx = Q.reshape(-1, 3).min(0), Q.reshape(-1, 3).max(0)
    배 = min(W * 0.76 / max(mx[0] - mn[0], 1e-6), H * 0.76 / max(mx[1] - mn[1], 1e-6))
    cx, cy = (mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2
    P = np.stack([(Q[..., 0] - cx) * 배 + W / 2, H / 2 - (Q[..., 1] - cy) * 배, Q[..., 2]], -1)
    깊이, 번호 = _칠하기(P, W, H)
    물건 = 번호 >= 0

    법선 = np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0])
    법선 /= np.maximum(np.linalg.norm(법선, axis=1, keepdims=True), 1e-12)
    N = 법선[np.where(물건, 번호, 0)]
    N = np.where((N @ M[2])[..., None] < 0, -N, N)

    # 화면 점 → 실제 자리. 빈 곳은 바닥 판에 닿는 자리로 본다(위에서 내려다볼 때만)
    yy, xx = np.mgrid[0:H, 0:W]
    sx, sy = (xx - W / 2) / 배 + cx, (H / 2 - yy) / 배 + cy
    자리 = sx[..., None] * M[0] + sy[..., None] * M[1]
    바닥보임 = 보는[1] > 5
    d = np.where(물건, 깊이, 0.0)
    if 바닥보임:
        d = np.where(물건, d, (바닥 - 자리[..., 2]) / M[2][2])
    자리 = 자리 + d[..., None] * M[2]

    빛 = M.T @ np.array([-0.50, 0.62, 0.60])  # 보는 이의 왼쪽 위에서
    if 바닥보임:
        빛[2] = max(빛[2], 0.75)
    빛 /= np.linalg.norm(빛)
    옆 = np.cross([0.0, 0.0, 1.0] if abs(빛[2]) < 0.95 else [0.0, 1.0, 0.0], 빛)
    옆 /= np.linalg.norm(옆)
    L = np.stack([옆, np.cross(빛, 옆), 빛])
    T = V @ L.T
    a0, a1 = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
    G = 1400
    lb = (G - 8) / max(a1[0] - a0[0], a1[1] - a0[1], 1e-6)
    그늘판, _ = _칠하기(np.stack([(T[..., 0] - a0[0]) * lb + 4, (T[..., 1] - a0[1]) * lb + 4, T[..., 2]], -1), G, G)
    R = 자리 @ L.T
    u = np.rint((R[..., 0] - a0[0]) * lb + 4).astype(np.int64)
    v = np.rint((R[..., 1] - a0[1]) * lb + 4).astype(np.int64)
    안 = (u >= 0) & (u < G) & (v >= 0) & (v < G)
    크기 = float(np.linalg.norm(a1 - a0))
    가림 = 안 & (그늘판[np.clip(v, 0, G - 1), np.clip(u, 0, G - 1)] > R[..., 2] + 크기 * 0.004 + 2.5 / lb)
    if not 바닥보임:
        가림 &= 물건
    그늘 = ndi.gaussian_filter(가림.astype(np.float64), 5)

    # 움푹한 곳은 어둡게, 도드라진 곳은 밝게: 주변 평균 깊이와 비교
    속 = np.where(물건, 깊이, 0.0)
    패임 = np.zeros((H, W))
    for 폭 in (4, 14, 40):
        무게 = ndi.gaussian_filter(물건.astype(np.float64), 폭)
        평균 = ndi.gaussian_filter(속, 폭) / np.maximum(무게, 1e-3)
        패임 += np.clip((평균 - 속) * 배 / 폭, -0.6, 1.4) * 물건
    패임 = np.clip(1 - 0.13 * 패임, 0.55, 1.12)

    보조 = M.T @ np.array([0.75, -0.10, 0.65])
    보조 /= np.linalg.norm(보조)
    중간 = 빛 + M[2]
    중간 /= np.linalg.norm(중간)
    해 = np.clip(N @ 빛, 0, 1) * (1 - 0.72 * 그늘)
    밝기 = (0.30 + 0.66 * 해 + 0.17 * np.clip(N @ 보조, 0, 1)) * 패임
    반짝 = 0.16 * np.clip(N @ 중간, 0, 1) ** 36 * (1 - 그늘)
    뒤판 = np.linspace(0.95, 0.86, H)[:, None] * np.ones((1, W))
    if 바닥보임:
        뒤판 = 뒤판 * (1 - 0.34 * ndi.gaussian_filter(그늘, 5))
    바탕 = np.array(색, dtype=np.float64) / 255
    그림 = np.where(물건[..., None], 바탕 * 밝기[..., None] + 반짝[..., None], 뒤판[..., None])
    Image.fromarray((np.clip(그림, 0, 1) * 255).astype(np.uint8)).resize((가로, 세로), Image.LANCZOS).save(str(파일))


def cmd_render(대상="", *옵션):
    """render 이름|파일.stl [앞|뒤|위|밑|왼쪽|오른쪽|비스듬히|밑비스듬히|각도 두 개] [색]"""
    if not 대상:
        sys.exit('예: python kcad.py render 이름 뒤 흰색   또는   render 파일.stl 35 28\n'
                 f"방향: {' '.join(VIEWS)} / 색: {' '.join(COLORS)}")
    보는말, 색말, 각 = "비스듬히", "민트", []
    for o in 옵션:
        if o in VIEWS:
            보는말 = o
        elif o in COLORS:
            색말 = o
        else:
            try:
                각.append(float(o))
            except ValueError:
                sys.exit(f"'{o}'를 모르겠습니다. 방향: {' '.join(VIEWS)} / 색: {' '.join(COLORS)}")
    보는 = VIEWS[보는말]
    if 각:
        보는 = (각[0], max(-90.0, min(90.0, 각[1])) if len(각) > 1 else 20.0)
        보는말 = "각도"
    if 대상.lower().endswith(".stl"):
        src = Path(대상)
        if not src.exists():
            sys.exit(f"파일이 없습니다: {대상}")
        out = src.with_name(f"{src.stem}_사진_{보는말}.png")
    else:
        from 명령_출력 import _최신
        r = _최신(대상)
        if r is None:
            sys.exit(1)
        src = r[1] / "model.stl"
        out = r[1] / f"사진_{보는말}.png"
    찍기(_읽기(src), out, 보는, COLORS[색말])
    print(f"사진: {out}\n3D 파일의 실제 모양을 찍은 것입니다(AI 그림 아님). 색·재질은 보기용입니다.")
    return out


def 높낮이(그림, 가로, 방식="자동"):
    """그림 → 0~1 높낮이판. 자동: 바탕색과 다를수록 높게 / 깊이: 밝을수록 높게(깊이 그림용)."""
    np, ndi, Image = _np()
    im = Image.open(그림)
    nx = min(900, max(8, round(가로 / 눈금)))
    ny = max(8, round(nx * im.height / im.width))
    if ny > 900:
        nx, ny = max(8, round(nx * 900 / ny)), 900
    if 방식 == "깊이":
        a = np.asarray(im.convert("I") if im.mode.startswith("I") else im.convert("L"), dtype=np.float32)
        a = np.asarray(Image.fromarray(a).resize((nx, ny), Image.LANCZOS), dtype=np.float64)
        낮, 높 = np.percentile(a, [1, 99.5])
        if 높 - 낮 < 1e-6:
            sys.exit("깊이 그림이 한 가지 밝기뿐이라 높낮이를 만들 수 없습니다.")
        return ndi.gaussian_filter(np.clip((a - 낮) / (높 - 낮), 0, 1), 0.6)
    rgba = np.asarray(im.convert("RGBA").resize((nx, ny), Image.LANCZOS), dtype=np.float64)
    rgb, 투명 = rgba[..., :3], rgba[..., 3] / 255
    if 투명.min() < 0.5:  # 배경이 투명한 그림: 그려진 곳 전체가 볼록
        h = np.clip((투명 - 0.35) / 0.3, 0, 1)
    else:
        가 = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        차 = np.linalg.norm(rgb - np.median(가, axis=0), axis=2)
        끝 = np.percentile(차, 99.5)
        if 끝 < 12:
            sys.exit("그림이 바탕과 거의 같은 색이라 볼록하게 만들 곳을 찾지 못했습니다.")
        h = np.clip((차 / 끝 - 0.12) / 0.70, 0, 1)
    return ndi.gaussian_filter(h, 0.6)


def 볼록판(h, 폭):
    """높이판(mm, 0이면 빈 곳) → 닫힌 삼각형 배열. 바닥 z=0, 아래로 '묻힘'만큼 더 내려간다."""
    np, _, _ = _np()
    칸 = np.maximum.reduce([h[:-1, :-1], h[1:, :-1], h[:-1, 1:], h[1:, 1:]]) > 최소높이
    while True:  # 모서리 한 점으로만 닿은 칸은 메운다(STL이 꼬이지 않게)
        a, b, c, d = 칸[:-1, :-1], 칸[:-1, 1:], 칸[1:, :-1], 칸[1:, 1:]
        꼬임1, 꼬임2 = a & d & ~b & ~c, b & c & ~a & ~d
        if not (꼬임1.any() or 꼬임2.any()):
            break
        칸 = 칸.copy()
        칸[:-1, 1:] |= 꼬임1
        칸[:-1, :-1] |= 꼬임2
    if not 칸.any():
        sys.exit("볼록하게 만들 곳이 없습니다.")
    ny, nx = h.shape
    간 = 폭 / (nx - 1)
    X, Y = np.meshgrid(np.arange(nx) * 간 - 폭 / 2, (ny - 1) * 간 / 2 - np.arange(ny) * 간)
    위, 밑 = np.stack([X, Y, np.maximum(h, 0)], -1), np.stack([X, Y, np.full_like(X, -묻힘)], -1)
    모음 = []

    def 네모(a, b, c, d):
        모음.extend([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])

    i, j = np.nonzero(칸)
    네모(위[i, j], 위[i + 1, j], 위[i + 1, j + 1], 위[i, j + 1])
    네모(밑[i, j], 밑[i, j + 1], 밑[i + 1, j + 1], 밑[i + 1, j])
    테 = np.pad(칸, 1)
    for di, dj, p, q in ((-1, 0, (0, 0), (0, 1)), (1, 0, (1, 1), (1, 0)), (0, -1, (1, 0), (0, 0)), (0, 1, (0, 1), (1, 1))):
        이웃 = 테[1 + di:1 + di + 칸.shape[0], 1 + dj:1 + dj + 칸.shape[1]]
        i, j = np.nonzero(칸 & ~이웃)
        네모(위[i + p[0], j + p[1]], 위[i + q[0], j + q[1]], 밑[i + q[0], j + q[1]], 밑[i + p[0], j + p[1]])
    return np.concatenate(모음)


def 메달로(h, 높이, 폭):
    """그림을 둥근 판과 테두리 안에 넣는다. (높이판 mm, 폭) — 정사각형으로 맞춘다."""
    np, _, _ = _np()
    n = max(h.shape)
    판 = np.zeros((n, n))
    y, x = (n - h.shape[0]) // 2, (n - h.shape[1]) // 2
    판[y:y + h.shape[0], x:x + h.shape[1]] = h
    yy, xx = np.mgrid[0:n, 0:n]
    r = np.hypot(xx - (n - 1) / 2, yy - (n - 1) / 2) * 폭 / (n - 1)
    R, 테 = 폭 / 2, max(1.2, 폭 * 0.03)
    z = 0.5 + 판 * 높이
    z = np.where(r > R - 테, 0.5 + 높이 * 0.7, z)
    return np.where(r <= R, z, 0.0)


def _놓을면(V, cx, cy, w, h, 밑면):
    """그림이 놓일 자리의 겉면 높이들(빈 곳은 -inf). 밑면이면 뒤집어서 본다."""
    np, _, _ = _np()
    n = 200
    T = V * np.array([-1, 1, -1.0]) if 밑면 else V
    P = np.stack([(T[..., 0] - cx + w / 2) / w * (n - 1), (T[..., 1] - cy + h / 2) / h * (n - 1), T[..., 2]], -1)
    안 = (P[..., 0].max(1) >= 0) & (P[..., 0].min(1) <= n - 1) & (P[..., 1].max(1) >= 0) & (P[..., 1].min(1) <= n - 1)
    return _칠하기(P[안], n, n)[0]


def _숫자(말, 이름):
    try:
        return float(말)
    except ValueError:
        sys.exit(f"{이름} 뒤에는 숫자를 적어 주세요(받은 값: {말}).")


def cmd_relief(이름="", 그림="", *옵션):
    """relief 이름 그림.png [가로 40] [높이 1.2] [자리 x,y] [밑면] [메달] [깊이]"""
    np, _, _ = _np()
    if not 이름 or not 그림:
        sys.exit("예: python kcad.py relief 이름 로고.png 가로 40 높이 1.2 자리 0,-30 밑면 메달\n"
                 "'깊이'를 붙이면 그림을 깊이 그림(밝을수록 볼록)으로 읽습니다.")
    if not Path(그림).exists():
        sys.exit(f"그림 파일이 없습니다: {그림}")
    폭, 높, 자리, 밑면, 메달, 방식 = 40.0, 1.2, None, False, False, "자동"
    남은 = list(옵션)
    while 남은:
        o = 남은.pop(0)
        if o in ("가로", "높이", "자리"):
            if not 남은:
                sys.exit(f"{o} 뒤에 값을 적어 주세요.")
            값 = 남은.pop(0)
            if o == "가로":
                폭 = _숫자(값, o)
            elif o == "높이":
                높 = _숫자(값, o)
            else:
                xy = 값.split(",")
                if len(xy) != 2:
                    sys.exit("자리는 x,y로 적어 주세요(예: 자리 0,-30).")
                자리 = (_숫자(xy[0], o), _숫자(xy[1], o))
        elif o in ("밑면", "윗면"):
            밑면 = o == "밑면"
        elif o == "메달":
            메달 = True
        elif o == "깊이":
            방식 = "깊이"
        else:
            sys.exit(f"'{o}'를 모르겠습니다. 쓸 수 있는 말: 가로 높이 자리 밑면 메달 깊이")
    if not 5 <= 폭 <= 300 or not 0.2 <= 높 <= 20:
        sys.exit("가로는 5~300mm, 높이는 0.2~20mm로 적어 주세요.")
    from 명령_출력 import _최신
    r = _최신(이름)
    if r is None:
        sys.exit(1)
    out = r[1]
    V = _읽기(out / "model.stl")

    h = 높낮이(그림, 폭, 방식)
    if 메달:
        h = 메달로(h, 높, 폭)
    else:
        h = np.where(h * 높 > 최소높이, h * 높, 0.0)
    세로 = 폭 * (h.shape[0] - 1) / (h.shape[1] - 1)
    if 자리 is None:
        가운데 = (V.reshape(-1, 3).min(0) + V.reshape(-1, 3).max(0)) / 2
        자리 = (float(가운데[0]), float(가운데[1]))
    보는x = -자리[0] if 밑면 else 자리[0]
    면 = _놓을면(V, 보는x, 자리[1], 폭, 세로, 밑면)
    쓰임 = np.nonzero(h > 최소높이)
    n = 면.shape[0]
    아래 = 면[(n - 1) - (쓰임[0] * (n - 1) / (h.shape[0] - 1)).round().astype(int),
              (쓰임[1] * (n - 1) / (h.shape[1] - 1)).round().astype(int)]
    있음 = np.isfinite(아래)
    if not 있음.any():
        sys.exit("그 자리에는 물건이 없습니다. 자리를 바꿔 주세요.")
    기준 = float(np.median(아래[있음]))
    뜬 = float(np.mean(~있음 | (아래 < 기준 - 묻힘 * 0.75)))
    솟은 = float(np.mean(있음 & (아래 > 기준 + 0.2)))

    T = 볼록판(h, 폭) + np.array([보는x, 자리[1], 기준])
    if 밑면:
        T = T * np.array([-1, 1, -1.0])
    stl, png = out / "볼록그림.stl", out / "볼록그림_사진.png"
    합 = np.concatenate([V, T])
    _쓰기(합, stl)
    찍기(합, png, (20, -62) if 밑면 else (20, 58))
    print(f"볼록 그림: {stl}\n사진: {png}\n"
          f"{'밑면' if 밑면 else '윗면'} ({자리[0]:g}, {자리[1]:g}) 자리에 {폭:.1f}×{세로:.1f}mm, 가장 높은 곳 {h.max():.1f}mm")
    if 뜬 > 0.02:
        print(f"주의: 그림의 {뜬 * 100:.0f}%가 구멍 위나 물건 밖에 떠 있습니다. 자리나 가로를 바꿔 주세요.")
    if 솟은 > 0.02:
        print(f"주의: 놓인 면이 평평하지 않아 그림의 {솟은 * 100:.0f}%가 물건 속에 묻힙니다.")
    if 방식 == "자동":
        print("바탕과 색이 다른 곳을 높였습니다. 글자·로고·단순한 그림에 맞습니다. "
              "얼굴 사진은 밝기가 높낮이와 달라 닮지 않습니다(깊이 그림이 있으면 '깊이'를 붙이세요).")
    print("물건과 그림은 살짝 겹쳐 붙인 여러 덩어리입니다. 뽑기 전에 슬라이서에서 확인하고 작은 조각으로 시험 출력하세요. "
          "0.4mm보다 가는 선은 안 나올 수 있습니다. 원본 model.stl은 그대로입니다.")
    return stl


def 자체시험():
    """selftest용: 만든 그림을 상자에 붙여 닫힌 모양인지·사진에 물건이 찍히는지 본다."""
    np, _, Image = _np()
    from PIL import ImageDraw
    with tempfile.TemporaryDirectory() as tmp:
        그림 = Path(tmp) / "a.png"
        im = Image.new("RGB", (200, 120), "white")
        붓 = ImageDraw.Draw(im)
        붓.ellipse((20, 20, 100, 100), fill="black")
        붓.line((90, 20, 180, 100), fill="black", width=12)
        im.save(그림)
        h = 높낮이(그림, 30)
        for 판, 폭 in ((np.where(h * 1.2 > 최소높이, h * 1.2, 0), 30.0), (메달로(h, 1.2, 30), 30.0)):
            T = 볼록판(판, 폭)
            점 = np.unique(np.rint(T.reshape(-1, 3) * 1e4).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1, 3)
            변 = np.concatenate([점[:, [0, 1]], 점[:, [1, 2]], 점[:, [2, 0]]])
            앞 = np.unique(변, axis=0, return_counts=True)
            뒤 = np.unique(변[:, ::-1], axis=0)
            if 앞[1].max() != 1 or len(앞[0]) != len(뒤) or (앞[0] != 뒤).any():
                raise RuntimeError("볼록판이 닫혀 있지 않음")
            부피 = float(np.einsum("ij,ij->i", T[:, 0], np.cross(T[:, 1], T[:, 2])).sum() / 6)
            if 부피 <= 0:
                raise RuntimeError("볼록판 면이 뒤집힘")
        사진 = Path(tmp) / "b.png"
        찍기(T, 사진, 가로=200, 세로=200)
        a = np.asarray(Image.open(사진).convert("RGB")).astype(int)
        if not 0.05 < float(np.mean(a[..., 1] - a[..., 0] > 20)) < 0.8:
            raise RuntimeError("사진에 물건이 안 보임")
