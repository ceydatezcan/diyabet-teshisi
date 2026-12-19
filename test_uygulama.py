"""Otomatik testler. Çalıştırmak için: python -m pytest -v"""
import re

import pytest

import veritabani as vt
from app import app
from tahmin import degerleri_kontrol_et, tahmin_et
from tarama import cevaplari_kontrol_et, tara, yas_grubu

YUKSEK = {"Glucose": "180", "BMI": "38,5", "Age": "50", "Insulin": "200"}
DUSUK = {"Glucose": "85", "BMI": "22", "Age": "23", "Pregnancies": "0"}

TARAMA_RISKLI = {"yas": "62", "boy": "165", "kilo": "92", "Sex": "0", "GenHlth": "4", "HighBP": "1", "HighChol": "1",
                 "HeartDiseaseorAttack": "0", "Stroke": "0", "DiffWalk": "1", "PhysActivity": "0"}
TARAMA_DUSUK = {"yas": "24", "boy": "170", "kilo": "60", "Sex": "0", "GenHlth": "1", "HighBP": "0", "HighChol": "0",
                "HeartDiseaseorAttack": "0", "Stroke": "0", "DiffWalk": "0", "PhysActivity": "1"}
# Sonucu ilk sorularda netleşmeyen, 10 sorunun hepsini cevaplayan kişi
TARAMA_BELIRSIZ = {"yas": "48", "boy": "162", "kilo": "78", "Sex": "0", "GenHlth": "3", "HighBP": "1", "HighChol": "1",
                   "HeartDiseaseorAttack": "0", "Stroke": "0", "DiffWalk": "0", "PhysActivity": "1"}
TEMEL = {k: TARAMA_BELIRSIZ[k] for k in ("yas", "boy", "kilo", "Sex")}


@pytest.fixture
def site(tmp_path):
    """Her test için boş bir veritabanı açar, gerçek kayıtlara dokunmaz."""
    app.config.update(TESTING=True, VERITABANI=str(tmp_path / "test.db"))
    vt.kur(app.config["VERITABANI"])
    with app.test_client() as istemci:
        yield istemci


def gonder(site, adres="/tahmin", **alanlar):
    sayfa = site.get("/olcum").get_data(as_text=True)
    anahtar = re.search(r'name="anahtar" value="(\w+)"', sayfa).group(1)
    return site.post(adres, data={**alanlar, "anahtar": anahtar}, follow_redirects=True)


def kayitlar():
    return vt.listele(app.config["VERITABANI"])


# ---- Model ----
def test_bilinen_kisilerde_beklenen_risk():
    assert round(tahmin_et(degerleri_kontrol_et(YUKSEK)[0])["risk"] * 100) == 81
    assert round(tahmin_et(degerleri_kontrol_et(DUSUK)[0])["risk"] * 100) == 5


def test_kan_sekeri_cok_artinca_risk_artar():
    riskler = [tahmin_et(degerleri_kontrol_et({**DUSUK, "Glucose": g})[0])["risk"] for g in ("80", "130", "190")]
    assert riskler[0] < riskler[1] < riskler[2]


def test_bos_olcumlerle_de_tahmin_yapar():
    assert 0 <= tahmin_et(degerleri_kontrol_et({"Glucose": "120", "BMI": "30", "Age": "35"})[0])["risk"] <= 1


# ---- Giriş kontrolü ----
@pytest.mark.parametrize("alan, deger", [
    ("Glucose", ""), ("Glucose", "0"), ("Glucose", "abc"), ("Glucose", "nan"), ("Glucose", "inf"),
    ("BMI", "-5"), ("Age", "5"), ("Age", "35,5"), ("Insulin", "99999")])
def test_hatali_deger_reddedilir(site, alan, deger):
    assert gonder(site, **{**YUKSEK, alan: deger}).status_code == 400
    assert kayitlar() == []


def test_virgul_ve_nokta_ayni_sayilir():
    assert degerleri_kontrol_et({**YUKSEK, "BMI": "38,5"}) == degerleri_kontrol_et({**YUKSEK, "BMI": "38.5"})


