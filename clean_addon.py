import re
import time
import bot as _b

if not hasattr(_b, "w_cl_price"):
    _b.w_cl_price = {}
if not hasattr(_b, "w_cl_addpl"):
    _b.w_cl_addpl = {}
if not hasattr(_b, "w_cl_docnote"):
    _b.w_cl_docnote = {}


def _cl_parse_dur_price(raw_text: str):
    if not raw_text:
        return None
    s = raw_text.strip()
    m_price = re.search(r"\$?\s*(\d+(?:\.\d{1,2})?)\s*\$?\s*$", s.replace(",", ""))
    if not m_price:
        return None
    price_val = round(float(m_price.group(1)), 2)
    if price_val <= 0:
        return None
    label_part = s[: m_price.start()].strip()
    if not label_part:
        return None
    label_norm = re.sub(r"(\d)([\u1780-\u17FFa-zA-Z]+)", r"\1 \2", label_part).strip()
    return label_norm, price_val


def _cl_plans_kb(mod_id: str, return_page: int = 0, viewer_is_admin: bool = False):
    cfg = _b.load_config()
    back_s = cfg["buttons"]["back_shop"]
    mod_data = cfg.get("mods", {}).get(mod_id, {})
    plans = mod_data.get("plans", {})
    rows = []

    for plan_id, info in plans.items():
        stock_count = len(info.get("stock", []))
        stock_badge = f"ស្តុក: {stock_count}" if stock_count > 0 else "អស់ស្តុក"
        btn_text = f"{info['label']} — ${float(info['price']):.2f} ({stock_badge})"
        rows.append([_b.build_button_obj(btn_text, style="primary", callback_data=f"plan_{mod_id}_{plan_id}_{return_page}")])
        if viewer_is_admin:
            rows.append([
                _b.build_button_obj(f"➕ ដាក់ស្តុក ({info['label']})", style="success", callback_data=f"adm_addstock_{mod_id}_{plan_id}"),
                _b.build_button_obj(f"🗑 លុបស្តុក ({info['label']})", style="danger", callback_data=f"adm_clrstock_{mod_id}_{plan_id}"),
            ])
            rows.append([
                _b.build_button_obj(f"💲 កែតម្លៃ ({info['label']})", style="primary", callback_data=f"cl_editpr_{mod_id}_{plan_id}_{return_page}"),
                _b.build_button_obj(f"✖ លុបកញ្ចប់ ({info['label']})", style="danger", callback_data=f"cl_delpl_{mod_id}_{plan_id}_{return_page}"),
            ])

    if viewer_is_admin:
        rows.append([_b.build_button_obj("➕ បន្ថែមកញ្ចប់ & តម្លៃ (ឧ. 10ម៉ោង3$)", style="success", callback_data=f"cl_addpl_{mod_id}_{return_page}")])
        rows.append([_b.build_button_obj("🗑 លុបឈ្មោះម៉ូតនេះ", style="danger", callback_data=f"cl_delmod_{mod_id}_{return_page}")])
        rows.append([_b.build_button_obj("🎬 កំណត់វីដេអូម៉ូតនេះ", style="primary", callback_data=f"adm_setvid_{mod_id}")])

    rows.append([_b.build_button_obj(back_s["text"], style=back_s["style"], emoji_id=back_s["emoji_id"], callback_data=f"shop_page_{return_page}")])
    return _b.build_inline_markup(rows)


def _cl_mods_cmd_kb():
    cfg = _b.load_config()
    rows = []
    for mod_id, mod_info in cfg.get("mods", {}).items():
        rows.append([
            _b.build_button_obj(
                f"💲 {mod_info.get('name', mod_id)}",
                style="primary",
                callback_data=f"cl_cmdmod_{mod_id}",
            )
        ])
    return _b.build_inline_markup(rows)


def _cl_plans_cmd_kb(mod_id: str):
    cfg = _b.load_config()
    plans = cfg.get("mods", {}).get(mod_id, {}).get("plans", {})
    rows = []
    for plan_id, info in plans.items():
        rows.append([
            _b.build_button_obj(
                f"💲 {info.get('label', plan_id)} — ${float(info.get('price', 0)):.2f}",
                style="success",
                callback_data=f"cl_editpr_{mod_id}_{plan_id}_0",
            )
        ])
    rows.append([_b.build_button_obj("⬅️ ត្រឡប់ទៅបញ្ជីម៉ូត", style="primary", callback_data="cl_cmdback")])
    return _b.build_inline_markup(rows)


