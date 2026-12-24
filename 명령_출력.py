"""출력 관련 명령: cost(시간·재료비 어림), orient(출력 방향), material(재료 고르기), inspect(받은 파일 검사·수리), 주문서.
kcad.py가 cmd_*를 명령으로 등록하고, build 끝에 build_hook을 부른다. kcad는 함수 안에서 늦게 불러온다."""
import json
import math
import re
import shutil
import struct
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REF = "※ 참고용이며 안전을 보증하지 않습니다."
GUESS = "(가정, 확인 필요)"


def 기준():
    return json.loads((HERE / "어림기준.json").read_text(encoding="utf-8"))


def _kcad():
    import kcad  # 늦게 불러온다(순환 방지)
    return kcad


def _최신(name):
    """(작업 폴더, 최신 버전 폴더, info) 또는 None(이유를 화면에 냄)."""
    try:
        k = _kcad()
        path = k.project(name)
        done = k.versions(path)
    except SystemExit as e:
        print(e.code)
        return None
    if not done:
        print("먼저 build를 실행하세요.")
        return None
    info = json.loads((done[-1] / "info.json").read_text(encoding="utf-8"))
    return path, done[-1], info


# ---------- STL 읽기(글자판·바이너리 둘 다) ----------
def 삼각형읽기(파일):
    data = Path(파일).read_bytes()
    tris = []
    if len(data) >= 84 and len(data) == 84 + 50 * struct.unpack_from("<I", data, 80)[0]:
        for i in range(struct.unpack_from("<I", data, 80)[0]):
            f = struct.unpack_from("<12f", data, 84 + i * 50)
            tris.append((f[3:6], f[6:9], f[9:12]))
        return tris
    text = data.decode("utf-8", "ignore")
    nums = re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", text)
    pts = [tuple(float(v) for v in n) for n in nums]
    return [tuple(pts[i:i + 3]) for i in range(0, len(pts) - 2, 3)]


def 바이너리쓰기(tris, 파일):
    with tempfile.TemporaryDirectory() as tmp:  # 영문 임시 폴더에 쓰고 옮긴다
        t = Path(tmp) / "m.stl"
        with open(t, "wb") as f:
            f.write(b"kcad".ljust(80, b" ") + struct.pack("<I", len(tris)))
            for a, b, c in tris:
                n = _normal(a, b, c)[0]
                f.write(struct.pack("<12fH", *n, *a, *b, *c, 0))
        shutil.move(str(t), str(파일))


def _normal(a, b, c):
    u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    s = math.sqrt(sum(x * x for x in n))
    return ((n[0] / s, n[1] / s, n[2] / s) if s > 1e-12 else (0.0, 0.0, 0.0)), s / 2  # (단위법선, 넓이)


def 넓이_부피(tris):
    area = sum(_normal(*t)[1] for t in tris)
    vol = sum(t[0][0] * (t[1][1] * t[2][2] - t[1][2] * t[2][1]) - t[0][1] * (t[1][0] * t[2][2] - t[1][2] * t[2][0])
              + t[0][2] * (t[1][0] * t[2][1] - t[1][1] * t[2][0]) for t in tris) / 6
    return area, abs(vol)


def 높이(tris):
    zs = [p[2] for t in tris for p in t]
    return max(zs) - min(zs)


# ---------- cost ----------
def 어림(tris, 재료="PLA", 채움=20.0, 기준값=None):
    """재료량·시간·재료비 어림. 부피·넓이 단위 mm."""
    g = 기준값 or 기준()
    m = g["재료"][재료]
    area, vol = 넓이_부피(tris)
    shell = min(area * g["벽_두께_mm"], vol)  # 껍데기는 전체 부피를 넘지 않게
    used = shell + (vol - shell) * 채움 / 100
    grams = used / 1000 * m["밀도_g_cm3"]
    secs = used / g["실효_토출_속도_mm3_s"] + (높이(tris) / g["층_높이_mm"]) * g["층당_덧시간_초"]
    e = g["오차_비율"]
    won = grams / 1000 * m["kg당_원"]
    return {"재료_g": round(grams, 1), "시간_h": [round(secs / 3600 * (1 - e), 2), round(secs / 3600 * (1 + e), 2)],
            "재료비_원": [round(won * (1 - e), -1), round(won * (1 + e), -1)], "재료": 재료, "채움_%": 채움,
            "가정": "가정값은 어림기준.json 참고, 확인 필요"}


