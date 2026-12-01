"""Konfiguration aus Umgebungsvariablen (.env).

Auth: Google OAuth (wie die anderen Tools). Single-User über E-Mail-Allowlist,
Session als HttpOnly-JWT-Cookie. Keine User-DB.
"""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # SQLite-Datei (im Prod-Bind-Mount /opt/appdata/tab/data → /app/data)
    DB_PATH: str = "/app/data/tab.db"

    # Beleg-Datei-Uploads (im Prod-Bind-Mount /opt/appdata/tab/uploads → /app/uploads)
    UPLOAD_ROOT: str = "/app/uploads"
    MAX_UPLOAD_MB: int = 10

    # ── Google OAuth ──────────────────────────────────────────────────────────
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    OAUTH_REDIRECT_URI: str = "https://tab.vrwb.de/api/auth/callback"
    # Anmeldung erlaubt für: diese exakten E-Mails (Komma-getrennt) ODER ...
    ALLOWED_EMAILS: str = ""
    # ... jede Adresse dieser Domains (Komma-getrennt, z. B. "example.com").
    ALLOWED_EMAIL_DOMAINS: str = ""
    # Offene Registrierung: true = jedes Google-Konto darf sich anmelden.
    # Die Allowlist bleibt dann als ADMIN-Liste (ALLOWED_EMAILS) und als Kreis
    # vertrauenswürdiger Mail-Import-Absender aktiv.
    OPEN_SIGNUP: bool = False
    # Speicher-Quota für Beleg-Dateien je Nutzer (Summe über alle seine Gewerbe).
    QUOTA_MB: int = 500

    # ── System-Mail (Absender für Registrierungs-/Reset-Codes) ────────────────
    # Ohne diese Daten ist die E-Mail+Passwort-Anmeldung deaktiviert (nur Google).
    SYSTEM_SMTP_HOST: str = ""
    SYSTEM_SMTP_PORT: int = 587
    SYSTEM_SMTP_USER: str = ""
    SYSTEM_SMTP_PASSWORT: str = ""
    SYSTEM_ABSENDER: str = ""  # leer = SYSTEM_SMTP_USER

    @property
    def system_mail_konfiguriert(self) -> bool:
        return bool(self.SYSTEM_SMTP_HOST and self.SYSTEM_SMTP_USER and self.SYSTEM_SMTP_PASSWORT)
    # ── Datenschutzseite (/datenschutz) ───────────────────────────────────────
    # Verantwortlicher (Name + Anschrift, Zeilen mit \n) und Kontakt-E-Mail. Stehen nur in der .env, nie im Repo
    # (das ist öffentlich). Leer = die Seite verweist auf das Impressum unter DATENSCHUTZ_IMPRESSUM_URL.
    DATENSCHUTZ_VERANTWORTLICHER: str = ""
    DATENSCHUTZ_EMAIL: str = ""
    DATENSCHUTZ_IMPRESSUM_URL: str = "https://vrwb.de/impressum"

    # ── Bankabruf (Enable Banking, PSD2) ──────────────────────────────────────
    # App-ID aus dem Enable-Banking-Kontrollzentrum und der private Schlüssel (PEM) dazu. Ohne beides ist der
    # Bankabruf aus. Der Schlüssel liegt als Datei neben der Datenbank (nicht im Backup, nicht im Repo).
    ENABLE_BANKING_APP_ID: str = ""
    ENABLE_BANKING_KEY_FILE: str = "/app/data/enablebanking.pem"
    ENABLE_BANKING_URL: str = "https://api.enablebanking.com"

    # ── Lexware Office (nur lesen, für die KI-Werkzeuge am MCP-Endpunkt) ─────
    # API-Schlüssel aus Lexware (Erweiterungen → Public API). Ohne ihn gibt es keine Lexware-Werkzeuge. Der Schlüssel geht nie an
    # einen Assistenten. Er gehört zu EINEM Lexware-Konto: nur diese Tab-Inhaber (Komma-getrennt) sehen die Werkzeuge,
    # leer = die Admins aus ALLOWED_EMAILS.
    LEXWARE_API_KEY: str = ""
    LEXWARE_EMAILS: str = ""
    LEXWARE_API_URL: str = "https://api.lexware.io"

    # Wohin nach Login/Logout zurück (Frontend-Origin).
    FRONTEND_URL: str = "https://tab.vrwb.de"

    # Passkeys (WebAuthn): Standard ist die Domain aus FRONTEND_URL. Nur für Tests/Entwicklung überschreiben —
    # der RP-ID-Wert ist an die Passkeys gebunden, ein späterer Wechsel macht sie unbrauchbar.
    PASSKEY_RP_ID: str = ""
    PASSKEY_ORIGIN: str = ""

    @property
    def public_origin(self) -> str:
        """Öffentliche Adresse dieser Installation (Aussteller und Ressource für OAuth/MCP)."""
        return self.FRONTEND_URL.rstrip("/")

    @property
    def passkey_origin(self) -> str:
        return (self.PASSKEY_ORIGIN or self.FRONTEND_URL).rstrip("/")

    @property
    def passkey_rp_id(self) -> str:
        from urllib.parse import urlparse

        return self.PASSKEY_RP_ID or (urlparse(self.passkey_origin).hostname or "")

    # ── Session (JWT im Cookie) + OAuth-State-Middleware ──────────────────────
    JWT_SECRET: str = "change-me-openssl-rand-hex-32"
    JWT_TTL_DAYS: int = 30
    SESSION_SECRET: str = "change-me-openssl-rand-hex-32"  # Starlette SessionMiddleware (OAuth-State)
    COOKIE_NAME: str = "tab_session"
    COOKIE_SECURE: bool = True
    COOKIE_DOMAIN: str | None = None

    # CORS: leer = same-origin (Frontend + API auf https://tab.vrwb.de → kein CORS).
    CORS_ORIGINS: str = ""

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def allowed_emails_list(self) -> list[str]:
        return [e.strip().lower() for e in self.ALLOWED_EMAILS.split(",") if e.strip()]

    @property
    def allowed_email_domains_list(self) -> list[str]:
        return [
            d.strip().lower().lstrip("@")
            for d in self.ALLOWED_EMAIL_DOMAINS.split(",")
            if d.strip()
        ]

    def is_email_allowed(self, email: str) -> bool:
        e = (email or "").strip().lower()
        if not e or "@" not in e:
            return False
        if e in self.allowed_emails_list:
            return True
        return e.split("@")[-1] in self.allowed_email_domains_list


settings = Settings()