if not hasattr(_b, "_ORIG_DELIVER_CL"):
    _b._ORIG_DELIVER_CL = _b.deliver_item_to_user


def _cl_deliver(chat_id, mod_name, plan_label, item_entry):
    if isinstance(item_entry, dict) and item_entry.get("type") == "document" and item_entry.get("file_id"):
        extra_note = (item_entry.get("note") or "").strip()
        cap_lines = [
            f"📦 <b>ម៉ូត៖</b> {mod_name}",
            f"⏳ <b>រយៈពេល៖</b> {plan_label}",
            f"📄 <b>ហ្វាល់៖</b> {item_entry.get('file_name', 'file')}",
        ]
        if extra_note:
            cap_lines.append(f"📝 <b>អក្សរ / Key / លីងបន្ថែម៖</b> <code>{extra_note}</code>")
        _b.tg_api(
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
    return _b._ORIG_DELIVER_CL(chat_id, mod_name, plan_label, item_entry)


_b.deliver_item_to_user = _cl_deliver
_b.plans_keyboard = _cl_plans_kb


def _intercept_cb(call) -> bool:
    user_id = call.from_user.id
    data = call.data or ""
    if not data.startswith("cl_"):
        return False

    _b.track_user(call.from_user)
    if not _b.is_admin(user_id):
        _b.bot.answer_callback_query(call.id, "សម្រាប់តែ Admin ប៉ុណ្ណោះ!", show_alert=True)
        return True

    cfg = _b.load_config()
    try:
        _b.bot.answer_callback_query(call.id)
    except Exception:
        pass

    if data == "cl_cmdback":
        _b.edit_styled_message(
            call.message.chat.id,
            call.message.message_id,
            "💲 <b>ជ្រើសរើសម៉ូតដើម្បីកែតម្លៃ៖</b>",
            reply_markup=_cl_mods_cmd_kb(),
        )
        return True

    if data.startswith("cl_cmdmod_"):
        mod_id = data.replace("cl_cmdmod_", "", 1)
        mod_info = cfg.get("mods", {}).get(mod_id)
        if not mod_info:
            _b.send_styled_message(call.message.chat.id, "❌ រកមិនឃើញម៉ូតនេះទេ។")
            return True
        _b.edit_styled_message(
            call.message.chat.id,
            call.message.message_id,
            f"💲 ម៉ូត៖ <b>{mod_info.get('name', mod_id)}</b>\nជ្រើសរើសកញ្ចប់ដើម្បីកែតម្លៃ៖",
            reply_markup=_cl_plans_cmd_kb(mod_id),
        )
        return True

    if data == "cl_doc_skip":
        pending = _b.w_cl_docnote.pop(user_id, None)
        if pending:
            res = _b.add_stock_items(pending["mod_id"], pending["plan_id"], [pending["entry"]])
            _b.send_styled_message(call.message.chat.id, f"{res}\n✅ ពេលអតិថិជនទិញនឹងបាន <b>តែហ្វាល់ប៉ុណ្ណោះ</b>។")
        return True

    if data == "cl_doc_write":
        if user_id in _b.w_cl_docnote:
            _b.w_cl_docnote[user_id]["awaiting_text"] = True
            _b.send_styled_message(
                call.message.chat.id,
                "✍️ សូមវាយ <b>អក្សរ / Key / លីងផ្សេង</b> ដែលបងចង់ផ្ញើបន្ថែមបន្ទាប់ពីហ្វាល់ទៅអតិថិជន៖",
            )
        return True

    if data.startswith("cl_delmod_"):
        raw = data.replace("cl_delmod_", "", 1)
        parts = raw.rsplit("_", 1)
        mod_id = parts[0]
        ret_page = int(parts[1]) if len(parts) == 2 and parts[1].isdigit() else 0
        res = _b.remove_mod(mod_id)
        _b.edit_styled_message(
            call.message.chat.id,
            call.message.message_id,
            f"{res}\n\n🛒 <b>បញ្ជីមុខទំនិញ</b>",
            reply_markup=_b.shop_menu_keyboard(ret_page),
        )
        return True

    if data.startswith("cl_editpr_"):
        raw = data.replace("cl_editpr_", "", 1)
        parts = raw.rsplit("_", 2)
        if len(parts) == 3:
            mod_id, plan_id, ret_s = parts[0], parts[1], parts[2]
            plan = cfg.get("mods", {}).get(mod_id, {}).get("plans", {}).get(plan_id, {})
            _b.w_cl_price[user_id] = {
                "mod_id": mod_id,
                "plan_id": plan_id,
                "return_page": int(ret_s) if ret_s.isdigit() else 0,
            }
            _b.send_styled_message(
                call.message.chat.id,
                f"💲 កែតម្លៃ <b>{plan.get('label', plan_id)}</b> (បច្ចុប្បន្ន: <b>${float(plan.get('price', 0)):.2f}</b>)\n"
                f"វាយតម្លៃថ្មី (ឧ. <code>3</code>) ឬ <code>10ម៉ោង3$</code>៖",
            )
        return True

    if data.startswith("cl_delpl_"):
        raw = data.replace("cl_delpl_", "", 1)
        parts = raw.rsplit("_", 2)
        if len(parts) == 3:
            mod_id, plan_id, ret_s = parts[0], parts[1], parts[2]
            ret_page = int(ret_s) if ret_s.isdigit() else 0
            res = _b.remove_plan(mod_id, plan_id)
            _b.send_styled_message(call.message.chat.id, res)
            if mod_id in _b.load_config().get("mods", {}):
                mod_info = _b.load_config()["mods"][mod_id]
                _b.edit_styled_message(
                    call.message.chat.id,
                    call.message.message_id,
                    f"{mod_info['name']}\n\n💰 សមតុល្យ៖ <b>${_b.get_balance(user_id):.2f}</b>\nជ្រើសរើសរយៈពេល៖",
                    reply_markup=_cl_plans_kb(mod_id, ret_page, viewer_is_admin=True),
                )
        return True

    if data.startswith("cl_addpl_"):
        raw = data.replace("cl_addpl_", "", 1)
        parts = raw.rsplit("_", 1)
        _b.w_cl_addpl[user_id] = {
            "mod_id": parts[0],
            "return_page": int(parts[1]) if len(parts) == 2 and parts[1].isdigit() else 0,
        }
        _b.send_styled_message(call.message.chat.id, "➕ វាយ <b>រយៈពេល និងតម្លៃ</b> (ឧ. <code>10ម៉ោង3$</code>)៖")
        return True

    return True


def _intercept_msg(message) -> bool:
    user_id = message.from_user.id
    txt = (message.text or "").strip()

    if message.content_type == "text" and txt.startswith("/"):
        cmd = txt.split()[0].split("@")[0].lstrip("/").strip()
        if cmd in ("កែតម្លៃ", "setprice"):
            _b.track_user(message.from_user)
            if not _b.is_admin(user_id):
                _b.send_styled_message(message.chat.id, "⚠️ សម្រាប់តែ Admin ប៉ុណ្ណោះ។")
                return True
            _b.send_styled_message(
                message.chat.id,
                "💲 <b>ជ្រើសរើសម៉ូតដើម្បីកែតម្លៃ៖</b>",
                reply_markup=_cl_mods_cmd_kb(),
            )
            return True

    if not _b.is_admin(user_id):
        return False

    if message.content_type == "document" and user_id in _b.waiting_stock_admin:
        _b.track_user(message.from_user)
        target = _b.waiting_stock_admin.pop(user_id)
        doc = message.document
        entry = {
            "type": "document",
            "file_id": doc.file_id,
            "file_name": doc.file_name or "file",
            "note": "",
        }
        _b.w_cl_docnote[user_id] = {
            "mod_id": target["mod_id"],
            "plan_id": target["plan_id"],
            "entry": entry,
            "awaiting_text": False,
        }
        markup = _b.build_inline_markup([
            [
                _b.build_button_obj("សរសេរអក្សរ", style="success", callback_data="cl_doc_write"),
                _b.build_button_obj("មិនសរសេរ", style="primary", callback_data="cl_doc_skip"),
            ]
        ])
        _b.send_styled_message(
            message.chat.id,
            f"📄 <b>បានទទួលហ្វាល់៖</b> <code>{doc.file_name or 'file'}</code>\n\n"
            f"តើបងចង់ <b>សរសេរអក្សរ</b> (ដាក់ Key / លីងផ្សេងបន្ថែមបន្ទាប់ពីហ្វាល់ពេលអតិថិជនទិញ) ឬ <b>មិនសរសេរ</b> (បានតែហ្វាល់)？",
            reply_markup=markup,
        )
        return True

    if message.content_type == "text":
        if user_id in _b.w_cl_docnote and _b.w_cl_docnote[user_id].get("awaiting_text"):
            _b.track_user(message.from_user)
            if not txt:
                _b.send_styled_message(message.chat.id, "⚠️ សូមវាយអក្សរ / Key / លីងផ្សេងបន្ថែម។")
                return True
            pending = _b.w_cl_docnote.pop(user_id)
            pending["entry"]["note"] = txt
            res = _b.add_stock_items(pending["mod_id"], pending["plan_id"], [pending["entry"]])
            _b.send_styled_message(
                message.chat.id,
                f"{res}\n✅ ពេលអតិថិជនទិញនឹងបាន <b>ទាំងហ្វាល់ និងអក្សរ/Key/លីងបន្ថែម</b>។",
            )
            return True

        if user_id in _b.w_cl_price:
            _b.track_user(message.from_user)
            p_info = _b.w_cl_price.pop(user_id)
            mod_id, plan_id = p_info["mod_id"], p_info["plan_id"]
            plan = _b.load_config().get("mods", {}).get(mod_id, {}).get("plans", {}).get(plan_id)
            if not plan:
                _b.send_styled_message(message.chat.id, "❌ រកមិនឃើញកញ្ចប់នេះទេ។")
                return True
            parsed = _cl_parse_dur_price(txt)
            if parsed:
                res = _b.set_mod_plan_price(mod_id, plan_id, parsed[0], parsed[1])
            else:
                amt = _b.parse_amount_from_text(txt)
                if amt is None or amt <= 0:
                    _b.send_styled_message(message.chat.id, "⚠️ វាយតម្លៃថ្មី (ឧ. <code>3</code>) ឬ <code>10ម៉ោង3$</code>")
                    return True
                res = _b.set_mod_plan_price(mod_id, plan_id, plan.get("label", plan_id), amt)
            _b.send_styled_message(
                message.chat.id,
                res,
                reply_markup=_cl_plans_kb(mod_id, p_info.get("return_page", 0), viewer_is_admin=True),
            )
            return True

        if user_id in _b.w_cl_addpl:
            _b.track_user(message.from_user)
            a_info = _b.w_cl_addpl.pop(user_id)
            mod_id = a_info["mod_id"]
            parsed = _cl_parse_dur_price(txt)
            if not parsed:
                _b.send_styled_message(message.chat.id, "⚠️ វាយ <b>រយៈពេល និងតម្លៃ</b> ឧ. <code>10ម៉ោង3$</code>")
                return True
            lbl, pr = parsed
            plan_key = re.sub(r"[^a-z0-9]+", "_", lbl.lower()).strip("_") or f"plan_{int(time.time())}"
            plans_dict = _b.load_config().get("mods", {}).get(mod_id, {}).get("plans", {})
            base_pk, c = plan_key, 2
            while plan_key in plans_dict:
                plan_key = f"{base_pk}_{c}"
                c += 1
            res = _b.set_mod_plan_price(mod_id, plan_key, lbl, pr)
            _b.send_styled_message(
                message.chat.id,
                res,
                reply_markup=_cl_plans_kb(mod_id, a_info.get("return_page", 0), viewer_is_admin=True),
            )
            return True

    return False


if not hasattr(_b.bot, "_ORIG_PROCESS_NEW_MESSAGES"):
    _b.bot._ORIG_PROCESS_NEW_MESSAGES = _b.bot.process_new_messages

if not hasattr(_b.bot, "_ORIG_PROCESS_NEW_CALLBACK_QUERY"):
    _b.bot._ORIG_PROCESS_NEW_CALLBACK_QUERY = _b.bot.process_new_callback_query


def _wrapped_process_new_messages(new_messages):
    rem = []
    for m in new_messages:
        try:
            if not _intercept_msg(m):
                rem.append(m)
        except Exception as e:
            print("MSG HOOK ERR:", e)
            rem.append(m)
    if rem:
        _b.bot._ORIG_PROCESS_NEW_MESSAGES(rem)


def _wrapped_process_new_callback_query(new_calls):
    rem = []
    for c in new_calls:
        try:
            if not _intercept_cb(c):
                rem.append(c)
        except Exception as e:
            print("CB HOOK ERR:", e)
            rem.append(c)
    if rem:
        _b.bot._ORIG_PROCESS_NEW_CALLBACK_QUERY(rem)


_b.bot.process_new_messages = _wrapped_process_new_messages
_b.bot.process_new_callback_query = _wrapped_process_new_callback_query
