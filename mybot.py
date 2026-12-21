import asyncio
import logging
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

# =====================================================================
# ⚙️ إعداداتك الخاصة (عدّل هذه البيانات فقط)
# =====================================================================

BOT_TOKEN = os.getenv("BOT_TOKEN", "")

ADMIN_ID = 7688468672

PAYMENT_INFO = """
💳 *طرق الدفع للاشتراك في التحدي (10 جنيه):*
• *فودافون كاش:* `010XXXXXXXX`
• *إنستاباي:* `username@instapay`

📸 بعد التحويل، أرسل *صورة إيصال التحويل* هنا مباشرة وانتظر التفعيل.
"""

VALID_COUPONS = ["VIP10", "TEST2026", "WIN1000"]

QUIZ_DATA = {
    "question": "ما هو العضو المسؤول عن ضخ الدم إلى جميع أجزاء الجسم؟",
    "options": [
        "الرئتان",          # الاختيار رقم 0
        "القلب",            # الاختيار رقم 1
        "الكبد",            # الاختيار رقم 2
        "الكليتان"          # الاختيار رقم 3
    ],
    "correct_index": 1,     # رقم الإجابة الصحيحة (العد يبدأ من 0، هنا 1 تعني "القلب")
    "time_limit": 20        # مدة المؤقت بالثواني
}

# =====================================================================
# 💻 كود تشغيل البوت (لا تعدّل أي شيء بالأسفل)
# =====================================================================

logging.basicConfig(level=logging.INFO)

