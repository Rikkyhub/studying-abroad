# -*- coding: utf-8 -*-
"""5月アフリカ周遊（Issue #215）の全体像ページ maps/may-2027-plan.html を生成する。標準ライブラリのみ。

使い方（リポジトリのルートで実行）:
    py scripts/build_may_plan.py           生成
    py scripts/build_may_plan.py --check   生成物が最新でなければ失敗（CI用）

- 入力（編集正本）: research/215-may-africa-lesotho-plan.md の MAYPLAN:* 表と、
  research/africa-budget-fermi.md（数量×仮単価。scripts/fermi_budget.py で読む）。
- 内容: 最上部に国別の大まかな日程表（A/B切替）→ 地図（空港・バス乗り場・区間番号）→ 移動区間 →
  体験の10段階評価（写真は押したときだけ Wikimedia Commons から読み込む）→ 費用 → 国別ページの案内 → 詳細（折りたたみ）。
- 陸路は点を結ぶ直線で、実際の道路ではない。空路は大圏の曲線。所要・料金は目安で、2027年の実売は未確認。
"""
from __future__ import annotations

import html
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_maps as bm  # noqa: E402
import fermi_budget  # noqa: E402
from build_html import BASE_CSS, FONT_SIZE_JS, bar, nav as site_nav  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "research" / "215-may-africa-lesotho-plan.md"
OUT = ROOT / "maps" / "may-2027-plan.html"
START, END = date(2027, 5, 4), date(2027, 6, 6)
PLANS = ("A", "B")
PLAN_NAME = {"A": "A：レソト最後", "B": "B：レソト先"}
VARIANTS = {"A": ("A",), "B": ("B1", "B2", "B3")}
VARIANT_NAME = {"A": "A", "B1": "B1：マウン→CPT 空路（直行候補）", "B2": "B2：マウン→CPT 陸路", "B3": "B3：バス＋空路の混合"}

# 国別ページの案内（どのページに何が書いてあるか）。slug は countries/*.md
COUNTRY_GUIDE = [
    ("モーリシャス", "mauritius", "ドードー展示・海底の滝（上空から）", "観光地の表、行き方、ビザ"),
    ("マダガスカル", "madagascar", "バオバブ並木・キツネザル（10点）", "日数モデル、国内線、安全・健康"),
    ("ジンバブエ", "zimbabwe", "ビクトリアの滝・旧ジンバブエドル紙幣（10点）", "滝の入場料、KAZAビザ、国境"),
    ("ザンビア", "zambia", "リビングストン（満月の虹などは未評価）", "リビングストンの過ごし方、国境"),
    ("ボツワナ", "botswana", "チョベのサファリ（10点）・ミーアキャット（8点）", "カサネ〜マウンの陸路、サファリ料金"),
    ("レソト", "lesotho", "馬で山越え・山村泊（8点）", "セモンコン・マレアレア、冬の寒さ、道路"),
]


def _table(text: str, key: str) -> list[dict]:
    s, e = f"<!-- MAYPLAN:{key}:START -->", f"<!-- MAYPLAN:{key}:END -->"
    if text.count(s) != 1 or text.count(e) != 1:
        raise ValueError(f"{SRC.name}: {key} の表の印が1組ではありません")
    lines = [ln.strip() for ln in text.split(s, 1)[1].split(e, 1)[0].splitlines() if ln.strip().startswith("|")]
    head = [c.strip() for c in lines[0].strip("|").split("|")]
    rows = []
    for ln in lines[2:]:
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if len(cells) != len(head):
            raise ValueError(f"{SRC.name}: {key} の列数が違います: {ln}")
        rows.append(dict(zip(head, cells)))
    return rows


def load(path: Path = SRC) -> dict:
    text = path.read_text(encoding="utf-8")
    sched = _table(text, "SCHEDULE")
    for r in sched:
        r["start"], r["end"] = date.fromisoformat(r["開始"]), date.fromisoformat(r["終了"])
        r["days"] = int(r["日数"])
    points = {r["ID"]: r for r in _table(text, "POINTS")}
    legs = _table(text, "LEGS")
    exps = _table(text, "EXPERIENCES")
    photos = {}
    if "<!-- MAYPLAN:PHOTOS:START -->" in text:
        photos = {r["ID"]: r for r in _table(text, "PHOTOS")}
    return {"schedule": sched, "points": points, "legs": legs, "experiences": exps, "photos": photos}


