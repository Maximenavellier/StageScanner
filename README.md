# Scanner de stages Data Analyst (3 mois, Mai–Juillet 2027)

Pipeline Python automatisé qui scanne les jobboards gratuits et les portails carrières d'entreprises du Nord (Lille, Maubeuge, Valenciennes, alentours 59/62 et Full Remote France), filtre strictement les stages de **3 mois** ou **mai–juillet 2027**, classe les offres de la plus avantageuse à la moins avantageuse (`S` → `C`), alimente ton Google Sheet de suivi et t'envoie une alerte Gmail dès qu'une nouvelle offre correspond.

## Google Sheet de suivi

- **Lien** : https://docs.google.com/spreadsheets/d/10K3Mfbq1nLNnVa751zUstoyja84-B6fO1qKZGj7Mmk4/edit
- **3 onglets** :
  - `Offres` : offres retenues, dédupliquées et classées (`S`, `A`, `B`, `C`), avec colonne `Statut` en liste déroulante.
  - `Portails Entreprises` : annuaire de 40 grands employeurs du Nord avec liens carrières directs et suivi de candidatures spontanées.
  - `Synthèse` : tableau de bord automatique (compteurs par statut, rang et bassin).

## Utilisation manuelle

```powershell
# Scan complet (sans envoi d'email)
.\.venv\Scripts\python -m src.main --no-email

# Test à blanc (aucune écriture ni email)
.\.venv\Scripts\python -m src.main --dry-run

# Lancer les tests unitaires
.\.venv\Scripts\python -m pytest -v
```

## Activer le mode 100 % autonome (scan quotidien à 18h00 + alertes Gmail + toutes les APIs gratuites)

Renseigne les variables dans `.env` (copié depuis `.env.example`) :

1. **Alerte Gmail (recommandé en premier)** :
   - Active la validation en 2 étapes sur ton compte Google puis crée un **Mot de passe d'application** sur https://myaccount.google.com/apppasswords.
   - Colle les 16 caractères dans `GMAIL_APP_PASSWORD` dans `.env`.

2. **3 APIs d'emploi officielles 100 % gratuites** :
   - **France Travail** : crée un compte développeur sur https://francetravail.io → crée une application avec l'API *Offres d'emploi v2* → renseigne `FRANCE_TRAVAIL_CLIENT_ID` et `FRANCE_TRAVAIL_CLIENT_SECRET`.
   - **Adzuna** : crée un compte gratuit sur https://developer.adzuna.com → renseigne `ADZUNA_APP_ID` et `ADZUNA_APP_KEY`.
   - **Jooble** : demande une clé gratuite sur https://jooble.org/api/about → renseigne `JOOBLE_API_KEY`.

3. **Écriture autonome dans Google Sheets (pour la tâche de 18h00)** :
   - Sur https://console.cloud.google.com, crée un projet gratuit → active **Google Sheets API** → crée un **Compte de service** → télécharge sa clé JSON et enregistre-la sous `service_account.json` à la racine du projet.
   - Partage ton Google Sheet en mode **Éditeur** avec l'adresse email du compte de service (`...@...iam.gserviceaccount.com`).

4. **Tâche planifiée Windows (tous les jours à 18h00)** :
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\install_schedule.ps1
   ```
   Les logs quotidiens sont enregistrés dans `logs/scan_YYYY-MM-DD.log`.
