#!/usr/bin/env python3
"""
Bot Telegram de recherche de commerces par ville.
Flux: 1) saisir une ville 2) sélectionner un type de commerce 3) afficher les résultats
"""

import logging
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    ConversationHandler,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)
import osm_queries

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# États de conversation
WAITING_FOR_CITY = 0
WAITING_FOR_TYPE = 1

# Groupes de commerces: {groupe: [(nom, [tags_osm])])}
COMMERCE_GROUPS = {
    "🥖 Alimentation": [
        ("Boulangerie", [{"shop": "bakery"}]),
        ("Supermarché", [{"shop": "supermarket"}, {"shop": "convenience"}]),
        ("Boucherie", [{"shop": "butcher"}]),
        ("Épicerie", [{"shop": "grocery"}]),
    ],
    "✂️ Services": [
        ("Coiffeur", [{"shop": "hairdresser"}]),
        ("Cordonnier", [{"craft": "shoemaker"}, {"shop": "shoe_repair"}]),
        ("Pressing", [{"shop": "dry_cleaning"}]),
        ("Banque", [{"amenity": "bank"}]),
    ],
    "💊 Santé": [
        ("Pharmacie", [{"amenity": "pharmacy"}]),
        ("Médecin", [{"amenity": "doctors"}]),
        ("Dentiste", [{"amenity": "dentist"}]),
    ],
    "🍽️ Restauration": [
        ("Restaurant", [{"amenity": "restaurant"}]),
        ("Café", [{"amenity": "cafe"}]),
        ("Bar", [{"amenity": "bar"}]),
    ],
}

# Index plat pour les callbacks: commerce_name -> tags
COMMERCE_INDEX = {}
for group, items in COMMERCE_GROUPS.items():
    for name, tags in items:
        COMMERCE_INDEX[name] = tags

