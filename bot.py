import json
import math
import os
import random
import re
import string
import time
import requests
import telebot

BOT_TOKEN = "9248011125:AAGq8-iK0LQ_r2CcAf3jCXeyASIIxPZI74k"
OWNER_ID = 6214336913
ADMIN_ID = OWNER_ID
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "ដាក់_GEMINI_API_KEY_របស់បងនៅទីនេះ")
CONFIG_FILE = "config.json"
STATE_FILE = "bot_state.json"
QR_DIR = "qr_images"

DEFAULT_QR_HEADER = (
    "⚡ <b>បញ្ចូលទឹកប្រាក់រហ័ស — ទទួល Key ភ្លាមៗ!</b>\n"
    "🔥 <i>ស្កេន QR ឬវេរប្រាក់ខាងក្រោម រួចវាយចំនួនទឹកប្រាក់ (ឧ. <code>5</code> ឬ <code>$5.00</code>) "
    "ហើយផ្ញើរូបវិក្កយបត្រមកកាន់ Bot នេះ ដើម្បីរង់ចាំ Admin អនុម័ត!</i>"
)

DEFAULT_BUTTONS = {
    "account": {"text": "ACCOUNT", "style": "primary", "emoji_id": ""},
    "add_funds": {"text": "ADD FUNDS", "style": "primary", "emoji_id": ""},
    "buy_now": {"text": "BUY NOW", "style": "success", "emoji_id": ""},
    "shop": {"text": "ហាងលក់ Key", "style": "primary", "emoji_id": ""},
    "my_keys": {"text": "Key របស់ខ្ញុំ", "style": "primary", "emoji_id": ""},
    "how_to_buy": {"text": "របៀបទិញ", "style": "primary", "emoji_id": ""},
    "language": {"text": "ភាសា", "style": "primary", "emoji_id": ""},
    "support": {"text": "ជំនួយ", "style": "primary", "emoji_id": ""},
    "transfer": {"text": "ផ្ទេរប្រាក់", "style": "primary", "emoji_id": ""},
    "back": {"text": "← ត្រឡប់", "style": "primary", "emoji_id": ""},
    "back_shop": {"text": "← ត្រឡប់ទៅហាងលក់", "style": "primary", "emoji_id": ""},
    "prev_page": {"text": "← មុន", "style": "primary", "emoji_id": ""},
    "next_page": {"text": "បន្ទាប់ →", "style": "primary", "emoji_id": ""},
}

bot = telebot.TeleBot(BOT_TOKEN)
waiting_qr_admins = set()
waiting_broadcast_admins = set()
waiting_stock_admin = {}
waiting_video_admin = {}
user_pending_amount = {}
user_pending_qty = {}
user_pending_transfer = {}
pending_topups = {}


def load_state():
    default_state = {"users": [], "usernames": {}, "balances": {}, "keys": {}}
    if not os.path.exists(STATE_FILE):
        return default_state
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return default_state
        data.setdefault("users", [])
        data.setdefault("usernames", {})
        data.setdefault("balances", {})
        data.setdefault("keys", {})
        return data
    except Exception:
        return default_state


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


bot_state = load_state()


def track_user(user_obj):
    if not user_obj:
        return
    uid_str = str(user_obj.id)
    changed = False
    if uid_str not in bot_state["users"]:
        bot_state["users"].append(uid_str)
        changed = True
    uname = (user_obj.username or "").strip().lstrip("@").lower()
    if uname and bot_state["usernames"].get(uname) != uid_str:
        bot_state["usernames"][uname] = uid_str
        changed = True
    if changed:
        save_state(bot_state)


def find_user_by_username(raw_username: str):
    clean = (raw_username or "").strip().lstrip("@").lower()
    if not clean:
        return None
    uid_str = bot_state["usernames"].get(clean)
    return int(uid_str) if uid_str else None


def get_balance(user_id):
    return round(float(bot_state["balances"].get(str(user_id), 0.0)), 2)


def add_balance(user_id, amount):
    uid_str = str(user_id)
    new_bal = round(get_balance(user_id) + float(amount), 2)
    bot_state["balances"][uid_str] = new_bal
    save_state(bot_state)
    return new_bal


def deduct_balance(user_id, amount):
    uid_str = str(user_id)
    amt = round(float(amount), 2)
    cur = get_balance(user_id)
    if cur + 1e-9 < amt:
        raise ValueError("សមតុល្យមិនគ្រប់គ្រាន់ទេ។")
    new_bal = round(max(0.0, cur - amt), 2)
    bot_state["balances"][uid_str] = new_bal
    save_state(bot_state)
    return new_bal


def get_user_keys(user_id):
    return list(bot_state["keys"].get(str(user_id), []))


def add_user_key(user_id, item):
    uid_str = str(user_id)
    bot_state["keys"].setdefault(uid_str, []).append(item)
    save_state(bot_state)


DEFAULT_CONFIG_FALLBACK = {
    "owner_id": OWNER_ID,
    "admin_ids": [OWNER_ID],
    "contact_admin_id": OWNER_ID,
    "support_contact": "@Username_របស់បង",
    "payment_info": "សូមវេរប្រាក់មកកាន់ ABA: 000 000 000 រួចផ្ញើវិក្កយបត្រ និង ID របស់អ្នកមកកាន់ Admin។",
    "qr_caption_header": DEFAULT_QR_HEADER,
    "qr_photo_url": "",
    "qr_photo_path": "",
    "page_size": 8,
    "buttons": DEFAULT_BUTTONS,
    "mods": {
        "all_in_one": {
            "name": "ម៉ូតបាញ់ក្បាល+បាញ់ខ្លួនចូលក្បាល+បាញ់ធ្លុះ+រត់លឿន",
            "style": "success",
            "emoji_id": "",
            "video_file_id": "",
            "video_url": "",
            "plans": {
                "1d": {"label": "1 ថ្ងៃ", "price": 2.0, "stock": []},
                "7d": {"label": "7 ថ្ងៃ", "price": 7.0, "stock": []},
                "30d": {"label": "30 ថ្ងៃ", "price": 15.0, "stock": []},
            },
        }
    },
}


def load_config():
    if not os.path.exists(CONFIG_FILE):
        return json.loads(json.dumps(DEFAULT_CONFIG_FALLBACK))
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    cfg.setdefault("owner_id", OWNER_ID)
    cfg.setdefault("admin_ids", [cfg["owner_id"]])
    if int(cfg["owner_id"]) not in [int(x) for x in cfg["admin_ids"]]:
        cfg["admin_ids"].insert(0, int(cfg["owner_id"]))
    cfg.setdefault("contact_admin_id", cfg["owner_id"])
    cfg.setdefault("support_contact", "@Username_របស់បង")
    cfg.setdefault("payment_info", "សូមវេរប្រាក់មកកាន់ ABA: 000 000 000 រួចផ្ញើវិក្កយបត្រ និង ID របស់អ្នកមកកាន់ Admin។")
    cfg.setdefault("qr_caption_header", DEFAULT_QR_HEADER)
    cfg.setdefault("qr_photo_url", "")
    cfg.setdefault("qr_photo_path", "")
    cfg.setdefault("page_size", 8)
    if "buttons" not in cfg or not isinstance(cfg["buttons"], dict):
        cfg["buttons"] = {}
    for k, v in DEFAULT_BUTTONS.items():
        raw = cfg["buttons"].get(k)
        if isinstance(raw, dict):
            cfg["buttons"][k] = {
                "text": str(raw.get("text", v["text"])),
                "style": str(raw.get("style", v["style"]) or ""),
                "emoji_id": str(raw.get("emoji_id", v["emoji_id"]) or ""),
            }
        elif isinstance(raw, str):
            cfg["buttons"][k] = {"text": raw, "style": v["style"], "emoji_id": v["emoji_id"]}
        else:
            cfg["buttons"][k] = dict(v)
    if "mods" not in cfg or not isinstance(cfg["mods"], dict):
        cfg["mods"] = {}
    for mod_id, mod_data in cfg["mods"].items():
        if isinstance(mod_data, dict):
            mod_data.setdefault("style", "success")
            mod_data.setdefault("emoji_id", "")
            mod_data.setdefault("video_file_id", "")
            mod_data.setdefault("video_url", "")
            mod_data.setdefault("plans", {})
            for p_id, p_info in mod_data["plans"].items():
                if isinstance(p_info, dict):
                    p_info.setdefault("stock", [])
    return cfg


def save_config(data):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def is_owner(user_id):
    cfg = load_config()
    return int(user_id) == int(cfg.get("owner_id", OWNER_ID))


def is_admin(user_id):
    cfg = load_config()
    uid = int(user_id)
    if uid == int(cfg.get("owner_id", OWNER_ID)):
        return True
    return uid in [int(x) for x in cfg.get("admin_ids", [])]


def get_all_admin_ids(cfg=None):
    if cfg is None:
        cfg = load_config()
    ids = set([int(cfg.get("owner_id", OWNER_ID))])
    for x in cfg.get("admin_ids", []):
        ids.add(int(x))
    return list(ids)


def resolve_contact_display(cfg=None):
    if cfg is None:
        cfg = load_config()
    target_id = int(cfg.get("contact_admin_id", cfg.get("owner_id", OWNER_ID)))
    try:
        chat_info = tg_api("getChat", {"chat_id": target_id})
        uname = (chat_info.get("username") or "").strip()
        if uname:
            return f"@{uname} (ID: <code>{target_id}</code>)"
        full_name = (chat_info.get("first_name") or "").strip() or "Admin"
        return f"<b>{full_name}</b> (ID: <code>{target_id}</code>)"
    except Exception:
        return f"{cfg.get('support_contact', '@Username_របស់បង')} (ID: <code>{target_id}</code>)"


def build_button_obj(text: str, style: str = "primary", emoji_id: str = "", callback_data: str = None):
    btn = {"text": text}
    if callback_data is not None:
        btn["callback_data"] = callback_data
    if style in ("primary", "success", "danger"):
        btn["style"] = style
    if emoji_id and str(emoji_id).strip():
        btn["icon_custom_emoji_id"] = str(emoji_id).strip()
    return btn


def build_inline_markup(rows):
    return json.dumps({"inline_keyboard": rows}, ensure_ascii=False)


def build_reply_markup(rows, resize_keyboard=True):
    return json.dumps(
        {
            "keyboard": rows,
            "resize_keyboard": resize_keyboard,
        },
        ensure_ascii=False,
    )


def tg_api(method: str, payload: dict):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    resp = requests.post(url, json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("description", "Telegram API error"))
    return data.get("result")


