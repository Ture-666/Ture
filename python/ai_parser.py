"""
AI 指令解析模块 - 将自然语言剪辑指令转换为结构化的剪辑操作序列
支持接入 OpenAI API 或兼容的 LLM 服务
"""

import os
import json
import re


# FFmpeg 剪辑操作定义
EDIT_OPS_SCHEMA = """
你是一个视频剪辑专家。用户会用自然语言描述剪辑需求。请将其转换为结构化的剪辑操作步骤。

可用的操作类型：
1. "cut" - 剪切片段，保留指定时间段。参数：start(秒), end(秒)
   例：{"op": "cut", "start": 0, "end": 10} 表示保留0-10秒

2. "trim_silence" - 删除静音/空白片段。参数：threshold(dB, 默认-30)
   例：{"op": "trim_silence", "threshold": -30}

3. "color_filter" - 调色/滤镜。参数：preset(滤镜名)
   可选预设：warm(暖色调), cool(冷色调), cinematic(电影感), vivid(鲜艳), vintage(复古), bw(黑白)
   例：{"op": "color_filter", "preset": "warm"}

4. "speed" - 变速处理。参数：factor(倍速, 0.5=慢放, 2.0=快放)
   例：{"op": "speed", "factor": 1.5}

5. "transition" - 添加转场。参数：type("fade"/"dissolve"/"wipe"), duration(秒)
   例：{"op": "transition", "type": "fade", "duration": 0.5}

6. "add_subtitles" - 生成并添加字幕。参数：language("zh"/"en")
   例：{"op": "add_subtitles", "language": "zh"}

7. "highlight" - 提取高光/精彩片段。参数：target_duration(目标时长秒数), keep_count(保留片段数)
   例：{"op": "highlight", "target_duration": 60, "keep_count": 5}

8. "merge" - 将当前结果与另一个操作结果合并(通常为终态,无需显式声明)

请返回纯JSON数组格式，不要包含其他文字。例如：
[{"op": "trim_silence", "threshold": -30}, {"op": "color_filter", "preset": "cinematic"}, {"op": "add_subtitles", "language": "zh"}]

如果用户的描述中没有提到具体数值，使用合理的默认值。
"""


def parse_instruction_with_llm(instruction, api_key=None, api_base=None, model="gpt-3.5-turbo"):
    """
    使用 LLM 解析用户的自然语言剪辑指令。

    返回：list of dicts，每个 dict 是一个剪辑操作步骤
    """
    try:
        from openai import OpenAI
    except ImportError:
        return _rule_based_parse(instruction)

    if not api_key:
        api_key = os.environ.get("OPENAI_API_KEY", "")
    
    if not api_key:
        return _rule_based_parse(instruction)

    client = OpenAI(
        api_key=api_key,
        base_url=api_base or os.environ.get("OPENAI_BASE_URL")
    )

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": EDIT_OPS_SCHEMA},
                {"role": "user", "content": f"用户的剪辑需求：{instruction}"}
            ],
            temperature=0.1,
            max_tokens=1000
        )

        content = response.choices[0].message.content.strip()

        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()

        ops = json.loads(content)
        if isinstance(ops, list):
            return ops
        return [ops] if isinstance(ops, dict) else []

    except Exception as e:
        print(f"LLM解析失败，回退到规则匹配: {e}")
        return _rule_based_parse(instruction)


def _rule_based_parse(instruction):
    """
    基于规则的指令解析（不依赖LLM API的备用方案）
    """
    ops = []
    text = instruction.lower()

    for _, pattern, op in RULES:
        if re.search(pattern, text):
            if op not in ops:
                ops.append(op)

    if not ops:
        ops.append({"op": "noop", "message": "未能解析出明确的剪辑操作"})

    return ops


