#!/usr/bin/env python3
# -*-coding: utf-8 -*-
"""
Interview-Debrief · report.py
读取 score.py 输出的评分 JSON，填充 HTML 模板，写出 .html 报告文件。
无 Base64 / 无 CDN：纯本地文件 + 内联 SVG 雷达图。
"""
import os
import sys
import json
import argparse
from datetime import datetime

DIM_ORDER = ["objective", "stress", "initiative", "clarity", "logic", "match"]
DIM_LABEL = {
    "objective": "客观力", "stress": "抗压力", "initiative": "主动权",
    "clarity": "表达清晰度", "logic": "逻辑思维", "match": "岗位匹配度",
}

DISCLAIMER = ("本结果仅基于你的自述生成，仅供参考，不构成任何面试通过或不通过的判定；"
              "面试实际表现以面试官评估为准。")
BLESSING = "祝你面试顺利！"


def build_radar(dims):
    cx, cy, R = 160, 160, 120
    n = len(DIM_ORDER)
    pts = []
    for i, k in enumerate(DIM_ORDER):
        ang = (-90 + i * (360 / n)) * 3.14159265 / 180
        val = dims[k]["score"] / 100.0
        r = max(4, val * R)
        x = cx + r * __import__("math").cos(ang)
        y = cy + r * __import__("math").sin(ang)
        pts.append((x, y))
    # 网格环
    rings = ""
    for ring in (0.25, 0.5, 0.75, 1.0):
        rp = []
        for i in range(n):
            ang = (-90 + i * (360 / n)) * 3.14159265 / 180
            rp.append(f"{cx + ring*R*__import__('math').cos(ang):.1f},{cy + ring*R*__import__('math').sin(ang):.1f}")
        rings += f'<polygon points="{" ".join(rp)}" fill="none" stroke="#e5e7eb" stroke-width="1"/>'
    # 轴线 + 标签
    axes = ""
    for i, k in enumerate(DIM_ORDER):
        ang = (-90 + i * (360 / n)) * 3.14159265 / 180
        ex = cx + R * __import__("math").cos(ang)
        ey = cy + R * __import__("math").sin(ang)
        lx = cx + (R + 22) * __import__("math").cos(ang)
        ly = cy + (R + 22) * __import__("math").sin(ang)
        anchor = "middle"
        axes += f'<line x1="{cx}" y1="{cy}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="#e5e7eb" stroke-width="1"/>'
        axes += f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="12" fill="#1f2329" text-anchor="{anchor}">{DIM_LABEL[k]}</text>'
    # 数据多边形
    data_pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    data_poly = f'<polygon points="{data_pts}" fill="rgba(37,99,235,0.25)" stroke="#2563eb" stroke-width="2"/>'
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="#2563eb"/>' for x, y in pts)
    svg = (f'<svg width="320" height="320" viewBox="0 0 320 320" role="img" aria-label="六维雷达图">'
           f'{rings}{axes}{data_poly}{dots}</svg>')
    return svg


def build_bars(dims):
    rows = []
    for k in DIM_ORDER:
        v = dims[k]["score"]
        desc = dims[k]["desc"]
        rows.append(
            f'<div class="bar-row">'
            f'<div class="bar-head"><span>{DIM_LABEL[k]}</span><span class="v">{v}</span></div>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{v}%"></div></div>'
            f'<div class="bar-desc">{desc}</div>'
            f'</div>'
        )
    return "\n".join(rows)


def build_drills(drills):
    out = []
    for i, d in enumerate(drills, 1):
        out.append(f'<div class="drill"><b>{i}.</b> {d}</div>')
    return "\n".join(out)


def build_match(match):
    cov = int(match.get("coverage", 0) * 100)
    matched = match.get("matched", [])
    gaps = match.get("gaps", [])
    details = match.get("details", [])
    label = {"hit": "命中", "命中": "命中", "partial": "部分", "部分": "部分",
             "miss": "未命中", "未命中": "未命中"}
    cls = {"hit": "ok", "命中": "ok", "partial": "warn", "部分": "warn",
           "miss": "gap", "未命中": "gap"}
    parts = [f'<p>JD 关键词覆盖率：<b>{cov}%</b></p>']
    if details:
        rows = []
        for d in details:
            v = label.get(d.get("verdict", "miss"), "未命中")
            c = cls.get(d.get("verdict", "miss"), "gap")
            ev = d.get("evidence", "")
            rows.append(f'<p class="{c}">· {d.get("kw", "")}：{v}'
                        + (f'（证据：{ev}）' if ev else '') + '</p>')
        parts.append('<div class="match-details">' + "\n".join(rows) + '</div>')
    else:
        if matched:
            parts.append('<p>匹配点：<span class="ok">' + "、".join(matched) + "</span></p>")
        if gaps:
            parts.append('<p>缺口：<span class="gap">' + "、".join(gaps) + "</span></p>")
        else:
            parts.append('<p class="ok">覆盖良好，无明显缺口。</p>')
    return "\n".join(parts)


