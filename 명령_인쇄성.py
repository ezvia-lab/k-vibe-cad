"""출력 가능성 보강 점검: check 이름 때 같이 나온다(따로 명령은 없다).
닫힌 모양인지, 바닥에 닿는 면이 충분한지, 공중에 뜬 평평한 아래면(브릿지)이 긴지, 큰 평평한 바닥은 없는지 본다.
기준 숫자는 공개된 설계 안내의 흔한 값이며 프린터·재료마다 달라 모두 참고용이다."""
import math
import struct
from pathlib import Path

닿는면_최소_mm2 = 50      # 바닥에 닿는 면이 이보다 작으면 출력 중 떨어질 수 있음(가정)
브릿지_주의_mm = 10       # 받침 없이 뜬 평평한 아래면의 짧은 쪽이 이보다 길면 처질 수 있음(가정)
큰바닥_mm = 150           # 바닥 면의 긴 쪽이 이보다 길면 모서리가 들릴 수 있음(가정)
삼각형_상한 = 300000


def _읽기(stl):
    data = Path(stl).read_bytes()
    n = struct.unpack_from("<I", data, 80)[0]
    return [struct.unpack_from("<12f", data, 84 + i * 50) for i in range(n)]


def _법선(f):
    a, b, c = f[3:6], f[6:9], f[9:12]
    u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    return n, math.hypot(*n)


def _키(p):
    return (round(p[0], 3), round(p[1], 3), round(p[2], 3))


def 열린곳(faces):
    """한 변을 정확히 두 면이 나눠 가지지 않는 변의 수. 0이면 닫힌 모양."""
    edges = {}
    for f in faces:
        v = [_키(f[3:6]), _키(f[6:9]), _키(f[9:12])]
        for i in range(3):
            e = tuple(sorted((v[i], v[(i + 1) % 3])))
            edges[e] = edges.get(e, 0) + 1
    return sum(1 for c in edges.values() if c != 2)