def _시간말(h):
    return f"{h * 60:.0f}분" if h < 1 else f"{h:.1f}시간"


def _한줄(r):
    t, w = r["시간_h"], r["재료비_원"]
    return (f"어림(참고용): {r['재료']} 채움 {r['채움_%']:g}% 약 {r['재료_g']}g, 출력 {_시간말(t[0])}~{_시간말(t[1])}, "
            f"재료비 {w[0]:,.0f}~{w[1]:,.0f}원 {GUESS}")


def _채움값(채움):
    try:
        v = float(str(채움).replace("%", ""))
    except ValueError:
        return None
    return v if 0 <= v <= 100 else None


def cmd_cost(이름="", 재료="PLA", 채움="20", *_):
    g = 기준()
    재료 = str(재료).upper()
    pct = _채움값(채움)
    if not 이름 or 재료 not in g["재료"] or pct is None:
        print("쓰는 법: cost 이름 [재료: " + "·".join(g["재료"]) + "] [채움 0~100]   예: cost 서랍칸막이 PETG 40")
        return
    r = _최신(이름)
    if not r:
        sys.exit(1)  # 기록에 실패로 남게
    path, out, info = r
    tris = 삼각형읽기(out / "model.stl")
    a = 어림(tris, 재료, pct, g)
    dens = g["재료"][재료]["밀도_g_cm3"]
    full = info.get("부피_cm3", 0) * dens
    print(f"{이름} {info['버전']} 출력 어림 (어림·참고용, 오차 약 ±{g['오차_비율'] * 100:.0f}%)")
    print(f"- 재료({재료}, 채움 {pct:g}%): 약 {a['재료_g']}g (꽉 채우면 {full:.1f}g)")
    print(f"- 출력 시간: 약 {_시간말(a['시간_h'][0])} ~ {_시간말(a['시간_h'][1])} {GUESS}")
    print(f"- 재료비: 약 {a['재료비_원'][0]:,.0f} ~ {a['재료비_원'][1]:,.0f}원 {GUESS}")
    print(f"- 가정: 벽 {g['벽_두께_mm']}mm, 층 {g['층_높이_mm']}mm, 노즐 {g['노즐_지름_mm']}mm, 실효 속도 {g['실효_토출_속도_mm3_s']}mm³/초 {GUESS}")
    print("- 업체 견적은 어림하지 않습니다. 업체마다 다름: 견적은 업체에 직접 받으세요.")


# ---------- orient ----------
회전 = {  # 바닥으로 만들 면 -> (이름, 회전식)
    "-Z": ("지금 그대로(아래면이 바닥)", lambda x, y, z: (x, y, z)),
    "+Z": ("뒤집어서(윗면이 바닥)", lambda x, y, z: (x, -y, -z)),
    "-X": ("왼쪽 면이 바닥", lambda x, y, z: (-z, y, x)),
    "+X": ("오른쪽 면이 바닥", lambda x, y, z: (z, y, -x)),
    "-Y": ("앞면이 바닥", lambda x, y, z: (x, -z, y)),
    "+Y": ("뒤면이 바닥", lambda x, y, z: (x, z, -y)),
}


def 방향평가(tris):
    rows = []
    for key, (label, f) in 회전.items():
        t2 = [tuple(f(*p) for p in t) for t in tris]
        floor = min(p[2] for t in t2 for p in t)
        over = touch = 0.0
        for t in t2:
            n, a = _normal(*t)
            top = max(p[2] for p in t)
            if n[2] < -0.72 and top > floor + 0.1:
                over += a
            elif n[2] < -0.99 and top <= floor + 0.1:
                touch += a
        rows.append({"방향": key, "이름": label, "받침_mm2": over, "닿는면_mm2": touch, "높이_mm": 높이(t2)})
    return rows


def _추천(rows, 힘방향=""):
    """받침 적고 넓게 닿는 방향. 힘방향("XY"처럼 당겨지거나 휘는 축)이 있으면 그 축으로 쌓는 방향은 뺀다(층 사이가 벌어진다)."""
    좋음 = [r for r in rows if r["방향"][1] not in 힘방향] or rows
    return min(좋음, key=lambda r: (round(r["받침_mm2"] / 100), -r["닿는면_mm2"], r["높이_mm"]))


def _힘방향(값):
    """model.py의 힘방향 = "XY"를 읽는다. 축 글자(X·Y·Z)만 남긴다."""
    return "".join(c for c in "XYZ" if c in str(값 or "").upper())


