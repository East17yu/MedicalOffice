
import re
from typing import List, Dict, Any, Optional

from config import USE_LLM_PARSE
from llm_extractor import parse_all_with_llm as llm_parse_all


def parse_vital_signs(text: str) -> Dict[str, str]:
    
    vital = {}
    t_match = re.search(r'T\s*([\d.]+)[℃°]', text)
    p_match = re.search(r'P\s*([\d.]+)\s*次/分', text)
    r_match = re.search(r'R\s*([\d.]+)\s*次/分', text)
    bp_match = re.search(r'BP\s*(\d+)/(\d+)\s*mmHg', text)
    spo2_match = re.search(r'SpO2\s*([\d.]+)%', text)

    if t_match: vital['体温'] = t_match.group(1) + '℃'
    if p_match: vital['脉搏'] = p_match.group(1) + '次/分'
    if r_match: vital['呼吸'] = r_match.group(1) + '次/分'
    if bp_match: vital['血压'] = bp_match.group(1) + '/' + bp_match.group(2) + 'mmHg'
    if spo2_match: vital['血氧'] = spo2_match.group(1) + '%'
    return vital


def parse_lab_results(text: str) -> List[Dict[str, str]]:
   
    results = []
    lines = text.split('\n')
    for line in lines:
        line = line.strip()
        if not line or line.startswith('**'):
            continue
        match = re.match(r'^(.+?)[：:]\s*(.+)$', line)
        if match:
            name = match.group(1).strip()
            value = match.group(2).strip()
            results.append({'name': name, 'value': value})
    return results


def parse_medications(text: str) -> List[Dict[str, str]]:
  
    meds = []
    for line in text.split('\n'):
        line = line.strip()
        if not line or line.startswith('**') or line.startswith('#'):
            continue
        match = re.match(r'[-–]\s*(.+?)(?:\s+(\d+mg|\d+g|\d+ml|\d+片))?(?:\s+(口服|静脉滴注|肌注|外用|舌下含服))?(?:\s+(每日\d+次|每晚\d+次|qd|bid|tid|qid))?', line)
        if match:
            med = {
                'name': match.group(1).strip() if match.group(1) else '',
                'dosage': match.group(2) if match.group(2) else '',
                'route': match.group(3) if match.group(3) else '',
                'frequency': match.group(4) if match.group(4) else ''
            }
            if not med['dosage'] and not med['route']:
                detail_match = re.match(r'(.+?)\s+(\S+)\s+(\S+)', line.lstrip('-').strip())
                if detail_match:
                    med['name'] = detail_match.group(1)
                    med['dosage'] = detail_match.group(2)
                    med['frequency'] = detail_match.group(3)
            meds.append(med)
    return meds


def parse_diagnoses(text: str) -> List[Dict[str, str]]:
 
    diagnoses = []
    current_diagnosis = {}
    for line in text.split('\n'):
        line = line.strip()
        if not line:
            continue
        diag_match = re.match(r'^(\d+)\.\s*(.+)$', line)
        if diag_match:
            if current_diagnosis:
                diagnoses.append(current_diagnosis)
            current_diagnosis = {'name': diag_match.group(2).strip(), 'index': diag_match.group(1)}
        elif current_diagnosis:
            icd_match = re.match(r'ICD编码[：:]\s*(\S+)', line)
            if icd_match:
                current_diagnosis['icd'] = icd_match.group(1)
            type_match = re.match(r'诊断类型[：:]\s*(.+)$', line)
            if type_match:
                current_diagnosis['type'] = type_match.group(1)

    if current_diagnosis:
        diagnoses.append(current_diagnosis)
    return diagnoses


def parse_patient_info(text: str) -> Dict[str, str]:
  
    info = {}
    for line in text.split('\n'):
        line = line.strip()
        if not line:
            continue
        match = re.match(r'^(.+?)[：:]\s*(.+)$', line)
        if match:
            key = match.group(1).strip()
            value = match.group(2).strip()
            info[key] = value
    return info


