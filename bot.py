import vk_api
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
import time
import threading
from datetime import datetime, timedelta

from config import settings
from database import Database
import re
import json

class WorkoutBot:
    def __init__(self, group_token, group_id):
        self.group_token = group_token
        self.group_id = group_id
        self.vk_session = vk_api.VkApi(token=group_token)
        self.vk = self.vk_session.get_api()
        self.longpoll = VkBotLongPoll(self.vk_session, group_id)
        self.db = Database()

        # Состояния пользователей
        self.user_states = {}

    def get_main_keyboard(self):
        """Главная клавиатура"""
        keyboard = {
            "one_time": False,
            "buttons": [
                [
                    {
                        "action": {
                            "type": "text",
                            "label": "📅 Добавить тренировку",
                            "payload": "{\"command\": \"add\"}"
                        },
                        "color": "positive"
                    },
                    {
                        "action": {
                            "type": "text",
                            "label": "📋 Мои тренировки",
                            "payload": "{\"command\": \"list\"}"
                        },
                        "color": "primary"
                    }
                ],
                [
                    {
                        "action": {
                            "type": "text",
                            "label": "✏️ Изменить тренировку",
                            "payload": "{\"command\": \"edit\"}"
                        },
                        "color": "default"
                    },
                    {
                        "action": {
                            "type": "text",
                            "label": "❌ Удалить тренировку",
                            "payload": "{\"command\": \"delete\"}"
                        },
                        "color": "negative"
                    }
                ],
                [
                    {
                        "action": {
                            "type": "text",
                            "label": "⏰ Мои напоминания",
                            "payload": "{\"command\": \"reminders\"}"
                        },
                        "color": "primary"
                    }
                ]
            ]
        }
        return json.dumps(keyboard, ensure_ascii=False)

    def get_reminder_keyboard(self):
        """Клавиатура выбора напоминания"""
        keyboard = {
            "one_time": True,
            "buttons": [
                [
                    {
                        "action": {
                            "type": "text",
                            "label": "⚠️ Без напоминания",
                            "payload": "{\"reminder\": \"none\"}"
                        },
                        "color": "secondary"
                    },
                    {
                        "action": {
                            "type": "text",
                            "label": "📅 За день",
                            "payload": "{\"reminder\": \"1d\"}"
                        },
                        "color": "primary"
                    }
                ],
                [
                    {
                        "action": {
                            "type": "text",
                            "label": "⏰ За час",
                            "payload": "{\"reminder\": \"1h\"}"
                        },
                        "color": "primary"
                    },
                    {
                        "action": {
                            "type": "text",
                            "label": "⏱️ За 30 минут",
                            "payload": "{\"reminder\": \"30m\"}"
                        },
                        "color": "primary"
                    }
                ]
            ]
        }
        return json.dumps(keyboard, ensure_ascii=False)

    def send_message(self, user_id, message, keyboard=None):
        """Отправка сообщения пользователю"""
        params = {
            'user_id': user_id,
            'message': message,
            'random_id': 0
        }
        if keyboard:
            params['keyboard'] = keyboard

        try:
            self.vk.messages.send(**params)
        except Exception as e:
            print(f"Ошибка отправки сообщения: {e}")
            # Пробуем отправить без клавиатуры
            params.pop('keyboard', None)
            self.vk.messages.send(**params)

    def parse_date_time(self, text):
        """Парсинг даты и времени из текста"""
        # Простой парсинг: ожидаем формат "ДД.ММ.ГГГГ ЧЧ:ММ"
        pattern = r'(\d{2})\.(\d{2})\.(\d{4})\s+(\d{2}):(\d{2})'
        match = re.search(pattern, text)

        if match:
            day, month, year, hour, minute = match.groups()
            try:
                date_str = f"{year}-{month}-{day}"
                time_str = f"{hour}:{minute}"
                # Проверяем, что дата не в прошлом
                event_datetime = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
                if event_datetime < datetime.now():
                    return None, "❌ Нельзя создать тренировку в прошлом!"
                return (date_str, time_str), None
            except:
                return None, "❌ Неверный формат даты/времени"

        return None, "❌ Неверный формат. Используйте: ДД.ММ.ГГГГ ЧЧ:ММ (например: 25.12.2024 18:30)"

    def handle_add_workout(self, user_id):
        """Начало добавления тренировки"""
        self.user_states[user_id] = {'step': 'waiting_title'}
        self.send_message(user_id, "🏋️ Введите название тренировки:", self.get_main_keyboard())

    def handle_edit_workout(self, user_id):
        """Начало редактирования тренировки"""
        events = self.db.get_events(user_id)
        if not events:
            self.send_message(user_id, "📭 У вас пока нет тренировок для редактирования", self.get_main_keyboard())
            return

        # Показываем список тренировок с порядковыми номерами
        message = "✏️ Выберите тренировку для редактирования:\n\n"
        for idx, event in enumerate(events, 1):
            message += f"{idx}. {event[2]} - {event[5]} {event[6]}\n"

        message += f"\nВведите номер тренировки (1-{len(events)}):"

        self.user_states[user_id] = {'step': 'waiting_edit_id', 'events': events}
        self.send_message(user_id, message)

    def handle_delete_workout(self, user_id):
        """Начало удаления тренировки"""
        events = self.db.get_events(user_id)
        if not events:
            self.send_message(user_id, "📭 У вас пока нет тренировок для удаления", self.get_main_keyboard())
            return

        # Показываем список тренировок с порядковыми номерами
        message = "❌ Выберите тренировку для удаления:\n\n"
        for idx, event in enumerate(events, 1):
            message += f"{idx}. {event[2]} - {event[5]} {event[6]}\n"

        message += f"\nВведите номер тренировки для удаления (1-{len(events)}):"

        self.user_states[user_id] = {'step': 'waiting_delete_id', 'events': events}
        self.send_message(user_id, message)

    def handle_my_workouts(self, user_id):
        """Показать все тренировки пользователя"""
        events = self.db.get_events(user_id)
        if not events:
            self.send_message(user_id, "📭 У вас пока нет запланированных тренировок", self.get_main_keyboard())
            return

        message = "📅 Ваши тренировки:\n\n"
        for idx, event in enumerate(events, 1):
            message += f"{idx}. ID в системе: {event[0]}\n"
            message += f"🏋️ {event[2]}\n"
            if event[3]:
                message += f"📝 {event[3]}\n"
            message += f"📅 {event[5]} {event[6]}\n"

            # Получаем напоминание
            reminder = self.db.get_reminder_for_event(event[0], user_id)
            if reminder:
                reminder_text = {
                    '1d': 'За день',
                    '1h': 'За час',
                    '30m': 'За 30 минут'
                }.get(reminder, '')
                message += f"⏰ Напоминание: {reminder_text}\n"

            message += "-" * 30 + "\n"

        self.send_message(user_id, message, self.get_main_keyboard())

    def handle_my_reminders(self, user_id):
        """Показать активные напоминания"""
        reminders = self.db.get_active_reminders(user_id)

        if not reminders:
            self.send_message(user_id, "⏰ У вас нет активных напоминаний", self.get_main_keyboard())
            return

        message = "⏰ Ваши активные напоминания:\n\n"
        for rem in reminders:
            event_id, title, event_date, event_time, rem_type = rem
            rem_text = {
                '1d': 'За день',
                '1h': 'За час',
                '30m': 'За 30 минут'
            }.get(rem_type, rem_type)

            # Форматируем дату для красоты
            formatted_date = event_date.replace('-', '.')
            message += f"• {title} - {formatted_date} {event_time} (напоминание {rem_text})\n"

        self.send_message(user_id, message, self.get_main_keyboard())

    def check_reminders(self):
        """Проверка и отправка напоминаний"""
        try:
            pending = self.db.get_pending_reminders()

            for reminder in pending:
                message = f"⏰ НАПОМИНАНИЕ!\n\n🏋️ {reminder['title']}\n"
                if reminder['description']:
                    message += f"📝 {reminder['description']}\n"
                message += f"📅 {reminder['event_date']} в {reminder['event_time']}"

                self.send_message(reminder['user_id'], message)
                self.db.mark_reminder_sent(reminder['reminder_id'])
        except Exception as e:
            print(f"Ошибка при проверке напоминаний: {e}")

    def run_reminder_checker(self):
        """Запуск проверки напоминаний в отдельном потоке"""
        print("🔄 Поток проверки напоминаний запущен")
        while True:
            try:
                self.check_reminders()
            except Exception as e:
                print(f"Ошибка в потоке напоминаний: {e}")
            time.sleep(60)  # Проверяем каждую минуту

    def handle_message(self, event):
        """Обработка сообщений"""
        user_id = event.obj.message['from_id']
        text = event.obj.message['text'].strip()
        text_lower = text.lower()

        print(f"Получено сообщение от {user_id}: {text}")

        # Обработка команды start
        if text_lower == "начать" or text_lower == "start":
            self.send_message(user_id, "👋 Привет! Я бот для ведения расписания тренировок!\n\nЧто вы хотите сделать?", self.get_main_keyboard())
            return

        # Отладочная команда
        if text_lower == "проверить бд" or text_lower == "debug":
            conn, cursor = self.db.get_connection()
            cursor.execute("SELECT * FROM events WHERE user_id = ?", (user_id,))
            events = cursor.fetchall()
            cursor.execute("SELECT * FROM reminders WHERE user_id = ?", (user_id,))
            reminders = cursor.fetchall()

            debug_msg = f"📊 Статус БД:\n\nСобытий: {len(events)}\nНапоминаний: {len(reminders)}\n\n"

            if reminders:
                debug_msg += "Напоминания в БД:\n"
                for r in reminders:
                    debug_msg += f"ID события: {r[1]}, тип: {r[3]}, отправлено: {r[4]}\n"

            self.send_message(user_id, debug_msg)
            return

        # Проверяем состояние пользователя
        if user_id in self.user_states:
            state = self.user_states[user_id]

            # Добавление тренировки
            if state['step'] == 'waiting_title':
                state['title'] = text
                state['step'] = 'waiting_description'
                self.send_message(user_id, "📝 Введите описание тренировки (или '-' чтобы пропустить):")
                return

            elif state['step'] == 'waiting_description':
                state['description'] = None if text == '-' else text
                state['step'] = 'waiting_datetime'
                self.send_message(user_id, "📅 Введите дату и время тренировки в формате: ДД.ММ.ГГГГ ЧЧ:ММ\nПример: 25.12.2024 18:30")
                return

            elif state['step'] == 'waiting_datetime':
                date_time, error = self.parse_date_time(text)
                if error:
                    self.send_message(user_id, error)
                    return

                state['event_date'], state['event_time'] = date_time
                state['step'] = 'waiting_reminder'
                self.send_message(user_id, "⏰ Выберите напоминание:", self.get_reminder_keyboard())
                return

            elif state['step'] == 'waiting_reminder':
                reminder_map = {
                    'без напоминания': None,
                    'за день': '1d',
                    'за час': '1h',
                    'за 30 минут': '30m',
                    '⚠️ без напоминания': None,
                    '📅 за день': '1d',
                    '⏰ за час': '1h',
                    '⏱️ за 30 минут': '30m'
                }

                reminder_type = reminder_map.get(text_lower, None)

                # Сохраняем тренировку
                self.db.add_event(
                    user_id,
                    state['title'],
                    state['description'],
                    state['event_date'],
                    state['event_time'],
                    reminder_type
                )

                self.send_message(user_id, "✅ Тренировка успешно добавлена!", self.get_main_keyboard())
                del self.user_states[user_id]
                return

            # Редактирование тренировки
            elif state['step'] == 'waiting_edit_id':
                try:
                    idx = int(text) - 1
                    if idx < 0 or idx >= len(state['events']):
                        self.send_message(user_id, f"❌ Неверный номер. Введите число от 1 до {len(state['events'])}")
                        return

                    event = state['events'][idx]
                    self.user_states[user_id] = {
                        'step': 'waiting_edit_field',
                        'event_id': event[0],
                        'event': event
                    }

                    self.send_message(user_id, f"✏️ Редактируем: {event[2]}\n\nЧто вы хотите изменить?\n1 - Название\n2 - Описание\n3 - Дату/время\n4 - Напоминание\n\nВведите номер:")
                except ValueError:
                    self.send_message(user_id, "❌ Введите число")
                return

            elif state['step'] == 'waiting_edit_field':
                field_map = {
                    '1': ('title', 'waiting_edit_title', 'Введите новое название:'),
                    '2': ('description', 'waiting_edit_description', 'Введите новое описание (или - чтобы удалить):'),
                    '3': ('datetime', 'waiting_edit_datetime', 'Введите новую дату и время (ДД.ММ.ГГГГ ЧЧ:ММ):'),
                    '4': ('reminder', 'waiting_edit_reminder', 'Выберите новое напоминание:')
                }

                if text in field_map:
                    field, new_state, prompt = field_map[text]
                    state['edit_field'] = field
                    state['step'] = new_state
                    self.send_message(user_id, prompt, self.get_reminder_keyboard() if field == 'reminder' else None)
                else:
                    self.send_message(user_id, "❌ Выберите 1, 2, 3 или 4")
                return

            elif state['step'] == 'waiting_edit_title':
                self.db.update_event(state['event_id'], user_id, title=text)
                self.send_message(user_id, "✅ Название обновлено!", self.get_main_keyboard())
                del self.user_states[user_id]
                return

            elif state['step'] == 'waiting_edit_description':
                desc = None if text == '-' else text
                self.db.update_event(state['event_id'], user_id, description=desc)
                self.send_message(user_id, "✅ Описание обновлено!", self.get_main_keyboard())
                del self.user_states[user_id]
                return

            elif state['step'] == 'waiting_edit_datetime':
                date_time, error = self.parse_date_time(text)
                if error:
                    self.send_message(user_id, error)
                    return

                event_date, event_time = date_time
                self.db.update_event(state['event_id'], user_id, event_date=event_date, event_time=event_time)
                self.send_message(user_id, "✅ Дата и время обновлены!", self.get_main_keyboard())
                del self.user_states[user_id]
                return

            elif state['step'] == 'waiting_edit_reminder':
                reminder_map = {
                    'без напоминания': None,
                    'за день': '1d',
                    'за час': '1h',
                    'за 30 минут': '30m',
                    '⚠️ без напоминания': None,
                    '📅 за день': '1d',
                    '⏰ за час': '1h',
                    '⏱️ за 30 минут': '30m'
                }

                reminder_type = reminder_map.get(text_lower, None)
                self.db.update_event(state['event_id'], user_id, reminder_type=reminder_type)
                self.send_message(user_id, "✅ Напоминание обновлено!", self.get_main_keyboard())
                del self.user_states[user_id]
                return

            # Удаление тренировки
            elif state['step'] == 'waiting_delete_id':
                try:
                    idx = int(text) - 1
                    if idx < 0 or idx >= len(state['events']):
                        self.send_message(user_id, f"❌ Неверный номер. Введите число от 1 до {len(state['events'])}")
                        return

                    event = state['events'][idx]
                    self.db.delete_event(event[0], user_id)
                    self.send_message(user_id, f"✅ Тренировка '{event[2]}' удалена!", self.get_main_keyboard())
                    del self.user_states[user_id]
                except ValueError:
                    self.send_message(user_id, "❌ Введите число")
                return

        # Обработка команд из главного меню
        if text_lower == "добавить тренировку" or text == "📅 Добавить тренировку":
            self.handle_add_workout(user_id)
        elif text_lower == "мои тренировки" or text == "📋 Мои тренировки":
            self.handle_my_workouts(user_id)
        elif text_lower == "изменить тренировку" or text == "✏️ Изменить тренировку":
            self.handle_edit_workout(user_id)
        elif text_lower == "удалить тренировку" or text == "❌ Удалить тренировку":
            self.handle_delete_workout(user_id)
        elif text_lower == "мои напоминания" or text == "⏰ Мои напоминания":
            self.handle_my_reminders(user_id)
        else:
            self.send_message(user_id, "❓ Неизвестная команда. Используйте кнопки меню или введите 'начать'", self.get_main_keyboard())

    def run(self):
        """Запуск бота"""
        print("🤖 Бот запущен и слушает сообщения...")
        print(f"Group ID: {self.group_id}")
        print(f"Token: {self.group_token[:20]}...")

        # Запускаем проверку напоминаний в отдельном потоке
        reminder_thread = threading.Thread(target=self.run_reminder_checker, daemon=True)
        reminder_thread.start()

        # Основной цикл обработки сообщений
        for event in self.longpoll.listen():
            if event.type == VkBotEventType.MESSAGE_NEW:
                try:
                    self.handle_message(event)
                except Exception as e:
                    print(f"Ошибка обработки сообщения: {e}")
                    import traceback
                    traceback.print_exc()
                    try:
                        self.send_message(event.obj.message['from_id'], "❌ Произошла ошибка. Попробуйте позже.")
                    except:
                        pass

# Запуск бота
if __name__ == "__main__":
    # Замените на ваши данные
    GROUP_TOKEN = settings.GROUP_TOKEN
    GROUP_ID = settings.GROUP_ID

    bot = WorkoutBot(GROUP_TOKEN, GROUP_ID)
    bot.run()