approved_users = set()
played_users = set()
active_timers = {}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id in played_users:
        await update.message.reply_text("⚠️ لقد خضت التحدي بالفعل! انتظر التحدي القادم.")
        return

    if user_id in approved_users:
        keyboard = [[InlineKeyboardButton("🚀 ابدأ الامتحان الآن", callback_data="start_quiz")]]
        await update.message.reply_text(
            "✅ حسابك مفعل وجاهز! اضغط على الزر بالأسفل لبدء السؤال.\n⚠️ انتبه: بمجرد الضغط سيبدأ المؤقت ولن يمكنك الإعادة.",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    keyboard = [
        [InlineKeyboardButton("💸 الدفع عبر فودافون كاش / إنستاباي", callback_data="pay_receipt")],
        [InlineKeyboardButton("🎟️ لدي كود اشتراك (كوبون)", callback_data="enter_coupon")]
    ]
    await update.message.reply_text(
        "👋 أهلاً بك في *تحدي الثانوية*!\n"
        "قيمة الاشتراك: *10 جنيه* | الجائزة: *1000 جنيه* 🏆\n\n"
        "اختر طريقة الاشتراك للبدء:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    data = query.data

    if data == "pay_receipt":
        context.user_data["state"] = "waiting_receipt"
        await query.edit_message_text(PAYMENT_INFO, parse_mode="Markdown")

    elif data == "enter_coupon":
        context.user_data["state"] = "waiting_coupon"
        await query.edit_message_text("🎟️ من فضلك اكتب *كود الاشتراك (الكوبون)* وأرسله الآن:", parse_mode="Markdown")

    elif data.startswith("approve_"):
        if user_id != ADMIN_ID:
            return
        target_user_id = int(data.split("_")[1])
        approved_users.add(target_user_id)
        await query.edit_message_caption(caption=f"{query.message.caption}\n\n✅ *تمت الموافقة والتفعيل للطالب.*", parse_mode="Markdown")
        
        keyboard = [[InlineKeyboardButton("🚀 ابدأ الامتحان الآن", callback_data="start_quiz")]]
        await context.bot.send_message(
            chat_id=target_user_id,
            text="🎉 *تم قبول الدفع وتفعيل اشتراكك!*\nاضغط بالأسفل لبدء السؤال فوراً:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data.startswith("reject_"):
        if user_id != ADMIN_ID:
            return
        target_user_id = int(data.split("_")[1])
        await query.edit_message_caption(caption=f"{query.message.caption}\n\n❌ *تم رفض الإيصال.*", parse_mode="Markdown")
        await context.bot.send_message(
            chat_id=target_user_id,
            text="❌ عذراً، لم يتم قبول صورة التحويل. تأكد من الصورة وأعد إرسالها أو تواصل مع الإدارة."
        )

    elif data == "start_quiz":
        if user_id not in approved_users:
            await query.edit_message_text("⚠️ يجب الاشتراك أولاً قبل دخول الامتحان.")
            return
        if user_id in played_users:
            await query.edit_message_text("⚠️ لقد قمت بحل هذا السؤال مسبقاً.")
            return

        played_users.add(user_id)
        approved_users.remove(user_id)

        options_buttons = []
        for idx, opt in enumerate(QUIZ_DATA["options"]):
            options_buttons.append([InlineKeyboardButton(opt, callback_data=f"ans_{idx}")])

        time_limit = QUIZ_DATA["time_limit"]
        msg = await query.edit_message_text(
            f"⏱️ *الوقت المتاح: {time_limit} ثانية*\n\n"
            f"❓ *السؤال:*\n{QUIZ_DATA['question']}",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(options_buttons)
        )

        task = asyncio.create_task(quiz_timer(context, user_id, msg.message_id, time_limit))
        active_timers[user_id] = task

    elif data.startswith("ans_"):
        if user_id not in active_timers:
            await query.answer("⏳ انتهى الوقت أو تم تسجيل إجابتك بالفعل!", show_alert=True)
            return

        active_timers[user_id].cancel()
        del active_timers[user_id]

        chosen_idx = int(data.split("_")[1])
        user_name = query.from_user.full_name
        username = f"@{query.from_user.username}" if query.from_user.username else "بدون معرف"

        if chosen_idx == QUIZ_DATA["correct_index"]:
            await query.edit_message_text(
                f"🎉 *إجابة صحيحة!*\nإجابتك: *{QUIZ_DATA['options'][chosen_idx]}*\n\n"
                "تم تسجيلك ضمن الفائزين بنجاح، سيتم التواصل معك لتسليم الجائزة 🏆",
                parse_mode="Markdown"
            )
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"🏆 *فائز جديد أجاب إجابة صحيحة!*\nالاسم: {user_name}\nالمعرف: {username}\nID: `{user_id}`",
                parse_mode="Markdown"
            )
        else:
            correct_text = QUIZ_DATA["options"][QUIZ_DATA["correct_index"]]
            await query.edit_message_text(
                f"❌ *للأسف إجابة خاطئة!*\nالإجابة الصحيحة هي: *{correct_text}*\n\nحظ أوفر في التحدي القادم!",
                parse_mode="Markdown"
            )

async def quiz_timer(context: ContextTypes.DEFAULT_TYPE, user_id: int, message_id: int, seconds: int):
    try:
        await asyncio.sleep(seconds)
        if user_id in active_timers:
            del active_timers[user_id]
            await context.bot.edit_message_text(
                chat_id=user_id,
                message_id=message_id,
                text="⏰ *انتهى الوقت المحدد للسؤال!*\nلم يتم تسجيل إجابة، حظ أوفر في المرة القادمة.",
                parse_mode="Markdown"
            )
    except asyncio.CancelledError:
        pass

async def handle_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    state = context.user_data.get("state")

    if update.message.photo and state == "waiting_receipt":
        context.user_data["state"] = None
        photo_file_id = update.message.photo[-1].file_id
        user_name = update.effective_user.full_name
        username = f"@{update.effective_user.username}" if update.effective_user.username else "بدون معرف"

        admin_keyboard = [[
            InlineKeyboardButton("✅ موافقة وتفعيل", callback_data=f"approve_{user_id}"),
            InlineKeyboardButton("❌ رفض", callback_data=f"reject_{user_id}")
        ]]

        await context.bot.send_photo(
            chat_id=ADMIN_ID,
            photo=photo_file_id,
            caption=f"📥 *طلب اشتراك جديد*\nالطالب: {user_name} ({username})\nID: `{user_id}`",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(admin_keyboard)
        )
        await update.message.reply_text("⏳ تم استلام صورة الإيصال وإرسالها للإدارة، سيصلك إشعار فور التفعيل.")

    elif update.message.text and state == "waiting_coupon":
        code = update.message.text.strip()
        if code in VALID_COUPONS:
            VALID_COUPONS.remove(code)
            approved_users.add(user_id)
            context.user_data["state"] = None

            keyboard = [[InlineKeyboardButton("🚀 ابدأ الامتحان الآن", callback_data="start_quiz")]]
            await update.message.reply_text(
                "✅ *تم تفعيل الكوبون بنجاح!*\nاضغط بالأسفل لبدء السؤال فوراً:",
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        else:
            await update.message.reply_text("❌ الكود غير صحيح أو تم استخدامه مسبقاً. تأكد من الكود وأعد إرساله أو اضغط /start")

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.PHOTO | (filters.TEXT & ~filters.COMMAND), handle_messages))
    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
