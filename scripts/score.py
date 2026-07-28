#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Interview-Debrief · score.py
六维面试复盘评分引擎（确定性逻辑，非黑箱）。

输入：结构化 7 轮回答 JSON（由 SKILL.md 指引 Agent 从对话中抽取，或测试 harness 直接构造）。
输出：评分 JSON（六维分 + 置信度 + 四棱镜特征 + 匹配度 + 短板/追问演练/话术）。

所有分数均可在输入确定时复现；每个维度都基于可解释的文本特征。
"""
import re
import sys
import json
import argparse


# ---------------- 文本特征工具 ----------------

def _text(*parts):
    return " ".join(str(p) for p in parts if p)


def count_numbers(text):
    """统计量化词：数字 + 单位（%/万/元/人/倍…）。"""
    if not text:
        return 0
    pat = r'\d+(?:\.\d+)?\s*(?:%|％|万|元|人|个|次|倍|千|亿|年|月|天|日|小时|分|秒)?'
    return len(re.findall(pat, text))


def count_causality(text):
    """统计因果连接词（用于逻辑思维）。"""
    if not text:
        return 0
    words = ["因为", "所以", "导致", "从而", "因此", "通过", "使得", "进而",
             "结果", "最终", "由于", "故", "鉴于", "由此"]
    return sum(text.count(w) for w in words)


VAGUE_WORDS = ["很多", "一些", "大概", "若干", "部分", "较多", "少量", "相关",
               "一定", "某些", "各种", "之类的", "差不多", "还行", "挺好"]

ATTR_IN = ["我主动", "我承担", "我主导", "我反思", "我意识到", "我低估", "我疏忽",
           "我负责", "我推动", "我改进", "我解决", "我自己", "主动", "承担", "主导", "反思"]
ATTR_OUT = ["公司", "环境", "运气", "市场", "队友", "领导", "客户", "他们", "外部",
            "客观", "大环境", "同事不给力", "对方", "政策"]

PRON_I = ["我", "本人"]
PRON_WE = ["我们", "我方", "团队", "组内"]


def clamp(x, lo=0, hi=100):
    return max(lo, min(hi, x))


# ---------------- 六维评分 ----------------

def score_objective(r3, r6):
    """客观力：事实/数字/结果支撑。"""
    ans = _text(r3.get("answer", ""))
    res = _text(r3.get("result", ""))
    weak = _text(r6.get("weakest_example", ""))
    base = 55
    num = count_numbers(ans) + count_numbers(res) + count_numbers(weak)
    if num >= 2:
        base += 20
    elif num == 1:
        base += 10
    else:
        base -= 12
    vague = sum(ans.count(w) + res.count(w) for w in VAGUE_WORDS)
    base -= min(vague * 4, 20)
    if res and count_numbers(res) >= 1:
        base += 8
    return clamp(base)


def score_stress(r3):
    """抗压力：高压下能否讲清应对与转折。"""
    base = 55
    reaction = r3.get("first_reaction", "B")
    reaction_map = {"A": -15, "B": 10, "C": 0, "D": 15}
    base += reaction_map.get(reaction, 0)
    remedy = r3.get("remedy", "")
    base += 12 if remedy.strip() else -8
    res = r3.get("result", "")
    if res.strip():
        base += 8
        if count_numbers(res) >= 1:
            base += 7
    expr = r3.get("interviewer_expr", "C")
    expr_map = {"A": 3, "B": 5, "C": 0, "D": 0}  # D=无法观察，不评分
    base += expr_map.get(expr, 0)
    return clamp(base)


def score_initiative(r3, r4, r5):
    """主动权：成果责任归己/外、主动收口。"""
    focus = r4.get("question_focus", "B")
    focus_comp = {"A": 0, "B": 100, "C": 50}
    guided = {"A": 80, "B": 40, "C": 60}.get(r4.get("guided_topic", "C"), 60)
    attitude = {"A": 55, "B": 90, "C": 40}.get(r4.get("challenged_attitude", "B"), 60)
    exposed = {"A": 85, "B": 50}.get(r4.get("exposed_weakness", "A"), 60)
    remedy_comp = 85 if r4.get("remedy") or r3.get("remedy", "").strip() else 55
    pace = {"A": 85, "B": 45, "C": 65}.get(r5.get("pace_owner", "C"), 65)
    w = [0.35, 0.15, 0.20, 0.10, 0.10, 0.10]
    comps = [focus_comp.get(focus, 70), guided, attitude, exposed, remedy_comp, pace]
    score = sum(c * wi for c, wi in zip(comps, w))
    return clamp(score)


def score_clarity(r2, r5):
    """表达清晰度：结构清楚、简明、不跑题。"""
    duration = {"A": 65, "B": 85, "C": 55}.get(r2.get("duration", "B"), 75)
    main_line = 75  # 有主线即视为结构化
    interrupted = {"A": 55, "B": 85, "C": 70}.get(r2.get("interrupted", "B"), 75)
    cold = {"A": 55, "B": 85}.get(r5.get("cold_silence", "B"), 75)
    watch = {"A": 55, "B": 85, "C": 70}.get(r5.get("interviewer_watch", "B"), 75)
    w = [0.25, 0.15, 0.20, 0.20, 0.20]
    comps = [duration, main_line, interrupted, cold, watch]
    return clamp(sum(c * wi for c, wi in zip(comps, w)))


def score_logic(r2, r3, r4):
    """逻辑思维：因果完整、有分析有结论（含 R3 因果链补强）。"""
    base = 55
    base += 10 if r2.get("main_line") else 0
    causality = count_causality(r3.get("answer", "")) + count_causality(r3.get("remedy", ""))
    base += min(causality * 12, 30)
    if r4.get("exposed_weakness") == "A":
        base += 15
    return clamp(base)


def score_match(r1, resume):
    """岗位匹配度：语义判定覆盖率（设计层优化，非枚举）。

    新契约：r1 含 `keyword_match` 列表，每项形如
        {"kw": "团队管理", "verdict": "hit", "evidence": "带过8人团队，负责两条业务线"}
    verdict ∈ {hit/命中, partial/部分, miss/未命中}（支持中英文）。
    语义判定由对话中的 LLM 结合简历文本对每个 JD 关键词完成——
    这样「带过8人团队」体现「团队管理」、「主导风控重构」体现「风险预判」
    等任意同义/近义表述都能被正确识别，无需任何硬编码同义词表。

    无 `keyword_match` 时回退到字面子串匹配（兼容旧数据 / 测试）。
    """
    keywords = [k for k in r1.get("keywords", []) if k]
    # 注：hard_requirement 是「硬性指标描述」，性质不同于能力关键词，
    # 不参与覆盖率分母，避免长句系统性拉低匹配度且无法在语义判定中命中。
    if not keywords:
        return clamp(60), 0.0, [], [], []

    km = r1.get("keyword_match") or []
    if km:
        verdict_w = {"hit": 1.0, "命中": 1.0,
                     "partial": 0.5, "部分": 0.5,
                     "miss": 0.0, "未命中": 0.0}
        matched, gaps, weighted = [], [], 0.0
        for item in km:
            kw = item.get("kw", "")
            w = verdict_w.get((item.get("verdict") or "miss"), 0.0)
            weighted += w
            (matched if w >= 1.0 else gaps).append(kw)
        coverage = weighted / len(keywords)
        score = 40 + coverage * 55
        return clamp(score), coverage, matched, gaps, km

    # 回退：字面子串匹配
    res_low = (resume or "").lower()
    matched = [k for k in keywords if k.lower() in res_low]
    gaps = [k for k in keywords if k.lower() not in res_low]
    coverage = len(matched) / len(keywords)
    score = 40 + coverage * 55
    return clamp(score), coverage, matched, gaps, []


# ---------------- 置信度 / 四棱镜 / 级别 ----------------

def infer_level(resume_years, resume):
    if isinstance(resume_years, int):
        yrs = resume_years
    else:
        yrs = None
        if resume:
            nums = re.findall(r"(\d+)\s*年", resume)
            if nums:
                try:
                    yrs = max(int(n) for n in nums)
                except ValueError:
                    yrs = None
    if yrs is None:
        return "资深", "未提供工作年限，按资深推测"
    if yrs < 3:
        return "初级", f"基于工作年限推算，约 {yrs} 年"
    if yrs <= 8:
        return "资深", f"基于工作年限推算，约 {yrs} 年"
    return "管理", f"基于工作年限推算，约 {yrs} 年"


def compute_confidence(unknown_count, r6, hollow):
    reasons = []
    if unknown_count >= 2:
        return "低", f"回忆模糊率较高（{unknown_count} 次「不知道/记不清」），报告可信度下降。"
    src = r6.get("data_source")
    if hollow:
        return "低", "关键描述缺乏可验证数据支撑（叙事空洞），置信度低。"
    if src == "A":
        return "高", "数据来源为精确统计，且回忆清晰，置信度高。"
    if src == "B":
        return "中", "数据多为估算，建议复盘时补充精确来源以提升可信度。"
    return "中", "数据校验信息不足，置信度中等。"


def compute_prism(r3, r4, r5, texts):
    num = count_numbers(_text(r3.get("answer", ""), r3.get("result", "")))
    attr_in = sum(texts.count(w) for w in ATTR_IN)
    attr_out = sum(texts.count(w) for w in ATTR_OUT)
    i_cnt = sum(texts.count(w) for w in PRON_I)
    we_cnt = sum(texts.count(w) for w in PRON_WE)
    direction = "内归因" if attr_in >= attr_out else ("外归因" if attr_out > 0 else "均衡")
    if we_cnt > 0 and i_cnt == 0:
        subject = "偏「我们」"
    elif i_cnt > we_cnt:
        subject = "偏「我」"
    else:
        subject = "均衡"
    return {
        "granularity": num,
        "attribution": direction,
        "subject": subject,
    }


# ---------------- 短板 / 追问演练 / 话术 ----------------

DIM_ORDER = ["objective", "stress", "initiative", "clarity", "logic", "match"]

DIM_DESC = {
    "objective": "考察你描述经历时，是否有具体事实、数字和结果支撑，而非空泛概括。",
    "stress": "考察你在高压或被挑战情境下，能否讲清自己的应对动作与转折。",
    "initiative": "考察你倾向把成果与责任归给自己还是外界，以及是否主动收口。",
    "clarity": "考察你的回答是否结构清楚、简明，不绕弯、不跑题。",
    "logic": "考察你的叙述是否因果完整、有分析有结论，而非逻辑跳跃。",
    "match": "考察你的简历背景与该岗位 JD 要求之间的覆盖与缺口。",
}

DRILL_TEMPLATES = {
    "objective": [
        "现场口述一个项目时，先抛 1 个精确数字（如提升 X%、涉及 Y 万元），再用动作支撑。",
        "被追问「数据怎么来的」时，备好 1 个精确来源（系统日志/数据库口径），不要说「大概」。",
        "把「优化流程」改成「把周报改成看板，漏看率从 5% 降到 0」这类可验证表述。",
    ],
    "stress": [
        "用「困境→动作→结果」三拍复述那次高压经历，重点讲你做了什么、带来了什么。",
        "被当众质疑时，先稳住再给事实，避免「当时很慌」这类削弱可信度的开场。",
        "准备一个「被挑战后反转」的 30 秒故事，结尾落到你主导的补救动作上。",
    ],
    "initiative": [
        "结尾主动抛一个与岗位痛点相关的问题（如「当前最大瓶颈是什么」），别只问薪酬。",
        "描述成果时把主语切回「我」：用「我主导/我推动」替代「我们做了」。",
        "主动暴露 1 个真实短板并附改进动作，比回避质疑更显担当。",
    ],
    "clarity": [
        "练习「结论先行」：开场一句结论，再展开论据，避免铺垫过长被面试官打断。",
        "自我介绍压缩到 1-3 分钟，主线只讲一条（项目线/能力线/动机线），不要混着说。",
        "出现冷场时准备一个过渡句，主动把话题拉回你的核心卖点。",
    ],
    "logic": [
        "叙述用「因为…所以…」显式因果链，避免跳跃，让面试官跟得上你的推理。",
        "被问策略时，按「问题→分析→方案→结果」四步作答，不要只给结论。",
        "暴露短板时补一句「我当时怎么分析、后来怎么改」，展示复盘与逻辑。",
    ],
    "match": [
        "把简历里与 JD 关键词对应的经历点出来，让面试官一眼看到匹配。",
        "针对最薄弱的能力关键词，补一个相关项目或学习经历作为缺口填补。",
        "主动提问时引用 JD 里的硬性指标，证明你认真研读过岗位要求。",
    ],
}


def build_feedback(dims, flags):
    # 短板：分数最低且 < 75 的维度
    low = sorted(dims.items(), key=lambda kv: kv[1])[0]
    lowest_key = low[0]
    shortboard_map = {
        "objective": "你的回答事实与数据支撑偏弱，面试官易怀疑实战真实性。",
        "stress": "高压情境下你的应对讲述不够清晰，容易显得被动。",
        "initiative": "你把成果更多归于外部或被动接招，主动性信号偏弱。",
        "clarity": "表达偏长或结构不清，存在被中途打断、冷场的风险。",
        "logic": "叙述因果链不完整，易被追问「为什么」时卡住。",
        "match": "简历与 JD 的覆盖存在缺口，匹配度有待补强。",
    }
    shortboard = shortboard_map.get(lowest_key, "整体较均衡，无明显短板。")
    if "学生思维" in flags:
        shortboard += "（注意：你最后主动问了薪酬/成长类问题，被标记为「学生思维」）"
    drills = DRILL_TEMPLATES.get(lowest_key, DRILL_TEMPLATES["objective"])
    tip = "练「结论先行 + STAR + 数据」：开场一句结论，再用数字与动作支撑，收尾回扣 JD 关键词。"
    return shortboard, drills, tip


# ---------------- 主流程 ----------------

def run(data):
    r1 = data.get("r1", {}) or {}
    r2 = data.get("r2", {}) or {}
    r3 = data.get("r3", {}) or {}
    r4 = data.get("r4", {}) or {}
    r5 = data.get("r5", {}) or {}
    r6 = data.get("r6", {}) or {}
    resume = data.get("resume", "")
    unknown_count = int(data.get("unknown_count", 0) or 0)

    # 叙事空洞判定
    hollow = False
    if r6.get("has_data") is False:
        hollow = True
    elif not r6.get("data_source") and count_numbers(r3.get("answer", "")) == 0:
        hollow = True

    dims = {
        "objective": score_objective(r3, r6),
        "stress": score_stress(r3),
        "initiative": score_initiative(r3, r4, r5),
        "clarity": score_clarity(r2, r5),
        "logic": score_logic(r2, r3, r4),
    }
    match_score, coverage, matched, gaps, km = score_match(r1, resume)
    dims["match"] = match_score

    # 修正系数
    flags = []
    coeff = 1.0
    if r1.get("fuzzy"):
        coeff *= 0.7
        flags.append("岗位模糊")
    if hollow:
        coeff *= 0.8
        flags.append("叙事空洞")
    if r4.get("question_focus") == "C":
        flags.append("学生思维")
    if r1.get("keywords_conflict"):
        flags.append("岗位信息矛盾")
    dims = {k: clamp(round(v * coeff)) for k, v in dims.items()}

    level_raw, level_note = infer_level(data.get("resume_years"), resume)
    confidence, conf_reason = compute_confidence(unknown_count, r6, hollow)

    texts = _text(r2.get("interrupted_what", ""), r3.get("answer", ""),
                  r3.get("remedy", ""), r3.get("result", ""), r4.get("question_wording", ""))
    prism = compute_prism(r3, r4, r5, texts)

    shortboard, drills, tip = build_feedback(dims, flags)

    return {
        "level_raw": level_raw,
        "level": f"{level_raw}（{level_note}）",
        "confidence": confidence,
        "confidence_reason": conf_reason,
        "dims": {k: {"score": dims[k], "desc": DIM_DESC[k]} for k in DIM_DESC},
        "weights": {"objective": 20, "stress": 20, "initiative": 20,
                    "clarity": 15, "logic": 15, "match": 10},
        "match": {
            "coverage": round(coverage, 2),
            "matched": matched,
            "gaps": gaps,
            "details": km,
        },
        "prism": prism,
        "flags": flags,
        "shortboard": shortboard,
        "drills": drills,
        "tip": tip,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", help="输入 JSON 文件路径（缺省读 stdin）")
    ap.add_argument("--output", help="输出 JSON 文件路径（缺省写 stdout）")
    args = ap.parse_args()

    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = json.load(sys.stdin)

    result = run(data)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
