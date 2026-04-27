#!/usr/bin/env python3
"""
Bot Telegram qui répond "bonjour" à chaque message.
"""

import logging
import os
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# Configuration du logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Token du bot (peut être défini via variable d'environnement)
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8619457124:AAFy7tSkmu2HDRtprUUMtUWZrAmRCXjf-VI")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Gère la commande /start."""
    await update.message.reply_text("Bonjour ! Je suis un bot qui répond bonjour.")


async def echo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Répond 'bonjour' à tous les messages."""
    await update.message.reply_text("bonjour")


def main() -> None:
    """Démarre le bot."""
    # Création de l'application
    application = Application.builder().token(TOKEN).build()

    # Ajout des handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, echo))

    # Démarrage du bot
    logger.info("Bot démarré...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
