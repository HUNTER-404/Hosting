import os
import sys
import time
import zipfile
import subprocess
import shutil
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

# ================= কনফিগারেশন =================
BOT_TOKEN = "8418808713:AAH2Vye2pu0C9tDIT6YLHC1iA_faD-oOIws"  # আপনার বটের টোকেন
ADMIN_ID = 6176685471  # আপনার টেলিগ্রাম আইডি
DOWNLOAD_DIR = "hosted_projects"

# ================= গ্লোবাল ভেরিয়েবল =================
running_processes = {}  # { 'project_name': {'proc': subprocess, 'log': file_handle} }

# ফোল্ডার তৈরি
if not os.path.exists(DOWNLOAD_DIR):
    os.makedirs(DOWNLOAD_DIR)

# ================= মেনু কিবোর্ড =================
async def main_menu_keyboard():
    keyboard = [
        ["📤 Upload File", "📂 My Files"],
        ["📊 Bot Status"]
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

# ================= প্রসেস ম্যানেজমেন্ট (SOLVED) =================
def start_process(project_name):
    project_path = os.path.abspath(os.path.join(DOWNLOAD_DIR, project_name))
    main_file = os.path.join(project_path, "main.py")
    req_file = os.path.join(project_path, "requirements.txt")
    log_file = os.path.join(project_path, "log.txt")

    # ফাইল আছে কিনা চেক করা
    if not os.path.exists(main_file):
        return False, "❌ 'main.py' পাওয়া যায়নি! জিপ ফাইলের গঠন চেক করুন।"

    # requirements.txt ইনস্টল করা
    if os.path.exists(req_file):
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", req_file])
        except Exception as e:
            return False, f"⚠️ লাইব্রেরি ইনস্টল হয়নি! \nএরর: {str(e)}"

    # লগ ফাইল ওপেন (আগের লগ মুছে নতুন করে শুরু)
    log_out = open(log_file, "w+", encoding="utf-8") 

    try:
        # প্রসেস রান করা
        proc = subprocess.Popen(
            [sys.executable, main_file],
            cwd=project_path,
            stdout=log_out,
            stderr=log_out
        )
        
        # === ফিক্স: ২ সেকেন্ড অপেক্ষা করে চেক করা ===
        time.sleep(2)
        
        if proc.poll() is not None:
            # যদি প্রসেস মরে যায় (Crash)
            log_out.seek(0)
            error_msg = log_out.read()
            log_out.close()
            return False, f"❌ স্ক্রিপ্ট রান হয়েই বন্ধ হয়ে গেছে (Crash)! \n\nলগ:\n`{error_msg[-600:]}`" # শেষের ৬০০ অক্ষর
            
        running_processes[project_name] = {'proc': proc, 'log': log_out}
        return True, "✅ প্রজেক্ট সফলভাবে চালু হয়েছে!"
        
    except Exception as e:
        log_out.close()
        return False, f"❌ রান করতে সমস্যা হয়েছে: {str(e)}"

def stop_process(project_name):
    if project_name in running_processes:
        process_info = running_processes[project_name]
        proc = process_info['proc']
        log_file = process_info['log']
        
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        
        if not log_file.closed:
            log_file.close()
            
        del running_processes[project_name]
        return True, "⏹️ প্রজেক্ট বন্ধ করা হয়েছে।"
    return False, "⚠️ প্রজেক্ট আগেই বন্ধ ছিল।"

def get_logs(project_name):
    log_path = os.path.join(DOWNLOAD_DIR, project_name, "log.txt")
    if os.path.exists(log_path):
        try:
            with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()
                return "".join(lines[-20:]) # শেষ ২০ লাইন
        except:
            return "লগ পড়তে সমস্যা হচ্ছে।"
    return "কোনো লগ পাওয়া যায়নি।"

# ================= হ্যান্ডলার ফাংশন =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "স্বাগতম! 👋 পাইথন ফাইল হোস্ট করতে বাটন ব্যবহার করুন।",
        reply_markup=await main_menu_keyboard()
    )

async def handle_text_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user_id = update.effective_user.id

    if text == "📤 Upload File":
        await update.message.reply_text("আপনার Python প্রজেক্টের **ZIP ফাইলটি** পাঠান।\n(শর্ত: `main.py` জিপের ভেতরে সরাসরি থাকতে হবে, কোনো ফোল্ডারের ভেতরে নয়।)")
        
    elif text == "📂 My Files":
        await show_my_files(update, context)

    elif text == "📊 Bot Status":
        active = len(running_processes)
        await update.message.reply_text(f"📊 **বট স্ট্যাটাস:**\n🟢 চালু প্রজেক্ট: {active} টি\n🆔 আপনার আইডি: `{user_id}`", parse_mode="Markdown")

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⚠️ অনুমতি নেই।")
        return

    document = update.message.document
    if not (document.mime_type == 'application/zip' or document.file_name.endswith('.zip')):
        await update.message.reply_text("❌ শুধুমাত্র ZIP ফাইল দিন।")
        return

    file_name = document.file_name.replace('.zip', '').replace(' ', '_')
    project_path = os.path.join(DOWNLOAD_DIR, file_name)

    # ক্লিনআপ এবং ডাউনলোড
    if os.path.exists(project_path):
        try:
            stop_process(file_name) # চালু থাকলে বন্ধ করবে
            shutil.rmtree(project_path)
        except:
            pass
            
    os.makedirs(project_path)
    zip_path = os.path.join(project_path, document.file_name)
    
    file = await document.get_file()
    await file.download_to_drive(zip_path)

    try:
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(project_path)
        os.remove(zip_path)
        
        # main.py চেক
        if not os.path.exists(os.path.join(project_path, "main.py")):
             await update.message.reply_text(f"⚠️ **সতর্কতা:** `{file_name}` ফোল্ডারে 'main.py' পাওয়া যায়নি!\nদয়া করে জিপ ফাইল চেক করুন।", parse_mode="Markdown")
        else:
             await update.message.reply_text(f"✅ **{file_name}** আপলোড সফল!\n'📂 My Files' থেকে চালু করুন।", parse_mode="Markdown")

    except Exception as e:
        await update.message.reply_text(f"❌ ত্রুটি: {str(e)}")