def build_flags(flags):
    if not flags:
        return ""
    spans = "".join(f"<span>{f}</span>" for f in flags)
    return (f'<div class="card" style="margin-top:18px">'
            f'<h2>🏷️ 标记</h2><div class="flags">{spans}</div></div>')


def render_markdown(score, candidate):
    """渲染 Markdown 文字版报告（对话流即时呈现用）。"""
    dims = score["dims"]
    level = score.get("level", "")
    conf = score.get("confidence", "")
    lines = []
    lines.append("# 面试复盘报告")
    lines.append("")
    lines.append(f"> 候选人代号：{candidate}　|　岗位级别：{level}　|　置信度：{conf}")
    lines.append("")
    lines.append(f"⚠️ **声明**：{DISCLAIMER}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 📊 六维能力评估（满分 100，仅代表复盘表达质量）")
    lines.append("")
    lines.append("| 维度 | 分数 | 考察说明 |")
    lines.append("| :--- | :---: | :--- |")
    for k in DIM_ORDER:
        v = dims[k]["score"]
        desc = dims[k]["desc"]
        lines.append(f"| {DIM_LABEL[k]} | **{v}** | {desc} |")
    lines.append("")
    lines.append("*六维雷达图见 HTML 版报告。*")
    lines.append("")

    # 岗位匹配度分析
    match = score.get("match", {})
    cov = int(match.get("coverage", 0) * 100)
    details = match.get("details", [])
    label = {"hit": "命中", "命中": "命中", "partial": "部分", "部分": "部分",
             "miss": "未命中", "未命中": "未命中"}
    lines.append("### 岗位匹配度分析")
    lines.append("")
    lines.append(f"JD 关键词覆盖率：**{cov}%**")
    if details:
        for d in details:
            v = label.get(d.get("verdict", "miss"), "未命中")
            ev = d.get("evidence", "")
            lines.append(f"- {d.get('kw', '')}：{v}" + (f"（证据：{ev}）" if ev else ""))
    else:
        matched = match.get("matched", [])
        gaps = match.get("gaps", [])
        if matched:
            lines.append(f"匹配点：{', '.join(matched)}")
        if gaps:
            lines.append(f"缺口：{', '.join(gaps)}")
    lines.append("")

    # 标记
    flags = score.get("flags", [])
    if flags:
        lines.append("### 🏷️ 标记")
        lines.append("")
        lines.append("、".join(flags))
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 🔍 核心短板（面试官视角）")
    lines.append("")
    lines.append(score.get("shortboard", ""))
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 🔪 二面追问演练（基于最薄弱维度）")
    lines.append("")
    for i, d in enumerate(score.get("drills", []), 1):
        lines.append(f"{i}. {d}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 💡 破局话术方向")
    lines.append("")
    lines.append(score.get("tip", ""))
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## ⚠️ 免责声明")
    lines.append("")
    lines.append(DISCLAIMER)
    lines.append("")
    lines.append(BLESSING)
    lines.append("")
    return "\n".join(lines)


def render(score, candidate, out_path, template_path):
    dims = score["dims"]
    bars = build_bars(dims)
    radar = build_radar(dims)
    drills = build_drills(score.get("drills", []))
    match_block = build_match(score.get("match", {}))
    flags_block = build_flags(score.get("flags", []))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    with open(template_path, "r", encoding="utf-8") as f:
        tpl = f.read()

    repl = {
        "{{title}}": "面试复盘报告",
        "{{candidate}}": candidate,
        "{{level}}": score.get("level", ""),
        "{{confidence}}": score.get("confidence", ""),
        "{{confidence_reason}}": score.get("confidence_reason", ""),
        "{{date}}": now,
        "{{radar_svg}}": radar,
        "{{bars}}": bars,
        "{{shortboard}}": score.get("shortboard", ""),
        "{{drills_list}}": drills,
        "{{tip}}": score.get("tip", ""),
        "{{match_block}}": match_block,
        "{{flags_block}}": flags_block,
        "{{disclaimer}}": DISCLAIMER,
        "{{blessing}}": BLESSING,
    }
    html = tpl
    for k, v in repl.items():
        html = html.replace(k, str(v))

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    return out_path


def main():
    ap = argparse.ArgumentParser()
    here = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument("--score", required=True, help="score.py 输出的 JSON")
    ap.add_argument("--output", help="html 模式必填；markdown 模式可选（不填则输出到 stdout）")
    ap.add_argument("--format", choices=["html", "markdown"], default="html", help="输出格式")
    ap.add_argument("--candidate", default="用户")
    ap.add_argument("--template", default=os.path.join(here, "..", "assets", "report_template.html"))
    args = ap.parse_args()

    with open(args.score, "r", encoding="utf-8") as f:
        score = json.load(f)

    if args.format == "markdown":
        md = render_markdown(score, args.candidate)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(md)
            print(f"markdown report written: {args.output}")
        else:
            print(md)
    else:
        if not args.output:
            ap.error("--output 在 html 模式下必填")
        out = render(score, args.candidate, args.output, args.template)
        print(f"report written: {out}")


if __name__ == "__main__":
    main()