def legs_for(data: dict, variant: str) -> list[dict]:
    """案（A, B1, B2, B3）で使う区間を順に。AB は両方、B は B1〜B3 共通"""
    base = "A" if variant == "A" else "B"
    out = [x for x in data["legs"] if x["案"] in ("AB", base, variant)]
    return sorted(out, key=lambda x: int(x["順"]))


def flights_after_tnr(data: dict, variant: str) -> int:
    """TNR出国以降の航空区間数（未定の区間は数えない）"""
    legs = legs_for(data, variant)
    idx = next(i for i, x in enumerate(legs) if x["出発"] == "TNR" and x["到着"] != "AND" and x["到着"] != "MOQ")
    return sum(1 for x in legs[idx:] if x["区分"] == "空路")


def validate(data: dict) -> list[str]:
    """日程の整合（34暦日・重複なし・6/4到着・5/17〜6/3＝18日）を確かめ、問題を文字列で返す"""
    errs = []
    for p in PLANS:
        rows = sorted([r for r in data["schedule"] if r["案"] == p], key=lambda r: int(r["順"]))
        if rows[0]["start"] != START or rows[-1]["end"] != END:
            errs.append(f"{p}: 期間が5/4〜6/6ではない")
        for a, b in zip(rows, rows[1:]):
            if (b["start"] - a["end"]).days != 1:
                errs.append(f"{p}: {a['区間']}と{b['区間']}の間に重複か空白がある")
        for r in rows:
            if (r["end"] - r["start"]).days + 1 != r["days"]:
                errs.append(f"{p}: {r['区間']}の日数が日付と合わない")
        if sum(r["days"] for r in rows) != (END - START).days + 1:
            errs.append(f"{p}: 合計が34日ではない")
        cpt = [r for r in rows if r["区間"] == "ケープタウン到着"]
        if not cpt or cpt[0]["start"] != date(2027, 6, 4):
            errs.append(f"{p}: ケープタウン到着が6/4ではない")
        mid = [r for r in rows if r["区間"] in ("ジンバブエ・ザンビア", "ボツワナ", "レソト")]
        if sum(r["days"] for r in mid) != 18:
            errs.append(f"{p}: 5/17〜6/3が18日ではない")
    for v in ("A", "B1", "B2", "B3"):
        seq = legs_for(data, v)
        for a, b in zip(seq, seq[1:]):
            if a["到着"] != b["出発"]:
                errs.append(f"{v}: 区間がつながらない（{a['到着']}→ の次が {b['出発']}→）")
            if b["日付"][:5] < a["日付"][:5]:
                errs.append(f"{v}: 区間の日付が逆順（{a['日付']}→{b['日付']}）")
    for x in data["legs"]:
        for k in ("出発", "到着"):
            if x[k] != "日本" and x[k] not in data["points"]:
                errs.append(f"区間{x['案']}-{x['順']}: 地点 {x[k]} が地点表にない")
        if x["区分"] not in ("空路", "陸路", "未定"):
            errs.append(f"区間{x['案']}-{x['順']}: 区分 {x['区分']}")
    for e in data["experiences"]:
        if e["地点"] not in data["points"]:
            errs.append(f"体験{e['ID']}: 地点 {e['地点']} が地点表にない")
        if e["評価"] != "未評価" and not re.fullmatch(r"\d+(\.5)?", e["評価"]):
            errs.append(f"体験{e['ID']}: 評価 {e['評価']}")
    return errs


def esc(s) -> str:
    return html.escape(str(s))


def md_inline(s: str) -> str:
    """表のセル用：[文字](URL) と **太字** だけを HTML にする"""
    out = esc(s)
    out = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', out)
    return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)


def md_block(md: str) -> str:
    """詳細欄用の簡単な Markdown（見出し###、箇条書き、段落、リンク）"""
    out, items = [], []

    def flush():
        if items:
            out.append("<ul>" + "".join(f"<li>{md_inline(i)}</li>" for i in items) + "</ul>")
            items.clear()
    for ln in md.strip().splitlines():
        ln = ln.rstrip()
        if not ln:
            flush()
        elif ln.startswith("- "):
            items.append(ln[2:])
        else:
            flush()
            out.append(f"<p>{md_inline(ln)}</p>")
    flush()
    return "".join(out)


def md_link(path: str) -> str:
    return path.replace(".md", ".html")


