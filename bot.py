import ast, re

with open("scambot_mine_updated (1).py", "r", encoding="utf-8") as f:
    src = f.read()

# 1. Add lang import right after set_user_language
target_import = """def set_user_language(uid: int, lang: str):
    with db() as c:
        c.execute("UPDATE users SET language=? WHERE user_id=?", (lang, uid))"""

replacement_import = """def set_user_language(uid: int, lang: str):
    with db() as c:
        c.execute("UPDATE users SET language=? WHERE user_id=?", (lang, uid))

from lang import SUPPORTED_LANGS, language_keyboard, tr as _tr

def tr(uid: int | None, key: str, **kwargs) -> str:
    return _tr(db, uid, key, **kwargs)"""

assert target_import in src, "target_import not found"
src = src.replace(target_import, replacement_import, 1)

# 2. Update set_my_commands in on_startup
old_cmds = 'await app.bot.set_my_commands([("start", "Start the bot")])'
new_cmds = 'await app.bot.set_my_commands([("start", "Start the bot"), ("lang", "Change language / ভাষা পরিবর্তন")])'
assert old_cmds in src, "old_cmds not found"
src = src.replace(old_cmds, new_cmds, 1)

# 3. Update send_welcome
old_welcome = '''async def send_welcome(message, tg_user):
    if setting("plan_enabled", "1") == "1":
        plan_rows = [
            (f"{pe('plan_title')} Subscription", "Buy a plan with your balance"),
        ]
    else:
        plan_rows = [(f"{pe('plan_title')} Subscription", "Coming soon")]
    text = table_card(f"Welcome, {tg_user.first_name or 'User'}!", "star", [
        (f"{pe('star')} Free Earn", "Earn rewards through the web app"),
        (f"{pe('plan_hour')} Mining System", "Start mining and claim your earnings"),
        ("🤖 Robot System", "Activate robots to earn while mining"),
        (f"{pe('support')} Help", "Tap Support anytime"),
    ] + plan_rows, footer=f"{pe('check')} Choose a button below to start.")
    await reply_card(message, text, user_keyboard(tg_user.id))'''

new_welcome = '''async def send_welcome(message, tg_user):
    uid = tg_user.id
    if setting("plan_enabled", "1") == "1":
        plan_rows = [
            (f"{pe('plan_title')} Subscription", tr(uid, "welcome_sub")),
        ]
    else:
        plan_rows = [(f"{pe('plan_title')} Subscription", tr(uid, "welcome_sub_soon"))]
    text = table_card(tr(uid, "welcome_title", name=tg_user.first_name or "User"), "star", [
        (f"{pe('star')} Free Earn", tr(uid, "welcome_free_earn")),
        (f"{pe('plan_hour')} Mining System", tr(uid, "welcome_mining")),
        ("🤖 Robot System", tr(uid, "welcome_robot")),
        (f"{pe('support')} Help", tr(uid, "welcome_help")),
    ] + plan_rows, footer=f"{pe('check')} {tr(uid, 'welcome_footer')}")
    await reply_card(message, text, user_keyboard(uid))'''
assert old_welcome in src, "old_welcome not found"
src = src.replace(old_welcome, new_welcome, 1)

# 4. Update language_command
old_lang_cmd = '''async def language_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    rows = [[_inline_btn("English", callback_data="lang:en", style="primary"),
             _inline_btn("বাংলা", callback_data="lang:bn", style="success")]]
    await update.effective_message.reply_text("Choose your bot language / ভাষা নির্বাচন করুন:",
                                              reply_markup=InlineKeyboardMarkup(rows))'''

new_lang_cmd = '''async def language_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    await update.effective_message.reply_text(
        tr(uid, "choose_lang"),
        reply_markup=language_keyboard(),
    )'''
assert old_lang_cmd in src, "old_lang_cmd not found"
src = src.replace(old_lang_cmd, new_lang_cmd, 1)

