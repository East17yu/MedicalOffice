
import json
import os
import sys
import threading

_app_dir = os.path.dirname(os.path.abspath(__file__))
if _app_dir not in sys.path:
    sys.path.insert(0, _app_dir)
os.chdir(_app_dir)

from flask import Flask, render_template, jsonify, request, send_from_directory

from parser import parse_all_records, get_statistics
from config import USE_LLM_PARSE, LLM_MODEL

app = Flask(__name__)

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
os.makedirs(UPLOAD_DIR, exist_ok=True)

_records_cache = None
_stats_cache = None
_data_file = None
_parsing = False
_parse_error = None


def load_records(filepath=None, force=False):
    global _records_cache, _stats_cache, _data_file
    if filepath is not None:
        _data_file = filepath
    elif _data_file is None:
        files = [f for f in os.listdir(UPLOAD_DIR) if f.endswith('.txt')]
        if files:
            files.sort(key=lambda f: os.path.getmtime(os.path.join(UPLOAD_DIR, f)), reverse=True)
            _data_file = os.path.join(UPLOAD_DIR, files[0])
    if _records_cache is None or force:
        if _data_file is None or not os.path.exists(_data_file):
            return [], {}
        _records_cache = parse_all_records(_data_file)
        _stats_cache = get_statistics(_records_cache)
    return _records_cache, _stats_cache


@app.route('/')
def index():
    records, stats = load_records()
    return render_template('index.html', 
                         records=records, 
                         stats=stats,
                         total=len(records))


@app.route('/api/records')
def api_records():
    records, _ = load_records(force=request.args.get('refresh', 'false').lower() == 'true')
    return jsonify(records)


@app.route('/api/records/<int:record_id>')
def api_record(record_id):
    records, _ = load_records()
    if 0 <= record_id < len(records):
        return jsonify(records[record_id])
    return jsonify({'error': '病历不存在'}), 404


@app.route('/api/stats')
def api_stats():
    _, stats = load_records(force=request.args.get('refresh', 'false').lower() == 'true')
    return jsonify(stats)


@app.route('/api/refresh')
def api_refresh():
    records, stats = load_records(force=True)
    return jsonify({
        'status': 'ok',
        'total': len(records),
        'stats': stats
    })


@app.route('/api/upload', methods=['POST'])
def api_upload():
    global _parsing, _parse_error
    if 'file' not in request.files:
        return jsonify({'error': '未选择文件'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': '文件名为空'}), 400
    
    save_path = os.path.join(UPLOAD_DIR, file.filename)
    file.save(save_path)
    
    _parsing = True
    _parse_error = None
    def do_parse():
        global _records_cache, _stats_cache, _data_file, _parsing, _parse_error
        try:
            _data_file = save_path
            _records_cache = parse_all_records(save_path)
            _stats_cache = get_statistics(_records_cache)
            _parsing = False
            print(f"  解析完成: {len(_records_cache)} 条记录")
        except Exception as e:
            _parsing = False
            _parse_error = str(e)
            print(f"  解析失败: {e}")
    
    thread = threading.Thread(target=do_parse, daemon=True)
    thread.start()
    
    return jsonify({
        'status': 'ok',
        'message': '文件已上传，正在解析...',
        'filename': file.filename
    })


@app.route('/api/parse-status')
def api_parse_status():
    global _parsing, _parse_error
    return jsonify({
        'parsing': _parsing,
        'error': _parse_error,
        'total': len(_records_cache) if _records_cache else 0
    })


if __name__ == '__main__':
    template_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates')
    if not os.path.exists(template_dir):
        os.makedirs(template_dir)
    
    records, stats = load_records()
    print(f"  病历解析插件已启动")
    print(f"  解析模式: {'LLM (' + LLM_MODEL + ')' if USE_LLM_PARSE else '规则解析'}")
    if _data_file:
        print(f"  当前数据: {_data_file} ({len(records)} 条记录)")
    else:
        print(f"  提示: 请通过页面上传病历文件进行解析")
    print(f"  访问地址: http://127.0.0.1:8899")
    print(f"  API: http://127.0.0.1:8899/api/records")
    app.run(debug=True, port=8899, host='0.0.0.0', use_reloader=False)