# ---- Ekranlar ve veritabanı ----
def test_tahmin_kaydedilir_ve_gecmiste_gorunur(site):
    cevap = gonder(site, **YUKSEK, kod="K-001").get_data(as_text=True)
    assert "%81" in cevap and "Kan şekeri" in cevap
    assert "K-001" in site.get("/gecmis").get_data(as_text=True)


def test_koda_gore_arama(site):
    gonder(site, **YUKSEK, kod="K-001")
    gonder(site, **DUSUK, kod="K-002")
    sayfa = site.get("/gecmis?kod=k-002").get_data(as_text=True)
    assert "%5" in sayfa and "%81" not in sayfa


def test_silinen_kaydin_etkileri_de_silinir(site):
    gonder(site, **YUKSEK)
    gonder(site, f"/sil/{kayitlar()[0]['id']}")
    with vt.baglan(app.config["VERITABANI"]) as baglanti:
        assert baglanti.execute("SELECT COUNT(*) FROM etkiler").fetchone()[0] == 0
    assert kayitlar() == []


def test_olmayan_sayfa_ve_kayit_404_verir(site):
    assert site.get("/sonuc/999").status_code == 404
    assert site.get("/yok").status_code == 404


# ---- Güvenlik ----
def test_sql_enjeksiyonu_ise_yaramaz(site):
    gonder(site, **YUKSEK, kod="K-001")
    sayfa = site.get("/gecmis?kod=' OR '1'='1").get_data(as_text=True)
    assert "Bu koda ait kayıt bulunamadı" in sayfa
    assert gonder(site, **YUKSEK, kod="';DROP--").status_code == 400
    assert len(kayitlar()) == 1


def test_zararli_kod_calistirilamaz(site):
    zararli = "<script>alert(1)</script>"
    assert zararli not in gonder(site, **{**YUKSEK, "Glucose": zararli}).get_data(as_text=True)
    assert zararli not in site.get("/gecmis", query_string={"kod": zararli}).get_data(as_text=True)


def test_disaridan_gonderilen_form_reddedilir(site):
    assert site.post("/tahmin", data=YUKSEK).status_code == 400
    assert site.post("/sil/1").status_code == 400
    assert site.post("/tarama", data=TARAMA_RISKLI).status_code == 400


# ---- Ön tarama ----
def test_taramada_riskli_ve_dusuk_riskli_kisi_ayrisir():
    riskli, dusuk = (tara_sonucu(k) for k in (TARAMA_RISKLI, TARAMA_DUSUK))
    assert riskli["riskli"] and round(riskli["risk"] * 100) == 45
    assert not dusuk["riskli"] and dusuk["risk"] < 0.01


@pytest.mark.parametrize("yas, grup", [(18, 1), (24, 1), (25, 2), (29, 2), (30, 3), (79, 12), (80, 13), (110, 13)])
def test_yas_dogru_gruba_girer(yas, grup):
    assert yas_grubu(yas) == grup


@pytest.mark.parametrize("alan, deger", [
    ("yas", "17"), ("yas", ""), ("boy", "1,65"), ("kilo", "abc"), ("Sex", "2"), ("GenHlth", ""), ("HighBP", "evet")])
def test_taramada_hatali_cevap_reddedilir(site, alan, deger):
    assert gonder(site, "/tarama", **{**TARAMA_BELIRSIZ, alan: deger}).status_code == 400
    assert vt.tarama_listele(app.config["VERITABANI"]) == []


def test_taramadan_olcume_bilgiler_tasinir_ve_kayitlar_baglanir(site):
    sayfa = gonder(site, "/tarama", **TARAMA_RISKLI, kod="K-010").get_data(as_text=True)
    assert "%45" in sayfa and "/olcum?tarama=1" in sayfa
    form = site.get("/olcum?tarama=1").get_data(as_text=True)
    assert 'value="62"' in form and 'value="33.8"' in form and 'value="K-010"' in form
    gonder(site, **YUKSEK, tarama_id="1")
    assert kayitlar()[0]["tarama_id"] == 1


def test_erkek_kullanici_kadin_verisiyle_egitilen_modele_yonlendirilmez(site):
    sayfa = gonder(site, "/tarama", **{**TARAMA_RISKLI, "Sex": "1"}).get_data(as_text=True)
    assert "size uygun değil" in sayfa and "/olcum?tarama=" not in sayfa


