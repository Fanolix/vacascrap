# Bot Telegram : Recherche de Commerces par Ville

Un bot Telegram qui permet de trouver des commerces (boulangerie, restaurants, coiffeurs, etc.) dans une ville, avec détails de contact et localisation.

## Fonctionnalités

### Flux principal
1. **Saisie d'une ville** : tapez le nom de la ville cherchée
   - Si trouvée directement → sélection automatique
   - Si résultats multiples → choix parmi les suggestions (avec codes postaux)
   - Si introuvable → suggestions lexicales des villes proches

2. **Sélection du type de commerce** : choisissez parmi les groupes :
   - 🥖 **Alimentation** : Boulangerie, Supermarché, Boucherie, Épicerie
   - ✂️ **Services** : Coiffeur, Cordonnier, Pressing, Banque
   - 💊 **Santé** : Pharmacie, Médecin, Dentiste
   - 🍽️ **Restauration** : Restaurant, Café, Bar

3. **Résultats avec pagination et filtres** :
   - Affichage de **10 résultats par page**
   - **Navigation** : boutons "Précédent"/"Suivant" pour tourner les pages
   - **Filtres** :
     - 📞 Afficher seulement ceux avec téléphone
     - 🌐 Afficher seulement ceux avec site web
   - Chaque résultat affiche :
     - Nom
     - Adresse (si disponible)
     - Téléphone (si disponible)
     - Site web (si disponible)
     - Lien vers OpenStreetMap

## Prérequis

- Python 3.12+
- [uv](https://github.com/astral-sh/uv) (gestionnaire de paquets)
- Un token de bot Telegram (obtenu via [@BotFather](https://t.me/botfather))

## Installation

```bash
cd vacascrap
uv sync
```

## Configuration

### Token du bot

Le token doit être défini **obligatoirement** via la variable d'environnement `TELEGRAM_BOT_TOKEN` :

```bash
export TELEGRAM_BOT_TOKEN="votre_token_ici"
```

Le bot refusera de démarrer sans ce token (sécurité).

## Utilisation

```bash
uv run bot.py
```

Le bot démarrera et écoutera les messages Telegram.

### Interaction

1. Envoyez `/start` ou n'importe quel message pour commencer
2. Tapez le nom d'une ville (ex: "Lyon", "Paris", "Marseille")
3. Cliquez sur la ville suggérée ou laissez-vous guider
4. Sélectionnez un type de commerce via les boutons
5. Visualisez les résultats avec les détails

### Boutons disponibles

- **🏪 Types de commerce** : 15 options regroupées par catégorie
- **🔄 Autre type** : revenir à la sélection du type
- **🔄 Changer de ville** : recommencer avec une autre ville

## Implémentation technique

### Architecture

- `bot.py` : bot Telegram avec gestion d'état (ConversationHandler)
- `osm_queries.py` : requêtes aux APIs OpenStreetMap (Nominatim + Overpass)

### APIs utilisées

- **Nominatim** : recherche de villes (gratuit, respecter la [politique d'usage](https://nominatim.org/usage_policy.html))
- **Overpass** : recherche de commerces par tags OSM (gratuit, respecter la [politique d'usage](https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_API_policy))

### Données OSM

Les commerces sont trouvés via leurs tags OpenStreetMap :
- Boulangerie : `shop=bakery`
- Supermarché : `shop=supermarket` ou `shop=convenience`
- Coiffeur : `shop=hairdresser`
- Pharmacie : `amenity=pharmacy`
- Restaurant : `amenity=restaurant`
- *etc.*

## Notes et limitations

- La recherche est limitée aux frontières exactes de la ville (bbox de Nominatim)
- Les résultats sont affichés par **10 par page** avec navigation
- Les informations de contact (téléphone, site web) dépendent de la complétude des données OSM
- Les filtres "📞 Avec tél" et "🌐 Avec web" affichent seulement les résultats avec ces informations
- Respectez la [politique d'usage des APIs](https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_API_policy) (pas de requêtes trop fréquentes)

## Dépannage

### Le bot ne démarre pas

```
OSError: TELEGRAM_BOT_TOKEN n'est pas défini
```
→ Assurez-vous que `TELEGRAM_BOT_TOKEN` est défini : `export TELEGRAM_BOT_TOKEN='votre_token'`

### Aucun résultat pour une ville

- Vérifiez l'orthographe (sensible à la casse pour la première lettre)
- Essayez une variante du nom
- Vérifiez que la ville existe sur OpenStreetMap

### Aucun commerce trouvé pour un type

- Le type de commerce n'existe pas dans cette ville
- Les données OSM peuvent être incomplètes pour cette région
- Essayez un type différent

## Licence

MIT
