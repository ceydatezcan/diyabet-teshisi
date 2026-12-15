"""Otomatik testler. Çalıştırmak için: python -m pytest -v"""
import re

import pytest

import veritabani as vt
from app import app
from tahmin import degerleri_kontrol_et, tahmin_et

YUKSEK = {"Glucose": "180", "BMI": "38,5", "Age": "50", "Insulin": "200"}
DUSUK = {"Glucose": "85", "BMI": "22", "Age": "23", "Pregnancies": "0"}


@pytest.fixture
def site(tmp_path):
    """Her test için boş bir veritabanı açar, gerçek kayıtlara dokunmaz."""
    app.config.update(TESTING=True, VERITABANI=str(tmp_path / "test.db"))
    vt.kur(app.config["VERITABANI"])
    with app.test_client() as istemci:
        yield istemci


def gonder(site, adres="/tahmin", **alanlar):
    sayfa = site.get("/").get_data(as_text=True)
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
