# Gestion Bancaire — FastAPI + SQLite + JS vanilla

Remplacement client/serveur de l'application Streamlit : mêmes fonctionnalités, sans WebSocket,
sans rechargement de script, sans déconnexion intempestive. **Multi-utilisateurs** : chaque utilisateur a son
identifiant, son mot de passe et ses propres données.

## Démarrage rapide (Docker)

```bash
# 1. (migration) déposez votre ancien fichier dans ./data — rien d'autre à faire
cp /chemin/vers/ancienne-appli/data/banque_data.json ./data/

# 2. build + lancement
PUID=$(id -u) PGID=$(id -g) docker compose up -d --build

# 3. http://localhost:8000
```

Au **premier** démarrage, `banque_data.json` est importé dans `data/banque.db` (comptes, soldes initiaux,
catégories + couleurs, transactions avec leurs ID, mot de passe) et rattaché à l'utilisateur administrateur **`Admin`**. Le JSON n'est jamais modifié : vous pouvez
revenir à Streamlit à tout moment. Si le JSON est illisible, l'application refuse de démarrer avec un message
explicite plutôt que de démarrer vide.

Sans fichier JSON : base neuve avec les mêmes comptes/catégories par défaut que l'ancienne appli.

## Sans Docker

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/fetch_vendor.py          # télécharge Chart.js (une fois)
uvicorn app.main:app --port 8000
```

## Utilisateurs

| | |
|---|---|
| **Données** | Chaque utilisateur a ses propres comptes, soldes initiaux, catégories, transactions et brouillon du simulateur. Rien n'est partagé ; un utilisateur ne peut ni lire ni modifier les données d'un autre (API : `404`). |
| **Administrateur** | `Admin` (créé à l'installation / migration) crée et supprime des utilisateurs, et réinitialise leurs mots de passe : **Paramètres → 👥 Utilisateurs**. Un administrateur peut en nommer d'autres à la création. |
| **Prérequis** | L'administrateur doit d'abord définir **son propre mot de passe** (sinon n'importe qui pourrait se connecter en son nom). Tant qu'il est seul et sans mot de passe, l'application reste en accès libre comme avant. |
| **Connexion** | Identifiant (insensible à la casse) + mot de passe. Dès qu'il y a 2 utilisateurs, la connexion est obligatoire et la protection ne peut plus être désactivée. |
| **Sessions** | Une session par appareil, indépendantes. Changer **son** mot de passe ne déconnecte pas les autres utilisateurs ; la réinitialisation par un admin ou la suppression d'un utilisateur coupent immédiatement ses sessions. |
| **Suppression** | Supprimer un utilisateur supprime **toutes** ses données (irréversible). On ne peut pas supprimer son propre profil. |

### Mise à niveau depuis la v1 (base sans utilisateurs)

Si vous utilisiez déjà la v1 (`data/banque.db` existant), la mise à niveau est **automatique au démarrage** :
copie de sauvegarde `data/banque.v1.bak.db`, puis migration atomique (rollback complet en cas d'erreur, l'application
refuse alors de démarrer). Toutes vos données et votre mot de passe passent à l'utilisateur `Admin` ; IDs de
transactions et soldes sont conservés. Seules les sessions ouvertes sont abandonnées (reconnexion unique).

## Configuration (variables d'environnement)

| Variable | Défaut | Rôle |
|---|---|---|
| `DATA_DIR` | `data` (`/data` en Docker) | Dossier de `banque.db` et de l'éventuel `banque_data.json` |
| `COOKIE_SECURE` | `false` | `true` dès que l'appli est servie en HTTPS |
| `SESSION_TTL_DAYS` | `30` | Durée de session **glissante** (prolongée à l'usage) |
| `ENABLE_DOCS` | `false` | `true` expose Swagger sur `/api/docs` |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | IP autorisées à fournir `X-Forwarded-For` (vraie IP pour l'anti brute-force : 8 échecs → blocage 15 min) |

## Reverse proxy

Aucune WebSocket : aucun en-tête `Upgrade` ni timeout spécial à configurer. Mettre `COOKIE_SECURE=true`.

```caddy
banque.example.com {
    reverse_proxy banque:8000
}
```

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

## Architecture

```
Navigateur ── JSON/HTTP ──► FastAPI (routes minces) ──► services.py (logique métier) ──► SQLite (WAL)
   │                          └─ sert aussi l'UI statique         ▲
   └─ filtre / tri / résumé / simulateur : 100 % local            └─ sessions, mot de passe, données