def split_record_sections(record_text: str) -> Dict[str, str]:
 
    sections = {}
    pattern = r'\*\*(.+?)\*\*'
    parts = re.split(pattern, record_text)

    current_section = 'header'
    sections[current_section] = ''

    for i, part in enumerate(parts):
        part = part.strip()
        if not part:
            continue
        if i % 2 == 0:
            if current_section:
                sections[current_section] = (sections.get(current_section, '') + '\n' + part).strip()
        else:
            current_section = part.strip()
            sections[current_section] = ''

    return sections


def parse_record_type(title: str) -> str:
   
    if '门诊' in title:
        return '门诊病历'
    elif '住院' in title:
        return '住院病历'
    elif '急诊' in title:
        return '急诊病历'
    return '其他'


def parse_all_records_rule(filepath: str) -> List[Dict[str, Any]]:
    
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    raw_records = re.split(r'\n---+\n', content)
    records = []

    for raw in raw_records:
        raw = raw.strip()
        if not raw:
            continue

        record = {}

        title_match = re.search(r'^#\s*(.+)$', raw, re.MULTILINE)
        if title_match:
            record['title'] = title_match.group(1).strip()
            record['type'] = parse_record_type(record['title'])
        else:
            record['title'] = '未知病历'
            record['type'] = '未知'

        sections = split_record_sections(raw)
        record['sections'] = {}

        for section_name, section_content in sections.items():
            if not section_content or section_content == raw:
                continue

            if section_name == '患者基本信息':
                record['patient_info'] = parse_patient_info(section_content)
            elif section_name == '体格检查':
                record['vital_signs'] = parse_vital_signs(section_content)
                record['sections'][section_name] = section_content
            elif section_name == '诊断' or section_name == '初步诊断':
                record['diagnoses'] = parse_diagnoses(section_content)
                record['sections'][section_name] = section_content
            elif section_name == '治疗方案' or section_name == '处理':
                record['medications'] = parse_medications(section_content)
                record['sections'][section_name] = section_content
            elif section_name == '辅助检查':
                record['lab_results'] = section_content
                record['sections'][section_name] = section_content
            else:
                record['sections'][section_name] = section_content

        if 'patient_info' in record:
            info = record['patient_info']
            record['name'] = info.get('姓名', '未知')
            record['gender'] = info.get('性别', '未知')
            record['age'] = info.get('年龄', '未知')

        records.append(record)

    return records


def parse_all_records(filepath: str) -> List[Dict[str, Any]]:
  
    if USE_LLM_PARSE:
        print("  使用 LLM (Qwen-turbo) 进行病历解析...")
        records = llm_parse_all(filepath)
        if records and any(r.get('name', '未知') != '未知' or r.get('diagnoses') for r in records):
            print(f"  LLM 解析完成，共 {len(records)} 条记录")
            return records
        print("  LLM 解析结果为空，回退到规则解析...")

    return parse_all_records_rule(filepath)


def get_statistics(records: List[Dict[str, Any]]) -> Dict[str, Any]:

    stats = {
        'total': len(records),
        'types': {},
        'genders': {},
        'age_groups': {'0-18': 0, '19-40': 0, '41-60': 0, '61-80': 0, '80+': 0},
        'common_diagnoses': [],
        'common_symptoms': [],
    }
    
    all_diagnoses = []
    all_symptoms = []
    
    for record in records:
      
        rtype = record.get('type', '未知')
        stats['types'][rtype] = stats['types'].get(rtype, 0) + 1
        
        gender = record.get('gender', '未知')
        stats['genders'][gender] = stats['genders'].get(gender, 0) + 1
        
        age_str = record.get('age', '')
        age_num = 0
        if '岁' in str(age_str):
            try:
                age_num = int(re.search(r'(\d+)', str(age_str)).group(1))
            except:
                pass
        if age_num > 0:
            if age_num <= 18: stats['age_groups']['0-18'] += 1
            elif age_num <= 40: stats['age_groups']['19-40'] += 1
            elif age_num <= 60: stats['age_groups']['41-60'] += 1
            elif age_num <= 80: stats['age_groups']['61-80'] += 1
            else: stats['age_groups']['80+'] += 1
        
        for diag in record.get('diagnoses', []):
            all_diagnoses.append(diag.get('name', ''))
    
    from collections import Counter
    stats['common_diagnoses'] = Counter(all_diagnoses).most_common(10)
    
    return stats



