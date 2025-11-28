import asyncio
import datetime
import pytz
from hikkatl.tl.types import Message
from hikkatl import functions
import logging

# meta developer: @dealdoxer
__version__ = (1, 0, 0)

from .. import loader, utils

logger = logging.getLogger(__name__)

@loader.tds
class ViewTimeModule(loader.Module):
    """Модуль для отображения текущего времени в last_name профиля"""

    strings = {
        "name": "ViewTimeLastName",
        "time_already_enabled": "🕐 Отображение времени уже включено!",
        "time_enabled": "🕐 Отображение времени включено!",
        "time_disabled": "🕐 Отображение времени выключено!",
        "time_not_enabled": "🕐 Отображение времени не было включено!",
        "invalid_timezone": "❌ Неверный часовой пояс! Используйте формат 'Europe/Moscow' или 'UTC'",
    }

    def __init__(self):
        self.time_enabled = False
        self.original_last_name = ""
        self.time_task = None
        self.config = loader.ModuleConfig(
            loader.ConfigValue(
                "timezone",
                "Europe/Moscow",
                lambda: "Часовой пояс для отображения времени (например: Europe/Moscow, UTC)",
                validator=loader.validators.String(),
            ),
        )

    async def client_ready(self, client, db):
        self._db = db
        self._client = client

    def get_current_time(self):
        try:
            timezone_str = self.config["timezone"]
            
            try:
                tz = pytz.timezone(timezone_str)
            except pytz.UnknownTimeZoneError:
                logger.warning(f"Часовой пояс '{timezone_str}' не найден, используем UTC")
                tz = pytz.UTC
            
            current_time = datetime.datetime.now(tz)
            
            return current_time.strftime("%H:%M")
            
        except Exception as e:
            logger.error(f"Ошибка: {e}")
            return datetime.datetime.now(pytz.UTC).strftime("%H:%M")

    async def update_time(self):
        while self.time_enabled:
            try:
                current_time = self.get_current_time()
                
                await self._client(
                    functions.account.UpdateProfileRequest(
                        last_name=current_time
                    )
                )
                
                await asyncio.sleep(60)
            except Exception as e:
                logger.error(f"Ошибка: {e}")
                await asyncio.sleep(60)

    @loader.command(ru_doc="Включить отображение времени в last_name")
    async def vtime(self, message: Message):
        """Включить отображение времени в last_name"""
        if self.time_enabled:
            return await utils.answer(message, self.strings("time_already_enabled"))

        try:
            pytz.timezone(self.config["timezone"])
        except pytz.UnknownTimeZoneError:
            return await utils.answer(
                message, 
                self.strings("invalid_timezone")
            )

        try:
            user = await self._client.get_entity("me")
            self.original_last_name = user.last_name or ""
        except Exception as e:
            logger.error(f"Ошибка: {e}")
            self.original_last_name = ""

        self.time_enabled = True
        
        self.time_task = asyncio.create_task(self.update_time())
        
        await utils.answer(
            message, 
            self.strings("time_enabled") + f"\n🕐 Часовой пояс: {self.config['timezone']}"
        )

    @loader.command(ru_doc="Выключить отображение времени и вернуть оригинальный last_name")
    async def offvtime(self, message: Message):
        """Выключить отображение времени"""
        if not self.time_enabled:
            return await utils.answer(message, self.strings("time_not_enabled"))

        self.time_enabled = False
        
        if self.time_task:
            self.time_task.cancel()
            try:
                await self.time_task
            except asyncio.CancelledError:
                pass
        
        try:
            await self._client(
                functions.account.UpdateProfileRequest(
                    last_name=self.original_last_name
                )
            )
        except Exception as e:
            logger.error(f"Ошибка: {e}")

        await utils.answer(message, self.strings("time_disabled"))

    async def on_unload(self):
        """Вызывается при выгрузке модуля - восстанавливаем оригинальный last_name"""
        if self.time_enabled and self.original_last_name is not None:
            try:
                await self._client(
                    functions.account.UpdateProfileRequest(
                        last_name=self.original_last_name
                    )
                )
            except Exception as e:
                logger.error(f"Ошибка: {e}")
        
        if self.time_task:
            self.time_task.cancel()
            try:
                await self.time_task
            except asyncio.CancelledError:
                pass