async def show_my_files(update: Update, context: ContextTypes.DEFAULT_TYPE):
    projects = [f for f in os.listdir(DOWNLOAD_DIR) if os.path.isdir(os.path.join(DOWNLOAD_DIR, f))]
    if not projects:
        await update.message.reply_text("📂 কোনো ফাইল নেই।")
        return

    keyboard = []
    for proj in projects:
        status = "🟢" if proj in running_processes else "🔴"
        keyboard.append([InlineKeyboardButton(f"{status} {proj}", callback_data=f"select_{proj}")])

    await update.message.reply_text("📂 ফাইল লিস্ট:", reply_markup=InlineKeyboardMarkup(keyboard))

# ================= বাটন কন্ট্রোল =================
async def button_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "back_to_list":
        await show_my_files(update, context)
        return

    action, project_name = data.split("_", 1)
    
    # কন্ট্রোল প্যানেল UI
    def get_panel(p_name):
        is_running = p_name in running_processes
        status_txt = "🟢 রানিং" if is_running else "🔴 বন্ধ"
        kb = [
            [InlineKeyboardButton("▶️ ON", callback_data=f"start_{p_name}"),
             InlineKeyboardButton("⏹️ OFF", callback_data=f"stop_{p_name}")],
            [InlineKeyboardButton("🔄 Restart", callback_data=f"restart_{p_name}"),
             InlineKeyboardButton("📝 Logs", callback_data=f"logs_{p_name}")],
            [InlineKeyboardButton("🗑️ Delete", callback_data=f"delete_{p_name}"),
             InlineKeyboardButton("🔙 Back", callback_data="back_to_list")]
        ]
        return InlineKeyboardMarkup(kb), status_txt

    if action == "select":
        kb, status = get_panel(project_name)
        await query.edit_message_text(f"⚙️ **প্যানেল:** {project_name}\nঅবস্থা: {status}", reply_markup=kb, parse_mode="Markdown")

    elif action == "start":
        if project_name in running_processes:
            await query.answer("অলরেডি চালু আছে!", show_alert=True)
            return
        
        await query.edit_message_text(f"⏳ চালু হচ্ছে... (অপেক্ষা করুন)")
        success, msg = start_process(project_name)
        kb, status = get_panel(project_name)
        
        # সফল বা ব্যর্থ যাই হোক মেসেজ আপডেট হবে
        await query.edit_message_text(f"{msg}\n\n⚙️ **প্যানেল:** {project_name}\nঅবস্থা: {status}", reply_markup=kb, parse_mode="Markdown")

    elif action == "stop":
        success, msg = stop_process(project_name)
        kb, status = get_panel(project_name)
        await query.edit_message_text(f"{msg}\n\n⚙️ **প্যানেল:** {project_name}\nঅবস্থা: {status}", reply_markup=kb, parse_mode="Markdown")

    elif action == "restart":
        stop_process(project_name)
        await query.edit_message_text(f"⏳ রিস্টার্ট হচ্ছে...")
        success, msg = start_process(project_name)
        kb, status = get_panel(project_name)
        await query.edit_message_text(f"{msg}\n\n⚙️ **প্যানেল:** {project_name}\nঅবস্থা: {status}", reply_markup=kb, parse_mode="Markdown")

    elif action == "logs":
        logs = get_logs(project_name)
        kb, _ = get_panel(project_name)
        if len(logs) > 3000: logs = logs[-3000:]
        msg_text = f"📝 **Logs ({project_name}):**\n\n`{logs}`"
        try:
            await query.edit_message_text(msg_text, reply_markup=kb, parse_mode="Markdown")
        except:
             await query.edit_message_text(f"লগে বিশেষ ক্যারেক্টার আছে যা দেখানো যাচ্ছে না।\n\n{logs}", reply_markup=kb)

    elif action == "delete":
        stop_process(project_name)
        shutil.rmtree(os.path.join(DOWNLOAD_DIR, project_name))
        await query.edit_message_text(f"🗑️ {project_name} ডিলিট করা হয়েছে।")
        # একটু পর লিস্টে ব্যাক করা
        # await show_my_files(update, context) 

def main():
    application = Application.builder().token(BOT_TOKEN).build()
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(MessageHandler(filters.Regex("^(📤 Upload File|📂 My Files|📊 Bot Status)$"), handle_text_buttons))
    application.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    application.add_handler(CallbackQueryHandler(button_click))

    print("🤖 Bot Started...")
    application.run_polling()

if __name__ == "__main__":
    main()