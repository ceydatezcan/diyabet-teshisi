"""Ön taramaları ve tahminleri SQLite veritabanına kaydeder, listeler ve siler."""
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
CREATE TABLE IF NOT EXISTS taramalar (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    tarih                 TEXT NOT NULL,
    kod                   TEXT NOT NULL DEFAULT '',
    model_id              INTEGER NOT NULL REFERENCES modeller(id),
    yas                   INTEGER NOT NULL,
    BMI                   REAL NOT NULL,
    Sex                   INTEGER NOT NULL,
    GenHlth               INTEGER NOT NULL CHECK (GenHlth BETWEEN 1 AND 5),
    HighBP                INTEGER,
    HighChol              INTEGER,
    HeartDiseaseorAttack  INTEGER,
    Stroke                INTEGER,
    DiffWalk              INTEGER,
    PhysActivity          INTEGER,
    risk                  REAL NOT NULL CHECK (risk BETWEEN 0 AND 1),
    riskli                INTEGER NOT NULL CHECK (riskli IN (0, 1)),
    soru_sayisi           INTEGER
);
CREATE TABLE IF NOT EXISTS tarama_etkileri (
    tarama_id  INTEGER NOT NULL REFERENCES taramalar(id) ON DELETE CASCADE,
    ad         TEXT NOT NULL,
    etki       REAL NOT NULL,
    PRIMARY KEY (tarama_id, ad)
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
    riskli                     INTEGER NOT NULL CHECK (riskli IN (0, 1)),
    tarama_id                  INTEGER REFERENCES taramalar(id) ON DELETE SET NULL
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
CEVAPLAR = ["yas", "BMI", "Sex", "GenHlth", "HighBP", "HighChol",
            "HeartDiseaseorAttack", "Stroke", "DiffWalk", "PhysActivity"]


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
    """Tabloları oluşturur. Eski sürümden kalan veritabanını yeni yapıya taşır, kayıtları korur."""
    with baglan(yol) as vt:
        vt.executescript(SEMA)
        sutunlar = [s["name"] for s in vt.execute("PRAGMA table_info(tahminler)")]
        if "tarama_id" not in sutunlar:
            vt.execute("ALTER TABLE tahminler ADD COLUMN tarama_id INTEGER "
                       "REFERENCES taramalar(id) ON DELETE SET NULL")
        eski = [s["name"] for s in vt.execute("PRAGMA table_info(taramalar)")]
    if "soru_sayisi" not in eski:
        _taramalari_tasi(yol, eski)


def _taramalari_tasi(yol, eski_sutunlar):
    """Uyarlanabilir sorularla bazı sorular boş kalabilir. SQLite sütun kuralını değiştirmeye
    izin vermediği için tablo yeni yapıyla kurulur ve eski kayıtlar içine kopyalanır."""
    yeni_tablo = SEMA[SEMA.index("CREATE TABLE IF NOT EXISTS taramalar"):SEMA.index("CREATE TABLE IF NOT EXISTS tarama_etkileri")]
    vt = sqlite3.connect(yol)
    try:
        vt.execute("PRAGMA foreign_keys = OFF")     # tablo silinirken bağlı kayıtlar silinmesin
        with vt:
            vt.execute(yeni_tablo.replace("IF NOT EXISTS taramalar", "taramalar_yeni"))
            sutunlar = ", ".join(eski_sutunlar)
            vt.execute(f"INSERT INTO taramalar_yeni ({sutunlar}, soru_sayisi) SELECT {sutunlar}, 10 FROM taramalar")
            vt.execute("DROP TABLE taramalar")
            vt.execute("ALTER TABLE taramalar_yeni RENAME TO taramalar")
    finally:
        vt.close()


def _kaydet(yol, tablo, etki_tablosu, alanlar, sonuc, model_adi, esik):
    """Ortak kayıt işi. Tablo ve sütun adları koddan gelir, kullanıcıdan asla gelmez.
    Kullanıcının yazdığı değerler ise soru işaretleriyle gönderilir, komut gibi çalışamaz."""
    with baglan(yol) as vt:
        vt.execute("INSERT OR IGNORE INTO modeller (ad, esik) VALUES (?, ?)", (model_adi, esik))
        model_id = vt.execute("SELECT id FROM modeller WHERE ad = ? AND esik = ?", (model_adi, esik)).fetchone()["id"]
        satir = {"tarih": datetime.now().isoformat(timespec="seconds"), "model_id": model_id,
                 **alanlar, "risk": sonuc["risk"], "riskli": int(sonuc["riskli"])}
        yeni_id = vt.execute(f"INSERT INTO {tablo} ({', '.join(satir)}) VALUES ({', '.join('?' * len(satir))})",
                             tuple(satir.values())).lastrowid
        vt.executemany(f"INSERT INTO {etki_tablosu} VALUES (?, ?, ?)",
                       [(yeni_id, e["ad"], e["etki"]) for e in sonuc["etkiler"]])
        return yeni_id


def _getir(yol, tablo, etki_tablosu, etki_sutunu, kayit_id):
    with baglan(yol) as vt:
        satir = vt.execute(f"SELECT t.*, m.esik FROM {tablo} t JOIN modeller m ON m.id = t.model_id "
                           "WHERE t.id = ?", (kayit_id,)).fetchone()
        if satir is None:
            return None
        etkiler = vt.execute(f"SELECT ad, etki FROM {etki_tablosu} WHERE {etki_sutunu} = ? ORDER BY ABS(etki) DESC",
                             (kayit_id,)).fetchall()
        return {**dict(satir), "etkiler": [dict(e) for e in etkiler]}


def _listele(yol, tablo, kod):
    """Son 100 kaydı getirir. Kod yazılmışsa sadece o kodu içerenler."""
    with baglan(yol) as vt:
        return [dict(s) for s in vt.execute(
            f"SELECT * FROM {tablo} WHERE instr(kod, ?) > 0 OR ? = '' ORDER BY id DESC LIMIT 100", (kod, kod))]


def _sil(yol, tablo, kayit_id):
    with baglan(yol) as vt:
        return vt.execute(f"DELETE FROM {tablo} WHERE id = ?", (kayit_id,)).rowcount > 0


# ---- Ölçümlerle değerlendirme ----
def kaydet(yol, kod, degerler, sonuc, model_adi, esik, tarama_id=None):
    alanlar = {"kod": kod, "tarama_id": tarama_id, **{o: degerler[o] for o in OLCUMLER}}
    return _kaydet(yol, "tahminler", "etkiler", alanlar, sonuc, model_adi, esik)


def getir(yol, tahmin_id):
    kayit = _getir(yol, "tahminler", "etkiler", "tahmin_id", tahmin_id)
    return kayit and {**kayit, "eksik": sum(kayit[o] is None for o in OLCUMLER)}


def listele(yol, kod=""):
    return _listele(yol, "tahminler", kod)


def sil(yol, tahmin_id):
    return _sil(yol, "tahminler", tahmin_id)


# ---- Ön tarama ----
def tarama_kaydet(yol, kod, cevaplar, sonuc, model_adi, esik):
    alanlar = {"kod": kod, "soru_sayisi": sonuc["soru_sayisi"], **{c: cevaplar.get(c) for c in CEVAPLAR}}
    return _kaydet(yol, "taramalar", "tarama_etkileri", alanlar, sonuc, model_adi, esik)


def tarama_getir(yol, tarama_id):
    return _getir(yol, "taramalar", "tarama_etkileri", "tarama_id", tarama_id)


def tarama_listele(yol, kod=""):
    return _listele(yol, "taramalar", kod)


def tarama_sil(yol, tarama_id):
    return _sil(yol, "taramalar", tarama_id)