def section(text: str, heading: str) -> str:
    m = re.search(rf"^## {re.escape(heading)}.*?$(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1) if m else ""


def md_body_html(md: str) -> str:
    """### 小見出しで区切った本文を <details> に"""
    parts = re.split(r"^### (.+)$", md, flags=re.M)
    out = []
    for i in range(1, len(parts), 2):
        body = re.sub(r"\]\(\.\./", "](../", parts[i + 1])
        body = re.sub(r"\]\((?!https?://)([^)#]+)\.md", r"](../research/\1.md", body)
        body = re.sub(r"\]\(\.\./research/\.\./", "](../", body)
        out.append(f'<details><summary>{esc(parts[i])}</summary>{md_block(body.replace(".md", ".html"))}</details>')
    return "".join(out)


# ---- 地図 ----
KIND_SHAPE = {"空港": "air", "バス": "bus", "町": "town", "見どころ": "spot", "国境": "border"}


def map_svg(data: dict, variant: str, proj, land: str, cid: str = "") -> str:
    pts = data["points"]
    W, H = proj.width, proj.height
    lines, badges, used = [], [], set()
    n = 0
    for x in legs_for(data, variant):
        if x["出発"] == "日本":
            continue
        a, b = pts[x["出発"]], pts[x["到着"]]
        la, lo, lb_, lob = float(a["緯度"]), float(a["経度"]), float(b["緯度"]), float(b["経度"])
        used.update((x["出発"], x["到着"]))
        n += 1
        if x["区分"] == "空路":
            seq = [proj.xy(q[1], q[0]) for q in bm.gc_points(la, lo, lb_, lob, 20)]
            cls = "fl"
        else:
            seq = [proj.xy(lo, la), proj.xy(lob, lb_)]
            cls = "rd" if x["区分"] == "陸路" else "tb"
        d = "M" + "L".join(f"{bm.f1(p[0])} {bm.f1(p[1])}" for p in seq)
        tip = f"{n}. {a['名前']}→{b['名前']}（{x['区分']}・{x['手段']}・所要 {x['所要']}）"
        lines.append(f'<path class="lg {cls}" d="{d}"><title>{esc(tip)}</title></path>')
        mx, my = seq[len(seq) // 2] if len(seq) > 2 else ((seq[0][0] + seq[1][0]) / 2, (seq[0][1] + seq[1][1]) / 2)
        badges.append(f'<g class="bd {cls}" transform="translate({bm.f1(mx)} {bm.f1(my)})"><title>{esc(tip)}</title>'
                      f'<circle r="9"/><text y="3.6">{n}</text></g>')
    marks = []
    for pid in sorted(used | {e["地点"] for e in data["experiences"] if e["評価"] != "未評価"}):
        p = pts[pid]
        x, y = proj.xy(float(p["経度"]), float(p["緯度"]))
        k = KIND_SHAPE.get(p["種類"], "town")
        name = p["名前"]
        if k == "air":
            code = re.search(r"（([A-Z]{3})）", name)
            label = code.group(1) if code else pid
            sym = f'<rect x="-5" y="-5" width="10" height="10" rx="2"/>'
        elif k == "bus":
            label, sym = re.sub(r"・.*|（.*", "", name), '<circle r="4.5"/>'
        else:
            label, sym = re.sub(r"（.*", "", name), '<circle r="3.2"/>'
        marks.append(f'<g class="pt {k}" transform="translate({bm.f1(x)} {bm.f1(y)})"><title>{esc(name)}（{esc(p["種類"])}）</title>'
                     f'{sym}<text x="7" y="-6">{esc(label)}</text></g>')
    outline = f"M0 0H{bm.f1(W)}V{bm.f1(H)}H0Z"
    cid = "clip" + (cid or variant)
    return (f'<svg class="m" viewBox="0 0 {bm.f1(W)} {bm.f1(H)}" role="img" aria-label="{esc(VARIANT_NAME[variant])}の地図">'
            f'<defs><clipPath id="{cid}"><path d="{outline}"/></clipPath></defs><g clip-path="url(#{cid})">'
            f'<path class="sea" d="{outline}"/>{land}<g>{"".join(lines)}</g><g>{"".join(marks)}</g><g>{"".join(badges)}</g></g>'
            f'<path class="frame" d="{outline}"/></svg>')


def land_paths(proj, geo) -> str:
    visit = {"480", "450", "716", "894", "072", "426", "710"}
    out = []
    for cid, (name, d) in bm.ring_paths(proj, geo, 0.6, skip=("010",)).items():
        nums = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", d)]
        xs, ys = nums[0::2], nums[1::2]
        if not xs or max(xs) < 0 or min(xs) > proj.width or max(ys) < 0 or min(ys) > proj.height:
            continue
        out.append(f'<path class="co{" v" if cid in visit else ""}" d="{d}"><title>{esc(name)}</title></path>')
    return f'<g>{"".join(out)}</g>'


# ---- 表 ----
def md_date(d: date) -> str:
    return f"{d.month}/{d.day}"


def schedule_table(data: dict) -> str:
    head = '<tr><th>区間</th><th>A：レソト最後</th><th>B：レソト先</th><th class="r">日数</th></tr>'
    a = sorted([r for r in data["schedule"] if r["案"] == "A"], key=lambda r: int(r["順"]))
    b = {r["区間"]: r for r in data["schedule"] if r["案"] == "B"}

    def rng(r):
        return md_date(r["start"]) if r["start"] == r["end"] else f"{md_date(r['start'])}〜{md_date(r['end'])}"
    rows = [f'<tr class="c-{esc(r["区間"])}"><th scope="row">{esc(r["区間"])}</th><td>{rng(r)}</td><td>{rng(b[r["区間"]])}</td><td class="r">{r["days"]}</td></tr>'
            for r in a]
    rows.append(f'<tr class="sum"><th scope="row">合計</th><td></td><td></td><td class="r">{sum(r["days"] for r in a)}</td></tr>')
    return f'<table class="t sched"><thead>{head}</thead><tbody>{"".join(rows)}</tbody></table>'


def timeline_bar(data: dict, plan: str) -> str:
    rows = sorted([r for r in data["schedule"] if r["案"] == plan], key=lambda r: int(r["順"]))
    total = sum(r["days"] for r in rows)
    segs = "".join(f'<div class="seg s{i % 8}" style="flex:{r["days"]}" title="{esc(r["区間"])} {md_date(r["start"])}〜{md_date(r["end"])}（{r["days"]}日）">'
                   f'<b>{esc(re.sub(r"ジンバブエ・ザンビア", "ジンバブエ・ザンビア", r["区間"]))}</b><span>{md_date(r["start"])}〜 {r["days"]}日</span></div>'
                   for i, r in enumerate(rows))
    order = " → ".join(esc(r["区間"]) for r in rows if r["区間"] not in ("準備・予備",))
    return (f'<div class="pl" data-plan="{plan}"{"" if plan == "A" else " hidden"}><div class="bar2" aria-label="{esc(PLAN_NAME[plan])}の日程（{total}日）">{segs}</div>'
            f'<p class="muted">{order}</p>'
            f'<table class="t"><thead><tr><th>区間</th><th>日付</th><th class="r">日数</th><th>内容</th></tr></thead><tbody>'
            + "".join(f'<tr><th scope="row">{esc(r["区間"])}</th><td>{md_date(r["start"])}〜{md_date(r["end"])}</td><td class="r">{r["days"]}</td><td>{md_inline(r["内容"])}</td></tr>' for r in rows)
            + "</tbody></table></div>")


def legs_table(data: dict, variant: str) -> str:
    rows, n = [], 0
    pts = data["points"]
    for x in legs_for(data, variant):
        name = lambda k: "日本" if x[k] == "日本" else pts[x[k]]["名前"]
        num = ""
        if x["出発"] != "日本":
            n += 1
            num = str(n)
        icon = {"空路": "✈ 空路", "陸路": "🚌 陸路", "未定": "？ 未定"}[x["区分"]]
        rows.append(f'<tr class="k-{esc(x["区分"])}"><td class="r">{num}</td><td>{esc(x["日付"].replace("-", "/").lstrip("0"))}</td>'
                    f'<td>{esc(name("出発"))} → {esc(name("到着"))}</td><td>{icon}</td><td>{md_inline(x["手段"])}</td>'
                    f'<td>{esc(x["所要"])}</td><td>{md_inline(x["参考料金"])}</td><td>{md_inline(x["備考"])}</td></tr>')
    return ('<table class="t legs"><thead><tr><th class="r">地図</th><th>日付</th><th>区間</th><th>区分</th><th>手段</th><th>所要（目安）</th><th>参考料金</th><th>備考</th></tr></thead><tbody>'
            + "".join(rows) + "</tbody></table>")


def score_cell(v: str) -> str:
    if v == "未評価":
        return '<span class="sc na">未評価</span>'
    f = float(v)
    cls = "s10" if f >= 10 else "s8" if f >= 8 else "s7" if f >= 7 else "s6"
    return f'<span class="sc {cls}" title="10段階で{esc(v)}">{esc(v)}</span><span class="meter" aria-hidden="true"><i style="width:{f * 10:.0f}%"></i></span>'


def experience_table(data: dict) -> str:
    rows = []
    pts = data["points"]
    def key(e):
        return (0, -float(e["評価"])) if e["評価"] != "未評価" else (1, 0)
    for e in sorted(data["experiences"], key=key):
        ph = data["photos"].get(e["ID"])
        if ph:
            fn = ph["ファイル"].replace(" ", "_")
            ph = {**ph, "サムネイル": "https://commons.wikimedia.org/wiki/Special:FilePath/" + quote(fn) + "?width=480",
                  "出典": "https://commons.wikimedia.org/wiki/File:" + quote(fn)}
            photo = (f'<button type="button" class="ph" data-src="{esc(ph["サムネイル"])}" data-alt="{esc(e["体験"])}">写真を表示</button>'
                     f'<div class="phbox" hidden></div><small><a href="{esc(ph["出典"])}" target="_blank" rel="noopener">出典</a>・{esc(ph["ライセンス"])}・{esc(ph["作者"])}{("・" + esc(ph["注記"])) if ph["注記"] else ""}</small>')
        else:
            photo = '<span class="muted">未登録</span>'
        rows.append(f'<tr><td>{score_cell(e["評価"])}</td><td>{esc(e["国"])}</td><td><b>{esc(e["体験"])}</b><br><small class="muted">{esc(e["ID"])}・{esc(pts[e["地点"]]["名前"])}</small></td>'
                    f'<td>{md_inline(e["参考料金"])}</td><td>{md_inline(e["状態"])}</td><td class="phc">{photo}</td></tr>')
    return ('<table class="t exp"><thead><tr><th>評価</th><th>国</th><th>体験</th><th>参考料金</th><th>状態</th><th>写真</th></tr></thead><tbody>'
            + "".join(rows) + "</tbody></table>")


def yen_of(s: str) -> int | None:
    m = re.search(r"約?([\d,]+)円", s)
    return int(m.group(1).replace(",", "")) if m and "往復参考" not in s else None


def cost_block(data: dict) -> str:
    entries = fermi_budget.read_assumptions(ROOT)
    std = sum(x["quantity"] * x["prices"][1] for x in entries)
    low = sum(x["quantity"] * x["prices"][0] for x in entries)
    high = sum(x["quantity"] * x["prices"][2] for x in entries)
    rows = []
    for v in ("A", "B1", "B2", "B3"):
        legs = legs_for(data, v)
        air = [x for x in legs if x["区分"] in ("空路", "未定") and "に含む" not in x["参考料金"]]
        ksum = sum(yen_of(x["参考料金"]) or 0 for x in air)
        unknown = sum(1 for x in air if yen_of(x["参考料金"]) is None)
        road_unknown = sum(1 for x in legs if x["区分"] == "陸路" and x["参考料金"] == "未確認" and "に含む" not in x["備考"])
        fl = flights_after_tnr(data, v)
        rows.append(f'<tr><th scope="row">{esc(VARIANT_NAME[v])}</th><td class="r">{fl}{"（未定区間あり）" if v == "B3" else ""}</td>'
                    f'<td class="r">¥{ksum:,}</td><td class="r">{unknown}区間</td><td class="r">{road_unknown}区間</td></tr>')
    return (f'<p>滞在費（宿泊・食費・陸路・サファリ・レソト乗馬など）の数量×仮単価：<b>低 ¥{low:,}／標準 ¥{std:,}／余裕 ¥{high:,}</b>'
            f'（<b>A・B1基準</b>。B2・B3はボツワナの泊数・陸路が変わるため<b>未試算</b>。<a href="../research/africa-budget-fermi.html">予算表</a>）。</p>'
            '<table class="t"><thead><tr><th>案</th><th class="r">航空区間数（TNR出国以降）</th><th class="r">参考額がある航空区間の小計</th><th class="r">運賃が未確認の航空区間</th><th class="r">料金が未確認の陸路区間</th></tr></thead><tbody>'
            + "".join(rows) + "</tbody></table>"
            '<p class="note">「小計」は参考額が分かっている区間だけの合計で、<b>総額ではありません</b>。未確認の区間は0円ではなく、運賃を取得してから足します。ビザ（KAZA等）・滝の入場料・ザンビアの任意観光は全体予算の別の行です。</p>')


def country_guide() -> str:
    cards = []
    for name, slug, see, find in COUNTRY_GUIDE:
        cards.append(f'<a class="cg" href="../countries/{slug}.html"><b>{esc(name)}</b><span>この旅で見るもの：{esc(see)}</span>'
                     f'<span class="muted">ページで分かること：{esc(find)}</span></a>')
    return '<div class="cgs">' + "".join(cards) + "</div>"


CSS = BASE_CSS + """
:root{--sea:#e6eef3;--land:#f4f1e8;--vis:#fbe9c6;--border:#b9b4a4;--fl:#0072B2;--rd:#D55E00;--tb:#777}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--sea:#1a2530;--land:#2b2f2c;--vis:#4a4030;--border:#59605a;--fl:#56B4E9;--rd:#FF9A5C;--tb:#aaa}}
:root[data-theme="dark"]{--sea:#1a2530;--land:#2b2f2c;--vis:#4a4030;--border:#59605a;--fl:#56B4E9;--rd:#FF9A5C;--tb:#aaa}
.t{border-collapse:collapse;width:100%;margin:8px 0;font-size:.95em}.t th,.t td{border:1px solid var(--line);padding:5px 8px;text-align:left;vertical-align:top}
.t thead th{background:var(--th)}.t .r{text-align:right;white-space:nowrap}.t tr.sum{font-weight:700}
.sched td,.sched th{white-space:nowrap}
.tw{overflow-x:auto}
.seg-btn{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}.seg-btn button{padding:6px 12px;border:1px solid var(--line);border-radius:999px;background:var(--bg);color:inherit;cursor:pointer;font:inherit}
.seg-btn button[aria-pressed=true]{background:var(--accent,#0072B2);color:#fff;border-color:transparent}
.bar2{display:flex;border-radius:8px;overflow:hidden;margin:8px 0;min-height:52px;font-size:.8em}
.seg{padding:4px 6px;color:#111;display:flex;flex-direction:column;justify-content:center;min-width:0;border-right:2px solid #fff}
.seg b,.seg span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.s0{background:#d9d9d9}.s1{background:#9ed9ee}.s2{background:#b9e3a6}.s3{background:#f6d48f}.s4{background:#f3b38f}.s5{background:#d7b7ec}.s6{background:#f5a3a3}.s7{background:#cfcfcf}
.mapbox{border:1px solid var(--line);border-radius:var(--rad);overflow-x:auto;background:var(--sea)}
.mapbox svg.m{min-width:680px}
.exp td:nth-child(3){min-width:11em}
.zoom{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px;margin:8px 0}.zoom h3{margin:4px 0;font-size:1em}
svg.m{display:block;width:100%;height:auto;font-family:var(--sans)}
svg .sea{fill:var(--sea)}svg .co{fill:var(--land);stroke:var(--border);stroke-width:.6}svg .co.v{fill:var(--vis)}svg .frame{fill:none;stroke:var(--line)}
svg .lg{fill:none;stroke-width:2.6}svg .lg.fl{stroke:var(--fl);stroke-dasharray:7 5}svg .lg.rd{stroke:var(--rd)}svg .lg.tb{stroke:var(--tb);stroke-dasharray:2 4}
svg .pt text{font-size:12px;fill:var(--fg,#222);paint-order:stroke;stroke:var(--sea);stroke-width:3px}
svg .pt.air rect{fill:#fff;stroke:var(--fl);stroke-width:2.2}svg .pt.bus circle{fill:#fff;stroke:var(--rd);stroke-width:2.2}
svg .pt.town circle,svg .pt.spot circle,svg .pt.border circle{fill:#444}
svg .bd circle{stroke:#fff;stroke-width:1.5}svg .bd.fl circle{fill:var(--fl)}svg .bd.rd circle{fill:var(--rd)}svg .bd.tb circle{fill:var(--tb)}
svg .bd text{font-size:10px;font-weight:700;fill:#fff;text-anchor:middle}
.lgd{display:flex;flex-wrap:wrap;gap:6px 18px;margin:8px 0;font-size:.92em}.lgd svg{vertical-align:-3px;margin-right:5px}
.sc{display:inline-block;min-width:2.4em;text-align:center;font-weight:700;border-radius:6px;padding:1px 4px}
.sc.s10{background:#c0392b;color:#fff}.sc.s8{background:#e67e22;color:#fff}.sc.s7{background:#f1c40f;color:#111}.sc.s6{background:#bdc3c7;color:#111}.sc.na{background:transparent;border:1px dashed var(--line);font-weight:400}
.meter{display:block;height:4px;background:var(--line);border-radius:2px;margin-top:3px}.meter i{display:block;height:100%;background:#c0392b;border-radius:2px}
.phc img{max-width:200px;width:100%;height:auto;border-radius:6px;display:block;margin:4px 0}
.ph{font:inherit;padding:3px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:inherit;cursor:pointer}
.cgs{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px;margin:8px 0}
.cg{display:flex;flex-direction:column;gap:4px;padding:10px 12px;border:1px solid var(--line);border-radius:var(--rad);text-decoration:none;color:inherit}
.cg:hover{border-color:var(--fl)}.cg b{font-size:1.05em}
details{border:1px solid var(--line);border-radius:var(--rad);padding:6px 10px;margin:6px 0}details summary{cursor:pointer;font-weight:700}
@media(max-width:700px){.seg span{display:none}.t{font-size:.88em}}
"""


def _build_raw() -> str:
    data = load()
    errs = validate(data)
    if errs:
        raise ValueError("日程・区間の検証に失敗: " + "; ".join(errs))
    text = SRC.read_text(encoding="utf-8")
    geo = bm.load_topo("countries-50m.json")
    proj = bm.Laea(37.0, -24.0, (16.0, 61.0, -35.0, -16.0))
    land = land_paths(proj, geo)
    maps = "".join(f'<div class="mapbox" data-v="{v}"{"" if v == "A" else " hidden"}>{map_svg(data, v, proj, land)}</div>'
                   for v in ("A", "B1", "B2", "B3"))
    zproj = [("ジンバブエ・ザンビア・ボツワナ（拡大）", bm.Laea(25.0, -19.0, (22.8, 27.2, -20.6, -17.4)), "z1"),
             ("レソト（拡大）", bm.Laea(27.9, -29.6, (26.9, 28.9, -30.3, -29.0)), "z2")]
    zooms = "".join(
        f'<div data-v="{v}"{"" if v == "A" else " hidden"} class="zoom">'
        + "".join(f'<div><h3>{esc(t_)}</h3><div class="mapbox">{map_svg(data, v, zp, land_paths(zp, geo), cid=v + z)}</div></div>' for t_, zp, z in zproj)
        + "</div>" for v in ("A", "B1", "B2", "B3"))
    legs = "".join(f'<div class="tw" data-v="{v}"{"" if v == "A" else " hidden"}>{legs_table(data, v)}</div>' for v in ("A", "B1", "B2", "B3"))
    vbtn = "".join(f'<button type="button" data-vbtn="{v}" aria-pressed="{"true" if v == "A" else "false"}">{esc(VARIANT_NAME[v])}</button>'
                   for v in ("A", "B1", "B2", "B3"))
    pbtn = "".join(f'<button type="button" data-pbtn="{p}" aria-pressed="{"true" if p == "A" else "false"}">{esc(PLAN_NAME[p])}</button>' for p in PLANS)
    legend = ('<div class="lgd">'
              '<span><svg width="14" height="14"><rect x="2" y="2" width="10" height="10" rx="2" style="fill:#fff;stroke:var(--fl);stroke-width:2"/></svg>空港（コード）</span>'
              '<span><svg width="14" height="14"><circle cx="7" cy="7" r="4.5" style="fill:#fff;stroke:var(--rd);stroke-width:2"/></svg>バス・乗合の乗り場（町）</span>'
              '<span><svg width="34" height="10"><path d="M0 5H34" style="stroke:var(--fl);stroke-dasharray:7 5;stroke-width:3"/></svg>空路</span>'
              '<span><svg width="34" height="10"><path d="M0 5H34" style="stroke:var(--rd);stroke-width:3"/></svg>陸路（直線で例示）</span>'
              '<span><svg width="34" height="10"><path d="M0 5H34" style="stroke:var(--tb);stroke-dasharray:2 4;stroke-width:3"/></svg>手段が未定</span>'
              '<span><svg width="18" height="18"><circle cx="9" cy="9" r="8" style="fill:var(--rd)"/><text x="9" y="12.5" style="font-size:10px;fill:#fff;text-anchor:middle;font-weight:700">3</text></svg>区間番号（下の表の「地図」列）</span></div>')
    details = md_body_html(section(text, "6. 国別の詳細"))
    todo = md_block(section(text, "9. 次に確認すること（未確認の一覧）").replace("\n1. ", "\n- ").replace("\n", "\n"))
    todo = md_block(re.sub(r"^\d+\. ", "- ", section(text, "9. 次に確認すること（未確認の一覧）"), flags=re.M))
    history = md_block(re.sub(r"\]\(([\w.-]+\.md)", r"](../research/\1", section(text, "8. 過去案と比較履歴")).replace("](../research/../", "](../").replace(".md", ".html"))
    return f"""<!doctype html>
<!-- generated by scripts/build_may_plan.py from research/215-may-africa-lesotho-plan.md; do not edit -->
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>5月アフリカ周遊の全体像（レソト先／後の比較）｜2027 留学・アフリカ周遊</title>
<style>
{CSS}</style>{FONT_SIZE_JS}</head><body>
{bar("../", "maps/may-2027-plan.html")}
<main class="wrap page">
<p class="crumb"><a href="../index.html">トップ</a> ／ <a href="../areas/africa.html">アフリカ周遊（5月）</a> ／ 全体像</p>
<div class="page-top"><h1>5月アフリカ周遊の全体像</h1>
<p class="lead">2027/5/4 日本発 → 6/4 ケープタウン着の<b>34日</b>。レソトを<b>先（B）</b>に行くか<b>最後（A）</b>に行くかを比べています。日付は比較用のモデルで、航空券・宿・ツアーの予約や確定ではありません。所要時間・料金は目安で、2027年の実売は未確認です。</p></div>

<h2 id="schedule">1. 国別の大まかな日程</h2>
<div class="tw">{schedule_table(data)}</div>
<div class="seg-btn" role="group" aria-label="案の切り替え">{pbtn}</div>
{timeline_bar(data, "A")}{timeline_bar(data, "B")}
<p class="muted">日数は両端を含む暦日で、各国への入域移動を含みます。意味のない待機日・予備日は置いていません（乗継で必要な宿泊は次の国の枠の中）。</p>

<h2 id="map">2. 地図と移動（空港・バスの目安）</h2>
<div class="seg-btn" role="group" aria-label="地図の案">{vbtn}</div>
{legend}
{maps}
<p class="muted">ビクトリアの滝周辺とレソトは地点が近く重なるので、下の拡大図で番号と町を確かめてください。</p>
{zooms}
<p class="muted">陸路は町と町を結ぶ直線で、実際の道路ではありません。B1〜B3は、Bのマウン→ケープタウンの手段だけが違います。</p>
{legs}

<h2 id="experiences">3. 体験の評価（10段階）</h2>
<p>10＝必須、8＝かなり行きたい（日数等で検討）、7＝候補、6＝興味あり。<b>未評価</b>は0点・見送りではありません。写真は「写真を表示」を押したときだけ Wikimedia Commons から読み込みます（それまで外部への通信はしません）。</p>
<div class="tw">{experience_table(data)}</div>

<h2 id="cost">4. 費用の目安（A・B比較）</h2>
{cost_block(data)}

<h2 id="countries">5. 国別ページの案内（どれを見ればいいか）</h2>
<p>各国のページは、観光地・食べ物・ビザ・安全・行き方を国ごとにまとめた調査ページです。この旅で関係する部分は次のとおりです。</p>
{country_guide()}

<h2 id="details">6. 詳細（必要に応じて開く）</h2>
{details}
<details><summary>次に確認すること（未確認の一覧）</summary>{todo}</details>
<details><summary>過去案・比較履歴（削除せず保持）</summary>{history}</details>

<footer><nav class="all" id="all-pages" aria-label="全ページ">{site_nav(ROOT, OUT)}</nav><p>編集正本：<a href="../research/215-may-africa-lesotho-plan.html">5月アフリカ周遊：レソト仮採用の2ルート比較</a>。地図データ：<a href="https://www.naturalearthdata.com/" target="_blank" rel="noopener">Natural Earth</a>（パブリックドメイン）。このページは <code>scripts/build_may_plan.py</code> が自動生成します（手で編集しない）。</p></footer>
</main>
<script>
(function(){{
function grp(attr,sel){{var bs=document.querySelectorAll('button['+attr+']');bs.forEach(function(b){{b.addEventListener('click',function(){{var k=b.getAttribute(attr);
 bs.forEach(function(x){{x.setAttribute('aria-pressed',x===b?'true':'false')}});
 document.querySelectorAll(sel).forEach(function(e){{e.hidden=e.getAttribute(sel.slice(1,-1))!==k}})}})}})}}
grp('data-pbtn','[data-plan]');grp('data-vbtn','[data-v]');
document.querySelectorAll('button.ph').forEach(function(b){{b.addEventListener('click',function(){{var box=b.nextElementSibling;
 if(!box.firstChild){{var im=document.createElement('img');im.src=b.getAttribute('data-src');im.alt=b.getAttribute('data-alt');im.referrerPolicy='no-referrer';box.appendChild(im)}}
 box.hidden=!box.hidden;b.textContent=box.hidden?'写真を表示':'写真を隠す'}})}});
}})();
</script>
</body></html>
"""


def build() -> str:
    from build_html import reader_clean
    return reader_clean(_build_raw())


def main() -> int:
    text = build()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("5月周遊の全体像HTMLが古いです。`py scripts/build_may_plan.py` を実行してコミットしてください", file=sys.stderr)
            return 1
        print("PASS: may-2027-plan is current")
        return 0
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"{OUT.relative_to(ROOT).as_posix()}: {len(text.encode('utf-8')) // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
