"""產生 data/map.json（示意路線圖座標）。
北北桃圖的版面取自 BillSavart/Taipei_MRT_Escalator_Map 的 src/data/schematic.ts（MIT License, Copyright (c) 2026 Bill）；
台中、高雄圖為本站自行繪製。用法： python3 -I scripts/build_map.py schematic.ts data"""
import json, re, sys
from pathlib import Path
ts = Path(sys.argv[1]).read_text(encoding="utf-8"); out = Path(sys.argv[2])
lay, path = ts.split("LINE_PATHS", 1)
pos = {m[1]: [float(m[2]), float(m[3]), m[4]] for m in re.finditer(r"(\w+): s\((-?[\d.]+), (-?[\d.]+), (?:'(\w+)'|null)\)", lay) if not m[1].startswith("MK")}
lines = {}
for m in re.finditer(r"^  (\w+): \[(.*?)\],?$(?=\n  \w+: |\n\})", path, re.S | re.M):
    if m[1] == "MK": continue
    lines[m[1]] = [[pos[a][:2] if a else [float(b), float(c)] for a, b, c in re.findall(r"'(\w+)'|\[(-?[\d.]+), (-?[\d.]+)\]", seg)]
                   for seg in re.findall(r"\[((?:\s*(?:'\w+'|\[-?[\d.]+, -?[\d.]+\]),?)+)\s*\]", m[2])]
links = [[pos[a][:2], pos[b][:2]] for a, b in re.findall(r"\['(\w+)', '(\w+)'\],\n", path.split("TRANSFER_LINKS")[1]) if a in pos and b in pos]

# 讓出位置給興建中路線
for u, d in {"R16": "ne", "A12": "w", "O52": "ne", "BR15": "sw", "BR01": "e", "R02": "sw", "G04": "ne"}.items(): pos[u][2] = d

# 高雄
k = {}
for i, c in enumerate("RK1 24 23 22A 22 21 20 19 18 17 16 15 14".split()): k["K" + ("R" + c if c[0] != "R" else c)] = [0, -16.6 + i, "e"]
k["KRK1"] = k.pop("KRK1")
k |= {"KR13": [0, -3.65, "e"], "KR12": [0, -2, "e"], "KR11": [0, -1, "e"], "KR10": [0, 0, "se"], "KR9": [0, 1, "e"], "KR8": [0, 2, "sw"], "KR7": [0, 3, "e"],
      "KR6": [0, 4.75, "e"], "KR5": [0, 5.75, "w"], "KR4A": [0, 6.75, "e"], "KR4": [0, 7.75, "e"], "KR3": [0, 8.75, "w"]}
k |= {"KO1": [-7, 0, "nw"], "KO2": [-4.7, 0, "n"], "KO4": [-2.3, 0, "s"]}
for c, x, l in zip("6 7 8 9 10 11 12 13 14 T1".split(), [1.6, 3.1, 4.6, 6.1, 8.8, 9.8, 10.8, 11.8, 12.8, 13.8], ["ne", "s", "n", "n", "ne", "s", "n", "s", "n", "e"]): k["KO" + c if c != "T1" else "KOT1"] = [x, 0, l]
for i in range(5): k[f"C{15 + i}"] = [-7, round(-.55 - .52 * i, 2), "w"]
for c, x, l in [("20", -6, "n"), ("21A", -5, "s"), ("21", -4, "n"), ("22", -3, "s"), ("23", -2, "n"), ("24", -.95, "s"), ("25", 1.3, "s"), ("26", 2.5, "n"), ("27", 3.7, "s"), ("28", 4.9, "n"), ("29", 6.1, "s")]: k["C" + c] = [x, -3, l]
k |= {"C30": [7, -2.2, "e"], "C31": [7, -1.3, "e"], "C32": [7, .8, "e"], "C33": [7, 1.45, "e"], "C34": [7, 2.1, "e"], "C35": [7, 2.75, "e"], "C36": [7, 3.4, "e"]}
for c, x, l in [("37", 5.9, "s"), ("1", 4.7, "n"), ("2", 3.5, "s"), ("3", .95, "s"), ("4", -1, "s"), ("5", -2.3, "n"), ("6", -3.6, "s"), ("7", -4.9, "n"), ("8", -6.1, "s")]: k["C" + c] = [x, 4, l]
for c, y in zip([9, 10, 11, 12, 13], [3.35, 2.75, 2.15, 1.55, .95]): k[f"C{c}"] = [-7, y, "w"]
P = lambda *a: [k[c][:2] if isinstance(c, str) else list(c) for c in a]
kl = {"KR": [P("KRK1", "KR3")], "KO": [P("KO1", "KOT1")],
      "C": [[[-7, 0], [-7, -2.7], [-6.7, -3], [6.7, -3], [7, -2.7], [7, 3.7], [6.7, 4], [-6.7, 4], [-7, 3.7], [-7, 0]]]}
klinks = [P("KR6", "C3"), P("KR13", "C24"), P("KO9", "C32")]
# 台中
order = "G0 G3 G4 G5 G6 G7 G8 G8a G9 G10 G10a G11 G12 G13 G14 G15 G16 G17".split()
ids = [c[0] for s in json.loads((out / "stations.json").read_text(encoding="utf-8")) if s["r"] == "tc" for c in s["codes"]]
order = next(l["paths"][0] for l in json.loads((out / "lines.json").read_text(encoding="utf-8")) if l["id"] == "TG")
if len(order) != 18: raise SystemExit("台中站數不符")
t = {}
for i, u in enumerate(order):
    x, y = (6 - i, -6) if i < 4 else (3 - (i - 3) * .8, -6 + (i - 3) * .8) if i < 9 else (-1.8, -1.2 + (i - 8) * .9) if i < 14 else (-1.8 - (i - 13) * .9, 3.3 + (i - 13) * .9)
    t[u] = [round(x, 2), round(y, 2), ("ns"[i % 2]) if i < 4 else "e"]
tl = {"TG": [[t[u][:2] for u in order]]}
mk = lambda p: [[u, *v] for u, v in p.items()]
json.dump({"tp": {"m": mk(pos), "l": lines, "x": links}, "tc": {"m": mk(t), "l": tl, "x": []}, "kh": {"m": mk(k), "l": kl, "x": klinks}},
          open(out / "map.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
allu = {c[0] for s in json.loads((out / "stations.json").read_text(encoding="utf-8")) for c in s["codes"]}
print({a: [len(x) for x in b] for a, b in lines.items()}, len(links)); print("圖上多出", set(pos) | set(k) | set(t) - allu and (set(pos) | set(k) | set(t)) - allu)
st = json.loads((out / "stations.json").read_text(encoding="utf-8")); m = set(pos) | set(k) | set(t)
print("圖上缺少", [s["name"] for s in st if not any(c[0] in m for c in s["codes"])])