def _힘필요(info):
    """힘을 받는 물건인데 힘방향이 안 적혀 있나."""
    return bool(info.get("힘받음")) and not info.get("힘방향")


def 눕히기(tris, 방향):
    """고른 면이 바닥에 오게 돌려 z=0에 앉히고 가운데를 원점으로 옮긴 삼각형들."""
    f = 회전[방향][1]
    t2 = [tuple(f(*p) for p in t) for t in tris]
    lo = [min(p[i] for t in t2 for p in t) for i in range(3)]
    hi = [max(p[i] for t in t2 for p in t) for i in range(3)]
    d = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2])
    return [tuple(tuple(p[i] - d[i] for i in range(3)) for p in t) for t in t2]


def cmd_orient(이름="", *_):
    if not 이름:
        print("쓰는 법: orient 이름   예: orient 서랍칸막이")
        return
    r = _최신(이름)
    if not r:
        sys.exit(1)
    rows = 방향평가(삼각형읽기(r[1] / "model.stl"))
    힘 = r[2].get("힘방향", "")
    best = _추천(rows, 힘)
    print(f"{REF} 출력 방향 6가지 비교 (45도 넘는 내민 면을 받침 필요로 계산)")
    for x in rows:
        mark = " <- 추천" if x is best else " (힘 받는 쪽으로 층이 쌓여 약함)" if x["방향"][1] in 힘 else ""
        print(f"- {x['이름']}: 받침 {x['받침_mm2'] / 100:.1f}cm², 바닥에 닿는 면 {x['닿는면_mm2'] / 100:.1f}cm², 높이 {x['높이_mm']:.0f}mm{mark}")
    print(f"추천: {best['이름']} - 받침이 가장 적고(또는 비슷하면) 바닥에 넓게 닿고 낮을수록 안정적이고 빨리 뽑힙니다.")
    if 힘:
        print(f"힘 받는 방향({'·'.join(힘)}축)으로 층이 쌓이는 자세는 추천에서 뺐습니다(층 사이가 가장 약함).")
    elif _힘필요(r[2]):
        print("무게를 받는 물건인데 힘 방향이 적혀 있지 않아 위 추천은 '뽑기 쉬운 순서'일 뿐입니다. "
              "model.py에 힘방향 = \"XY\"처럼 휘거나 당겨지는 축을 적으면 그 방향을 빼고 고릅니다.")
    else:
        print("힘을 받는 물건이면 model.py에 힘방향 = \"XY\"처럼 적어 주세요. 층 사이가 약해 그 축으로는 쌓지 않는 것이 좋습니다.")


# ---------- material ----------
def cmd_material(*조건):
    g = 기준()
    if not 조건:
        print("재료 한눈에 (일반 참고, 제품마다 다름 / 가정, 확인 필요)")
        for k, m in g["재료"].items():
            print(f"- {k}: {m['설명']}")
        print("조건으로 고르려면: material 햇빛 물  (말: 햇빛·열·물·충격·유연·음식·싸게)")
        return
    keys = []
    for w in 조건:
        if w in g["조건_말"]:
            keys.append(g["조건_말"][w])
        else:
            print(f"모르는 말: {w}. 쓸 수 있는 말: 햇빛·열·물·충격·유연·음식·싸게")
            return
    score = {k: sum(m[c] for c in keys) for k, m in g["재료"].items()}
    top = sorted(score, key=lambda k: -score[k])[:2]
    print(f"조건 {'·'.join(조건)} 에 맞는 재료 (일반 참고이며 제품마다 다름 / 가정, 확인 필요)")
    for i, k in enumerate(top):
        print(f"- {'1순위' if i == 0 else '2순위'} {k}: {g['재료'][k]['설명']}")
    if "음식" in keys:
        print("- 음식에 닿는 물건은 3D 출력 표면에 틈이 있어 세균이 낄 수 있습니다. 식품용 표시 필라멘트와 사용 조건을 확인하세요.")
    print("조건이 여러 개면 서로 부딪칠 수 있습니다(예: 값 vs 열). 정확한 선택은 시험 출력으로 확인하세요.")


