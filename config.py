import os
BASE = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "change-me-in-production")
    # PostgreSQL: postgresql+psycopg2://user:pass@localhost/dengue
    # MySQL:      mysql+pymysql://user:pass@localhost/dengue
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///" + os.path.join(BASE, "dengue.db"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024          # 10 MB dataset uploads
    APP_NAME = "PU Dengue Expert System"
    UNIVERSITY = "Presidency University"
