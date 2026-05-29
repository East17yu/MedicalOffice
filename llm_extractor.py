
import json
import re
from typing import List, Dict, Any
from http import HTTPStatus
import dashscope
from dashscope import Generation

from config import DASHSCOPE_API_KEY, LLM_MODEL, LLM_TEMPERATURE, LLM_MAX_TOKENS

dashscope.api_key = DASHSCOPE_API_KEY



MEDICAL_RECORD_SYSTEM_PROMPT = """你是一位专业的医疗病历结构化提取专家。你的任务是从病历文本中提取结构化信息，并严格按照 JSON 格式输出。

## 提取规则
1. 仔细阅读病历文本，提取所有可见的信息
2. 如果某字段在文本中未提及，使用空字符串 "" 代替
3. 诊断列表(diagnoses)中，每个诊断必须包含：序号(index)、名称(name)、ICD编码(icd)、类型(type，如"主要诊断"/"次要诊断")
4. 药物列表(medications)中，每项药物必须包含：名称(name)、剂量(dosage)、用法(route)、频次(frequency)
5. 生命体征(vital_signs)用字典表示，键为体征名称，值为测量结果
6. 所有输出必须是合法的 JSON，不要包含任何额外解释文字
7. 保留原始文本中出现的所有数值和单位"""

MEDICAL_RECORD_EXTRACT_PROMPT = """请从以下病历文本中提取结构化数据：

```
{record_text}
```

## 输出 JSON 结构
```json
{{
  "title": "病历标题（从#开头行提取）",
  "type": "病历类型（门诊病历/住院病历/急诊病历/其他）",
  "patient_info": {{
    "姓名": "",
    "性别": "",
    "年龄": "",
    "就诊日期": "",
    "病历号": "",
    "科室": "",
    "其他字段": ""
  }},
  "vital_signs": {{
    "体温": "",
    "脉搏": "",
    "呼吸": "",
    "血压": "",
    "血氧": ""
  }},
  "diagnoses": [
    {{
      "index": "1",
      "name": "诊断名称",
      "icd": "ICD编码",
      "type": "主要诊断/次要诊断"
    }}
  ],
  "medications": [
    {{
      "name": "药物名称",
      "dosage": "剂量",
      "route": "口服/静脉滴注/肌注等",
      "frequency": "频次"
    }}
  ],
  "sections": {{
    "主诉": "",
    "现病史": "",
    "既往史": "",
    "个人史": "",
    "家族史": "",
    "过敏史": "",
    "体格检查": "",
    "辅助检查": "",
    "诊断": "",
    "治疗方案": "",
    "处理": "",
    "治疗经过": "",
    "出院情况": "",
    "出院医嘱": "",
    "医嘱": "",
    "随访建议": "",
    "注意事项": "",
    "其他": ""
  }}
}}

请只输出 JSON，不要包含任何其他内容。"""


def call_qwen(prompt: str, system_prompt: str = None) -> str:
 
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    response = Generation.call(
        model=LLM_MODEL,
        messages=messages,
        temperature=LLM_TEMPERATURE,
        max_tokens=LLM_MAX_TOKENS,
        result_format="message"
    )

    if response.status_code == HTTPStatus.OK:
        content = response.output.choices[0].message.content
        return content.strip()
    else:
        print(f"API 调用失败: code={response.status_code}, message={response.message}")
        return ""



def extract_json_from_response(text: str) -> Dict:
    if not text:
        return {}

    # 尝试提取 ```json ... ``` 代码块
    json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', text, re.DOTALL)
    if json_match:
        json_str = json_match.group(1)
    else:
        # 尝试直接找到第一个 { 和最后一个 }
        start = text.find('{')
        end = text.rfind('}')
        if start != -1 and end != -1 and end > start:
            json_str = text[start:end + 1]
        else:
            print(f"未找到 JSON 结构，原始响应: {text[:200]}")
            return {}

    return json.loads(json_str)
    


def extract_single_record(record_text: str) -> Dict[str, Any]:
    
    prompt = MEDICAL_RECORD_EXTRACT_PROMPT.format(record_text=record_text)

    response_text = call_qwen(prompt, system_prompt=MEDICAL_RECORD_SYSTEM_PROMPT)

    result = extract_json_from_response(response_text)

    if result.get('patient_info'):
        info = result['patient_info']
        result['name'] = info.get('姓名', '未知')
        result['gender'] = info.get('性别', '未知')
        result['age'] = info.get('年龄', '未知')

    return result


def parse_all_with_llm(filepath: str) -> List[Dict[str, Any]]:
   
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    raw_records = re.split(r'\n---+\n', content)
    records = []

    for i, raw in enumerate(raw_records):
        raw = raw.strip()
        if not raw:
            continue

        print(f"  正在解析第 {i + 1}/{len(raw_records)} 条病历...")
        record = extract_single_record(raw)

        if not record or not record.get('title'):
            # 如果 LLM 提取失败，使用标题回退
            print(f"  第 {i + 1} 条病历 LLM 提取结果为空，使用标题回退")
            title_match = re.search(r'^#\s*(.+)$', raw, re.MULTILINE)
            record = record or {}
            record['title'] = title_match.group(1).strip() if title_match else f'病历{i + 1}'
            if '门诊' in record.get('title', ''):
                record['type'] = '门诊病历'
            elif '住院' in record.get('title', ''):
                record['type'] = '住院病历'
            elif '急诊' in record.get('title', ''):
                record['type'] = '急诊病历'
            else:
                record['type'] = '其他'

        records.append(record)

    return records


