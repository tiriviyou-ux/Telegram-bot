import time
import bot

_orig_setup = getattr(bot, "setup_bot_commands", None)
if callable(_orig_setup):
    def _safe_setup(*a, **kw):
        for i in range(5):
            try:
                return _orig_setup(*a, **kw)
            except Exception as e:
                print(f"⚠️ setup_bot_commands ព្យាយាមម្ដងទៀត ({i+1}/5):", e)
                time.sleep(2)
    bot.setup_bot_commands = _safe_setup

_orig_poll = bot.bot.infinity_polling
bot.bot.infinity_polling = lambda *a, **kw: None

import clean_addon

bot.bot.infinity_polling = _orig_poll

try:
    bot.setup_bot_commands()
except Exception as e:
    print("⚠️ setup_bot_commands warning:", e)

print("✅ BOT ដើម (គ្មានលាយបតថ្មី) + មុខងារបន្ថែម កំពុងដំណើរការ...")
bot.bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