# 5. Update callbacks lang:
old_lang_cb = '''    if data.startswith("lang:"):
        lang = data.split(":", 1)[1]
        if lang in ("en", "bn"):
            set_user_language(uid, lang)
        await q.edit_message_text("Language set to English." if lang == "en" else "ভাষা বাংলা করা হয়েছে।")
        await send_welcome(q.message, q.from_user)
        return'''

new_lang_cb = '''    if data.startswith("lang:"):
        lang = data.split(":", 1)[1]
        if lang in SUPPORTED_LANGS:
            set_user_language(uid, lang)
        await q.edit_message_text(tr(uid, "lang_saved"))
        await send_welcome(q.message, q.from_user)
        return'''
assert old_lang_cb in src, "old_lang_cb not found"
src = src.replace(old_lang_cb, new_lang_cb, 1)

# 6. Update blocked messages, force_join_prompt, user_panel, text_handler, deposit, free_earn, mining
replacements = [
    ('await update.message.reply_text(f"{pe(\'warn\')} Your account is blocked.", parse_mode=ParseMode.HTML)',
     'await update.message.reply_text(f"{pe(\'warn\')} {tr(user.id, \'blocked\')}", parse_mode=ParseMode.HTML)'),
    ('await q.message.reply_text("Your account is blocked.")',
     'await q.message.reply_text(tr(uid, "blocked"))'),
    ('await update.message.reply_text("Your account is blocked.")',
     'await update.message.reply_text(tr(uid, "blocked"))'),
    ('f"{pe(\'warn\')} <b>Join all channels, then press Verify.</b>"',
     'f"{pe(\'warn\')} <b>{tr(message.chat_id, \'join_prompt\')}</b>"'),
    ('[_inline_btn("I Joined - Verify", callback_data="force_verify", style="success")]',
     '[_inline_btn(tr(message.chat_id, "verify_btn"), callback_data="force_verify", style="success")]'),
    ('await q.edit_message_text(f"{pe(\'check\')} Membership verified.", parse_mode=ParseMode.HTML)',
     'await q.edit_message_text(f"{pe(\'check\')} {tr(uid, \'verified\')}", parse_mode=ParseMode.HTML)'),
    ('await q.answer("Please join every required channel first.", show_alert=True)',
     'await q.answer(tr(uid, "join_first"), show_alert=True)'),
    ('text = table_card(\n                "Cannot withdraw",\n                "warn",\n                [\n                    ("Minimum withdraw", f"{symbol()}{money(min_wd)}"),\n                    ("Your balance", f"{symbol()}{money(user[\'balance\'])}"),\n                ],\n            )',
     'text = table_card(\n                tr(uid, "cannot_withdraw"),\n                "warn",\n                [\n                    (tr(uid, "min_withdraw"), f"{symbol()}{money(min_wd)}"),\n                    (tr(uid, "your_balance"), f"{symbol()}{money(user[\'balance\'])}"),\n                ],\n            )'),
    ('await update.message.reply_text(withdraw_prompt(), parse_mode=ParseMode.HTML)',
     'await update.message.reply_text(withdraw_prompt(uid), parse_mode=ParseMode.HTML)'),
    ('await q.message.reply_text(withdraw_prompt(), parse_mode=ParseMode.HTML)',
     'await q.message.reply_text(withdraw_prompt(uid), parse_mode=ParseMode.HTML)'),
    ('await update.message.reply_text("Tap a button below.", reply_markup=user_keyboard(uid))',
     'await update.message.reply_text(tr(uid, "tap_btn"), reply_markup=user_keyboard(uid))'),
    ('await update.message.reply_text("This feature is currently disabled by the admin.")',
     'await update.message.reply_text(tr(uid, "feature_disabled"))'),
    ('await update.message.reply_text("Enter a valid amount.")',
     'await update.message.reply_text(tr(uid, "invalid_amount"))'),
    ('await update.message.reply_text("Tap a payment method button.")',
     'await update.message.reply_text(tr(uid, "tap_method"))'),
    ('await update.message.reply_text("এই wallet টি এখন বন্ধ আছে। আবার Withdraw চাপুন।")',
     'await update.message.reply_text(tr(uid, "wallet_off"))'),
    ('await update.message.reply_text("সঠিক number দিন (কমপক্ষে ৯ সংখ্যা, শুধু digit)।")',
     'await update.message.reply_text(tr(uid, "invalid_account"))'),
    ('await update.message.reply_text("Not enough balance.")',
     'await update.message.reply_text(tr(uid, "not_enough_balance"))'),
    ('await message.reply_text("Free Earn শীঘ্রই আসছে।")',
     'await message.reply_text(tr(message.chat_id, "free_earn_soon"))'),
    ('f"{pe(\'star\')} <b>Tap the button below to open Free Earn.</b>"',
     'f"{pe(\'star\')} <b>{tr(message.chat_id, \'free_earn_open\')}</b>"'),
    ('return False, "Robot is not available."',
     'return False, tr(uid, "robot_active", kind="Robot") if False else "Robot is not available."'),
    ('return False, f"একটি {\'Robot\' if auto else \'Booster\'} এখনো চালু আছে।"',
     'return False, tr(uid, "robot_active", kind="Robot" if auto else "Booster")'),
    ('return False, f"Balance কম। দরকার {symbol()}{money(cost)}। আগে Deposit করুন।"',
     'return False, tr(uid, "robot_low_bal", cost=f"{symbol()}{money(cost)}")'),
    ('return True, f"{r[\'name\']} চালু হয়েছে।"',
     'return True, tr(uid, "robot_started", name=r[\'name\'])'),
    ('return True, f"{symbol()}{money(amount)} আপনার Balance এ যোগ হয়েছে।"',
     'return True, tr(uid, "claim_added", amount=f"{symbol()}{money(amount)}")'),
    ('return False, "Withdraw: Opening Soon"',
     'return False, tr(uid, "wd_soon")'),
    ('return False, "আগে bot এ গিয়ে channel এ join করুন।"',
     'return False, tr(uid, "wd_join_first")'),
    ('return False, "Payment method বেছে নিন।"',
     'return False, tr(uid, "wd_pick_method")'),
    ('return False, f"Minimum withdraw {symbol()}{money(mining_wd_min(m))}"',
     'return False, tr(uid, "wd_min_msg", amount=f"{symbol()}{money(mining_wd_min(m))}")'),
    ('return False, "Account number / UID সঠিক নয়।"',
     'return False, tr(uid, "wd_bad_acc")'),
    ('return True, f"Withdraw request পাঠানো হয়েছে। ID: {code} | {value} | {m[\'name\']}"',
     'return True, tr(uid, "wd_sent", code=code, value=value, method=m[\'name\'])'),
    ('return {"ok": False, "message": "Bot থেকে Free Earn আবার খুলুন।"}',
     'return {"ok": False, "message": tr(uid, "reopen_webapp")}'),
    ('return "নেই"',
     'return tr(uid, "mining_none")'),
]

for old, new in replacements:
    src = src.replace(old, new)

# Also update withdraw_prompt signature to accept optional uid
src = src.replace(
    'def withdraw_prompt() -> str:\n    example = "5" if currency() == "USD" else "500"\n    return (f"{pe(\'withdraw\')} কত withdraw করতে চান?\\nAmount <b>{currency()} ({symbol()})</b> তে লিখুন।\\n"\n            f"ex: <code>{example}</code>")',
    'def withdraw_prompt(uid: int | None = None) -> str:\n    example = "5" if currency() == "USD" else "500"\n    return f"{pe(\'withdraw\')} " + tr(uid, "withdraw_prompt", currency=currency(), symbol=symbol(), example=example)',
    1
)

# Parse AST to confirm valid Python
ast.parse(src)
with open("main.py", "w", encoding="utf-8") as f:
    f.write(src)
print("main.py generated and AST-verified successfully. Lines:", len(src.splitlines()))