def test_tarama_silinince_olcum_kaydi_kalir(site):
    gonder(site, "/tarama", **TARAMA_RISKLI)
    gonder(site, **YUKSEK, tarama_id="1")
    gonder(site, "/tarama/sil/1")
    assert vt.tarama_listele(app.config["VERITABANI"]) == []
    assert len(kayitlar()) == 1 and kayitlar()[0]["tarama_id"] is None


# ---- Uyarlanabilir sorular ----
def test_temel_bilgilerden_sonra_ilk_soru_gelir(site):
    cevap = gonder(site, "/tarama", **TEMEL)
    sayfa = cevap.get_data(as_text=True)
    assert cevap.status_code == 200 and "Genel sağlığınızı" in sayfa and 'name="yas" value="48"' in sayfa
    assert vt.tarama_listele(app.config["VERITABANI"]) == []


def test_secim_yapmadan_devam_edilemez(site):
    cevap = gonder(site, "/tarama", **TEMEL, soru="GenHlth")
    assert cevap.status_code == 400 and "Bir seçenek işaretleyin" in cevap.get_data(as_text=True)


def test_sonucu_net_kisiler_az_soru_cevaplar(site):
    for kisi in (TARAMA_DUSUK, TARAMA_RISKLI):
        assert tara_ve_soru_say(kisi) == 4


def test_belirsiz_kisi_butun_sorulari_cevaplar():
    assert tara_ve_soru_say(TARAMA_BELIRSIZ) == 10


def test_sorular_tek_tek_sorulunca_sonuc_ayni_cikar(site):
    """Tarayıcıdaki gibi her sayfada tek cevap gönderilir."""
    gonderilen = dict(TEMEL)
    for _ in range(10):
        sayfa = gonder(site, "/tarama", **gonderilen).get_data(as_text=True)
        soru = re.search(r'name="soru" value="(\w+)"', sayfa)
        if not soru:
            break
        gonderilen[soru.group(1)] = TARAMA_BELIRSIZ[soru.group(1)]
    kayit = vt.tarama_listele(app.config["VERITABANI"])[0]
    assert kayit["soru_sayisi"] == 10 and abs(kayit["risk"] - tara(cevaplari_kontrol_et(TARAMA_BELIRSIZ)[0])["risk"]) < 1e-9


def test_eski_veritabani_kayitlari_korunarak_tasinir(tmp_path):
    import sqlite3
    yol = str(tmp_path / "eski.db")
    eski = vt.SEMA.replace("    soru_sayisi           INTEGER\n", "").replace("riskli IN (0, 1)),\n);", "riskli IN (0, 1))\n);")
    for c in ["HighBP", "HighChol", "HeartDiseaseorAttack", "Stroke", "DiffWalk", "PhysActivity"]:
        eski = re.sub(rf"(    {c} +)INTEGER,", r"\1INTEGER NOT NULL,", eski)
    with sqlite3.connect(yol) as b:
        b.executescript(eski)
        b.execute("INSERT INTO modeller VALUES (1, 'eski', 0.13)")
        b.execute("INSERT INTO taramalar VALUES (1,'2026-12-15T10:00:00','K-1',1,62,33.8,0,4,1,1,0,0,1,0,0.49,1)")
        b.execute("INSERT INTO tarama_etkileri VALUES (1, 'Yaş', 0.2)")
    vt.kur(yol)
    kayit = vt.tarama_getir(yol, 1)
    assert kayit["kod"] == "K-1" and kayit["soru_sayisi"] == 10 and len(kayit["etkiler"]) == 1
    vt.tarama_kaydet(yol, "", {"yas": 30, "BMI": 22.0, "Sex": 0, "GenHlth": 1}, {"risk": 0.01, "riskli": False,
                     "etkiler": [], "soru_sayisi": 4}, "yeni", 0.13)


def tara_ve_soru_say(kisi):
    return tara_sonucu(kisi)["soru_sayisi"]


def tara_sonucu(kisi):
    from tarama import ilerle
    return ilerle(kisi)[3]
