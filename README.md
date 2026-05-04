# Snowflake Stored Procedures Collector

Interface web pour collecter, explorer et organiser les procédures stockées Snowflake.

## Prérequis

- Python 3.9+
- Un compte Snowflake avec accès `externalbrowser` (SSO)

## Installation

```bash
pip install -r requirements.txt
```

## Configuration

Créer un fichier `.env` (voir `.env.example`) :

```env
SNOWFLAKE_ACCOUNT=your-account
SNOWFLAKE_USER=your-username
SNOWFLAKE_WAREHOUSE=COMPUTE_WH
SNOWFLAKE_DATABASE=your_database
```

## Utilisation

```bash
streamlit run streamlit_app.py
```

L'application s'ouvre dans votre navigateur à `http://localhost:8501`.

## Fonctionnalités

- **Connexion SSO** via external browser (sans mot de passe)
- **Exploration des schémas** et procédures stockées
- **Filtrage par nom** pour retrouver rapidement une procédure
- **Sélection multiple** des procédures à exporter
- **Organisation automatique** par préfixe (valeur avant le premier underscore)
- **Export SQL** avec en-têtes commentés et code source via `GET_DDL`
- **Logs temps réel** pour suivre les opérations

## Structure des fichiers exportés

```
procedures_output/
├── PREFIX1/
│   ├── proc_name1.sql
│   └── proc_name2.sql
└── PREFIX2/
    └── proc_name3.sql
```

Chaque fichier contient un en-tête SQL commentée avec les métadonnées de la procédure.