RULES = [
    ("删除静音", r"删除.*(静音|空白|无声)|剪掉.*(静音|空白|无声)|去掉.*(静音|空白|无声)", {"op": "trim_silence", "threshold": -30}),
    ("暖色调", r"暖色|暖调|温暖|warm", {"op": "color_filter", "preset": "warm"}),
    ("冷色调", r"冷色|冷调|清冷|cool", {"op": "color_filter", "preset": "cool"}),
    ("电影感", r"电影感|cinematic|电影色调|大片", {"op": "color_filter", "preset": "cinematic"}),
    ("鲜艳", r"鲜艳|饱和|vivid|鲜艳模式", {"op": "color_filter", "preset": "vivid"}),
    ("复古", r"复古|vintage|旧电影|怀旧", {"op": "color_filter", "preset": "vintage"}),
    ("黑白", r"黑白|bw|灰度|去色", {"op": "color_filter", "preset": "bw"}),
    ("加字幕", r"(?<!\S)(字幕|subtitle|add.*sub)(?!\S)", {"op": "add_subtitles", "language": "zh"}),
    ("高光集锦", r"(?<!\S)(高光|精彩|highlight|集锦|精华)(?!\S)", {"op": "highlight", "target_duration": 60, "keep_count": 5}),
    ("慢放", r"慢放|慢动作|slow.*(motion|down)|放慢", {"op": "speed", "factor": 0.5}),
    ("快放", r"快放|加速|speed.*up|快进", {"op": "speed", "factor": 2.0}),
    ("淡入淡出", r"淡入淡出|fade|渐隐|渐现", {"op": "transition", "type": "fade", "duration": 0.5}),
    ("转场", r"转场|transition|切换效果", {"op": "transition", "type": "dissolve", "duration": 0.5}),
    ("卡点", r"卡点|节奏|beat|rhythm", {"op": "cut_to_beats"}),
    ("柔光", r"柔光|soft.*light|柔焦", {"op": "soft_filter"}),
    ("锐化", r"(?<!\S)(锐化|sharpen)(?!\S)", {"op": "sharpen"}),
]

# 裁切规则 - 匹配具体时间描述
TIME_CUT_PATTERNS = [
    (r"删除.*?前?\s*(\d+)\s*秒.*?(?:到|至|-)\s*(\d+)\s*秒", "cut_start_end"),
    (r"保留.*?(\d+)\s*秒.*?(?:到|至|-)\s*(\d+)\s*秒", "keep_start_end"),
    (r"剪掉开头.*?(\d+)\s*秒", "trim_start"),
    (r"剪掉结尾.*?(\d+)\s*秒", "trim_end"),
    (r"只保留前.*?(\d+)\s*秒", "keep_first_n"),
    (r"只保留后.*?(\d+)\s*秒", "keep_last_n"),
]


def parse_time_cuts(instruction, video_duration):
    """从指令中提取具体的裁切时间点"""
    cuts = []

    for pattern, cut_type in TIME_CUT_PATTERNS:
        match = re.search(pattern, instruction)
        if not match:
            continue

        if cut_type == "cut_start_end":
            s, e = float(match.group(1)), float(match.group(2))
            if s > e:
                s, e = e, s
            if s > 0:
                cuts.append({"type": "remove", "start": 0, "end": s})
            if e < video_duration:
                cuts.append({"type": "remove", "start": e, "end": video_duration})
        elif cut_type == "keep_start_end":
            s, e = float(match.group(1)), float(match.group(2))
            if s > e:
                s, e = e, s
            cuts.append({"type": "keep", "start": s, "end": min(e, video_duration)})
        elif cut_type == "trim_start":
            n = float(match.group(1))
            cuts.append({"type": "remove", "start": 0, "end": n})
        elif cut_type == "trim_end":
            n = float(match.group(1))
            start = max(0, video_duration - n)
            cuts.append({"type": "remove", "start": start, "end": video_duration})
        elif cut_type == "keep_first_n":
            n = float(match.group(1))
            cuts.append({"type": "keep", "start": 0, "end": min(n, video_duration)})
        elif cut_type == "keep_last_n":
            n = float(match.group(1))
            start = max(0, video_duration - n)
            cuts.append({"type": "keep", "start": start, "end": video_duration})

    return cuts