def _묶기(tris):
    """꼭짓점을 나눠 가진 삼각형끼리 한 덩어리로 묶는다. 각 덩어리의 (x범위, y범위, 넓이)."""
    parent = list(range(len(tris)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen = {}
    for i, t in enumerate(tris):
        for p in t[0]:
            k = _키(p)
            if k in seen:
                parent[find(i)] = find(seen[k])
            else:
                seen[k] = i
    groups = {}
    for i, t in enumerate(tris):
        groups.setdefault(find(i), []).append(t)
    out = []
    for g in groups.values():
        xs = [p[0] for t in g for p in t[0]]
        ys = [p[1] for t in g for p in t[0]]
        out.append((max(xs) - min(xs), max(ys) - min(ys), sum(t[1] for t in g)))
    return out


def 줄들(stl):
    """점검 결과 문장 목록. 문제가 없어도 확인한 것은 한 줄로 알린다."""
    faces = _읽기(stl)
    if not faces:
        return []
    if len(faces) > 삼각형_상한:
        return ["출력 가능성 보강 점검: 삼각형이 너무 많아(30만 개 초과) 건너뛰었습니다."]
    out = []
    open_n = 열린곳(faces)
    if open_n:
        out.append(f"닫힌 모양: 이어지지 않은 변이 {open_n}개 있습니다. 슬라이서가 못 읽거나 구멍으로 보일 수 있습니다(inspect로 확인).")
    else:
        out.append("닫힌 모양: 빈틈 없이 닫혀 있습니다.")
    floor = min(z for f in faces for z in f[5::3])
    bottom, hang = [], []
    for f in faces:
        n, length = _법선(f)
        if length < 1e-9 or n[2] / length > -0.99:
            continue
        zs = (f[5], f[8], f[11])
        area = length / 2
        tri = ([f[3:6], f[6:9], f[9:12]], area)
        if max(zs) <= floor + 0.05:
            bottom.append(tri)
        elif min(zs) > floor + 0.1 and max(zs) - min(zs) < 0.01:
            hang.append(tri)
    area = sum(t[1] for t in bottom)
    if area < 닿는면_최소_mm2:
        out.append(f"바닥 닿는 면: 약 {area:.0f}mm2로 작습니다. 출력 중 떨어지거나 넘어질 수 있어 눕히거나 받침판(브림)을 권합니다.")
    else:
        out.append(f"바닥 닿는 면: 약 {area / 100:.1f}cm2로 충분합니다.")
    if bottom:
        biggest = max(_묶기(bottom), key=lambda g: max(g[0], g[1]))
        if max(biggest[0], biggest[1]) > 큰바닥_mm:
            out.append(f"큰 평평한 바닥: 긴 쪽이 약 {max(biggest[0], biggest[1]):.0f}mm입니다. 식으면서 모서리가 들릴 수 있어 ABS는 특히 조심하고 모서리를 둥글게 하는 것을 권합니다.")
    if hang:
        gaps = [(min(g[0], g[1]), g) for g in _묶기(hang) if g[2] > 4]
        if gaps:
            worst = max(gaps, key=lambda x: x[0])[0]
            if worst > 브릿지_주의_mm:
                out.append(f"공중에 뜬 평평한 아래면: 짧은 쪽이 약 {worst:.0f}mm입니다. 받침 없이 뽑으면 처질 수 있어 받침을 쓰거나 모양을 바꾸는 것을 권합니다(10mm 안팎 이하가 무난).")
    return out


def 크기_일치(model_py, size):
    """model.py의 원하는크기 = (가로, 세로, 높이)(mm)를 글자만 읽어 실제 크기와 견준다. 없으면 빈 목록."""
    import ast
    try:
        tree = ast.parse(Path(model_py).read_text(encoding="utf-8"))
    except Exception:
        return []
    want = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "원하는크기" for t in node.targets):
            try:
                want = ast.literal_eval(node.value)
            except Exception:
                return ["요청 크기 확인: 원하는크기를 읽지 못했습니다((가로, 세로, 높이) 숫자로 적어 주세요)."]
    if not want:
        return []
    if not (isinstance(want, (list, tuple)) and len(want) == 3 and all(isinstance(v, (int, float)) for v in want)):
        return ["요청 크기 확인: 원하는크기는 (가로, 세로, 높이) 숫자 3개여야 합니다."]
    gap = [abs(a - b) for a, b in zip(sorted(want), sorted(size))]
    ok = all(g <= max(1.0, 0.01 * w) for g, w in zip(gap, sorted(want)))
    txt = "×".join(f"{v:g}" for v in sorted(want)) + "mm"
    now = "×".join(f"{v:.1f}" for v in sorted(size)) + "mm"
    if ok:
        return [f"요청 크기 확인: 요청 {txt}와 실제 {now}가 맞습니다(방향은 달라도 크기 순서로 견줌, 오차 1mm 또는 1%)."]
    return [f"요청 크기 확인: 요청 {txt}인데 실제는 {now}입니다. 말한 크기와 다르니 model.py를 고쳐 다시 build 하세요(참고용)."]


def 자체시험():
    import tempfile

    def 상자(x0, y0, z0, x1, y1, z1):
        P = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        Q = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
        return [tuple(P[i] for i in q) for q in Q]

    def 쓰기(경로, 삼각형들):
        with open(경로, "wb") as fh:
            fh.write(b"\0" * 80 + struct.pack("<I", len(삼각형들)))
            for t in 삼각형들:
                fh.write(struct.pack("<12f", 0, 0, 0, *t[0], *t[1], *t[2]) + b"\0\0")

    with tempfile.TemporaryDirectory() as 임시:
        임시 = Path(임시)
        쓰기(임시 / "a.stl", 상자(0, 0, 0, 20, 20, 10))
        글 = "\n".join(줄들(임시 / "a.stl"))
        assert "빈틈 없이" in 글 and "충분" in 글 and "공중" not in 글, 글
        쓰기(임시 / "b.stl", 상자(0, 0, 0, 20, 20, 10)[1:])
        assert "이어지지 않은 변" in "\n".join(줄들(임시 / "b.stl"))
        쓰기(임시 / "c.stl", 상자(0, 0, 0, 2, 2, 5))
        assert "작습니다" in "\n".join(줄들(임시 / "c.stl"))
        쓰기(임시 / "d.stl", 상자(0, 0, 0, 10, 10, 10) + 상자(-15, -10, 10, 25, 20, 12))
        assert "공중에 뜬" in "\n".join(줄들(임시 / "d.stl"))
        쓰기(임시 / "e.stl", 상자(0, 0, 0, 200, 20, 3))
        assert "큰 평평한 바닥" in "\n".join(줄들(임시 / "e.stl"))
        (임시 / "m.py").write_text("원하는크기 = (80, 50, 30)\n", encoding="utf-8")
        assert "맞습니다" in 크기_일치(임시 / "m.py", (30, 80, 50.4))[0]
        assert "다릅니다" in 크기_일치(임시 / "m.py", (30, 80, 60))[0] or "다르니" in 크기_일치(임시 / "m.py", (30, 80, 60))[0]
        (임시 / "n.py").write_text("x = 1\n", encoding="utf-8")
        assert 크기_일치(임시 / "n.py", (1, 2, 3)) == []
    print("OK 출력 가능성 보강 점검: 통과")