def send_styled_photo(chat_id, photo, caption, reply_markup=None):
    if hasattr(photo, "read"):
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
        data = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}
        if reply_markup:
            data["reply_markup"] = reply_markup
        resp = requests.post(url, data=data, files={"photo": photo}, timeout=30)
        resp.raise_for_status()
        res = resp.json()
        if not res.get("ok"):
            raise RuntimeError(res.get("description", "sendPhoto error"))
        return res.get("result")

    payload = {
        "chat_id": chat_id,
        "photo": photo,
        "caption": caption,
        "parse_mode": "HTML",
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return tg_api("sendPhoto", payload)


def send_styled_message(chat_id, text, reply_markup=None):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return tg_api("sendMessage", payload)


def edit_styled_message(chat_id, message_id, text, reply_markup=None):
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return tg_api("editMessageText", payload)


def deliver_item_to_user(chat_id, mod_name, plan_label, item_entry):
    if isinstance(item_entry, dict):
        itype = item_entry.get("type", "text")
        if itype == "document" and item_entry.get("file_id"):
            tg_api(
                "sendDocument",
                {
                    "chat_id": chat_id,
                    "document": item_entry["file_id"],
                    "caption": (
                        f"📦 <b>ម៉ូត៖</b> {mod_name}\n"
                        f"⏳ <b>រយៈពេល៖</b> {plan_label}\n"
                        f"📄 <b>ហ្វាល់៖</b> {item_entry.get('file_name', 'file')}"
                    ),
                    "parse_mode": "HTML",
                },
            )
            return f"[File: {item_entry.get('file_name', 'file')}]"
        if itype == "video" and item_entry.get("file_id"):
            tg_api(
                "sendVideo",
                {
                    "chat_id": chat_id,
                    "video": item_entry["file_id"],
                    "caption": f"📦 <b>ម៉ូត៖</b> {mod_name} ({plan_label})",
                    "parse_mode": "HTML",
                },
            )
            return "[Video Item]"
        return str(item_entry.get("value", ""))
    return str(item_entry)


def send_mod_video_if_set(chat_id, mod_data):
    v_file_id = (mod_data.get("video_file_id") or "").strip()
    v_url = (mod_data.get("video_url") or "").strip()
    caption = f"🎬 <b>វីដេអូបង្ហាញម៉ូត៖</b> {mod_data.get('name', '')}"
    try:
        if v_file_id:
            tg_api("sendVideo", {"chat_id": chat_id, "video": v_file_id, "caption": caption, "parse_mode": "HTML"})
        elif v_url:
            tg_api("sendVideo", {"chat_id": chat_id, "video": v_url, "caption": caption, "parse_mode": "HTML"})
    except Exception:
        pass


def process_key_purchase(chat_id, user_id, mod_id, plan_id, qty=1):
    cfg = load_config()
    mod_info = cfg["mods"].get(mod_id)
    if not mod_info:
        send_styled_message(chat_id, "❌ រកមិនឃើញម៉ូតនេះទេ។")
        return False
    plan = mod_info.get("plans", {}).get(plan_id)
    if not plan:
        send_styled_message(chat_id, "❌ កញ្ចប់នេះត្រូវបានកែប្រែ។")
        return False

    qty = max(1, int(qty))
    stock_list = plan.get("stock", [])
    if len(stock_list) < qty:
        send_styled_message(
            chat_id,
            f"⚠️ <b>អស់ស្តុក!</b>\n"
            f"📦 ម៉ូត៖ {mod_info['name']} ({plan['label']})\n"
            f"📊 ស្តុកនៅសល់៖ <b>{len(stock_list)}</b> (អ្នកចង់បាន <b>{qty}</b>)\n"
            f"សូមរង់ចាំ Admin បន្ថែមស្តុកបន្ថែម។",
        )
        return False

    unit_price = float(plan["price"])
    total_price = round(unit_price * qty, 2)
    current_bal = get_balance(user_id)
    if current_bal + 1e-9 < total_price:
        send_styled_message(
            chat_id,
            f"❌ ទឹកប្រាក់មិនគ្រប់! ត្រូវការ <b>${total_price:.2f}</b> ({qty} x ${unit_price:.2f}) "
            f"តែអ្នកមាន <b>${current_bal:.2f}</b>។",
        )
        return False

    taken_items = []
    for _ in range(qty):
        taken_items.append(stock_list.pop(0))
    cfg["mods"][mod_id]["plans"][plan_id]["stock"] = stock_list
    save_config(cfg)

    try:
        new_bal = deduct_balance(user_id, total_price)
    except Exception:
        cfg = load_config()
        cfg["mods"][mod_id]["plans"][plan_id]["stock"] = taken_items + cfg["mods"][mod_id]["plans"][plan_id].get("stock", [])
        save_config(cfg)
        send_styled_message(chat_id, "❌ ទឹកប្រាក់មិនគ្រប់គ្រាន់ទេ!")
        return False

    delivered_labels = []
    for item in taken_items:
        disp = deliver_item_to_user(chat_id, mod_info["name"], plan["label"], item)
        delivered_labels.append(disp)
        add_user_key(user_id, {"mod": mod_info["name"], "plan": plan["label"], "key": disp})

    keys_formatted = "\n".join(f"  • <code>{k}</code>" for k in delivered_labels)
    send_styled_message(
        chat_id,
        f"✅ <b>ទិញបានជោគជ័យ!</b>\n\n"
        f"📦 ម៉ូត៖ {mod_info['name']}\n"
        f"⏳ រយៈពេល៖ {plan['label']}\n"
        f"🔢 ចំនួន៖ <b>{qty}</b>\n"
        f"🔑 Key / ទំនិញ៖\n{keys_formatted}\n"
        f"💵 តម្លៃសរុប៖ <b>${total_price:.2f}</b>\n"
        f"💰 សមតុល្យនៅសល់៖ <b>${new_bal:.2f}</b>",
    )
    send_mod_video_if_set(chat_id, mod_info)
    return True


def add_admin_id(target_admin_id: int) -> str:
    cfg = load_config()
    uid = int(target_admin_id)
    admins = [int(x) for x in cfg.get("admin_ids", [])]
    if uid not in admins:
        admins.append(uid)
    cfg["admin_ids"] = admins
    save_config(cfg)
    return f"✅ បានបន្ថែម Admin ID <code>{uid}</code> (សិទ្ធគ្រប់គ្រងដូច Owner លើកលែងតែដក Admin/Owner)។"


def remove_admin_id(actor_id: int, target_admin_id: int) -> str:
    if not is_owner(actor_id):
        return "⛔ មានតែ Owner ប៉ុណ្ណោះដែលអាចដក Admin ID ចេញបាន។"
    uid = int(target_admin_id)
    if uid == int(OWNER_ID):
        return "⚠️ មិនអាចដក Owner ID ចេញបានទេ។"
    cfg = load_config()
    cfg["admin_ids"] = [int(x) for x in cfg.get("admin_ids", []) if int(x) != uid]
    save_config(cfg)
    return f"✅ បានដក Admin ID <code>{uid}</code> ចេញរួចរាល់។"


def set_contact_admin(contact_user_id: int) -> str:
    cfg = load_config()
    cfg["contact_admin_id"] = int(contact_user_id)
    save_config(cfg)
    disp = resolve_contact_display(cfg)
    return f"✅ បានកំណត់ Admin ទាក់ទងទៅជា {disp} រួចរាល់។"


def admin_topup_user(target_user_id: int, amount: float) -> str:
    amt = float(amount)
    if amt <= 0:
        return "⚠️ ចំនួនទឹកប្រាក់ត្រូវតែធំជាង 0។"
    new_bal = add_balance(int(target_user_id), amt)
    try:
        send_styled_message(
            int(target_user_id),
            f"💵 <b>Admin បានបញ្ចូលទឹកប្រាក់ +${amt:.2f} ចូលគណនីរបស់អ្នក!</b>\n"
            f"💰 សមតុល្យបច្ចុប្បន្ន៖ <b>${new_bal:.2f}</b>",
        )
    except Exception:
        pass
    return f"✅ បានបញ្ចូល +${amt:.2f} ឲ្យ User ID <code>{target_user_id}</code> (សមតុល្យថ្មី: <b>${new_bal:.2f}</b>)។"


def admin_deduct_user(target_user_id: int, amount: float) -> str:
    amt = float(amount)
    if amt <= 0:
        return "⚠️ ចំនួនទឹកប្រាក់ត្រូវតែធំជាង 0។"
    new_bal = deduct_balance(int(target_user_id), amt)
    try:
        send_styled_message(
            int(target_user_id),
            f"💸 <b>Admin បានដកទឹកប្រាក់ -${amt:.2f} ពីគណនីរបស់អ្នក។</b>\n"
            f"💰 សមតុល្យបច្ចុប្បន្ន៖ <b>${new_bal:.2f}</b>",
        )
    except Exception:
        pass
    return f"✅ បានដក -${amt:.2f} ពី User ID <code>{target_user_id}</code> (សមតុល្យថ្មី: <b>${new_bal:.2f}</b>)។"


def list_users_balances() -> str:
    users = bot_state.get("users", [])
    if not users:
        return "មិនទាន់មានអ្នកប្រើប្រាស់ក្នុងប្រព័ន្ធនៅឡើយទេ។"
    lines = ["👥 <b>បញ្ជីអ្នកប្រើប្រាស់ និងសមតុល្យ៖</b>\n"]
    rev_uname = {v: k for k, v in bot_state.get("usernames", {}).items()}
    for u_str in users[:50]:
        bal = get_balance(int(u_str))
        uname = rev_uname.get(u_str)
        u_tag = f"@{uname}" if uname else "គ្មាន Username"
        lines.append(f"• ID <code>{u_str}</code> | {u_tag} — <b>${bal:.2f}</b>")
    return "\n".join(lines)


def set_mod_video(mod_key: str, video_url: str = "", video_file_id: str = "") -> str:
    cfg = load_config()
    if mod_key not in cfg["mods"]:
        return f"❌ រកមិនឃើញម៉ូត '{mod_key}' ទេ។"
    if video_url is not None and str(video_url).strip():
        cfg["mods"][mod_key]["video_url"] = str(video_url).strip()
    if video_file_id is not None and str(video_file_id).strip():
        cfg["mods"][mod_key]["video_file_id"] = str(video_file_id).strip()
    save_config(cfg)
    return f"✅ បានកំណត់វីដេអូសម្រាប់ម៉ូត '{cfg['mods'][mod_key]['name']}' រួចរាល់។"


def add_stock_items(mod_key: str, plan_key: str, items: list) -> str:
    cfg = load_config()
    if mod_key not in cfg["mods"]:
        return f"❌ រកមិនឃើញម៉ូត '{mod_key}' ទេ។"
    plans = cfg["mods"][mod_key].setdefault("plans", {})
    if plan_key not in plans:
        plans[plan_key] = {"label": plan_key, "price": 1.0, "stock": []}
    plans[plan_key].setdefault("stock", [])
    clean_items = [x for x in items if x]
    plans[plan_key]["stock"].extend(clean_items)
    save_config(cfg)
    total_now = len(plans[plan_key]["stock"])
    return f"✅ បានបន្ថែមស្តុក <b>{len(clean_items)}</b> ទៅ {cfg['mods'][mod_key]['name']} ({plans[plan_key]['label']}) — ស្តុកសរុបឥឡូវ៖ <b>{total_now}</b>។"


def clear_stock_items(mod_key: str, plan_key: str = "") -> str:
    cfg = load_config()
    if mod_key not in cfg["mods"]:
        return f"❌ រកមិនឃើញម៉ូត '{mod_key}' ទេ។"
    plans = cfg["mods"][mod_key].get("plans", {})
    if plan_key:
        if plan_key not in plans:
            return f"❌ រកមិនឃើញកញ្ចប់ '{plan_key}' ទេ។"
        plans[plan_key]["stock"] = []
        save_config(cfg)
        return f"✅ បានលុបស្តុកទាំងអស់នៃ {cfg['mods'][mod_key]['name']} ({plans[plan_key]['label']}) រួចរាល់។"
    for p in plans.values():
        p["stock"] = []
    save_config(cfg)
    return f"✅ បានលុបស្តុកទាំងអស់នៃម៉ូត '{cfg['mods'][mod_key]['name']}' រួចរាល់។"


def remove_plan(mod_key: str, plan_key: str) -> str:
    cfg = load_config()
    if mod_key not in cfg["mods"]:
        return f"❌ រកមិនឃើញម៉ូត '{mod_key}' ទេ។"
    plans = cfg["mods"][mod_key].get("plans", {})
    if plan_key in plans:
        removed = plans.pop(plan_key)
        save_config(cfg)
        return f"✅ បានលុបតម្លៃ/កញ្ចប់ '{removed.get('label', plan_key)}' ចេញពី '{cfg['mods'][mod_key]['name']}' រួចរាល់។"
    return f"❌ រកមិនឃើញកញ្ចប់ '{plan_key}' ទេ។"


def set_qr_url(qr_url: str) -> str:
    cfg = load_config()
    cfg["qr_photo_url"] = qr_url.strip()
    cfg["qr_photo_path"] = ""
    save_config(cfg)
    return "បានកំណត់រូប QR បង់ប្រាក់ (URL) រួចរាល់។"


def clear_qr() -> str:
    cfg = load_config()
    cfg["qr_photo_url"] = ""
    cfg["qr_photo_path"] = ""
    save_config(cfg)
    return "បានលុបរូប QR បង់ប្រាក់ចេញរួចរាល់។"


def set_mod_plan_price(mod_key: str, plan_key: str, label: str, price: float) -> str:
    cfg = load_config()
    mods = cfg["mods"]
    if mod_key not in mods:
        mods[mod_key] = {
            "name": mod_key.upper(),
            "style": "success",
            "emoji_id": "",
            "video_file_id": "",
            "video_url": "",
            "plans": {},
        }
    existing_stock = mods[mod_key]["plans"].get(plan_key, {}).get("stock", [])
    mods[mod_key]["plans"][plan_key] = {"label": label, "price": float(price), "stock": existing_stock}
    save_config(cfg)
    return f"✅ បានកែតម្លៃ {mods[mod_key]['name']} ({label}) ទៅជា ${float(price):.2f} រួចរាល់។"


def add_or_rename_mod(
    mod_key: str,
    display_name: str = "",
    replace_text: str = "",
    with_text: str = "",
    style: str = "",
    emoji_id: str = "",
) -> str:
    cfg = load_config()
    mods = cfg["mods"]
    if mod_key not in mods:
        mods[mod_key] = {
            "name": display_name or mod_key.upper(),
            "style": style if style in ("primary", "success", "danger") else "success",
            "emoji_id": str(emoji_id or "").strip(),
            "video_file_id": "",
            "video_url": "",
            "plans": {
                "1d": {"label": "1 ថ្ងៃ", "price": 2.0, "stock": []},
                "7d": {"label": "7 ថ្ងៃ", "price": 7.0, "stock": []},
                "30d": {"label": "30 ថ្ងៃ", "price": 15.0, "stock": []},
            },
        }
        final_name = mods[mod_key]["name"]
    else:
        old_name = mods[mod_key]["name"]
        if replace_text and replace_text in old_name:
            final_name = old_name.replace(replace_text, with_text).strip()
        elif display_name:
            final_name = display_name
        else:
            final_name = old_name
        mods[mod_key]["name"] = final_name
        if style in ("primary", "success", "danger"):
            mods[mod_key]["style"] = style
        if emoji_id is not None and str(emoji_id).strip():
            mods[mod_key]["emoji_id"] = str(emoji_id).strip()
    save_config(cfg)
    return f"✅ បានកែម៉ូត ({mod_key}) ទៅជា '{final_name}' រួចរាល់។"


def rename_button(button_key: str, new_label: str = "", style: str = "", emoji_id: str = "") -> str:
    cfg = load_config()
    if button_key not in DEFAULT_BUTTONS:
        return f"មិនស្គាល់ឈ្មោះគន្លឹះប៊ូតុង '{button_key}' ទេ។"
    btn_cfg = cfg["buttons"].get(button_key, dict(DEFAULT_BUTTONS[button_key]))
    if new_label:
        btn_cfg["text"] = new_label
    if style in ("primary", "success", "danger"):
        btn_cfg["style"] = style
    if emoji_id is not None and str(emoji_id).strip():
        btn_cfg["emoji_id"] = str(emoji_id).strip()
    cfg["buttons"][button_key] = btn_cfg
    save_config(cfg)
    return f"✅ បានកែប៊ូតុង '{button_key}' (អក្សរ: '{btn_cfg['text']}', ពណ៌: '{btn_cfg['style']}', emoji_id: '{btn_cfg['emoji_id']}') រួចរាល់។"


def remove_mod(mod_key: str) -> str:
    cfg = load_config()
    if mod_key in cfg["mods"]:
        removed_name = cfg["mods"].pop(mod_key)["name"]
        save_config(cfg)
        return f"✅ បានលុបម៉ូត '{removed_name}' ចេញរួចរាល់។"
    return f"❌ រកមិនឃើញម៉ូត '{mod_key}' ទេ។"


def update_bot_settings(support_contact: str = "", payment_info: str = "", qr_caption_header: str = "") -> str:
    cfg = load_config()
    if support_contact:
        cfg["support_contact"] = support_contact
    if payment_info:
        cfg["payment_info"] = payment_info
    if qr_caption_header:
        cfg["qr_caption_header"] = qr_caption_header
    save_config(cfg)
    return "✅ បានកែសម្រួលការកំណត់ Bot រួចរាល់។"


TOOLS_SCHEMA = [
    {
        "functionDeclarations": [
            {
                "name": "rename_button",
                "description": "កែឈ្មោះប៊ូតុង ពណ៌ប៊ូតុង (primary=ខៀវ, success=បៃតង, danger=ក្រហម) ឬ Premium Emoji ID របស់ប៊ូតុង",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "button_key": {"type": "STRING"},
                        "new_label": {"type": "STRING"},
                        "style": {"type": "STRING"},
                        "emoji_id": {"type": "STRING"},
                    },
                    "required": ["button_key"],
                },
            },
            {
                "name": "add_or_rename_mod",
                "description": "បន្ថែមម៉ូតថ្មី កែឈ្មោះម៉ូត ពណ៌ប៊ូតុង ឬ Emoji ID ម៉ូត",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "mod_key": {"type": "STRING"},
                        "display_name": {"type": "STRING"},
                        "replace_text": {"type": "STRING"},
                        "with_text": {"type": "STRING"},
                        "style": {"type": "STRING"},
                        "emoji_id": {"type": "STRING"},
                    },
                    "required": ["mod_key"],
                },
            },
            {
                "name": "set_mod_plan_price",
                "description": "បន្ថែម ឬកែតម្លៃ និងរយៈពេល/ម៉ោងរបស់ម៉ូត",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "mod_key": {"type": "STRING"},
                        "plan_key": {"type": "STRING"},
                        "label": {"type": "STRING"},
                        "price": {"type": "NUMBER"},
                    },
                    "required": ["mod_key", "plan_key", "label", "price"],
                },
            },
            {
                "name": "remove_plan",
                "description": "លុបតម្លៃ ឬកញ្ចប់រយៈពេលរបស់ម៉ូត",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "mod_key": {"type": "STRING"},
                        "plan_key": {"type": "STRING"},
                    },
                    "required": ["mod_key", "plan_key"],
                },
            },
            {
                "name": "add_stock_items",
                "description": "បន្ថែម Key ឬអត្ថបទស្តុកទៅម៉ូត និងកញ្ចប់",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "mod_key": {"type": "STRING"},
                        "plan_key": {"type": "STRING"},
                        "items": {"type": "ARRAY", "items": {"type": "STRING"}},
                    },
                    "required": ["mod_key", "plan_key", "items"],
                },
            },
            {
                "name": "clear_stock_items",
                "description": "លុបស្តុករបស់ម៉ូត ឬកញ្ចប់",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "mod_key": {"type": "STRING"},
                        "plan_key": {"type": "STRING"},
                    },
                    "required": ["mod_key"],
                },
            },
            {
                "name": "add_admin_id",
                "description": "បន្ថែម Admin ID ជំនួយការ (សិទ្ធដូច Owner លើកលែងតែដក Admin)",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "target_admin_id": {"type": "INTEGER"},
                    },
                    "required": ["target_admin_id"],
                },
            },
            {
                "name": "set_contact_admin",
                "description": "កំណត់ User ID Admin ដែលត្រូវទាក់ទង",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "contact_user_id": {"type": "INTEGER"},
                    },
                    "required": ["contact_user_id"],
                },
            },
            {
                "name": "admin_topup_user",
                "description": "បញ្ចូលលុយឲ្យភ្ញៀវតាម User ID",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "target_user_id": {"type": "INTEGER"},
                        "amount": {"type": "NUMBER"},
                    },
                    "required": ["target_user_id", "amount"],
                },
            },
            {
                "name": "admin_deduct_user",
                "description": "ដកប្រាក់អតិថិជនតាម User ID",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "target_user_id": {"type": "INTEGER"},
                        "amount": {"type": "NUMBER"},
                    },
                    "required": ["target_user_id", "amount"],
                },
            },
            {
                "name": "list_users_balances",
                "description": "មើលបញ្ជីអ្នកប្រើ ចំនួនលុយ និង Username របស់គេ",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "set_mod_video",
                "description": "កំណត់ Link វីដេអូបង្ហាញម៉ូតពេលគេទិញ",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "mod_key": {"type": "STRING"},
                        "video_url": {"type": "STRING"},
                        "video_file_id": {"type": "STRING"},
                    },
                    "required": ["mod_key"],
                },
            },
            {
                "name": "set_qr_url",
                "description": "កំណត់ Link រូបភាព QR បង់ប្រាក់",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"qr_url": {"type": "STRING"}},
                    "required": ["qr_url"],
                },
            },
            {
                "name": "clear_qr",
                "description": "លុបរូបភាព QR បង់ប្រាក់",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "remove_mod",
                "description": "លុបឈ្មោះម៉ូតចេញពីបញ្ជី",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"mod_key": {"type": "STRING"}},
                    "required": ["mod_key"],
                },
            },
            {
                "name": "update_bot_settings",
                "description": "កែព័ត៌មានទំនាក់ទំនង វិធីបញ្ចូលលុយ ឬប្រយោគទាក់ទាញលើ QR",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "support_contact": {"type": "STRING"},
                        "payment_info": {"type": "STRING"},
                        "qr_caption_header": {"type": "STRING"},
                    },
                },
            },
        ]
    }
]