# Token du bot
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
if not TOKEN:
    raise EnvironmentError(
        "TELEGRAM_BOT_TOKEN n'est pas défini. Définissez-le via: "
        "export TELEGRAM_BOT_TOKEN='votre_token'"
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Démarre la conversation et demande le nom d'une ville."""
    await update.message.reply_text(
        "🏙️ Bienvenue! Quel est le nom de la ville où vous cherchez des commerces?"
    )
    return WAITING_FOR_CITY


async def handle_city_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Traite la saisie du nom d'une ville."""
    city_query = update.message.text.strip()

    # Chercher la ville via Nominatim
    cities = await osm_queries.search_city(city_query, limit=10)

    if not cities:
        await update.message.reply_text(
            "❌ Aucune ville trouvée. Veuillez réessayer avec un autre nom."
        )
        return WAITING_FOR_CITY

    # Scorer les résultats
    scored = osm_queries.score_city_matches(city_query, cities)

    # Stocker la liste pour les callbacks
    context.user_data["city_list"] = scored

    # Si une seule ville avec un très bon score, la sélectionner automatiquement
    if len(scored) == 1 and scored[0]["is_exact"]:
        context.user_data["city_data"] = scored[0]
        context.user_data["city_name"] = scored[0]["name"]
        return await _show_commerce_types(update, context, scored[0])

    # Sinon, proposer un choix
    if scored:
        keyboard = [
            [
                InlineKeyboardButton(
                    f"{c['name']} ({c['postcode']})" if c["postcode"] else c["name"],
                    callback_data=f"city_{i}",
                )
            ]
            for i, c in enumerate(scored)
        ]

        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(
            "📍 Plusieurs résultats trouvés. Laquelle?", reply_markup=reply_markup
        )
        return WAITING_FOR_CITY

    return WAITING_FOR_CITY


async def handle_city_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Gère le choix d'une ville via bouton."""
    query = update.callback_query
    await query.answer()

    # Récupérer l'index du choix
    callback_data = query.data
    if callback_data == "cancel":
        await query.edit_message_text("Annulé. Envoyez /start pour recommencer.")
        return ConversationHandler.END

    city_index = int(callback_data.split("_")[1])

    # Récupérer la ville depuis le contexte ou refaire la recherche
    # Pour simplifier, on refait une petite recherche et on prend le index
    # (en production, mieux vaudrait stocker la liste en user_data)
    await query.edit_message_text("🔄 Chargement...")

    # On stocke simplement l'index et le nom
    if "city_list" in context.user_data and city_index < len(
        context.user_data["city_list"]
    ):
        city_data = context.user_data["city_list"][city_index]
    else:
        # Fallback
        await query.edit_message_text("❌ Erreur. Veuillez recommencer avec /start.")
        return WAITING_FOR_CITY

    context.user_data["city_data"] = city_data
    context.user_data["city_name"] = city_data["name"]

    return await _show_commerce_types(query, context, city_data)


async def _show_commerce_types(
    update_or_query, context: ContextTypes.DEFAULT_TYPE, city_data: dict
) -> int:
    """Affiche les boutons de sélection des types de commerce."""
    # update_or_query peut être Update ou CallbackQuery
    is_query = hasattr(update_or_query, "edit_message_text")

    # Construire le clavier par groupe (une rangée par type)
    keyboard = []
    for group_name, items in COMMERCE_GROUPS.items():
        for item_name, tags in items:
            emoji = group_name.split()[0]  # Prendre l'emoji du groupe
            keyboard.append([
                InlineKeyboardButton(f"{emoji} {item_name}", callback_data=f"type_{item_name}")
            ])

    # Ajouter le bouton pour changer de ville
    keyboard.append([InlineKeyboardButton("🔄 Changer de ville", callback_data="back")])

    reply_markup = InlineKeyboardMarkup(keyboard)

    postcode_str = f" ({city_data['postcode']})" if city_data.get("postcode") else ""
    message_text = f"🏪 {city_data['name']}{postcode_str}\n\nSélectionnez un type de commerce:"

    try:
        if is_query:
            await update_or_query.edit_message_text(message_text, reply_markup=reply_markup)
        else:
            await update_or_query.message.reply_text(message_text, reply_markup=reply_markup)
    except Exception as e:
        logger.error(f"Erreur lors de l'affichage des types: {e}")

    return WAITING_FOR_TYPE


async def handle_type_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Gère le choix d'un type de commerce."""
    query = update.callback_query
    await query.answer()

    commerce_name = query.data.split("_", 1)[1]

    if commerce_name not in COMMERCE_INDEX:
        await query.answer("❌ Type invalide", show_alert=True)
        return WAITING_FOR_TYPE

    city_data = context.user_data.get("city_data")
    if not city_data:
        await query.answer("❌ Erreur: ville non sélectionnée", show_alert=True)
        return WAITING_FOR_CITY

    # Construire le bbox pour Overpass
    lat, lon = city_data["lat"], city_data["lon"]
    # Bbox de 5km autour de la ville (approximatif)
    offset = 0.045  # ~5km
    bbox = f"{lat - offset},{lon - offset},{lat + offset},{lon + offset}"

    # Chercher les commerces
    await query.edit_message_text(f"🔍 Recherche de {commerce_name}...")

    tags = COMMERCE_INDEX[commerce_name]
    businesses = await osm_queries.search_businesses(bbox, tags, limit=30)

    if not businesses:
        keyboard = [[InlineKeyboardButton("🔄 Autre type", callback_data="back")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            f"❌ Aucun résultat trouvé pour '{commerce_name}'.",
            reply_markup=reply_markup,
        )
        return WAITING_FOR_TYPE

    # Afficher les résultats (limiter à 20 pour ne pas surcharger)
    header = f"🔍 {commerce_name} à {context.user_data['city_name']} ({len(businesses)} résultats):\n\n"
    results_text = "\n".join(
        osm_queries.format_business(b) for b in businesses[:20]
    )

    keyboard = [
        [InlineKeyboardButton("🔄 Autre type", callback_data="back")],
        [InlineKeyboardButton("🔄 Changer de ville", callback_data="new_city")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    # Si le texte est trop long (limite Telegram ~4096 chars), découper
    full_text = header + results_text
    if len(full_text) > 4000:
        # Envoyer d'abord les X premiers résultats
        partial_text = header + "\n".join(
            osm_queries.format_business(b) for b in businesses[:10]
        )
        await query.edit_message_text(partial_text, reply_markup=reply_markup)
        # Puis envoyer les autres via des messages suivants
        await query.message.reply_text(
            "\n".join(osm_queries.format_business(b) for b in businesses[10:20])
        )
    else:
        await query.edit_message_text(full_text, reply_markup=reply_markup)

    return WAITING_FOR_TYPE


async def handle_back(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Revenir à la sélection du type de commerce ou changer de ville."""
    query = update.callback_query
    await query.answer()

    callback_data = query.data
    if callback_data == "back":
        # Retourner à la sélection du type
        city_data = context.user_data.get("city_data")
        if city_data:
            return await _show_commerce_types(query, context, city_data)
    elif callback_data == "new_city":
        # Changer de ville
        await query.edit_message_text("🏙️ Entrez le nom d'une nouvelle ville:")
        return WAITING_FOR_CITY

    return WAITING_FOR_CITY


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Annule la conversation."""
    await update.message.reply_text("Annulé. Envoyez /start pour recommencer.")
    return ConversationHandler.END


def main() -> None:
    """Démarre le bot."""
    application = Application.builder().token(TOKEN).build()

    # Conversation handler
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            WAITING_FOR_CITY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_city_text),
                CallbackQueryHandler(handle_city_choice, pattern=r"^city_"),
                CallbackQueryHandler(handle_back, pattern=r"^(new_city|back)$"),
            ],
            WAITING_FOR_TYPE: [
                CallbackQueryHandler(handle_type_choice, pattern=r"^type_"),
                CallbackQueryHandler(handle_back, pattern=r"^(new_city|back)$"),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cancel),
        ],
    )

    application.add_handler(conv_handler)

    logger.info("Bot démarré...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
