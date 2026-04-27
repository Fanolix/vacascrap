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
    """Démarre ou redémarre la conversation et demande le nom d'une ville."""
    # Réinitialiser complètement les données de l'utilisateur
    context.user_data.clear()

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


async def _show_results_page(update_or_query, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Affiche une page de résultats avec pagination."""
    is_query = hasattr(update_or_query, "edit_message_text")

    businesses = context.user_data.get("current_results", [])
    page = context.user_data.get("current_page", 0)
    per_page = context.user_data.get("results_per_page", 10)
    commerce_type = context.user_data.get("current_commerce_type", "")
    city_name = context.user_data.get("city_name", "")

    if not businesses:
        msg = "❌ Aucun résultat."
        if is_query:
            await update_or_query.edit_message_text(msg)
        else:
            await update_or_query.message.reply_text(msg)
        return WAITING_FOR_TYPE

    # Pagination
    start = page * per_page
    end = start + per_page
    page_results = businesses[start:end]

    # Construire le message
    total_pages = (len(businesses) + per_page - 1) // per_page
    header = f"🔍 {commerce_type} à {city_name}\n"
    header += f"Page {page + 1}/{total_pages} ({len(businesses)} résultats total)\n\n"

    results_text = "\n".join(osm_queries.format_business(b) for b in page_results)

    # Boutons de pagination
    keyboard = []
    pagination_row = []
    if page > 0:
        pagination_row.append(InlineKeyboardButton("⬅️ Précédent", callback_data="page_prev"))
    if page < total_pages - 1:
        pagination_row.append(InlineKeyboardButton("Suivant ➡️", callback_data="page_next"))
    if pagination_row:
        keyboard.append(pagination_row)

    # Boutons de filtre et navigation (avec indicateur visuel si actif)
    active_filters = context.user_data.get("active_filters", set())
    phone_label = "☑️ Avec tél" if "phone" in active_filters else "📞 Avec tél"
    web_label = "☑️ Avec web" if "web" in active_filters else "🌐 Avec web"

    keyboard.append([
        InlineKeyboardButton(phone_label, callback_data="filter_phone"),
        InlineKeyboardButton(web_label, callback_data="filter_web"),
    ])
    keyboard.append([InlineKeyboardButton("🔄 Changer de ville", callback_data="new_city")])
    keyboard.append([InlineKeyboardButton("🔙 Autre type", callback_data="back")])

    reply_markup = InlineKeyboardMarkup(keyboard)
    message_text = header + results_text

    try:
        if is_query:
            await update_or_query.edit_message_text(message_text, reply_markup=reply_markup)
        else:
            await update_or_query.message.reply_text(message_text, reply_markup=reply_markup)
    except Exception as e:
        logger.error(f"Erreur lors de l'affichage: {e}")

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

    # Utiliser le bbox exact de la ville
    bbox = city_data.get("bbox")
    if not bbox:
        await query.answer("❌ Erreur: bbox non disponible", show_alert=True)
        return WAITING_FOR_TYPE

    # Chercher les commerces
    await query.edit_message_text(f"🔍 Recherche de {commerce_name}...")

    tags = COMMERCE_INDEX[commerce_name]
    businesses = await osm_queries.search_businesses(bbox, tags, limit=100)

    if not businesses:
        keyboard = [[InlineKeyboardButton("🔄 Autre type", callback_data="back")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            f"❌ Aucun résultat trouvé pour '{commerce_name}'.",
            reply_markup=reply_markup,
        )
        return WAITING_FOR_TYPE

    # Stocker les résultats complets (non filtrés) et afficher la première page
    context.user_data["all_results"] = businesses
    context.user_data["current_results"] = businesses
    context.user_data["current_commerce_type"] = commerce_name
    context.user_data["current_page"] = 0
    context.user_data["results_per_page"] = 10
    context.user_data["active_filters"] = set()  # Garder track des filtres appliqués

    return await _show_results_page(query, context)


def _apply_filters(all_results: list, active_filters: set) -> list:
    """Applique tous les filtres actifs aux résultats."""
    results = all_results
    for filter_name in active_filters:
        if filter_name == "phone":
            results = [b for b in results if b.get("phone")]
        elif filter_name == "web":
            results = [b for b in results if b.get("website")]
    return results


async def handle_pagination_and_filters(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Gère la pagination et les filtres (toggles)."""
    query = update.callback_query
    await query.answer()

    callback_data = query.data

    if callback_data == "page_prev":
        page = context.user_data.get("current_page", 0)
        if page > 0:
            context.user_data["current_page"] = page - 1
        return await _show_results_page(query, context)

    elif callback_data == "page_next":
        page = context.user_data.get("current_page", 0)
        businesses = context.user_data.get("current_results", [])
        per_page = context.user_data.get("results_per_page", 10)
        total_pages = (len(businesses) + per_page - 1) // per_page
        if page < total_pages - 1:
            context.user_data["current_page"] = page + 1
        return await _show_results_page(query, context)

    elif callback_data in ["filter_phone", "filter_web"]:
        # Toggle les filtres
        all_results = context.user_data.get("all_results", [])
        active_filters = context.user_data.get("active_filters", set())

        filter_name = "phone" if callback_data == "filter_phone" else "web"

        # Toggle: ajouter ou enlever le filtre
        if filter_name in active_filters:
            active_filters.discard(filter_name)
            action = "désactivé"
        else:
            active_filters.add(filter_name)
            action = "activé"

        # Appliquer tous les filtres actifs
        filtered_results = _apply_filters(all_results, active_filters)

        if not filtered_results and active_filters:
            await query.answer(f"❌ Aucun résultat avec ce filtre", show_alert=True)
            # Remettre le filtre à l'état précédent
            active_filters.discard(filter_name)
            filtered_results = _apply_filters(all_results, active_filters)
        else:
            await query.answer(f"✅ Filtre {action}")

        context.user_data["current_results"] = filtered_results
        context.user_data["active_filters"] = active_filters
        context.user_data["current_page"] = 0
        return await _show_results_page(query, context)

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
                CallbackQueryHandler(handle_pagination_and_filters, pattern=r"^(page_|filter_)"),
                CallbackQueryHandler(handle_back, pattern=r"^(new_city|back)$"),
            ],
        },
        fallbacks=[
            CommandHandler("start", start),
            CommandHandler("cancel", cancel),
        ],
    )

    application.add_handler(conv_handler)

    logger.info("Bot démarré...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