TOOL_MAP = {
    "rename_button": rename_button,
    "add_or_rename_mod": add_or_rename_mod,
    "set_mod_plan_price": set_mod_plan_price,
    "remove_plan": remove_plan,
    "add_stock_items": add_stock_items,
    "clear_stock_items": clear_stock_items,
    "add_admin_id": add_admin_id,
    "set_contact_admin": set_contact_admin,
    "admin_topup_user": admin_topup_user,
    "admin_deduct_user": admin_deduct_user,
    "list_users_balances": list_users_balances,
    "set_mod_video": set_mod_video,
    "set_qr_url": set_qr_url,
    "clear_qr": clear_qr,
    "remove_mod": remove_mod,
    "update_bot_settings": update_bot_settings,
}


def ask_gemini_to_edit(instruction: str) -> str:
    if not GEMINI_API_KEY or "ដាក់_GEMINI_API_KEY" in GEMINI_API_KEY:
        return "❌ សូមដាក់ GEMINI_API_KEY ជាមុនសិន។"
    cfg = load_config()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent?key={GEMINI_API_KEY}"
    system_instruction = (
        "អ្នកជាជំនួយការគ្រប់គ្រង Bot លក់ Key នៅលើ Telegram។ "
        "សូមហៅ Function ដែលសមស្រប ដោយផ្អែកលើទិន្នន័យបច្ចុប្បន្នខាងក្រោម។ "
        "ឆ្លើយតបជាភាសាខ្មែរឲ្យខ្លី និងច្បាស់លាស់។\n"
        f"ទិន្នន័យបច្ចុប្បន្ន:\n{json.dumps(cfg, ensure_ascii=False, indent=2)}"
    )
    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": instruction}]}],
        "tools": TOOLS_SCHEMA,
        "generationConfig": {"temperature": 0.2},
    }
    resp = requests.post(url, json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    candidate = data.get("candidates", [{}])[0]
    parts = candidate.get("content", {}).get("parts", [])
    results = []
    for part in parts:
        if "functionCall" in part:
            fn = part["functionCall"]
            fn_name = fn.get("name")
            fn_args = fn.get("args", {})
            if fn_name in TOOL_MAP:
                results.append(TOOL_MAP[fn_name](**fn_args))
        elif "text" in part and part["text"].strip():
            results.append(part["text"].strip())
    return "\n".join(results) if results else "បានអនុវត្តរួចរាល់។"


def parse_amount_from_text(text: str):
    if not text:
        return None
    cleaned = text.strip().replace(",", "")
    m = re.search(r"(?<!\w)(\$?\s*\d+(?:\.\d{1,2})?)\s*\$?(?!\w)", cleaned)
    if not m:
        return None
    num_str = m.group(1).replace("$", "").strip()
    try:
        val = float(num_str)
        if 0.01 <= val <= 100000.0:
            return round(val, 2)
    except ValueError:
        return None
    return None


def send_payment_details(chat_id, user_id, cfg):
    header = cfg.get("qr_caption_header") or DEFAULT_QR_HEADER
    caption = (
        f"{header}\n\n"
        f"💳 {cfg['payment_info']}\n"
        f"🆔 ID របស់អ្នក៖ <code>{user_id}</code>\n"
        f"💰 សមតុល្យបច្ចុប្បន្ន៖ <b>${get_balance(user_id):.2f}</b>"
    )
    qr_path = cfg.get("qr_photo_path", "")
    qr_url = cfg.get("qr_photo_url", "")

    if qr_path and os.path.exists(qr_path):
        with open(qr_path, "rb") as photo_file:
            send_styled_photo(chat_id, photo=photo_file, caption=caption)
    elif qr_url:
        try:
            send_styled_photo(chat_id, photo=qr_url, caption=caption)
        except Exception:
            send_styled_message(chat_id, caption)
    else:
        send_styled_message(chat_id, caption)


def submit_topup_request(user_id, full_name, username, amount, photo_file_id):
    req_id = f"TOP-{int(time.time())}-{random.randint(100, 999)}"
    pending_topups[req_id] = {
        "user_id": user_id,
        "full_name": full_name,
        "username": username or "",
        "amount": float(amount),
        "photo_file_id": photo_file_id,
        "status": "pending",
    }
    markup = build_inline_markup([
        [
            build_button_obj(f"✅ អនុម័ត (+${float(amount):.2f})", style="success", callback_data=f"topup_ok_{req_id}"),
            build_button_obj("❌ បដិសេធ", style="danger", callback_data=f"topup_no_{req_id}"),
        ]
    ])
    uname_str = f"@{username}" if username else "គ្មាន Username"
    admin_caption = (
        "📥 <b>សំណើបញ្ចូលទឹកប្រាក់ថ្មី!</b>\n\n"
        f"🧾 លេខសំណើ៖ <code>{req_id}</code>\n"
        f"👤 ឈ្មោះ៖ <b>{full_name}</b> ({uname_str})\n"
        f"🆔 User ID៖ <code>{user_id}</code>\n"
        f"💵 ចំនួនទឹកប្រាក់៖ <b>${float(amount):.2f}</b>\n"
        f"💰 សមតុល្យបច្ចុប្បន្នរបស់គេ៖ <b>${get_balance(user_id):.2f}</b>"
    )
    for aid in get_all_admin_ids():
        try:
            send_styled_photo(aid, photo=photo_file_id, caption=admin_caption, reply_markup=markup)
        except Exception:
            pass


def perform_broadcast(admin_chat_id, text_content, photo_file_id=None):
    users = list(bot_state.get("users", []))
    sent_count = 0
    failed_count = 0
    for uid_str in users:
        try:
            uid = int(uid_str)
            if photo_file_id:
                send_styled_photo(uid, photo=photo_file_id, caption=text_content)
            else:
                send_styled_message(uid, text_content)
            sent_count += 1
            time.sleep(0.05)
        except Exception:
            failed_count += 1
    send_styled_message(
        admin_chat_id,
        f"📣 <b>ផ្សាយសាររួចរាល់!</b>\n"
        f"✅ ផ្ញើបានជោគជ័យ៖ <b>{sent_count}</b> នាក់\n"
        f"❌ ផ្ញើមិនបាន៖ <b>{failed_count}</b> នាក់",
    )


def main_reply_keyboard():
    btns = load_config()["buttons"]
    acc = btns["account"]
    add_f = btns["add_funds"]
    buy_n = btns["buy_now"]
    rows = [
        [
            build_button_obj(acc["text"], style=acc["style"], emoji_id=acc["emoji_id"]),
            build_button_obj(add_f["text"], style=add_f["style"], emoji_id=add_f["emoji_id"]),
        ],
        [
            build_button_obj(buy_n["text"], style=buy_n["style"], emoji_id=buy_n["emoji_id"]),
        ],
    ]
    return build_reply_markup(rows, resize_keyboard=True)


def main_inline_keyboard():
    btns = load_config()["buttons"]
    shop_b = btns["shop"]
    keys_b = btns["my_keys"]
    how_b = btns["how_to_buy"]
    trans_b = btns["transfer"]
    lang_b = btns["language"]
    supp_b = btns["support"]
    rows = [
        [build_button_obj(shop_b["text"], style=shop_b["style"], emoji_id=shop_b["emoji_id"], callback_data="shop_page_0")],
        [
            build_button_obj(keys_b["text"], style=keys_b["style"], emoji_id=keys_b["emoji_id"], callback_data="my_keys"),
            build_button_obj(trans_b["text"], style=trans_b["style"], emoji_id=trans_b["emoji_id"], callback_data="transfer_start"),
        ],
        [build_button_obj(how_b["text"], style=how_b["style"], emoji_id=how_b["emoji_id"], callback_data="how_to_buy")],
        [
            build_button_obj(lang_b["text"], style=lang_b["style"], emoji_id=lang_b["emoji_id"], callback_data="language"),
            build_button_obj(supp_b["text"], style=supp_b["style"], emoji_id=supp_b["emoji_id"], callback_data="support"),
        ],
    ]
    return build_inline_markup(rows)


def shop_menu_keyboard(page: int = 0):
    cfg = load_config()
    btns = cfg["buttons"]
    back_b = btns["back"]
    prev_b = btns["prev_page"]
    next_b = btns["next_page"]

    mod_items = list(cfg["mods"].items())
    page_size = max(1, int(cfg.get("page_size", 8)))
    total_pages = max(1, math.ceil(len(mod_items) / page_size))
    page = max(0, min(page, total_pages - 1))

    start_idx = page * page_size
    end_idx = start_idx + page_size
    page_mods = mod_items[start_idx:end_idx]

    rows = []
    for mod_id, mod_data in page_mods:
        rows.append([
            build_button_obj(
                mod_data["name"],
                style=mod_data.get("style", "success"),
                emoji_id=mod_data.get("emoji_id", ""),
                callback_data=f"mod_{mod_id}_{page}",
            )
        ])

    if total_pages > 1:
        prev_page = (page - 1) if page > 0 else (total_pages - 1)
        next_page = (page + 1) if page < (total_pages - 1) else 0
        rows.append([
            build_button_obj(prev_b["text"], style=prev_b["style"], emoji_id=prev_b["emoji_id"], callback_data=f"shop_page_{prev_page}"),
            build_button_obj(f"{page + 1} / {total_pages}", style="primary", callback_data=f"shop_page_{page}"),
            build_button_obj(next_b["text"], style=next_b["style"], emoji_id=next_b["emoji_id"], callback_data=f"shop_page_{next_page}"),
        ])

    rows.append([build_button_obj(back_b["text"], style=back_b["style"], emoji_id=back_b["emoji_id"], callback_data="back_main")])
    return build_inline_markup(rows)


def plans_keyboard(mod_id, return_page: int = 0, viewer_is_admin: bool = False):
    cfg = load_config()
    back_s = cfg["buttons"]["back_shop"]
    plans = cfg["mods"][mod_id].get("plans", {})
    rows = []
    for plan_id, info in plans.items():
        stock_count = len(info.get("stock", []))
        stock_badge = f"ស្តុក: {stock_count}" if stock_count > 0 else "អស់ស្តុក"
        btn_text = f"{info['label']} — ${float(info['price']):.2f} ({stock_badge})"
        rows.append([build_button_obj(btn_text, style="primary", callback_data=f"plan_{mod_id}_{plan_id}_{return_page}")])
        if viewer_is_admin:
            rows.append([
                build_button_obj(f"➕ ដាក់ស្តុក ({info['label']})", style="success", callback_data=f"adm_addstock_{mod_id}_{plan_id}"),
                build_button_obj(f"🗑 លុបស្តុក ({info['label']})", style="danger", callback_data=f"adm_clrstock_{mod_id}_{plan_id}"),
            ])
    if viewer_is_admin:
        rows.append([build_button_obj("🎬 កំណត់វីដេអូម៉ូតនេះ", style="primary", callback_data=f"adm_setvid_{mod_id}")])
    rows.append([build_button_obj(back_s["text"], style=back_s["style"], emoji_id=back_s["emoji_id"], callback_data=f"shop_page_{return_page}")])
    return build_inline_markup(rows)


def plan_detail_keyboard(mod_id, plan_id, return_page: int = 0):
    rows = [
        [build_button_obj("🛒 ទិញ 1 កញ្ចប់", style="success", callback_data=f"buyqty_{mod_id}_{plan_id}_1")],
        [build_button_obj("🔢 ទិញច្រើន (សរសេរចំនួន)", style="primary", callback_data=f"buycustom_{mod_id}_{plan_id}_{return_page}")],
        [build_button_obj("← ត្រឡប់ទៅជ្រើសរើសរយៈពេល", style="primary", callback_data=f"mod_{mod_id}_{return_page}")],
    ]
    return build_inline_markup(rows)


def setup_bot_commands():
    user_commands = [
        {"command": "start", "description": "ចាប់ផ្តើម Bot"},
        {"command": "menu", "description": "បង្ហាញម៉ឺនុយហាងលក់ Key"},
        {"command": "transfer", "description": "ផ្ទេរប្រាក់តាម Username"},
        {"command": "help", "description": "ជំនួយ និងម៉ឺនុយ"},
    ]
    tg_api("setMyCommands", {"commands": user_commands})

    admin_commands = user_commands + [
        {"command": "ai", "description": "បញ្ជា Gemini AI កែ Bot"},
        {"command": "addadmin", "description": "បន្ថែម Admin ID ជំនួយការ"},
        {"command": "deladmin", "description": "Owner ដក Admin ID"},
        {"command": "setcontact", "description": "កំណត់ Admin ID ទាក់ទង"},
        {"command": "topup", "description": "បញ្ចូលលុយឲ្យភ្ញៀវ (ID ចំនួន)"},
        {"command": "deduct", "description": "ដកប្រាក់អតិថិជន (ID ចំនួន)"},
        {"command": "users", "description": "មើលអ្នកប្រើ លុយ និង Username"},
        {"command": "broadcast", "description": "ផ្ញើសារទៅអ្នកប្រើទាំងអស់"},
        {"command": "setqr", "description": "កំណត់រូបភាព QR បង់ប្រាក់"},
        {"command": "delqr", "description": "លុបរូបភាព QR បង់ប្រាក់"},
    ]
    for aid in get_all_admin_ids():
        try:
            tg_api("setMyCommands", {"commands": admin_commands, "scope": {"type": "chat", "chat_id": aid}})
        except Exception:
            pass


@bot.message_handler(commands=["addadmin"])
def handle_add_admin(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ មុខងារនេះសម្រាប់តែ Admin ប៉ុណ្ណោះ។")
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "ប្រើ៖ <code>/addadmin 123456789</code>", parse_mode="HTML")
        return
    res = add_admin_id(int(parts[1]))
    setup_bot_commands()
    send_styled_message(message.chat.id, res)


@bot.message_handler(commands=["deladmin"])
def handle_del_admin(message):
    if not is_owner(message.from_user.id):
        bot.reply_to(message, "⛔ មានតែ Owner ប៉ុណ្ណោះដែលអាចដក Admin បាន។")
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "ប្រើ៖ <code>/deladmin 123456789</code>", parse_mode="HTML")
        return
    send_styled_message(message.chat.id, remove_admin_id(message.from_user.id, int(parts[1])))


