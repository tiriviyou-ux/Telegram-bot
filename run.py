import time
import bot
import price_cmd

bot.setup_bot_commands()
while True:
    try:
        print("Bot + /កែតម្លៃ កំពុងដំណើរការ...")
        bot.bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
    except Exception as e:
        print("បណ្តាញដាច់ កំពុងតភ្ជាប់ឡើងវិញ...", e)
        time.sleep(2)
