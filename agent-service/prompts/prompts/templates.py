def build_user_prompt(transcript_part1, transcript_part2, transcript_part3, image_description=None):
    img_info = image_description if image_description else "无图片，请根据转写内容推断"
    return f"""
【考生口语转写】
第1部分（个人陈述 - 图片描述与发挥）：
{transcript_part1}

第2部分（后续讨论）：
{transcript_part2}

第3部分（综合讨论）：
{transcript_part3}

【视觉刺激图片描述】
{img_info}

【评分任务】
请严格按照IB中文B SL口语评分标准，对该考生进行评分。
注意各准则的适用范围：
- A（语言）：基于第1、2、3部分整体表现评分。
- B1（讯息 - 视觉启发材料）：只基于第1部分（图片描述与发挥）评分。
- B2（讯息 - 对话）：基于第2部分和第3部分的对话内容评分，只看考生回答，不看考官提问。
- C（互动交流技能 - 沟通交流）：基于第2部分和第3部分的互动交流表现评分，只看考生回答，不看考官提问。
输出必须为以下JSON格式，不要包含其他文字：
{{
    "A": {{ "score": 整数, "comment": "中文评语" }},
    "B1": {{ "score": 整数, "comment": "中文评语" }},
    "B2": {{ "score": 整数, "comment": "中文评语" }},
    "C": {{ "score": 整数, "comment": "中文评语" }},
    "overall_score": 整数,
    "overall_comment": "综合评判"
}}
"""