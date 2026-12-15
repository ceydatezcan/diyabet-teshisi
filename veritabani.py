"""Tahminleri SQLite veritabanına kaydeder, listeler ve siler."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime

SEMA = """
CREATE TABLE IF NOT EXISTS modeller (
    id    INTEGER PRIMARY KEY,
    ad    TEXT NOT NULL,
    esik  REAL NOT NULL,
    UNIQUE (ad, esik)
);
CREATE TABLE IF NOT EXISTS tahminler (
    id                         INTEGER PRIMARY KEY AUTOINCREMENT,
    tarih                      TEXT NOT NULL,
    kod                        TEXT NOT NULL DEFAULT '',
    model_id                   INTEGER NOT NULL REFERENCES modeller(id),
    Glucose                    REAL NOT NULL,
    BMI                        REAL NOT NULL,
    Age                        INTEGER NOT NULL,
    BloodPressure              REAL,
    Insulin                    REAL,
    SkinThickness              REAL,
    Pregnancies                INTEGER,
    DiabetesPedigreeFunction   REAL,
    risk                       REAL NOT NULL CHECK (risk BETWEEN 0 AND 1),
    riskli                     INTEGER NOT NULL CHECK (riskli IN (0, 1))
);
CREATE TABLE IF NOT EXISTS etkiler (
    tahmin_id  INTEGER NOT NULL REFERENCES tahminler(id) ON DELETE CASCADE,
    ad         TEXT NOT NULL,
    etki       REAL NOT NULL,
    PRIMARY KEY (tahmin_id, ad)
);
"""
OLCUMLER = ["Glucose", "BMI", "Age", "BloodPressure", "Insulin",
            "SkinThickness", "Pregnancies", "DiabetesPedigreeFunction"]


@contextmanager
def baglan(yol):
    """Veritabanını açar; hata olursa değişiklikleri geri alır, sonunda kapatır."""
    vt = sqlite3.connect(yol)
    vt.row_factory = sqlite3.Row
    vt.execute("PRAGMA foreign_keys = ON")
    try:
        with vt:
            yield vt
    finally:
        vt.close()


def kur(yol):
    with baglan(yol) as vt:
        vt.executescript(SEMA)


def kaydet(yol, kod, degerler, sonuc, model_adi, esik):
    """Tahmini ve nedenlerini kaydeder, yeni kaydın numarasını döndürür."""
    with baglan(yol) as vt:
        vt.execute("INSERT OR IGNORE INTO modeller (ad, esik) VALUES (?, ?)", (model_adi, esik))
        model_id = vt.execute("SELECT id FROM modeller WHERE ad = ? AND esik = ?", (model_adi, esik)).fetchone()["id"]
        # Soru işaretleri sayesinde kullanıcının yazdığı metin asla SQL komutu gibi çalışmaz
        tahmin_id = vt.execute(
            f"INSERT INTO tahminler (tarih, kod, model_id, {', '.join(OLCUMLER)}, risk, riskli) "
            f"VALUES (?, ?, ?, {', '.join('?' * len(OLCUMLER))}, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), kod, model_id,
             *[degerler[o] for o in OLCUMLER], sonuc["risk"], int(sonuc["riskli"])),
        ).lastrowid
        vt.executemany("INSERT INTO etkiler VALUES (?, ?, ?)",
                       [(tahmin_id, e["ad"], e["etki"]) for e in sonuc["etkiler"]])
        return tahmin_id


def getir(yol, tahmin_id):
    with baglan(yol) as vt:
        satir = vt.execute("SELECT t.*, m.esik FROM tahminler t JOIN modeller m ON m.id = t.model_id "
                           "WHERE t.id = ?", (tahmin_id,)).fetchone()
        if satir is None:
            return None
        etkiler = vt.execute("SELECT ad, etki FROM etkiler WHERE tahmin_id = ? ORDER BY ABS(etki) DESC",
                             (tahmin_id,)).fetchall()
        return {**dict(satir), "etkiler": [dict(e) for e in etkiler],
                "eksik": sum(satir[o] is None for o in OLCUMLER)}


def listele(yol, kod=""):
    """Son 100 kaydı getirir. Kod yazılmışsa sadece o kodu içerenler."""
    with baglan(yol) as vt:
        return [dict(s) for s in vt.execute(
            "SELECT * FROM tahminler WHERE instr(kod, ?) > 0 OR ? = '' ORDER BY id DESC LIMIT 100", (kod, kod))]


def sil(yol, tahmin_id):
    with baglan(yol) as vt:
        return vt.execute("DELETE FROM tahminler WHERE id = ?", (tahmin_id,)).rowcount > 0