```

* **Sans état serveur** : sessions en base (hash du jeton), cookie `HttpOnly` + `SameSite=Strict`, durée glissante.
  Redémarrer le conteneur ou passer par un proxy ne déconnecte personne.
* **Un seul appel au chargement** (`/api/bootstrap`), puis uniquement de petites requêtes ciblées.
* **Argent en centimes entiers** en base : aucune dérive d'arrondi dans les soldes.

```
banque/
├── Dockerfile · docker-compose.yml · requirements*.txt · pytest.ini
├── scripts/fetch_vendor.py        Télécharge Chart.js (build Docker)
├── app/
│   ├── main.py                    Routes REST, auth, en-têtes de sécurité, statique
│   ├── services.py                Utilisateurs, soldes, transactions, dashboard (SQL), paramètres, export CSV (tout filtré par user_id)
│   ├── security.py                SHA-256 compatible, sessions par utilisateur, anti brute-force
│   ├── migration.py               Import de banque_data.json
│   ├── db.py (schéma v2 + mise à niveau v1) · schemas.py · config.py · constants.py · money.py
│   └── static/
│       ├── index.html · css/app.css
│       └── js/  main · api · store · ui · logic · dashboard · transactions · simulator · settings · theme
├── tests/                         unittest (logique), node:test (frontend), pytest (API)
└── data/                          banque.db (volume Docker)
```

## API (JSON)

`GET /api/bootstrap` · `GET /api/dashboard?year=&month=` · `POST|PUT|DELETE /api/transactions[/{id}]` ·
`POST|PUT|DELETE /api/accounts[/{nom}]` · `POST|PUT|DELETE /api/categories[/{nom}]` ·
`PUT /api/settings/password` (mon mot de passe) · `GET /api/export.csv` · `POST /api/auth/login` (`{username, password}`) · `POST /api/auth/logout` · `GET /api/auth/status` · `GET /api/health`

Administrateurs uniquement (`403` sinon) : `GET|POST /api/users` · `DELETE /api/users/{id}` · `PUT /api/users/{id}/password`

## Tests

```bash
python -m unittest discover -s tests -p "test_services.py"   # logique métier, isolation entre utilisateurs, migrations (stdlib seule)
python tests/make_fixtures.py                     # régénère les payloads réels du backend…
node --test tests/frontend_smoke.mjs              # …et rejoue le frontend dessus (mini-DOM, sans navigateur)
node --test tests/logic.test.mjs                  # filtres, tris, résumé, simulateur
pip install -r requirements-dev.txt && pytest     # API de bout en bout (FastAPI TestClient)
```

## Écarts volontaires par rapport à Streamlit

1. **Courbe d'évolution des soldes corrigée.** L'ancienne version repartait des *soldes initiaux* chaque année,
   en ignorant les années précédentes : dès la 2ᵉ année la courbe ne correspondait plus aux soldes affichés.
   Elle part désormais du solde réel au 1ᵉʳ janvier (`services._evolution`).
2. **Liste triée par montant/catégorie** : liste continue au lieu de répéter un titre de mois à chaque changement de mois.
3. **Recherche** insensible aux accents et à la casse. Années proposées : 2020 → année courante + 4, étendu si des données plus anciennes existent.
4. Ajouts : **multi-utilisateurs** (voir plus haut), annulation de suppression (« Annuler » 7 s), confirmation avant
   suppression de compte/catégorie/réinitialisation, blocage après 8 échecs de connexion (15 min), révocation des sessions
   au changement de mot de passe.
5. Montants affichés au format français (`1 234,56 €`).

## Sauvegarde

Copier `data/banque.db` à froid, ou à chaud : `sqlite3 data/banque.db ".backup 'sauvegarde.db'"`.
L'export CSV (Paramètres) exporte les transactions de l'utilisateur connecté, avec les mêmes colonnes que l'ancienne version.

## Note de sécurité

Le mot de passe est stocké en **SHA-256 non salé**, volontairement, pour rester compatible avec les empreintes de
`banque_data.json`. C'est suffisant pour un usage personnel derrière HTTPS avec anti brute-force ; si l'appli est
exposée sur Internet, préférez un mot de passe long et/ou un contrôle d'accès au niveau du reverse proxy.