@bot.message_handler(commands=["setcontact"])
def handle_set_contact(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ មុខងារនេះសម្រាប់តែ Admin ប៉ុណ្ណោះ។")
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "ប្រើ៖ <code>/setcontact 123456789</code>", parse_mode="HTML")
        return
    send_styled_message(message.chat.id, set_contact_admin(int(parts[1])))


@bot.message_handler(commands=["topup"])
def handle_topup_cmd(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ មុខងារនេះសម្រាប់តែ Admin ប៉ុណ្ណោះ។")
        return
    parts = (message.text or "").split()
    if len(parts) < 3 or not parts[1].isdigit():
        bot.reply_to(message, "ប្រើ៖ <code>/topup USER_ID 5</code>", parse_mode="HTML")
        return
    amt = parse_amount_from_text(parts[2])
    if amt is None:
        bot.reply_to(message, "⚠️ ចំនួនទឹកប្រាក់មិនត្រឹមត្រូវ។")
        return
    send_styled_message(message.chat.id, admin_topup_user(int(parts[1]), amt))


@bot.message_handler(commands=["deduct"])
def handle_deduct_cmd(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ មុខងារនេះសម្រាប់តែ Admin ប៉ុណ្ណោះ។")
        return
    parts = (message.text or "").split()
    if len(parts) < 3 or not parts[1].isdigit():
        bot.reply_to(message, "ប្រើ៖ <code>/deduct USER_ID 2</code>", parse_mode="HTML")
        return
    amt = parse_amount_from_text(parts[2])
    if amt is None:
        bot.reply_to(message, "⚠️ ចំនួនទឹកប្រាក់មិនត្រឹមត្រូវ។")
        return
    send_styled_message(message.chat.id, admin_deduct_user(int(parts[1]), amt))


@bot.message_handler(commands=["users"])
def handle_users_cmd(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ មុខងារនេះសម្រាប់តែ Admin ប៉ុណ្ណោះ។")
        return
    send_styled_message(message.chat.id, list_users_balances())


@bot.message_handler(commands=["setqr"])
def handle_set_qr_command(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ មុខងារនេះសម្រាប់តែ Admin ប៉ុណ្ណោះ។")
        return
    waiting_qr_admins.add(message.from_user.id)
    bot.reply_to(
        message,
        "📸 សូមផ្ញើរូបភាព QR បង់ប្រាក់មកក្នុង Chat នេះឥឡូវ (ឬវាយ <code>/delqr</code> ដើម្បីលុប QR)។",
        parse_mode="HTML",
    )


@bot.message_handler(commands=["delqr"])
def handle_del_qr_command(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ មុខងារនេះសម្រាប់តែ Admin ប៉ុណ្ណោះ។")
        return
    waiting_qr_admins.discard(message.from_user.id)
    bot.reply_to(message, clear_qr())


@bot.message_handler(commands=["broadcast"])
def handle_broadcast_command(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ មុខងារនេះសម្រាប់តែ Admin ប៉ុណ្ណោះ។")
        return
    msg_text = message.text.replace("/broadcast", "", 1).strip()
    if msg_text:
        perform_broadcast(message.chat.id, msg_text, photo_file_id=None)
        return
    waiting_broadcast_admins.add(message.from_user.id)
    total_users = len(bot_state.get("users", []))
    send_styled_message(
        message.chat.id,
        f"📣 <b>ផ្ញើសារទៅអ្នកប្រើគ្រប់គ្នា ({total_users} នាក់)</b>\n"
        f"សូមវាយសារ ឬផ្ញើរូបភាព (មាន Caption) មកក្នុង Chat នេះឥឡូវ។",
    )


@bot.message_handler(content_types=["document"])
def handle_document_upload(message):
    user_id = message.from_user.id
    track_user(message.from_user)
    if is_admin(user_id) and user_id in waiting_stock_admin:
        target = waiting_stock_admin.pop(user_id)
        doc = message.document
        entry = {"type": "document", "file_id": doc.file_id, "file_name": doc.file_name or "file"}
        res = add_stock_items(target["mod_id"], target["plan_id"], [entry])
        send_styled_message(message.chat.id, res)


@bot.message_handler(content_types=["video"])
def handle_video_upload(message):
    user_id = message.from_user.id
    track_user(message.from_user)
    if is_admin(user_id) and user_id in waiting_stock_admin:
        target = waiting_stock_admin.pop(user_id)
        entry = {"type": "video", "file_id": message.video.file_id}
        res = add_stock_items(target["mod_id"], target["plan_id"], [entry])
        send_styled_message(message.chat.id, res)
        return
    if is_admin(user_id) and user_id in waiting_video_admin:
        mod_id = waiting_video_admin.pop(user_id)
        res = set_mod_video(mod_id, video_file_id=message.video.file_id)
        send_styled_message(message.chat.id, res)


@bot.message_handler(content_types=["photo"])
def handle_photo_upload(message):
    user_id = message.from_user.id
    track_user(message.from_user)
    photo_id = message.photo[-1].file_id

    if is_admin(user_id) and user_id in waiting_qr_admins:
        os.makedirs(QR_DIR, exist_ok=True)
        file_info = bot.get_file(photo_id)
        downloaded_bytes = bot.download_file(file_info.file_path)
        save_path = os.path.join(QR_DIR, "payment_qr.jpg")
        with open(save_path, "wb") as f:
            f.write(downloaded_bytes)

        cfg = load_config()
        cfg["qr_photo_path"] = save_path
        cfg["qr_photo_url"] = ""
        save_config(cfg)
        waiting_qr_admins.discard(user_id)
        bot.reply_to(message, "✅ បានរក្សាទុករូបភាព QR បង់ប្រាក់រួចរាល់!")
        return

    if is_admin(user_id) and user_id in waiting_broadcast_admins:
        waiting_broadcast_admins.discard(user_id)
        b_caption = (message.caption or "").strip()
        if not b_caption:
            send_styled_message(message.chat.id, "⚠️ សូមដាក់អក្សរ Caption លើរូបភាព ឬវាយ <code>/broadcast សាររបស់បង</code>។")
            return
        perform_broadcast(message.chat.id, b_caption, photo_file_id=photo_id)
        return

    amount = user_pending_amount.get(user_id)
    if not amount and message.caption:
        amount = parse_amount_from_text(message.caption)

    if amount and amount > 0:
        user_pending_amount.pop(user_id, None)
        submit_topup_request(
            user_id=user_id,
            full_name=message.from_user.first_name or "User",
            username=message.from_user.username or "",
            amount=amount,
            photo_file_id=photo_id,
        )
        send_styled_message(
            message.chat.id,
            f"⏳ <b>បានផ្ញើសំណើបញ្ចូលទឹកប្រាក់ ${amount:.2f} ទៅ Admin រួចរាល់!</b>\n"
            f"សូមរង់ចាំ Admin ពិនិត្យវិក្កយបត្រ និងអនុម័ត លុយនឹងចូលគណនីរបស់អ្នកភ្លាម។",
        )
    else:
        send_styled_message(
            message.chat.id,
            "💵 <b>សូមបញ្ចូលចំនួនទឹកប្រាក់ជាមុនសិន!</b>\n"
            "សូមវាយចំនួនទឹកប្រាក់ដែលអ្នកបានវេរ (ឧទាហរណ៍៖ <code>5</code> ឬ <code>$5.00</code>) "
            "រួចផ្ញើរូបវិក្កយបត្រមកម្តងទៀត។",
        )


@bot.message_handler(commands=["ai"])
def handle_ai_edit(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ មុខងារនេះសម្រាប់តែ Admin ប៉ុណ្ណោះ។")
        return
    instruction = message.text.replace("/ai", "", 1).strip()
    if not instruction:
        bot.reply_to(
            message,
            "សូមសរសេរពាក្យបញ្ជាក្រោយ /ai\n"
            "ឧទាហរណ៍៖ <code>/ai ដូរឈ្មោះប៊ូតុង buy_now ទៅជា ទិញម៉ូត ពណ៌បៃតង</code>",
            parse_mode="HTML",
        )
        return
    wait_msg = bot.reply_to(message, "🤖 AI កំពុងកែមុខងារឲ្យបង...")
    try:
        result_text = ask_gemini_to_edit(instruction)
        setup_bot_commands()
        bot.edit_message_text(result_text, message.chat.id, wait_msg.message_id, parse_mode="HTML")
    except Exception as e:
        bot.edit_message_text(f"❌ មានបញ្ហា៖ {e}", message.chat.id, wait_msg.message_id)


@bot.message_handler(commands=["transfer"])
def handle_transfer_cmd(message):
    track_user(message.from_user)
    user_pending_transfer[message.from_user.id] = {"step": "username"}
    send_styled_message(
        message.chat.id,
        f"💸 <b>ផ្ទេរប្រាក់តាម Username</b>\n"
        f"💰 សមតុល្យបច្ចុប្បន្នរបស់អ្នក៖ <b>${get_balance(message.from_user.id):.2f}</b>\n"
        f"សូមវាយ <b>@Username</b> របស់អ្នកដែលចង់ផ្ទេរទៅឲ្យ (អ្នកទទួលត្រូវធ្លាប់ចុច /start ក្នុង Bot នេះ)៖",
    )


@bot.message_handler(commands=["start"])
def send_welcome(message):
    track_user(message.from_user)
    user_name = message.from_user.first_name
    user_id = message.from_user.id
    photo_url = "https://i.imgur.com/8Km9tLL.jpg"
    caption_text = (
        f"👋 សួស្តី {user_name} !\n"
        f"🆔 លេខសម្គាល់អ្នកប្រើ៖ <code>{user_id}</code>\n"
        f"💰 សមតុល្យបច្ចុប្បន្ន៖ <b>${get_balance(user_id):.2f}</b>\n\n"
        f"សូមស្វាគមន៍មកកាន់ហាងលក់ Key ម៉ូតរបស់យើង! 👇"
    )
    send_styled_photo(message.chat.id, photo=photo_url, caption=caption_text, reply_markup=main_reply_keyboard())


@bot.message_handler(commands=["help", "menu"])
def send_menu(message):
    track_user(message.from_user)
    text = (
        "ប្រើប៊ូតុងខាងក្រោមដើម្បីរកទំនិញ មើលការបញ្ជាទិញ ផ្ទេរប្រាក់ ឬទាក់ទងជំនួយ។ "
        "អ្នកអាចប្រើ <code>/start</code> ដើម្បីបើកហាងឡើងវិញ និង <code>/menu</code> ដើម្បីបង្ហាញម៉ឺនុយ។"
    )
    send_styled_message(message.chat.id, text, reply_markup=main_inline_keyboard())


@bot.callback_query_handler(func=lambda call: True)
def callback_query(call):
    user_id = call.from_user.id
    track_user(call.from_user)
    data = call.data
    cfg = load_config()

    if data.startswith("topup_ok_"):
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "សម្រាប់តែ Admin ប៉ុណ្ណោះ!", show_alert=True)
            return
        req_id = data.replace("topup_ok_", "", 1)
        req = pending_topups.get(req_id)
        if not req or req.get("status") != "pending":
            bot.answer_callback_query(call.id, "សំណើនេះត្រូវបានដោះស្រាយរួចហើយ។", show_alert=True)
            return
        req["status"] = "approved"
        target_uid = req["user_id"]
        amt = float(req["amount"])
        new_bal = add_balance(target_uid, amt)
        bot.answer_callback_query(call.id, f"បានអនុម័ត +${amt:.2f} រួចរាល់!")
        try:
            tg_api(
                "editMessageCaption",
                {
                    "chat_id": call.message.chat.id,
                    "message_id": call.message.message_id,
                    "caption": (call.message.caption or "") + f"\n\n✅ <b>បានអនុម័ត (+${amt:.2f}) រួចរាល់!</b>",
                    "parse_mode": "HTML",
                },
            )
        except Exception:
            pass
        try:
            send_styled_message(
                target_uid,
                f"🎉 <b>ការបញ្ចូលទឹកប្រាក់ត្រូវបានអនុម័ត!</b>\n\n"
                f"💵 ទឹកប្រាក់ចូល៖ <b>+${amt:.2f}</b>\n"
                f"💰 សមតុល្យបច្ចុប្បន្នរបស់អ្នក៖ <b>${new_bal:.2f}</b>",
            )
        except Exception:
            pass
        return

    if data.startswith("topup_no_"):
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "សម្រាប់តែ Admin ប៉ុណ្ណោះ!", show_alert=True)
            return
        req_id = data.replace("topup_no_", "", 1)
        req = pending_topups.get(req_id)
        if not req or req.get("status") != "pending":
            bot.answer_callback_query(call.id, "សំណើនេះត្រូវបានដោះស្រាយរួចហើយ។", show_alert=True)
            return
        req["status"] = "rejected"
        target_uid = req["user_id"]
        amt = float(req["amount"])
        bot.answer_callback_query(call.id, "បានបដិសេធសំណើ។")
        try:
            tg_api(
                "editMessageCaption",
                {
                    "chat_id": call.message.chat.id,
                    "message_id": call.message.message_id,
                    "caption": (call.message.caption or "") + "\n\n❌ <b>បានបដិសេធសំណើនេះ។</b>",
                    "parse_mode": "HTML",
                },
            )
        except Exception:
            pass
        try:
            send_styled_message(
                target_uid,
                f"❌ <b>សំណើបញ្ចូលទឹកប្រាក់ ${amt:.2f} ត្រូវបានបដិសេធ។</b>\n"
                f"សូមពិនិត្យវិក្កយបត្រ ឬទាក់ទង Admin៖ {resolve_contact_display(cfg)}",
            )
        except Exception:
            pass
        return

    if data.startswith("adm_addstock_"):
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "សម្រាប់តែ Admin ប៉ុណ្ណោះ!", show_alert=True)
            return
        bot.answer_callback_query(call.id)
        raw = data.replace("adm_addstock_", "", 1)
        mod_id, plan_id = raw.rsplit("_", 1)
        waiting_stock_admin[user_id] = {"mod_id": mod_id, "plan_id": plan_id}
        plan_lbl = cfg.get("mods", {}).get(mod_id, {}).get("plans", {}).get(plan_id, {}).get("label", plan_id)
        send_styled_message(
            call.message.chat.id,
            f"📦 <b>ដាក់ស្តុកសម្រាប់ {cfg.get('mods', {}).get(mod_id, {}).get('name', mod_id)} ({plan_lbl})</b>\n"
            f"សូមផ្ញើ <b>អត្ថបទ / Key</b> (អាចផ្ញើច្រើនជួរសម្រាប់ច្រើន Key) ឬ <b>ហ្វាល់ (File / Document)</b> ផ្សេងៗមកកាន់ Bot នេះ!",
        )
        return

    if data.startswith("adm_clrstock_"):
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "សម្រាប់តែ Admin ប៉ុណ្ណោះ!", show_alert=True)
            return
        raw = data.replace("adm_clrstock_", "", 1)
        mod_id, plan_id = raw.rsplit("_", 1)
        res = clear_stock_items(mod_id, plan_id)
        bot.answer_callback_query(call.id, "បានលុបស្តុក!")
        send_styled_message(call.message.chat.id, res)
        return

    if data.startswith("adm_setvid_"):
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "សម្រាប់តែ Admin ប៉ុណ្ណោះ!", show_alert=True)
            return
        bot.answer_callback_query(call.id)
        mod_id = data.replace("adm_setvid_", "", 1)
        waiting_video_admin[user_id] = mod_id
        send_styled_message(
            call.message.chat.id,
            f"🎬 <b>កំណត់វីដេអូសម្រាប់ម៉ូត {cfg.get('mods', {}).get(mod_id, {}).get('name', mod_id)}</b>\n"
            f"សូមផ្ញើ <b>វីដេអូ</b> មកក្នុង Chat នេះ ឬវាយ <code>/ai set_mod_video {mod_id} https://...</code>។",
        )
        return

    if data == "back_main":
        bot.answer_callback_query(call.id)
        text = (
            "ប្រើប៊ូតុងខាងក្រោមដើម្បីរកទំនិញ មើលការបញ្ជាទិញ ផ្ទេរប្រាក់ ឬទាក់ទងជំនួយ។ "
            "អ្នកអាចប្រើ <code>/start</code> ដើម្បីបើកហាងឡើងវិញ និង <code>/menu</code> ដើម្បីបង្ហាញម៉ឺនុយ។"
        )
        edit_styled_message(call.message.chat.id, call.message.message_id, text, reply_markup=main_inline_keyboard())
    elif data == "shop" or data.startswith("shop_page_"):
        bot.answer_callback_query(call.id)
        page = 0
        if data.startswith("shop_page_"):
            try:
                page = int(data.replace("shop_page_", "", 1))
            except ValueError:
                page = 0
        text = "🛒 <b>សូមជ្រើសរើសបញ្ជីមុខទំនិញ</b>\nជ្រើសរើសបញ្ជីខាងក្រោម ដើម្បីមើលកញ្ចប់ទំនិញ៖"
        edit_styled_message(call.message.chat.id, call.message.message_id, text, reply_markup=shop_menu_keyboard(page))
    elif data.startswith("mod_"):
        raw = data.replace("mod_", "", 1)
        parts = raw.rsplit("_", 1)
        mod_id = raw
        return_page = 0
        if len(parts) == 2 and parts[1].isdigit():
            mod_id = parts[0]
            return_page = int(parts[1])
        if mod_id in cfg["mods"]:
            bot.answer_callback_query(call.id)
            mod_info = cfg["mods"][mod_id]
            text = f"{mod_info['name']}\n\n💰 សមតុល្យរបស់អ្នក៖ <b>${get_balance(user_id):.2f}</b>\nជ្រើសរើសរយៈពេល៖"
            edit_styled_message(
                call.message.chat.id,
                call.message.message_id,
                text,
                reply_markup=plans_keyboard(mod_id, return_page, viewer_is_admin=is_admin(user_id)),
            )
    elif data.startswith("plan_"):
        raw = data.replace("plan_", "", 1)
        parts = raw.rsplit("_", 2)
        if len(parts) == 3:
            mod_id, plan_id, ret_page_s = parts[0], parts[1], parts[2]
            ret_page = int(ret_page_s) if ret_page_s.isdigit() else 0
            mod_info = cfg["mods"].get(mod_id)
            plan = mod_info.get("plans", {}).get(plan_id) if mod_info else None
            if not plan:
                bot.answer_callback_query(call.id, "កញ្ចប់នេះត្រូវបានកែប្រែ។", show_alert=True)
                return
            stock_cnt = len(plan.get("stock", []))
            if stock_cnt <= 0:
                bot.answer_callback_query(call.id, "អស់ស្តុកហើយ!", show_alert=True)
                send_styled_message(
                    call.message.chat.id,
                    f"⚠️ <b>អស់ស្តុក!</b> ម៉ូត <b>{mod_info['name']}</b> ({plan['label']}) មិនទាន់មានស្តុកនៅឡើយទេ។",
                )
                return
            bot.answer_callback_query(call.id)
            text = (
                f"📦 <b>{mod_info['name']}</b>\n"
                f"⏳ រយៈពេល៖ <b>{plan['label']}</b>\n"
                f"💵 តម្លៃ៖ <b>${float(plan['price']):.2f}</b> / 1 កញ្ចប់\n"
                f"📊 ស្តុកមានស្រាប់៖ <b>{stock_cnt}</b>\n"
                f"💰 សមតុល្យរបស់អ្នក៖ <b>${get_balance(user_id):.2f}</b>"
            )
            edit_styled_message(call.message.chat.id, call.message.message_id, text, reply_markup=plan_detail_keyboard(mod_id, plan_id, ret_page))
    elif data.startswith("buyqty_"):
        raw = data.replace("buyqty_", "", 1)
        parts = raw.rsplit("_", 2)
        if len(parts) == 3:
            mod_id, plan_id, qty_s = parts[0], parts[1], parts[2]
            qty = int(qty_s) if qty_s.isdigit() else 1
            bot.answer_callback_query(call.id)
            process_key_purchase(call.message.chat.id, user_id, mod_id, plan_id, qty=qty)
    elif data.startswith("buycustom_"):
        raw = data.replace("buycustom_", "", 1)
        parts = raw.rsplit("_", 2)
        if len(parts) == 3:
            mod_id, plan_id, ret_page_s = parts[0], parts[1], parts[2]
            ret_page = int(ret_page_s) if ret_page_s.isdigit() else 0
            bot.answer_callback_query(call.id)
            user_pending_qty[user_id] = {"mod_id": mod_id, "plan_id": plan_id, "return_page": ret_page}
            send_styled_message(
                call.message.chat.id,
                "🔢 <b>ទិញម៉ូតច្រើន</b>\nសូមវាយ <b>ចំនួនម៉ូត</b> ដែលអ្នកចង់បាន (ឧទាហរណ៍៖ <code>2</code> ឬ <code>5</code>)៖",
            )
    elif data == "transfer_start":
        bot.answer_callback_query(call.id)
        user_pending_transfer[user_id] = {"step": "username"}
        send_styled_message(
            call.message.chat.id,
            f"💸 <b>ផ្ទេរប្រាក់តាម Username</b>\n"
            f"💰 សមតុល្យបច្ចុប្បន្នរបស់អ្នក៖ <b>${get_balance(user_id):.2f}</b>\n"
            f"សូមវាយ <b>@Username</b> របស់អ្នកដែលចង់ផ្ទេរទៅឲ្យ៖",
        )
    elif data == "my_keys":
        keys_list = get_user_keys(user_id)
        bot.answer_callback_query(call.id)
        if not keys_list:
            send_styled_message(call.message.chat.id, "🔑 អ្នកមិនទាន់មាន Key ណាមួយនៅឡើយទេ។")
        else:
            msg = "🔑 <b>បញ្ជី Key របស់អ្នក៖</b>\n\n" + "\n".join(
                f"{i}. {x['mod']} ({x['plan']}) — <code>{x['key']}</code>" for i, x in enumerate(keys_list, 1)
            )
            send_styled_message(call.message.chat.id, msg)
    elif data == "how_to_buy":
        bot.answer_callback_query(call.id)
        send_payment_details(call.message.chat.id, user_id, cfg)
    elif data == "language":
        bot.answer_callback_query(call.id, "ភាសាបច្ចុប្បន្ន៖ ខ្មែរ 🇰🇭")
    elif data == "support":
        bot.answer_callback_query(call.id)
        send_styled_message(call.message.chat.id, f"💬 ទាក់ទង Admin៖ {resolve_contact_display(cfg)}")


@bot.message_handler(func=lambda message: True)
def handle_text(message):
    user_id = message.from_user.id
    track_user(message.from_user)
    cfg = load_config()
    btns = cfg["buttons"]
    txt = (message.text or "").strip()

    if is_admin(user_id) and user_id in waiting_stock_admin:
        target = waiting_stock_admin.pop(user_id)
        lines = [line.strip() for line in txt.splitlines() if line.strip()]
        if not lines:
            send_styled_message(message.chat.id, "⚠️ សូមវាយ Key / អត្ថបទ ឬផ្ញើហ្វាល់ដើម្បីដាក់ស្តុក។")
            return
        entries = [{"type": "text", "value": ln} for ln in lines]
        send_styled_message(message.chat.id, add_stock_items(target["mod_id"], target["plan_id"], entries))
        return

    if is_admin(user_id) and user_id in waiting_broadcast_admins:
        waiting_broadcast_admins.discard(user_id)
        if not txt:
            send_styled_message(message.chat.id, "⚠️ សូមវាយខ្លឹមសារសារដែលចង់ផ្ញើទៅអ្នកប្រើទាំងអស់។")
            return
        perform_broadcast(message.chat.id, txt, photo_file_id=None)
        return

    if user_id in user_pending_qty:
        q_info = user_pending_qty.pop(user_id)
        if re.fullmatch(r"\d+", txt) and int(txt) >= 1:
            process_key_purchase(message.chat.id, user_id, q_info["mod_id"], q_info["plan_id"], qty=int(txt))
        else:
            send_styled_message(message.chat.id, "⚠️ សូមវាយចំនួនជាលេខគត់ធំជាង 0 (ឧទាហរណ៍៖ <code>2</code>)។")
        return

    if user_id in user_pending_transfer:
        t_state = user_pending_transfer[user_id]
        if t_state.get("step") == "username":
            target_uid = find_user_by_username(txt)
            clean_u = txt.lstrip("@")
            if not target_uid:
                user_pending_transfer.pop(user_id, None)
                send_styled_message(
                    message.chat.id,
                    f"❌ រកមិនឃើញអ្នកប្រើ <code>@{clean_u}</code> ក្នុងប្រព័ន្ធទេ (គេត្រូវធ្លាប់ចុច /start ក្នុង Bot នេះជាមុនសិន)។",
                )
                return
            if target_uid == user_id:
                user_pending_transfer.pop(user_id, None)
                send_styled_message(message.chat.id, "⚠️ មិនអាចផ្ទេរប្រាក់ឲ្យខ្លួនឯងបានទេ។")
                return
            t_state["step"] = "amount"
            t_state["target_uid"] = target_uid
            t_state["target_uname"] = clean_u
            send_styled_message(
                message.chat.id,
                f"💵 ផ្ទេរទៅ <code>@{clean_u}</code> (សមតុល្យរបស់អ្នក៖ <b>${get_balance(user_id):.2f}</b>)\n"
                f"សូមវាយចំនួនទឹកប្រាក់ដែលចង់ផ្ទេរ (ឧទាហរណ៍៖ <code>3</code> ឬ <code>$3.00</code>)៖",
            )
            return
        if t_state.get("step") == "amount":
            user_pending_transfer.pop(user_id, None)
            amt = parse_amount_from_text(txt)
            if amt is None or amt <= 0:
                send_styled_message(message.chat.id, "⚠️ ចំនួនទឹកប្រាក់មិនត្រឹមត្រូវទេ។")
                return
            if get_balance(user_id) + 1e-9 < amt:
                send_styled_message(
                    message.chat.id,
                    f"❌ ទឹកប្រាក់មិនគ្រប់! សមតុល្យរបស់អ្នកមានតែ <b>${get_balance(user_id):.2f}</b>។",
                )
                return
            try:
                sender_new = deduct_balance(user_id, amt)
                receiver_new = add_balance(t_state["target_uid"], amt)
            except Exception as e:
                send_styled_message(message.chat.id, f"❌ ផ្ទេរមិនបាន៖ {e}")
                return
            send_styled_message(
                message.chat.id,
                f"✅ <b>ផ្ទេរប្រាក់បានជោគជ័យ!</b>\n"
                f"➡️ ទៅកាន់៖ <code>@{t_state['target_uname']}</code>\n"
                f"💵 ចំនួន៖ <b>${amt:.2f}</b>\n"
                f"💰 សមតុល្យនៅសល់៖ <b>${sender_new:.2f}</b>",
            )
            try:
                sender_tag = f"@{message.from_user.username}" if message.from_user.username else f"ID {user_id}"
                send_styled_message(
                    t_state["target_uid"],
                    f"📥 <b>អ្នកទទួលបានការផ្ទេរប្រាក់!</b>\n"
                    f"⬅️ ពី៖ <b>{sender_tag}</b>\n"
                    f"💵 ចំនួន៖ <b>+${amt:.2f}</b>\n"
                    f"💰 សមតុល្យបច្ចុប្បន្ន៖ <b>${receiver_new:.2f}</b>",
                )
            except Exception:
                pass
            return

    if txt == btns["account"]["text"]:
        uname_disp = f"@{message.from_user.username}" if message.from_user.username else "គ្មាន Username"
        send_styled_message(
            message.chat.id,
            f"👤 {message.from_user.first_name} ({uname_disp})\n🆔 <code>{user_id}</code>\n💰 <b>${get_balance(user_id):.2f}</b>",
        )
    elif txt == btns["add_funds"]["text"]:
        send_payment_details(message.chat.id, user_id, cfg)
    elif txt == btns["buy_now"]["text"]:
        send_styled_message(
            message.chat.id,
            "🛒 <b>សូមជ្រើសរើសបញ្ជីមុខទំនិញ</b>\nជ្រើសរើសបញ្ជីខាងក្រោម ដើម្បីមើលកញ្ចប់ទំនិញ៖",
            reply_markup=shop_menu_keyboard(0),
        )
    else:
        amt = parse_amount_from_text(txt)
        if amt is not None:
            user_pending_amount[user_id] = amt
            send_styled_message(
                message.chat.id,
                f"💵 <b>បានកត់ចំនួនទឹកប្រាក់៖ ${amt:.2f}</b>\n"
                f"📸 ឥឡូវសូមផ្ញើ <b>រូបភាពវិក្កយបត្រ (Receipt)</b> មកក្នុង Chat នេះ ដើម្បីរង់ចាំ Admin អនុម័ត!",
            )


setup_bot_commands()
print("Bot + Gemini AI កំពុងដំណើរការហើយ...")
bot.infinity_polling()


# === EXTERNAL_PATCH_V2 ===
import re as _re
import time as _time

waiting_doc_note_ext = {}
waiting_edit_price_ext = {}
waiting_add_plan_ext = {}
waiting_add_mod_ext = {}


def _parse_dur_price_ext(raw_text: str):
    if not raw_text:
        return None
    s = raw_text.strip()
    m_price = _re.search(r"\$?\s*(\d+(?:\.\d{1,2})?)\s*\$?\s*$", s.replace(",", ""))
    if not m_price:
        return None
    price_val = round(float(m_price.group(1)), 2)
    if price_val <= 0:
        return None
    label_part = s[: m_price.start()].strip()
    if not label_part:
        parts = s.split()
        if len(parts) >= 2:
            amt = parse_amount_from_text(parts[-1])
            if amt is not None:
                label_part = " ".join(parts[:-1]).strip()
                price_val = amt
    if not label_part:
        return None
    label_norm = _re.sub(r"(\d)([\u1780-\u17FFa-zA-Z]+)", r"\1 \2", label_part).strip()
    return label_norm, price_val


def _shop_kb_ext(page: int = 0):
    cfg = load_config()
    btns = cfg["buttons"]
    back_b = btns["back"]
    prev_b = btns["prev_page"]
    next_b = btns["next_page"]

    mod_items = list(cfg["mods"].items())
    page_size = max(1, int(cfg.get("page_size", 8)))
    total_pages = max(1, (len(mod_items) + page_size - 1) // page_size)
    page = max(0, min(page, total_pages - 1))
    page_mods = mod_items[page * page_size : (page + 1) * page_size]

    rows = []
    for mod_id, mod_data in page_mods:
        rows.append([
            build_button_obj(
                mod_data["name"],
                style=mod_data.get("style", "success"),
                emoji_id=mod_data.get("emoji_id", ""),
                callback_data=f"mod_{mod_id}_{page}",
            )
        ])

    if total_pages > 1:
        prev_page = (page - 1) if page > 0 else (total_pages - 1)
        next_page = (page + 1) if page < (total_pages - 1) else 0
        rows.append([
            build_button_obj(prev_b["text"], style=prev_b["style"], emoji_id=prev_b["emoji_id"], callback_data=f"shop_page_{prev_page}"),
            build_button_obj(f"{page + 1} / {total_pages}", style="primary", callback_data=f"shop_page_{page}"),
            build_button_obj(next_b["text"], style=next_b["style"], emoji_id=next_b["emoji_id"], callback_data=f"shop_page_{next_page}"),
        ])

    rows.append([build_button_obj("➕ បង្កើតម៉ូតថ្មី", style="success", callback_data=f"ext_addmod_{page}")])
    rows.append([build_button_obj(back_b["text"], style=back_b["style"], emoji_id=back_b["emoji_id"], callback_data="back_main")])
    return build_inline_markup(rows)


def _plans_kb_ext(mod_id, return_page: int = 0, viewer_is_admin: bool = False):
    cfg = load_config()
    back_s = cfg["buttons"]["back_shop"]
    plans = cfg["mods"][mod_id].get("plans", {})
    rows = []
    for plan_id, info in plans.items():
        stock_count = len(info.get("stock", []))
        stock_badge = f"ស្តុក: {stock_count}" if stock_count > 0 else "អស់ស្តុក"
        btn_text = f"{info['label']} — ${float(info['price']):.2f} ({stock_badge})"
        rows.append([build_button_obj(btn_text, style="primary", callback_data=f"plan_{mod_id}_{plan_id}_{return_page}")])
        if viewer_is_admin:
            rows.append([
                build_button_obj(f"➕ ដាក់ស្តុក ({info['label']})", style="success", callback_data=f"adm_addstock_{mod_id}_{plan_id}"),
                build_button_obj(f"🗑 លុបស្តុក ({info['label']})", style="danger", callback_data=f"adm_clrstock_{mod_id}_{plan_id}"),
            ])
            rows.append([
                build_button_obj(f"💲 កែតម្លៃ ({info['label']})", style="primary", callback_data=f"ext_editpr_{mod_id}_{plan_id}_{return_page}"),
                build_button_obj(f"✖ លុបកញ្ចប់ ({info['label']})", style="danger", callback_data=f"ext_delpl_{mod_id}_{plan_id}_{return_page}"),
            ])
    if viewer_is_admin:
        rows.append([build_button_obj("➕ បន្ថែមរយៈពេល & តម្លៃ (ឧ. 10ម៉ោង3$)", style="success", callback_data=f"ext_addpl_{mod_id}_{return_page}")])
        rows.append([build_button_obj("🎬 កំណត់វីដេអូម៉ូតនេះ", style="primary", callback_data=f"adm_setvid_{mod_id}")])
    rows.append([build_button_obj(back_s["text"], style=back_s["style"], emoji_id=back_s["emoji_id"], callback_data=f"shop_page_{return_page}")])
    return build_inline_markup(rows)


def _deliver_ext(chat_id, mod_name, plan_label, item_entry):
    if isinstance(item_entry, dict) and item_entry.get("type") == "document" and item_entry.get("file_id"):
        extra_note = (item_entry.get("note") or "").strip()
        cap_lines = [
            f"📦 <b>ម៉ូត៖</b> {mod_name}",
            f"⏳ <b>រយៈពេល៖</b> {plan_label}",
            f"📄 <b>ហ្វាល់៖</b> {item_entry.get('file_name', 'file')}",
        ]
        if extra_note:
            cap_lines.append(f"📝 <b>កំណត់សម្គាល់ / Key៖</b> <code>{extra_note}</code>")
        tg_api(
            "sendDocument",
            {
                "chat_id": chat_id,
                "document": item_entry["file_id"],
                "caption": "\n".join(cap_lines),
                "parse_mode": "HTML",
            },
        )
        fname = item_entry.get("file_name", "file")
        return f"{fname} ({extra_note})" if extra_note else f"[File: {fname}]"
    return _ORIG_DELIVER(chat_id, mod_name, plan_label, item_entry)


if "_ORIG_DELIVER" not in globals():
    _ORIG_DELIVER = deliver_item_to_user
deliver_item_to_user = _deliver_ext
shop_menu_keyboard = _shop_kb_ext
plans_keyboard = _plans_kb_ext


@bot.message_handler(content_types=["document"], func=lambda m: is_admin(m.from_user.id) and m.from_user.id in waiting_stock_admin)
def _ext_doc_stock(message):
    user_id = message.from_user.id
    track_user(message.from_user)
    target = waiting_stock_admin.pop(user_id)
    doc = message.document
    entry = {
        "type": "document",
        "file_id": doc.file_id,
        "file_name": doc.file_name or "file",
        "note": "",
    }
    waiting_doc_note_ext[user_id] = {
        "mod_id": target["mod_id"],
        "plan_id": target["plan_id"],
        "entry": entry,
        "awaiting_text": False,
    }
    markup = build_inline_markup([
        [
            build_button_obj("⏭ មិនសរសេរទេ", style="primary", callback_data="ext_doc_skip"),
            build_button_obj("✍️ សរសេរអក្សរ / Key បន្ថែម", style="success", callback_data="ext_doc_write"),
        ]
    ])
    send_styled_message(
        message.chat.id,
        f"📄 <b>បានទទួលហ្វាល់៖</b> <code>{doc.file_name or 'file'}</code>\n\n"
        f"តើបងត្រូវការសរសេរ <b>អក្សរបន្ថែម</b> ឬ <b>Key</b> សម្រាប់ផ្ញើរួមជាមួយហ្វាល់នេះទេ?\n"
        f"• ចុច <b>មិនសរសេរទេ</b> បើមិនត្រូវការសរសេរ\n"
        f"• ចុច <b>សរសេរអក្សរ / Key បន្ថែម</b> រួចវាយអក្សរ/Key ដែលចង់ផ្ញើ",
        reply_markup=markup,
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("ext_"))
def _ext_callbacks(call):
    user_id = call.from_user.id
    track_user(call.from_user)
    data = call.data
    cfg = load_config()

    if not is_admin(user_id):
        bot.answer_callback_query(call.id, "សម្រាប់តែ Admin ប៉ុណ្ណោះ!", show_alert=True)
        return

    if data == "ext_doc_skip":
        pending = waiting_doc_note_ext.pop(user_id, None)
        bot.answer_callback_query(call.id, "បានរក្សាទុកហ្វាល់!")
        if not pending:
            send_styled_message(call.message.chat.id, "⚠️ មិនមានហ្វាល់កំពុងរង់ចាំទេ។")
            return
        send_styled_message(call.message.chat.id, add_stock_items(pending["mod_id"], pending["plan_id"], [pending["entry"]]))
        return

    if data == "ext_doc_write":
        bot.answer_callback_query(call.id)
        if user_id not in waiting_doc_note_ext:
            send_styled_message(call.message.chat.id, "⚠️ មិនមានហ្វាល់កំពុងរង់ចាំទេ។")
            return
        waiting_doc_note_ext[user_id]["awaiting_text"] = True
        send_styled_message(
            call.message.chat.id,
            "✍️ សូមវាយ <b>អក្សរបន្ថែម</b> ឬ <b>Key</b> ដែលបងចង់ផ្ញើរួមជាមួយហ្វាល់នេះ ហើយចុចផ្ញើ៖",
        )
        return

    if data.startswith("ext_addmod_"):
        bot.answer_callback_query(call.id)
        p_s = data.replace("ext_addmod_", "", 1)
        waiting_add_mod_ext[user_id] = {"page": int(p_s) if p_s.isdigit() else 0}
        send_styled_message(
            call.message.chat.id,
            "➕ <b>បង្កើតម៉ូតថ្មី</b>\n"
            "សូមវាយ <b>ឈ្មោះម៉ូតថ្មី</b> ដែលបងចង់បង្កើត (បន្ទាប់ពីបង្កើតរួច ចុចចូលម៉ូតនោះដើម្បីដាក់ស្តុកភ្លាម)៖",
        )
        return

    if data.startswith("ext_editpr_"):
        bot.answer_callback_query(call.id)
        raw = data.replace("ext_editpr_", "", 1)
        parts = raw.rsplit("_", 2)
        if len(parts) == 3:
            mod_id, plan_id, ret_s = parts[0], parts[1], parts[2]
            plan = cfg.get("mods", {}).get(mod_id, {}).get("plans", {}).get(plan_id, {})
            waiting_edit_price_ext[user_id] = {
                "mod_id": mod_id,
                "plan_id": plan_id,
                "return_page": int(ret_s) if ret_s.isdigit() else 0,
            }
            send_styled_message(
                call.message.chat.id,
                f"💲 <b>កែតម្លៃកញ្ចប់ {plan.get('label', plan_id)}</b> (បច្ចុប្បន្ន: <b>${float(plan.get('price', 0)):.2f}</b>)\n"
                f"សូមវាយ <b>តម្លៃថ្មី</b> (ឧ. <code>3</code>) ឬ <code>រយៈពេល តម្លៃ</code> (ឧ. <code>10ម៉ោង3$</code>)៖",
            )
        return

    if data.startswith("ext_delpl_"):
        raw = data.replace("ext_delpl_", "", 1)
        parts = raw.rsplit("_", 2)
        if len(parts) == 3:
            mod_id, plan_id, ret_s = parts[0], parts[1], parts[2]
            ret_page = int(ret_s) if ret_s.isdigit() else 0
            res = remove_plan(mod_id, plan_id)
            bot.answer_callback_query(call.id, "បានលុបកញ្ចប់!")
            send_styled_message(call.message.chat.id, res)
            if mod_id in load_config().get("mods", {}):
                mod_info = load_config()["mods"][mod_id]
                edit_styled_message(
                    call.message.chat.id,
                    call.message.message_id,
                    f"{mod_info['name']}\n\n💰 សមតុល្យរបស់អ្នក៖ <b>${get_balance(user_id):.2f}</b>\nជ្រើសរើសរយៈពេល៖",
                    reply_markup=_plans_kb_ext(mod_id, ret_page, viewer_is_admin=True),
                )
        return

    if data.startswith("ext_addpl_"):
        bot.answer_callback_query(call.id)
        raw = data.replace("ext_addpl_", "", 1)
        parts = raw.rsplit("_", 1)
        waiting_add_plan_ext[user_id] = {
            "mod_id": parts[0],
            "return_page": int(parts[1]) if len(parts) == 2 and parts[1].isdigit() else 0,
        }
        send_styled_message(
            call.message.chat.id,
            "➕ <b>បន្ថែមរយៈពេល និងតម្លៃម៉ូត</b>\n"
            "សូមវាយ <b>រយៈពេល និងតម្លៃ</b> (ឧទាហរណ៍៖ <code>10ម៉ោង3$</code> ឬ <code>7 ថ្ងៃ 5$</code>)៖",
        )
        return


@bot.message_handler(
    func=lambda m: is_admin(m.from_user.id) and (
        (m.from_user.id in waiting_doc_note_ext and waiting_doc_note_ext[m.from_user.id].get("awaiting_text"))
        or (m.from_user.id in waiting_add_mod_ext)
        or (m.from_user.id in waiting_edit_price_ext)
        or (m.from_user.id in waiting_add_plan_ext)
    )
)
def _ext_text_handler(message):
    user_id = message.from_user.id
    track_user(message.from_user)
    txt = (message.text or "").strip()

    if user_id in waiting_doc_note_ext and waiting_doc_note_ext[user_id].get("awaiting_text"):
        if not txt:
            send_styled_message(message.chat.id, "⚠️ សូមវាយអក្សរ ឬ Key បន្ថែម ឬចុច <b>មិនសរសេរទេ</b>។")
            return
        pending = waiting_doc_note_ext.pop(user_id)
        pending["entry"]["note"] = txt
        send_styled_message(message.chat.id, add_stock_items(pending["mod_id"], pending["plan_id"], [pending["entry"]]))
        return

    if user_id in waiting_add_mod_ext:
        info = waiting_add_mod_ext.pop(user_id)
        if not txt:
            send_styled_message(message.chat.id, "⚠️ សូមវាយឈ្មោះម៉ូតថ្មី។")
            return
        slug = _re.sub(r"[^a-z0-9]+", "_", txt.lower()).strip("_") or f"mod_{int(_time.time())}"
        cfg_now = load_config()
        base_slug, c = slug, 2
        while slug in cfg_now.get("mods", {}):
            slug = f"{base_slug}_{c}"
            c += 1
        res = add_or_rename_mod(slug, display_name=txt, style="success")
        send_styled_message(
            message.chat.id,
            f"{res}\n👉 ចុចលើឈ្មោះម៉ូត <b>{txt}</b> ខាងក្រោម ដើម្បីកែតម្លៃ ឬដាក់ស្តុកភ្លាម!",
            reply_markup=_shop_kb_ext(info.get("page", 0)),
        )
        return

    if user_id in waiting_edit_price_ext:
        p_info = waiting_edit_price_ext.pop(user_id)
        mod_id, plan_id = p_info["mod_id"], p_info["plan_id"]
        plan = load_config().get("mods", {}).get(mod_id, {}).get("plans", {}).get(plan_id)
        if not plan:
            send_styled_message(message.chat.id, "❌ រកមិនឃើញកញ្ចប់នេះទេ។")
            return
        parsed = _parse_dur_price_ext(txt)
        if parsed:
            res = set_mod_plan_price(mod_id, plan_id, parsed[0], parsed[1])
        else:
            amt = parse_amount_from_text(txt)
            if amt is None or amt <= 0:
                send_styled_message(message.chat.id, "⚠️ តម្លៃមិនត្រឹមត្រូវទេ។ ឧទាហរណ៍៖ <code>3</code> ឬ <code>10ម៉ោង3$</code>")
                return
            res = set_mod_plan_price(mod_id, plan_id, plan.get("label", plan_id), amt)
        send_styled_message(
            message.chat.id,
            res,
            reply_markup=_plans_kb_ext(mod_id, p_info.get("return_page", 0), viewer_is_admin=True),
        )
        return

    if user_id in waiting_add_plan_ext:
        a_info = waiting_add_plan_ext.pop(user_id)
        mod_id = a_info["mod_id"]
        parsed = _parse_dur_price_ext(txt)
        if not parsed:
            send_styled_message(
                message.chat.id,
                "⚠️ ទម្រង់មិនត្រឹមត្រូវទេ! សូមវាយ <b>រយៈពេល និងតម្លៃ</b> ឧទាហរណ៍៖ <code>10ម៉ោង3$</code>",
            )
            return
        lbl, pr = parsed
        plan_key = _re.sub(r"[^a-z0-9]+", "_", lbl.lower()).strip("_") or f"plan_{int(_time.time())}"
        plans_dict = load_config().get("mods", {}).get(mod_id, {}).get("plans", {})
        base_pk, c = plan_key, 2
        while plan_key in plans_dict:
            plan_key = f"{base_pk}_{c}"
            c += 1
        res = set_mod_plan_price(mod_id, plan_key, lbl, pr)
        send_styled_message(
            message.chat.id,
            res,
            reply_markup=_plans_kb_ext(mod_id, a_info.get("return_page", 0), viewer_is_admin=True),
        )
        return
