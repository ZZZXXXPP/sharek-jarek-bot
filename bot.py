import asyncio
import logging
import os
import sys
import random
import string
import signal
from datetime import datetime

from aiogram import Bot, Dispatcher, Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
    FSInputFile
)

from config import *
from database import init_db, db_execute, db_fetch_one, db_fetch_all
from ai_engine import (
    generate_project_plan, generate_campaign_ideas,
    admin_advisor, generate_document, predict_needs, guide_user
)
from pdf_generator import generate_project_pdf, generate_document_pdf
import qrcode

# Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("sharek")

# Bot setup
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
router = Router()
dp.include_router(router)

# States
class BotStates(StatesGroup):
    waiting_code = State()
    pending_section = State()
    donate_name = State()
    donate_amount = State()
    donate_method = State()
    donate_campaign = State()
    track_code = State()
    campaign_name = State()
    campaign_desc = State()
    campaign_target = State()
    campaign_area = State()
    volunteer_name = State()
    volunteer_phone = State()
    volunteer_skills = State()
    family_name = State()
    family_phone = State()
    family_area = State()
    family_members = State()
    family_needs = State()
    project_idea = State()
    doc_type = State()
    doc_details = State()
    inventory_name = State()
    inventory_qty = State()
    partner_name = State()
    partner_contact = State()
    partner_type = State()
    advisor_question = State()
    guide_question = State()
    suggestion_text = State()
    campaign_ideas_ctx = State()
    field_doc_campaign = State()
    field_doc_desc = State()
    predict_data = State()

# Auth tracking
authenticated_users = set()

def gen_code(prefix="SJ", length=6):
    chars = string.ascii_uppercase + string.digits
    return f"{prefix}-{''.join(random.choices(chars, k=length))}"

def make_qr(data, filename):
    os.makedirs(QRCODES_DIR, exist_ok=True)
    path = os.path.join(QRCODES_DIR, filename)
    qr = qrcode.make(data)
    qr.save(path)
    return path