# ---------- inspect ----------
def _분석(tris, 눈금=1e-4):
    """용접한 점 기준으로 열린 모서리·방향 어긋남·조각 수·찌그러진 삼각형을 센다."""
    ids, pts = {}, []

    def vid(p):
        k = tuple(round(c / 눈금) for c in p)
        if k not in ids:
            ids[k] = len(ids)
            pts.append(p)
        return ids[k]

    edges, degen, parent = {}, 0, {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for t in tris:
        v = [vid(p) for p in t]
        if len(set(v)) < 3 or _normal(*t)[1] < 1e-9:
            degen += 1
            continue
        for i in range(3):
            a, b = v[i], v[(i + 1) % 3]
            edges.setdefault((min(a, b), max(a, b)), []).append(a < b)
            parent[find(a)] = find(b)
    open_e = sum(1 for d in edges.values() if len(d) == 1)
    many = sum(1 for d in edges.values() if len(d) > 2)
    flipped = sum(1 for d in edges.values() if len(d) == 2 and d[0] == d[1])
    comps = len({find(a) for a in list(parent)})
    return {"열린": open_e, "여러겹": many, "뒤집힘": flipped, "조각": comps, "찌그러짐": degen}


def _고치기(tris, 눈금=1e-3):
    """가까운 점을 합치고, 찌그러진·겹친 삼각형을 지운다. 구멍 메우기·방향 맞추기는 못 한다."""
    snap = {}
    seen, out = set(), []
    for t in tris:
        s = tuple(snap.setdefault(tuple(round(c / 눈금) for c in p), tuple(round(c / 눈금) * 눈금 for c in p)) for p in t)
        if len(set(s)) < 3 or _normal(*s)[1] < 1e-9:
            continue
        key = frozenset(s)
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out


def cmd_inspect(파일="", 고치기="", *_):
    if not 파일 or not Path(파일).is_file():
        print("쓰는 법: inspect 파일.stl [고치기]   (파일을 찾을 수 없으면 경로를 확인하세요. STL만 점검합니다)")
        return
    p = Path(파일)
    if p.suffix.lower() != ".stl":
        print("지금은 STL만 점검합니다. STEP 등은 open 명령으로 불러온 뒤 check를 쓰세요.")
        return
    tris = 삼각형읽기(p)
    if not tris:
        print("삼각형을 읽지 못했습니다. 깨졌거나 STL이 아닌 파일일 수 있습니다.")
        return
    s = _분석(tris)
    xs = [[q[i] for t in tris for q in t] for i in range(3)]
    size = [max(a) - min(a) for a in xs]
    big = max(size)
    print(f"{REF} {p.name} 검사")
    print(f"- 삼각형 {len(tris):,}개, 크기 {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} (단위 mm로 가정), 조각 {s['조각']}개")
    if big < 5:
        print(f"- 단위 의심: 가장 긴 변이 {big:g}밖에 안 됩니다. 인치·cm·m로 만든 파일일 수 있습니다(×25.4, ×10, ×1000 확인).")
    elif big > 2000:
        print(f"- 단위 의심: 가장 긴 변이 {big:g}로 매우 큽니다. 마이크로미터 등일 수 있습니다.")
    print(f"- 열린 모서리 {s['열린']}개" + (" (구멍이 있어 그대로는 출력이 실패할 수 있음)" if s["열린"] else " (막힌 모양)"))
    print(f"- 방향 어긋난 모서리 {s['뒤집힘']}개, 3겹 이상 모서리 {s['여러겹']}개, 찌그러진 삼각형 {s['찌그러짐']}개")
    if len(tris) <= 20000:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                t = Path(tmp) / "m.stl"
                바이너리쓰기(tris, t)
                th = _kcad().thinnest(t)
            print("- 얇은 벽(1.2mm 미만): " + (f"약 {th:.2f}mm인 곳이 있음" if th else "찾지 못함(간이 점검)"))
        except Exception as e:
            print(f"- 얇은 벽 점검을 건너뜀({type(e).__name__})")
    else:
        print("- 삼각형이 많아 얇은 벽 점검은 건너뜀")
    if 고치기:
        fixed = _고치기(tris)
        s2 = _분석(fixed)
        dest = p.with_name(p.stem + "_고침.stl")
        바이너리쓰기(fixed, dest)
        print(f"- 고침: 점 합치기·찌그러진·겹친 삼각형 제거 -> {dest.name} (원본은 그대로). 열린 모서리 {s['열린']}->{s2['열린']}, 삼각형 {len(tris)}->{len(fixed)}")
        if s2["열린"] or s2["뒤집힘"]:
            print("  못 고친 것: 큰 구멍 메우기·면 방향 맞추기는 이 도구가 못 합니다. 전용 프로그램(예: 슬라이서의 수리 기능)을 쓰세요.")
    elif s["열린"] or s["찌그러짐"]:
        print("- 간단히 고치려면 같은 명령 끝에 '고치기'를 붙이세요(예: inspect 파일.stl 고치기).")
    print("내려받은 모형이면 저작권·사용 조건을 확인하세요.")


# ---------- 주문서 / build_hook ----------
def 주문서(이름, 수량="1", 재료="PLA", 색=""):
    """order가 견적요청서에 붙일 줄(list[str]). 업체에 가는 글이라 우리 쪽 금액 어림은 넣지 않는다."""
    재료 = str(재료).upper()
    r = _최신(이름)
    lines = [f"수량: {수량}", f"재질: {재료}", f"색상: {색 or '(미정)'}"]
    if not r:
        return lines
    path, out, info = r
    mark = path / "확정.txt"  # order는 확정본을 묶으니 주문서도 확정본 기준
    if mark.exists() and (path / "versions" / mark.read_text(encoding="utf-8").strip() / "info.json").exists():
        out = path / "versions" / mark.read_text(encoding="utf-8").strip()
        info = json.loads((out / "info.json").read_text(encoding="utf-8"))
    if "구멍" in info:  # 명령_건축이 찾은 구멍(윗면·앞면·옆면)
        holes = info["구멍"]
        if holes:
            groups = {}
            for h in holes:
                key = (h.get("면", "윗면"), h["지름_mm"])
                groups[key] = groups.get(key, 0) + 1
            lines.append(f"구멍 {len(holes)}개: " + ", ".join(f"{face} 지름 {d:g}mm {n}개" for (face, d), n in groups.items())
                         + " (번호·위치·깊이는 치수도면.svg)")
        else:
            lines.append("구멍: 없음")
    must = info.get("중요", {})  # model.py에 중요 = ["이름", …]으로 표시한 값만
    if must:
        lines.append("꼭 맞아야 하는 치수: " + ", ".join(f"{k} {v}" for k, v in must.items()))
    try:  # 무게·시간·재료비 어림은 우리 쪽 참고값이라 업체에 보내는 글에는 넣지 않는다(cost 명령·info.json에 있음)
        tris = 삼각형읽기(out / "model.stl")
        best = _추천(방향평가(tris), info.get("힘방향", ""))
        if info.get("힘방향"):
            lines.append(f"출력 방향: {best['이름']}. 힘을 받는 {'·'.join(info['힘방향'])}축으로 층이 쌓이지 않게 해 주세요 (참고용이며 안전을 보증하지 않습니다)")
        elif _힘필요(info):
            lines.append("출력 방향: 무게를 받는 물건이라 층이 힘 방향으로 쌓이지 않게 상의 부탁드립니다")
        else:
            lines.append(f"출력 방향 추천: {best['이름']} (참고용이며 안전을 보증하지 않습니다)")
    except Exception as e:
        lines.append(f"방향은 계산하지 못했습니다({type(e).__name__}).")
    lines.append("앞 버전과 바뀐 점: " + " / ".join(info.get("바뀐점", ["없음"])))
    return lines


def _중요(module, info):
    """model.py의 중요 = ["이름", …](꼭 맞아야 하는 치수)를 PARAMS에서 찾아 info["중요"]에 둔다. 주문서는 이것만 싣는다."""
    get = module.get if isinstance(module, dict) else (lambda k, d=None: getattr(module, k, d))
    names, par = get("중요"), get("PARAMS") or {}
    if not names:
        return []
    if isinstance(names, str):
        names = [names]
    info["중요"] = {str(k): par[k] for k in names if k in par}
    missing = [str(k) for k in names if k not in par]
    return [f"알림: 중요에 적은 {', '.join(missing)}을(를) PARAMS에서 찾지 못해 주문서에서 뺐습니다."] if missing else []


def build_hook(out, shape, module, info):
    notes = _중요(module, info)
    info["힘방향"] = _힘방향(module.get("힘방향"))
    info["힘받음"] = any(module.get(k) for k in ("ARM", "LOAD")) or module.get("MOUNT") == "벽"
    try:
        tris = 삼각형읽기(Path(out) / "model.stl")
        a = 어림(tris, "PLA", 20.0)
        info["어림"] = {k: a[k] for k in ("재료_g", "시간_h", "재료비_원", "가정")}
        info["어림"]["기준"] = "PLA 채움 20%"
        return notes + [_한줄(a)]
    except Exception as e:
        return notes + [f"출력 어림은 건너뜀({type(e).__name__}: {e})"]
