
import os
from dotenv import load_dotenv

load_dotenv()
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))

DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "sk-36a8b203c71149ed8b8ce4f2c33758a9")
DASHSCOPE_BASE_URL = os.getenv("DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")

LLM_MODEL = os.getenv("LLM_MODEL", "qwen-turbo")
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.1"))
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "4096"))

USE_LLM_PARSE = os.getenv("USE_LLM_PARSE", "true").lower() == "true"
