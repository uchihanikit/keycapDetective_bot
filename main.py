import logging
from datetime import datetime
from typing import Dict, Set
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackContext, CallbackQueryHandler
import json
import os

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Файл для хранения данных
DATA_FILE = "reports_data.json"

class ReportTracker:
    def __init__(self):
        self.reports: Dict[int, Dict] = {}  # user_id -> {text, timestamp, last_update}
        self.load_data()
    
    def load_data(self):
        """Загружает данные из файла"""
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    # Конвертируем ключи обратно в int
                    self.reports = {int(k): v for k, v in data.items()}
            except Exception as e:
                logger.error(f"Ошибка загрузки данных: {e}")
                self.reports = {}
    
    def save_data(self):
        """Сохраняет данные в файл"""
        try:
            with open(DATA_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.reports, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Ошибка сохранения данных: {e}")
    
    def add_or_update_report(self, user_id: int, text: str) -> bool:
        """Добавляет или обновляет отчет. Возвращает True если это обновление"""
        is_update = user_id in self.reports
        current_time = datetime.now().isoformat()
        
        if is_update:
            old_text = self.reports[user_id]['text']
            if old_text == text:
                # Если текст не изменился, просто обновляем время
                self.reports[user_id]['last_update'] = current_time
                self.save_data()
                return False
        
        self.reports[user_id] = {
            'text': text,
            'timestamp': current_time,
            'last_update': current_time
        }
        self.save_data()
        return is_update
    
    def get_all_reports(self) -> Dict:
        """Возвращает все отчеты"""
        return self.reports

# Создаем экземпляр трекера
tracker = ReportTracker()

# Команда /start
async def start(update: Update, context: CallbackContext):
    user = update.effective_user
    welcome_text = (
        f"👋 Привет, {user.first_name}!\n\n"
        "📋 Этот бот принимает отчеты о клавишах.\n\n"
        "📝 **Формат отчета:**\n"
        "Номер строки - клавиша(и)\n\n"
        "**Пример:**\n"
        "5 - o, правый ctrl\n"
        "9 - вверх, вправо, вниз\n"
        "22 - print\n"
        "24 - esc\n\n"
        "Просто отправь мне текст с отчетом, и я сохраню его!\n\n"
        "🔔 Я буду уведомлять тебя, когда кто-то отправляет новый отчет или обновляет существующий."
    )
    await update.message.reply_text(welcome_text, parse_mode='Markdown')

# Обработка текстовых сообщений (отчетов)
async def handle_report(update: Update, context: CallbackContext):
    user = update.effective_user
    user_id = user.id
    text = update.message.text
    
    # Проверяем, что текст содержит хотя бы одну строку с форматом "число - текст"
    lines = text.strip().split('\n')
    valid_lines = 0
    for line in lines:
        if ' - ' in line or '- ' in line:
            valid_lines += 1
    
    if valid_lines == 0:
        await update.message.reply_text(
            "❌ Неверный формат отчета!\n\n"
            "Отчет должен содержать строки вида:\n"
            "`число - клавиша(и)`\n\n"
            "Пример:\n"
            "`5 - o, правый ctrl`\n"
            "`9 - вверх, вправо, вниз`"
        )
        return
    
    # Добавляем или обновляем отчет
    is_update = tracker.add_or_update_report(user_id, text)
    
    # Отправляем подтверждение пользователю
    if is_update:
        await update.message.reply_text(
            "✅ Ваш отчет был обновлен!\n"
            f"📅 Время обновления: {datetime.now().strftime('%H:%M:%S')}"
        )
    else:
        await update.message.reply_text(
            "✅ Ваш отчет принят!\n"
            f"📅 Время отправки: {datetime.now().strftime('%H:%M:%S')}"
        )
    
    # Отправляем уведомление админу (если админ задан)
    admin_chat_id = context.bot_data.get('admin_chat_id')
    if admin_chat_id:
        try:
            username = user.username or f"ID: {user_id}"
            full_name = f"{user.first_name} {user.last_name or ''}".strip()
            
            notification = (
                f"📢 **{'🔄 ОБНОВЛЕНИЕ' if is_update else '📥 НОВЫЙ ОТЧЕТ'}**\n"
                f"👤 Пользователь: {full_name}\n"
                f"🆔 @{username}\n"
                f"📅 Время: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}\n\n"
                f"**Текст отчета:**\n"
                f"```\n{text}\n```"
            )
            
            # Добавляем кнопку для просмотра всех отчетов
            keyboard = [[InlineKeyboardButton("📋 Посмотреть все отчеты", callback_data="view_all")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await context.bot.send_message(
                chat_id=admin_chat_id,
                text=notification,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        except Exception as e:
            logger.error(f"Ошибка отправки уведомления админу: {e}")

# Команда /stats - показать статистику
async def stats(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    # Только админ может видеть статистику
    admin_chat_id = context.bot_data.get('admin_chat_id')
    if user_id != admin_chat_id:
        await update.message.reply_text("⛔ У вас нет прав на просмотр статистики.")
        return
    
    reports = tracker.get_all_reports()
    if not reports:
        await update.message.reply_text("📊 Нет сохраненных отчетов.")
        return
    
    stats_text = "📊 **Статистика отчетов:**\n\n"
    for uid, data in reports.items():
        username = data.get('username', f"ID: {uid}")
        stats_text += f"👤 {username}\n"
        stats_text += f"📅 Создан: {data['timestamp'][:16]}\n"
        stats_text += f"🔄 Обновлен: {data['last_update'][:16]}\n"
        stats_text += f"📝 Строк: {len(data['text'].splitlines())}\n"
        stats_text += f"---\n"
    
    await update.message.reply_text(stats_text, parse_mode='Markdown')

# Команда /view - посмотреть свой отчет
async def view_report(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    reports = tracker.get_all_reports()
    
    if user_id not in reports:
        await update.message.reply_text("❌ У вас нет сохраненного отчета.")
        return
    
    data = reports[user_id]
    report_text = (
        f"📋 **Ваш отчет:**\n\n"
        f"```\n{data['text']}\n```\n"
        f"📅 Создан: {data['timestamp']}\n"
        f"🔄 Обновлен: {data['last_update']}"
    )
    await update.message.reply_text(report_text, parse_mode='Markdown')

# Обработка кнопок
async def button_callback(update: Update, context: CallbackContext):
    query = update.callback_query
    await query.answer()
    
    if query.data == "view_all":
        reports = tracker.get_all_reports()
        if not reports:
            await query.edit_message_text("📊 Нет сохраненных отчетов.")
            return
        
        text = "📋 **Все отчеты:**\n\n"
        for uid, data in reports.items():
            # Показываем только первые 50 символов отчета
            preview = data['text'][:100] + "..." if len(data['text']) > 100 else data['text']
            text += f"👤 ID: `{uid}`\n"
            text += f"📝 {preview}\n"
            text += f"📅 {data['last_update'][:16]}\n"
            text += f"---\n\n"
        
        await query.edit_message_text(text, parse_mode='Markdown')

# Команда /help
async def help_command(update: Update, context: CallbackContext):
    help_text = (
        "📚 **Доступные команды:**\n\n"
        "/start - Приветственное сообщение\n"
        "/help - Показать это сообщение\n"
        "/view - Посмотреть свой отчет\n"
        "/stats - Статистика (только для админа)\n\n"
        "📝 **Как отправить отчет:**\n"
        "Просто отправьте текст в формате:\n"
        "`номер - клавиша(и)`\n\n"
        "Пример:\n"
        "`5 - o, правый ctrl`\n"
        "`9 - вверх, вправо, вниз`"
    )
    await update.message.reply_text(help_text, parse_mode='Markdown')

def main():
    # Замените на ваш токен
    TOKEN = "YOUR_BOT_TOKEN_HERE"
    
    # ID администратора (кто будет получать уведомления)
    # Можно указать None, если уведомления не нужны
    ADMIN_CHAT_ID = None  # Замените на ваш ID, например: 123456789
    
    # Создаем приложение
    application = Application.builder().token(TOKEN).build()
    
    # Сохраняем ID админа в bot_data
    application.bot_data['admin_chat_id'] = ADMIN_CHAT_ID
    
    # Регистрируем обработчики
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("view", view_report))
    application.add_handler(CommandHandler("stats", stats))
    application.add_handler(CallbackQueryHandler(button_callback))
    
    # Обработчик для текстовых сообщений
    application.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        handle_report
    ))
    
    # Запускаем бота
    print("🤖 Бот запущен...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