# ===== KEYBOARDS =====
def main_menu_kb():
    buttons = [
        [KeyboardButton(text="🌟 عن المبادرة"), KeyboardButton(text="💰 تبرّع الآن")],
        [KeyboardButton(text="🔍 تتبع التبرعات"), KeyboardButton(text="📢 الحملات النشطة")],
        [KeyboardButton(text="🤝 التطوع"), KeyboardButton(text="👥 فريق العمل")],
        [KeyboardButton(text="📊 الإحصائيات"), KeyboardButton(text="📞 تواصل معنا")],
        [KeyboardButton(text="🔐 لوحة الإدارة")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def admin_menu_kb():
    buttons = [
        [KeyboardButton(text="📢 إنشاء حملة"), KeyboardButton(text="👨‍👩‍👧 تسجيل عائلة")],
        [KeyboardButton(text="📦 المخزون"), KeyboardButton(text="🤝 الشراكات")],
        [KeyboardButton(text="🏆 ترتيب المتطوعين"), KeyboardButton(text="👤 المتطوعين السابقين")],
        [KeyboardButton(text="🧠 مولد المشاريع"), KeyboardButton(text="📄 المستندات الرسمية")],
        [KeyboardButton(text="💡 مولد أفكار الحملات"), KeyboardButton(text="🧭 المستشار الإداري")],
        [KeyboardButton(text="📸 التوثيق الميداني"), KeyboardButton(text="📈 التوقعات")],
        [KeyboardButton(text="🧭 الإرشاد"), KeyboardButton(text="💬 الاقتراحات")],
        [KeyboardButton(text="📊 مؤشرات الأداء"), KeyboardButton(text="🗂️ أرشيف المتبرعين")],
        [KeyboardButton(text="🏠 القائمة الرئيسية")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def back_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🏠 القائمة الرئيسية")]],
        resize_keyboard=True
    )

def donate_method_kb():
    buttons = [
        [KeyboardButton(text="💳 K-CARD"), KeyboardButton(text="🏦 بنك الرافدين")],
        [KeyboardButton(text="📱 آسيا سيل"), KeyboardButton(text="📱 زين كاش")],
        [KeyboardButton(text="🏠 القائمة الرئيسية")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def doc_type_kb():
    buttons = [
        [KeyboardButton(text="📝 خطاب طلب دعم"), KeyboardButton(text="🤝 اتفاقية شراكة")],
        [KeyboardButton(text="📋 نموذج تسجيل متطوع"), KeyboardButton(text="📊 تقرير حملة")],
        [KeyboardButton(text="🏠 القائمة الرئيسية")],
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

# ===== HELPER =====
async def safe_send(message, text, reply_markup=None, parse_mode=None):
    try:
        return await message.answer(text, reply_markup=reply_markup, parse_mode=parse_mode)
    except Exception as e:
        logger.error(f"Send error: {e}")
        try:
            if len(text) > 4096:
                for i in range(0, len(text), 4096):
                    await message.answer(text[i:i+4096], reply_markup=reply_markup if i+4096 >= len(text) else None)
            else:
                await message.answer("حدث خطأ، حاول مرة أخرى.", reply_markup=main_menu_kb())
        except:
            pass

async def check_auth(message, state):
    uid = message.from_user.id
    if uid in authenticated_users:
        return True
    await safe_send(message, "🔐 هذا القسم محمي. أدخل كود الحماية:", reply_markup=back_kb())
    await state.set_state(BotStates.waiting_code)
    return False

# ===== HANDLERS =====

@router.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    try:
        await state.clear()
        user = await db_fetch_one("SELECT * FROM users WHERE telegram_id=?", (message.from_user.id,))
        if not user:
            await db_execute(
                "INSERT OR IGNORE INTO users (telegram_id, name, role) VALUES (?,?,?)",
                (message.from_user.id, message.from_user.full_name, "volunteer")
            )
        welcome = """🌟 أهلاً بك في بوت مبادرة شارك جارك! 🌟

مبادرة خيرية تطوعية من قلب الموصل 🇮🇶
الجسر بين المتبرع والمحتاج

اختر من القائمة أدناه:"""
        await safe_send(message, welcome, reply_markup=main_menu_kb())
    except Exception as e:
        logger.error(f"start error: {e}")

@router.message(Command("admin"))
async def cmd_admin(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id in authenticated_users:
            await safe_send(message, "🔐 لوحة الإدارة - اختر القسم:", reply_markup=admin_menu_kb())
        else:
            await state.update_data(pending_section="admin")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            await state.set_state(BotStates.waiting_code)
    except Exception as e:
        logger.error(f"admin error: {e}")

# === Protection Code Handler ===
@router.message(BotStates.waiting_code)
async def handle_code(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
            return
        if message.text == PROTECTION_CODE:
            authenticated_users.add(message.from_user.id)
            await db_execute("UPDATE users SET authenticated=1 WHERE telegram_id=?", (message.from_user.id,))
            data = await state.get_data()
            section = data.get("pending_section", "admin")
            await state.clear()
            await safe_send(message, "✅ تم التحقق بنجاح! مرحباً بك في لوحة الإدارة.", reply_markup=admin_menu_kb())
        else:
            await safe_send(message, "❌ كود خاطئ. حاول مرة أخرى:", reply_markup=back_kb())
    except Exception as e:
        logger.error(f"code error: {e}")

# === Main Menu ===
@router.message(F.text == "🏠 القائمة الرئيسية")
async def go_home(message: types.Message, state: FSMContext):
    try:
        await state.clear()
        await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
    except Exception as e:
        logger.error(f"home error: {e}")

# === About ===
@router.message(F.text == "🌟 عن المبادرة")
async def about(message: types.Message):
    try:
        await safe_send(message, ABOUT_TEXT, reply_markup=main_menu_kb())
    except Exception as e:
        logger.error(f"about error: {e}")

# === Donate ===
@router.message(F.text == "💰 تبرّع الآن")
async def donate_start(message: types.Message, state: FSMContext):
    try:
        text = DONATION_METHODS + "\n\nلتسجيل تبرعك، أرسل اسمك الكريم:"
        await safe_send(message, text, reply_markup=back_kb())
        await state.set_state(BotStates.donate_name)
    except Exception as e:
        logger.error(f"donate error: {e}")

@router.message(BotStates.donate_name)
async def donate_name(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await state.update_data(donor_name=message.text)
        await safe_send(message, "💵 أدخل مبلغ التبرع (بالدينار العراقي):", reply_markup=back_kb())
        await state.set_state(BotStates.donate_amount)
    except Exception as e:
        logger.error(f"donate_name error: {e}")

@router.message(BotStates.donate_amount)
async def donate_amount(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        try:
            amount = float(message.text.replace(",", ""))
        except:
            return await safe_send(message, "❌ أدخل رقم صحيح:", reply_markup=back_kb())
        await state.update_data(amount=amount)
        await safe_send(message, "اختر طريقة التبرع:", reply_markup=donate_method_kb())
        await state.set_state(BotStates.donate_method)
    except Exception as e:
        logger.error(f"donate_amount error: {e}")

@router.message(BotStates.donate_method)
async def donate_method(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        method_map = {
            "💳 K-CARD": "K-CARD (9936702472)",
            "🏦 بنك الرافدين": "بنك الرافدين (7115711462)",
            "📱 آسيا سيل": "آسيا سيل (07719883000)",
            "📱 زين كاش": "زين كاش (07870002629)",
        }
        method = method_map.get(message.text, message.text)
        data = await state.get_data()
        code = gen_code("DON")
        await db_execute(
            "INSERT INTO donations (donor_name, amount, method, tracking_code, status) VALUES (?,?,?,?,?)",
            (data["donor_name"], data["amount"], method, code, "pending")
        )
        qr_path = make_qr(f"شارك جارك - تبرع\nكود: {code}\nمبلغ: {data['amount']} د.ع", f"don_{code}.png")
        amount_fmt = f"{data['amount']:,.0f}"
        text = f"""✅ تم تسجيل تبرعك بنجاح!

👤 الاسم: {data['donor_name']}
💵 المبلغ: {amount_fmt} د.ع
💳 الطريقة: {method}
🔖 كود التتبع: {code}

احتفظ بالكود لتتبع تبرعك.
جزاك الله خيراً! 🤲"""
        await state.clear()
        await safe_send(message, text, reply_markup=main_menu_kb())
        try:
            await message.answer_photo(FSInputFile(qr_path), caption=f"🔖 QR Code لتبرعك - كود: {code}")
        except:
            pass
    except Exception as e:
        logger.error(f"donate_method error: {e}")
        await state.clear()

# === Track Donation ===
@router.message(F.text == "🔍 تتبع التبرعات")
async def track_start(message: types.Message, state: FSMContext):
    try:
        await safe_send(message, "🔍 أدخل كود التتبع:", reply_markup=back_kb())
        await state.set_state(BotStates.track_code)
    except Exception as e:
        logger.error(f"track error: {e}")

@router.message(BotStates.track_code)
async def track_code(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        don = await db_fetch_one("SELECT * FROM donations WHERE tracking_code=?", (message.text.strip(),))
        if don:
            status_map = {"pending": "⏳ قيد المراجعة", "confirmed": "✅ مؤكد", "distributed": "📦 تم التوزيع"}
            text = f"""🔍 تفاصيل التبرع:

👤 المتبرع: {don['donor_name']}
💵 المبلغ: {don['amount']:,.0f} د.ع
💳 الطريقة: {don['method']}
📊 الحالة: {status_map.get(don['status'], don['status'])}
📅 التاريخ: {don['created_at']}"""
        else:
            text = "❌ لم يتم العثور على تبرع بهذا الكود. تأكد من الكود وحاول مرة أخرى."
        await state.clear()
        await safe_send(message, text, reply_markup=main_menu_kb())
    except Exception as e:
        logger.error(f"track_code error: {e}")
        await state.clear()

# === Campaigns ===
@router.message(F.text == "📢 الحملات النشطة")
async def campaigns_list(message: types.Message):
    try:
        campaigns = await db_fetch_all("SELECT * FROM campaigns WHERE status='active' ORDER BY created_at DESC LIMIT 10")
        if campaigns:
            text = "📢 الحملات النشطة:\n\n"
            for c in campaigns:
                progress = (c['collected_amount'] / c['target_amount'] * 100) if c['target_amount'] > 0 else 0
                bar = "█" * int(progress / 10) + "░" * (10 - int(progress / 10))
                text += f"📌 {c['name']}\n"
                text += f"   📍 {c['area'] or '-'}\n"
                text += f"   💰 {c['collected_amount']:,.0f} / {c['target_amount']:,.0f} د.ع\n"
                text += f"   [{bar}] {progress:.0f}%\n"
                text += f"   👨‍👩‍👧 مستفيدين: {c['beneficiaries']}\n\n"
        else:
            text = "📢 لا توجد حملات نشطة حالياً.\n\nترقبوا حملاتنا القادمة! 🌟"
        await safe_send(message, text, reply_markup=main_menu_kb())
    except Exception as e:
        logger.error(f"campaigns error: {e}")

# === Create Campaign (Admin) ===
@router.message(F.text == "📢 إنشاء حملة")
async def create_campaign(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="create_campaign")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        await safe_send(message, "📢 إنشاء حملة جديدة\n\nأدخل اسم الحملة:", reply_markup=back_kb())
        await state.set_state(BotStates.campaign_name)
    except Exception as e:
        logger.error(f"create_campaign error: {e}")

@router.message(BotStates.campaign_name)
async def campaign_name(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await state.update_data(campaign_name=message.text)
        await safe_send(message, "📝 أدخل وصف الحملة:", reply_markup=back_kb())
        await state.set_state(BotStates.campaign_desc)
    except Exception as e:
        logger.error(f"campaign_name error: {e}")

@router.message(BotStates.campaign_desc)
async def campaign_desc(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await state.update_data(campaign_desc=message.text)
        await safe_send(message, "💰 أدخل المبلغ المستهدف (بالدينار العراقي):", reply_markup=back_kb())
        await state.set_state(BotStates.campaign_target)
    except Exception as e:
        logger.error(f"campaign_desc error: {e}")

@router.message(BotStates.campaign_target)
async def campaign_target(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        try:
            target = float(message.text.replace(",", ""))
        except:
            return await safe_send(message, "❌ أدخل رقم صحيح:", reply_markup=back_kb())
        await state.update_data(campaign_target=target)
        await safe_send(message, "📍 أدخل المنطقة المستهدفة:", reply_markup=back_kb())
        await state.set_state(BotStates.campaign_area)
    except Exception as e:
        logger.error(f"campaign_target error: {e}")

@router.message(BotStates.campaign_area)
async def campaign_area(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        data = await state.get_data()
        await db_execute(
            "INSERT INTO campaigns (name, description, target_amount, area, created_by) VALUES (?,?,?,?,?)",
            (data["campaign_name"], data["campaign_desc"], data["campaign_target"], message.text, message.from_user.id)
        )
        text = f"""✅ تم إنشاء الحملة بنجاح!

📌 {data['campaign_name']}
📝 {data['campaign_desc']}
💰 المستهدف: {data['campaign_target']:,.0f} د.ع
📍 المنطقة: {message.text}"""
        await state.clear()
        await safe_send(message, text, reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"campaign_area error: {e}")
        await state.clear()

# === Volunteer Registration ===
@router.message(F.text == "🤝 التطوع")
async def volunteer_start(message: types.Message, state: FSMContext):
    try:
        vol = await db_fetch_one("SELECT * FROM volunteers WHERE telegram_id=?", (message.from_user.id,))
        if vol:
            text = f"""👤 ملفك التطوعي:

📛 الاسم: {vol['name']}
📱 الهاتف: {vol['phone']}
🛠️ المهارات: {vol['skills']}
⭐ النقاط: {vol['points']}
🏅 الشارات: {vol['badges'] or 'لا توجد بعد'}
📊 الحالة: {'نشط ✅' if vol['status'] == 'active' else 'غير نشط'}
📅 تاريخ الانضمام: {vol['joined_at']}"""
            await safe_send(message, text, reply_markup=main_menu_kb())
        else:
            await safe_send(message, "🤝 مرحباً بك في فريق التطوع!\n\nأدخل اسمك الكامل:", reply_markup=back_kb())
            await state.set_state(BotStates.volunteer_name)
    except Exception as e:
        logger.error(f"volunteer error: {e}")

@router.message(BotStates.volunteer_name)
async def vol_name(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await state.update_data(vol_name=message.text)
        await safe_send(message, "📱 أدخل رقم هاتفك:", reply_markup=back_kb())
        await state.set_state(BotStates.volunteer_phone)
    except Exception as e:
        logger.error(f"vol_name error: {e}")

@router.message(BotStates.volunteer_phone)
async def vol_phone(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await state.update_data(vol_phone=message.text)
        await safe_send(message, "🛠️ اذكر مهاراتك (تصميم، تصوير، تنظيم، إلخ):", reply_markup=back_kb())
        await state.set_state(BotStates.volunteer_skills)
    except Exception as e:
        logger.error(f"vol_phone error: {e}")

@router.message(BotStates.volunteer_skills)
async def vol_skills(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        data = await state.get_data()
        await db_execute(
            "INSERT INTO volunteers (telegram_id, name, phone, skills) VALUES (?,?,?,?)",
            (message.from_user.id, data["vol_name"], data["vol_phone"], message.text)
        )
        code = gen_code("VOL")
        qr_path = make_qr(f"متطوع شارك جارك\n{data['vol_name']}\nكود: {code}", f"vol_{code}.png")
        text = f"""✅ تم تسجيلك كمتطوع بنجاح!

📛 {data['vol_name']}
📱 {data['vol_phone']}
🛠️ {message.text}
⭐ النقاط: 0

مرحباً بك في فريق شارك جارك! 🌟"""
        await state.clear()
        await safe_send(message, text, reply_markup=main_menu_kb())
        try:
            await message.answer_photo(FSInputFile(qr_path), caption=f"🏅 بطاقة المتطوع - {data['vol_name']}")
        except:
            pass
    except Exception as e:
        logger.error(f"vol_skills error: {e}")
        await state.clear()

# === Team ===
@router.message(F.text == "👥 فريق العمل")
async def team(message: types.Message):
    try:
        text = "👥 فريق شارك جارك:\n\n"
        text += "🏛️ القيادة والإدارة:\n"
        for m in TEAM_MEMBERS[:6]:
            text += f"  {m['emoji']} {m['name']} - {m['role']}\n"
        text += "\n🎬 فريق الميديا:\n"
        for m in TEAM_MEMBERS[6:]:
            text += f"  {m['emoji']} {m['name']} - {m['role']}\n"
        text += "\n💪 فريق من 12 شاب وشابة من الموصل (15-18 سنة)"
        await safe_send(message, text, reply_markup=main_menu_kb())
    except Exception as e:
        logger.error(f"team error: {e}")

# === Contact ===
@router.message(F.text == "📞 تواصل معنا")
async def contact(message: types.Message):
    try:
        text = """📞 تواصل معنا:

📸 إنستغرام: @sharik.jark
https://www.instagram.com/sharik.jark

💼 لينكدإن: sharik-jark
https://www.linkedin.com/company/sharik-jark

🤖 البوت: @sharik_jark1bot"""
        await safe_send(message, text, reply_markup=main_menu_kb())
    except Exception as e:
        logger.error(f"contact error: {e}")

# === Stats ===
@router.message(F.text == "📊 الإحصائيات")
async def stats(message: types.Message):
    try:
        donations = await db_fetch_one("SELECT COUNT(*) as cnt, COALESCE(SUM(amount),0) as total FROM donations")
        campaigns = await db_fetch_one("SELECT COUNT(*) as cnt FROM campaigns")
        volunteers = await db_fetch_one("SELECT COUNT(*) as cnt FROM volunteers")
        families = await db_fetch_one("SELECT COUNT(*) as cnt FROM families")
        d_cnt = donations['cnt'] if donations else 0
        d_total = donations['total'] if donations else 0
        c_cnt = campaigns['cnt'] if campaigns else 0
        v_cnt = volunteers['cnt'] if volunteers else 0
        f_cnt = families['cnt'] if families else 0
        text = f"""📊 إحصائيات شارك جارك:

📈 الإنجازات التاريخية:
• 💰 6,200,000 د.ع تم جمعها
• 🧺 182+ سلة غذائية
• 👨‍👩‍👧 75+ عائلة مستفيدة
• 📍 15+ منطقة في الموصل
• 👗 70+ يتيم (كسوة العيد)
• 👨‍👩‍👧‍👦 400+ عائلة و 1,100+ فرد

📊 إحصائيات النظام:
• 💰 التبرعات المسجلة: {d_cnt} ({d_total:,.0f} د.ع)
• 📢 الحملات: {c_cnt}
• 🤝 المتطوعين: {v_cnt}
• 👨‍👩‍👧 العوائل المسجلة: {f_cnt}"""
        await safe_send(message, text, reply_markup=main_menu_kb())
    except Exception as e:
        logger.error(f"stats error: {e}")

# === Admin Panel ===
@router.message(F.text == "🔐 لوحة الإدارة")
async def admin_panel(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id in authenticated_users:
            await safe_send(message, "🔐 لوحة الإدارة - اختر القسم:", reply_markup=admin_menu_kb())
        else:
            await state.update_data(pending_section="admin")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            await state.set_state(BotStates.waiting_code)
    except Exception as e:
        logger.error(f"admin_panel error: {e}")

# === Register Family (Admin) ===
@router.message(F.text == "👨‍👩‍👧 تسجيل عائلة")
async def register_family(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="family")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        await safe_send(message, "👨‍👩‍👧 تسجيل عائلة محتاجة\n\nأدخل اسم رب الأسرة:", reply_markup=back_kb())
        await state.set_state(BotStates.family_name)
    except Exception as e:
        logger.error(f"register_family error: {e}")

@router.message(BotStates.family_name)
async def fam_name(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await state.update_data(fam_name=message.text)
        await safe_send(message, "📱 رقم الهاتف:", reply_markup=back_kb())
        await state.set_state(BotStates.family_phone)
    except Exception as e:
        logger.error(f"fam_name error: {e}")

@router.message(BotStates.family_phone)
async def fam_phone(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await state.update_data(fam_phone=message.text)
        await safe_send(message, "📍 المنطقة:", reply_markup=back_kb())
        await state.set_state(BotStates.family_area)
    except Exception as e:
        logger.error(f"fam_phone error: {e}")

@router.message(BotStates.family_area)
async def fam_area(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await state.update_data(fam_area=message.text)
        await safe_send(message, "👨‍👩‍👧‍👦 عدد أفراد الأسرة:", reply_markup=back_kb())
        await state.set_state(BotStates.family_members)
    except Exception as e:
        logger.error(f"fam_area error: {e}")

@router.message(BotStates.family_members)
async def fam_members(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        try:
            members = int(message.text)
        except:
            return await safe_send(message, "❌ أدخل رقم صحيح:", reply_markup=back_kb())
        await state.update_data(fam_members=members)
        await safe_send(message, "📋 الاحتياجات (غذاء، ملابس، إيجار، إلخ):", reply_markup=back_kb())
        await state.set_state(BotStates.family_needs)
    except Exception as e:
        logger.error(f"fam_members error: {e}")

@router.message(BotStates.family_needs)
async def fam_needs(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        data = await state.get_data()
        await db_execute(
            "INSERT INTO families (head_name, phone, area, members_count, needs, registered_by) VALUES (?,?,?,?,?,?)",
            (data["fam_name"], data["fam_phone"], data["fam_area"], data["fam_members"], message.text, message.from_user.id)
        )
        text = f"""✅ تم تسجيل العائلة بنجاح!

👤 {data['fam_name']}
📱 {data['fam_phone']}
📍 {data['fam_area']}
👨‍👩‍👧‍👦 {data['fam_members']} أفراد
📋 {message.text}"""
        await state.clear()
        await safe_send(message, text, reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"fam_needs error: {e}")
        await state.clear()

# === Past Volunteers ===
@router.message(F.text == "👤 المتطوعين السابقين")
async def past_volunteers(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="past_vol")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        text = "👤 المتطوعين السابقين (من تحليل إنستغرام):\n\n"
        for i, v in enumerate(PAST_VOLUNTEERS, 1):
            text += f"{i}. 🌟 {v['name']}\n   📌 {v['role']}\n   💬 {v['desc']}\n\n"
        await safe_send(message, text, reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"past_vol error: {e}")

# === Project Generator ===
@router.message(F.text == "🧠 مولد المشاريع")
async def project_gen(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="project")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        await safe_send(message, "🧠 مولد المشاريع الذكي\n\nأدخل فكرة المشروع أو الحملة:", reply_markup=back_kb())
        await state.set_state(BotStates.project_idea)
    except Exception as e:
        logger.error(f"project_gen error: {e}")

@router.message(BotStates.project_idea)
async def project_idea(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await safe_send(message, "⏳ جاري إنشاء خطة المشروع بالذكاء الاصطناعي...", reply_markup=back_kb())
        plan = await generate_project_plan(message.text)
        await safe_send(message, plan, reply_markup=admin_menu_kb())
        try:
            pdf_path = generate_project_pdf(f"خطة مشروع: {message.text[:50]}", plan)
            await message.answer_document(FSInputFile(pdf_path), caption="📄 خطة المشروع بصيغة PDF")
        except Exception as pe:
            logger.error(f"PDF error: {pe}")
        await state.clear()
    except Exception as e:
        logger.error(f"project_idea error: {e}")
        await state.clear()

# === Official Documents ===
@router.message(F.text == "📄 المستندات الرسمية")
async def docs_start(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="docs")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        await safe_send(message, "📄 اختر نوع المستند:", reply_markup=doc_type_kb())
        await state.set_state(BotStates.doc_type)
    except Exception as e:
        logger.error(f"docs error: {e}")

@router.message(BotStates.doc_type)
async def doc_type_handler(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        type_map = {
            "📝 خطاب طلب دعم": "support",
            "🤝 اتفاقية شراكة": "partnership",
            "📋 نموذج تسجيل متطوع": "volunteer_form",
            "📊 تقرير حملة": "campaign_report",
        }
        doc_t = type_map.get(message.text, "support")
        await state.update_data(doc_type=doc_t)
        await safe_send(message, "📝 أدخل التفاصيل المطلوبة (اسم الجهة، الغرض، إلخ):", reply_markup=back_kb())
        await state.set_state(BotStates.doc_details)
    except Exception as e:
        logger.error(f"doc_type error: {e}")

@router.message(BotStates.doc_details)
async def doc_details(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        data = await state.get_data()
        await safe_send(message, "⏳ جاري إنشاء المستند...", reply_markup=back_kb())
        content = await generate_document(data["doc_type"], message.text)
        await safe_send(message, content, reply_markup=admin_menu_kb())
        try:
            pdf_path = generate_document_pdf(data["doc_type"], {"title": data["doc_type"], "content": content})
            await message.answer_document(FSInputFile(pdf_path), caption="📄 المستند بصيغة PDF")
        except Exception as pe:
            logger.error(f"PDF error: {pe}")
        await state.clear()
    except Exception as e:
        logger.error(f"doc_details error: {e}")
        await state.clear()

# === Inventory ===
@router.message(F.text == "📦 المخزون")
async def inventory(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="inventory")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        items = await db_fetch_all("SELECT * FROM inventory ORDER BY quantity ASC")
        if items:
            text = "📦 المخزون الحالي:\n\n"
            for item in items:
                warn = " ⚠️" if item['quantity'] <= item['min_quantity'] else ""
                text += f"• {item['item_name']}: {item['quantity']} ({item['category'] or '-'}){warn}\n"
        else:
            text = "📦 المخزون فارغ حالياً.\n\nلإضافة مادة جديدة، أدخل اسم المادة:"
            await state.set_state(BotStates.inventory_name)
            return await safe_send(message, text, reply_markup=back_kb())
        text += "\n\nلإضافة مادة جديدة، أدخل اسم المادة:"
        await safe_send(message, text, reply_markup=back_kb())
        await state.set_state(BotStates.inventory_name)
    except Exception as e:
        logger.error(f"inventory error: {e}")

@router.message(BotStates.inventory_name)
async def inv_name(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await state.update_data(inv_name=message.text)
        await safe_send(message, "📦 أدخل الكمية:", reply_markup=back_kb())
        await state.set_state(BotStates.inventory_qty)
    except Exception as e:
        logger.error(f"inv_name error: {e}")

@router.message(BotStates.inventory_qty)
async def inv_qty(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        try:
            qty = int(message.text)
        except:
            return await safe_send(message, "❌ أدخل رقم صحيح:", reply_markup=back_kb())
        data = await state.get_data()
        await db_execute("INSERT INTO inventory (item_name, quantity, category) VALUES (?,?,?)", (data["inv_name"], qty, "عام"))
        await state.clear()
        await safe_send(message, f"✅ تم إضافة {data['inv_name']} - الكمية: {qty}", reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"inv_qty error: {e}")
        await state.clear()

# === Partnerships ===
@router.message(F.text == "🤝 الشراكات")
async def partnerships(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="partners")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        partners = await db_fetch_all("SELECT * FROM partnerships ORDER BY created_at DESC")
        if partners:
            text = "🤝 الشراكات:\n\n"
            for p in partners:
                text += f"• {p['partner_name']} ({p['type']}) - {p['status']}\n"
        else:
            text = "🤝 لا توجد شراكات مسجلة بعد."
        text += "\n\nلإضافة شريك جديد، أدخل اسم الجهة:"
        await safe_send(message, text, reply_markup=back_kb())
        await state.set_state(BotStates.partner_name)
    except Exception as e:
        logger.error(f"partnerships error: {e}")

@router.message(BotStates.partner_name)
async def part_name(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await state.update_data(part_name=message.text)
        await safe_send(message, "📱 معلومات التواصل:", reply_markup=back_kb())
        await state.set_state(BotStates.partner_contact)
    except Exception as e:
        logger.error(f"part_name error: {e}")

@router.message(BotStates.partner_contact)
async def part_contact(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await state.update_data(part_contact=message.text)
        await safe_send(message, "📋 نوع الشراكة (مالية، عينية، إعلامية، إلخ):", reply_markup=back_kb())
        await state.set_state(BotStates.partner_type)
    except Exception as e:
        logger.error(f"part_contact error: {e}")

@router.message(BotStates.partner_type)
async def part_type(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        data = await state.get_data()
        await db_execute("INSERT INTO partnerships (partner_name, contact, type) VALUES (?,?,?)", (data["part_name"], data["part_contact"], message.text))
        await state.clear()
        await safe_send(message, f"✅ تم تسجيل الشراكة مع {data['part_name']}", reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"part_type error: {e}")
        await state.clear()

# === Volunteer Ranking ===
@router.message(F.text == "🏆 ترتيب المتطوعين")
async def ranking(message: types.Message):
    try:
        vols = await db_fetch_all("SELECT * FROM volunteers ORDER BY points DESC LIMIT 10")
        if vols:
            text = "🏆 ترتيب المتطوعين:\n\n"
            medals = ["🥇", "🥈", "🥉"]
            for i, v in enumerate(vols):
                medal = medals[i] if i < 3 else f"{i+1}."
                text += f"{medal} {v['name']} - {v['points']} نقطة\n"
        else:
            text = "🏆 لا يوجد متطوعين مسجلين بعد."
        await safe_send(message, text, reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"ranking error: {e}")

# === Campaign Ideas ===
@router.message(F.text == "💡 مولد أفكار الحملات")
async def ideas_start(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="ideas")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        await safe_send(message, "⏳ جاري توليد أفكار حملات جديدة...", reply_markup=back_kb())
        ideas = await generate_campaign_ideas()
        await safe_send(message, f"💡 أفكار حملات مقترحة:\n\n{ideas}", reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"ideas error: {e}")

# === Admin Advisor ===
@router.message(F.text == "🧭 المستشار الإداري")
async def advisor_start(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="advisor")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        await safe_send(message, "🧭 المستشار الإداري\n\nاكتب سؤالك أو استفسارك:", reply_markup=back_kb())
        await state.set_state(BotStates.advisor_question)
    except Exception as e:
        logger.error(f"advisor error: {e}")

@router.message(BotStates.advisor_question)
async def advisor_answer(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await safe_send(message, "⏳ جاري التحليل...", reply_markup=back_kb())
        answer = await admin_advisor(message.text)
        await state.clear()
        await safe_send(message, f"🧭 نصيحة المستشار:\n\n{answer}", reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"advisor_answer error: {e}")
        await state.clear()

# === Field Documentation ===
@router.message(F.text == "📸 التوثيق الميداني")
async def field_docs(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="field")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        docs = await db_fetch_all("SELECT * FROM field_docs ORDER BY uploaded_at DESC LIMIT 10")
        text = "📸 التوثيق الميداني\n\n"
        if docs:
            text += f"آخر {len(docs)} توثيقات:\n"
            for d in docs:
                text += f"• {d['description'] or '-'} ({d['file_type']}) - {d['uploaded_at']}\n"
        text += "\nأرسل صورة أو فيديو مع وصف للتوثيق."
        await safe_send(message, text, reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"field_docs error: {e}")

@router.message(F.photo)
async def handle_photo(message: types.Message):
    try:
        if message.from_user.id not in authenticated_users:
            return
        file_id = message.photo[-1].file_id
        desc = message.caption or "توثيق ميداني"
        await db_execute("INSERT INTO field_docs (file_id, file_type, description, uploaded_by) VALUES (?,?,?,?)",
                        (file_id, "photo", desc, message.from_user.id))
        await safe_send(message, f"✅ تم حفظ الصورة: {desc}", reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"photo error: {e}")

# === Predictions ===
@router.message(F.text == "📈 التوقعات")
async def predictions(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="predict")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        donations = await db_fetch_one("SELECT COUNT(*) as cnt, COALESCE(SUM(amount),0) as total FROM donations")
        families = await db_fetch_one("SELECT COUNT(*) as cnt FROM families")
        campaigns = await db_fetch_one("SELECT COUNT(*) as cnt FROM campaigns")
        summary = f"التبرعات: {donations['cnt']} بمبلغ {donations['total']:,.0f} د.ع، العوائل: {families['cnt']}، الحملات: {campaigns['cnt']}"
        await safe_send(message, "⏳ جاري تحليل البيانات والتوقعات...", reply_markup=back_kb())
        result = await predict_needs(summary)
        await safe_send(message, f"📈 التوقعات والتحليلات:\n\n{result}", reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"predictions error: {e}")

# === Guidance ===
@router.message(F.text == "🧭 الإرشاد")
async def guidance(message: types.Message, state: FSMContext):
    try:
        await safe_send(message, "🧭 مرشد شارك جارك\n\nاكتب سؤالك وسنساعدك:", reply_markup=back_kb())
        await state.set_state(BotStates.guide_question)
    except Exception as e:
        logger.error(f"guidance error: {e}")

@router.message(BotStates.guide_question)
async def guide_answer(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await safe_send(message, "⏳ جاري البحث عن إجابة...", reply_markup=back_kb())
        answer = await guide_user(message.text)
        await state.clear()
        await safe_send(message, f"🧭 الإجابة:\n\n{answer}", reply_markup=main_menu_kb())
    except Exception as e:
        logger.error(f"guide_answer error: {e}")
        await state.clear()

# === Suggestions ===
@router.message(F.text == "💬 الاقتراحات")
async def suggestions(message: types.Message, state: FSMContext):
    try:
        await safe_send(message, "💬 مركز الاقتراحات\n\nاكتب اقتراحك أو ملاحظتك:", reply_markup=back_kb())
        await state.set_state(BotStates.suggestion_text)
    except Exception as e:
        logger.error(f"suggestions error: {e}")

@router.message(BotStates.suggestion_text)
async def save_suggestion(message: types.Message, state: FSMContext):
    try:
        if message.text == "🏠 القائمة الرئيسية":
            await state.clear()
            return await safe_send(message, "🏠 القائمة الرئيسية:", reply_markup=main_menu_kb())
        await db_execute("INSERT INTO suggestions (telegram_id, text, type) VALUES (?,?,?)",
                        (message.from_user.id, message.text, "suggestion"))
        await state.clear()
        await safe_send(message, "✅ شكراً! تم حفظ اقتراحك وسيتم مراجعته.", reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"suggestion error: {e}")
        await state.clear()

# === KPI ===
@router.message(F.text == "📊 مؤشرات الأداء")
async def kpi(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="kpi")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        donations = await db_fetch_one("SELECT COUNT(*) as cnt, COALESCE(SUM(amount),0) as total FROM donations")
        campaigns = await db_fetch_one("SELECT COUNT(*) as cnt FROM campaigns WHERE status='active'")
        volunteers = await db_fetch_one("SELECT COUNT(*) as cnt FROM volunteers")
        families = await db_fetch_one("SELECT COUNT(*) as cnt FROM families")
        suggestions_cnt = await db_fetch_one("SELECT COUNT(*) as cnt FROM suggestions")
        text = f"""📊 مؤشرات الأداء KPI:

💰 التبرعات:
  • العدد: {donations['cnt']}
  • المبلغ الكلي: {donations['total']:,.0f} د.ع

📢 الحملات النشطة: {campaigns['cnt']}
🤝 المتطوعين: {volunteers['cnt']}
👨‍👩‍👧 العوائل المسجلة: {families['cnt']}
💬 الاقتراحات: {suggestions_cnt['cnt']}

📈 الأداء العام: {'ممتاز 🟢' if donations['total'] > 1000000 else 'جيد 🟡' if donations['total'] > 500000 else 'يحتاج تحسين 🔴'}"""
        await safe_send(message, text, reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"kpi error: {e}")

# === Donor Archive ===
@router.message(F.text == "🗂️ أرشيف المتبرعين")
async def archive(message: types.Message, state: FSMContext):
    try:
        if message.from_user.id not in authenticated_users:
            await state.update_data(pending_section="archive")
            await safe_send(message, "🔐 أدخل كود الحماية:", reply_markup=back_kb())
            return await state.set_state(BotStates.waiting_code)
        donors = await db_fetch_all("SELECT donor_name, SUM(amount) as total, COUNT(*) as cnt FROM donations GROUP BY donor_name ORDER BY total DESC LIMIT 20")
        if donors:
            text = "🗂️ أرشيف المتبرعين:\n\n"
            for d in donors:
                text += f"• {d['donor_name']}: {d['total']:,.0f} د.ع ({d['cnt']} تبرعات)\n"
        else:
            text = "🗂️ لا توجد تبرعات مسجلة بعد."
        await safe_send(message, text, reply_markup=admin_menu_kb())
    except Exception as e:
        logger.error(f"archive error: {e}")

# === Help ===
@router.message(Command("help"))
async def cmd_help(message: types.Message):
    try:
        text = """📖 مساعدة بوت شارك جارك:

/start - القائمة الرئيسية
/admin - لوحة الإدارة
/help - المساعدة

الأقسام العامة: عن المبادرة، تبرع، تتبع، حملات، تطوع، فريق العمل، إحصائيات، تواصل

الأقسام الإدارية (تحتاج كود): إنشاء حملة، تسجيل عائلة، المخزون، الشراكات، المتطوعين السابقين، مولد المشاريع، المستندات، أفكار الحملات، المستشار، التوثيق، التوقعات، KPI، الأرشيف"""
        await safe_send(message, text, reply_markup=main_menu_kb())
    except Exception as e:
        logger.error(f"help error: {e}")

# ===== MAIN =====
async def main():
    logger.info("Initializing database...")
    await init_db()
    # Start keep-alive web server for free hosting
    try:
        from keep_alive import start_keepalive
        port = int(os.environ.get("PORT", 8080))
        await start_keepalive(port)
        logger.info(f"Keep-alive server started on port {port}")
    except Exception as e:
        logger.warning(f"Keep-alive failed (ok for local): {e}")
    logger.info("Starting Sharek Jarek bot...")
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()

if __name__ == "__main__":
    while True:
        try:
            asyncio.run(main())
        except KeyboardInterrupt:
            logger.info("Bot stopped by user")
            break
        except Exception as e:
            logger.error(f"Bot crashed: {e}")
            import time
            time.sleep(5)
            logger.info("Restarting bot...")
