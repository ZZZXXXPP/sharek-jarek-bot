import logging
import hashlib
import json
import os
import aiohttp
import asyncio
from functools import lru_cache

logger = logging.getLogger("sharek")

SYSTEM_PROMPT = """أنت مساعد ذكي لمبادرة "شارك جارك" الخيرية في الموصل، العراق.
المبادرة تربط المتبرعين بالمحتاجين وتوزع السلال الغذائية وتدعم العوائل المحتاجة.
تحدث باللهجة العراقية البسيطة. كن مختصراً ومفيداً."""

# === CACHE SYSTEM ===
_cache = {}
_cache_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "ai_cache.json")

def _load_cache():
    global _cache
    try:
        if os.path.exists(_cache_file):
            with open(_cache_file, "r", encoding="utf-8") as f:
                _cache = json.load(f)
    except:
        _cache = {}

def _save_cache():
    try:
        os.makedirs(os.path.dirname(_cache_file), exist_ok=True)
        with open(_cache_file, "w", encoding="utf-8") as f:
            json.dump(_cache, f, ensure_ascii=False)
    except:
        pass

def _cache_key(prompt, system):
    return hashlib.md5(f"{system}:{prompt}".encode()).hexdigest()

_load_cache()

# === FREE AI PROVIDERS ===

# Provider 1: Groq (free tier - very fast)
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# Provider 2: OpenRouter (has free models)  
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Provider 3: HuggingFace Inference (free)
HF_API_KEY = os.environ.get("HF_API_KEY", "")
HF_URL = "https://api-inference.huggingface.co/models/microsoft/Phi-3-mini-4k-instruct"

# Provider 4: Manus OpenAI (current - works while credits available)
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")

async def _call_groq(prompt, system, max_tokens=1500):
    if not GROQ_API_KEY:
        raise Exception("No Groq API key")
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    data = {
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        "max_tokens": max_tokens, "temperature": 0.7
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(GROQ_URL, json=data, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
            if resp.status == 200:
                result = await resp.json()
                return result["choices"][0]["message"]["content"]
            raise Exception(f"Groq error: {resp.status}")

async def _call_openrouter(prompt, system, max_tokens=1500):
    if not OPENROUTER_API_KEY:
        raise Exception("No OpenRouter API key")
    headers = {"Authorization": f"Bearer {OPENROUTER_API_KEY}", "Content-Type": "application/json"}
    data = {
        "model": "meta-llama/llama-3.3-70b-instruct:free",
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        "max_tokens": max_tokens
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(OPENROUTER_URL, json=data, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
            if resp.status == 200:
                result = await resp.json()
                return result["choices"][0]["message"]["content"]
            raise Exception(f"OpenRouter error: {resp.status}")

async def _call_huggingface(prompt, system, max_tokens=1500):
    if not HF_API_KEY:
        raise Exception("No HF API key")
    headers = {"Authorization": f"Bearer {HF_API_KEY}", "Content-Type": "application/json"}
    full_prompt = f"System: {system}\n\nUser: {prompt}\n\nAssistant:"
    data = {"inputs": full_prompt, "parameters": {"max_new_tokens": max_tokens, "temperature": 0.7}}
    async with aiohttp.ClientSession() as session:
        async with session.post(HF_URL, json=data, headers=headers, timeout=aiohttp.ClientTimeout(total=45)) as resp:
            if resp.status == 200:
                result = await resp.json()
                if isinstance(result, list) and len(result) > 0:
                    text = result[0].get("generated_text", "")
                    if "Assistant:" in text:
                        return text.split("Assistant:")[-1].strip()
                    return text
                raise Exception("Empty HF response")
            raise Exception(f"HF error: {resp.status}")

async def _call_openai(prompt, system, max_tokens=1500):
    if not OPENAI_API_KEY:
        raise Exception("No OpenAI API key")
    headers = {"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"}
    base = OPENAI_BASE_URL.rstrip("/")
    data = {
        "model": "gpt-4.1-mini",
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        "max_tokens": max_tokens, "temperature": 0.7
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(f"{base}/chat/completions", json=data, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
            if resp.status == 200:
                result = await resp.json()
                return result["choices"][0]["message"]["content"]
            raise Exception(f"OpenAI error: {resp.status}")

# === FALLBACK AI SYSTEM ===
async def ai_generate(prompt, system=None, max_tokens=1500):
    system = system or SYSTEM_PROMPT
    
    # Check cache first
    key = _cache_key(prompt, system)
    if key in _cache:
        logger.info("AI cache hit")
        return _cache[key]
    
    # Try providers in order: Groq -> OpenRouter -> OpenAI -> HuggingFace
    providers = [
        ("Groq", _call_groq),
        ("OpenRouter", _call_openrouter),
        ("OpenAI", _call_openai),
        ("HuggingFace", _call_huggingface),
    ]
    
    for name, func in providers:
        try:
            logger.info(f"Trying AI provider: {name}")
            result = await func(prompt, system, max_tokens)
            if result and len(result.strip()) > 10:
                # Cache successful result
                _cache[key] = result
                if len(_cache) % 5 == 0:
                    _save_cache()
                logger.info(f"AI success via {name}")
                return result
        except Exception as e:
            logger.warning(f"{name} failed: {e}")
            continue
    
    return "عذراً، خدمة الذكاء الاصطناعي غير متوفرة حالياً. حاول مرة أخرى لاحقاً."

# === SPECIALIZED FUNCTIONS ===
async def generate_project_plan(idea):
    prompt = f"""أنشئ خطة مشروع كاملة لمبادرة شارك جارك بناءً على هذه الفكرة:
{idea}

اكتب الخطة بالعربية وتشمل:
# عنوان المشروع
# الهدف
# المراحل التنفيذية (مرقمة)
# الميزانية التفصيلية (بالدينار العراقي)
# عدد المتطوعين المطلوب
# المخاطر المحتملة
# الجدول الزمني
# النتائج المتوقعة"""
    return await ai_generate(prompt)

async def generate_campaign_ideas(context=""):
    prompt = f"""اقترح 5 أفكار حملات خيرية جديدة لمبادرة شارك جارك في الموصل.
السياق: {context if context else 'حملات عامة'}
لكل فكرة اكتب: الاسم، الوصف، الميزانية المقدرة، عدد المستفيدين المتوقع."""
    return await ai_generate(prompt)

async def admin_advisor(question):
    prompt = f"""كمستشار إداري لمبادرة شارك جارك، أجب على هذا السؤال:
{question}
قدم نصائح عملية ومختصرة."""
    return await ai_generate(prompt)

async def generate_document(doc_type, details):
    templates = {
        "support": "خطاب طلب دعم رسمي",
        "partnership": "اتفاقية شراكة",
        "volunteer_form": "نموذج تسجيل متطوع",
        "campaign_report": "تقرير حملة"
    }
    prompt = f"""أنشئ {templates.get(doc_type, doc_type)} لمبادرة شارك جارك.
التفاصيل: {details}
اكتب المستند بشكل رسمي ومهني بالعربية."""
    return await ai_generate(prompt)

async def predict_needs(data_summary):
    prompt = f"""بناءً على بيانات مبادرة شارك جارك التالية:
{data_summary}
حلل وتوقع:
1. الاحتياجات المستقبلية
2. المناطق الأكثر احتياجاً
3. التوصيات
4. الأولويات"""
    return await ai_generate(prompt)

async def guide_user(question):
    prompt = f"""كمرشد لمبادرة شارك جارك، أجب على هذا السؤال بشكل بسيط ومفيد:
{question}"""
    return await ai_generate(prompt)
