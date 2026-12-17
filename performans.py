"""Uygulamanın hızını ölçer. Çalıştırmak için: python performans.py"""
import re
import tempfile
import time
from pathlib import Path

import numpy as np

import veritabani as vt
from app import app

TEKRAR = 100


def olc(ad, is_):
    sureler = []
    for _ in range(TEKRAR):
        basla = time.perf_counter()
        cevap = is_()
        sureler.append((time.perf_counter() - basla) * 1000)
        assert cevap.status_code in (200, 303)
    print(f"{ad:<24}{np.mean(sureler):>10.1f}{np.percentile(sureler, 95):>12.1f}{max(sureler):>12.1f}")


with tempfile.TemporaryDirectory() as klasor:      # gerçek kayıtlara dokunmaz
    app.config["VERITABANI"] = str(Path(klasor) / "performans.db")
    vt.kur(app.config["VERITABANI"])
    with app.test_client() as site:
        anahtar = re.search(r'name="anahtar" value="(\w+)"', site.get("/olcum").get_data(as_text=True)).group(1)
        veri = {"Glucose": "150", "BMI": "32", "Age": "40", "anahtar": anahtar}
        site.post("/tahmin", data=veri)            # ilk istek ısınma için, sayılmaz
        print(f"Her işlem {TEKRAR} kez denendi (milisaniye)")
        print(f"{'İşlem':<24}{'Ortalama':>10}{'%95':>12}{'En yavaş':>12}")
        olc("Ana sayfa", lambda: site.get("/"))
        tarama = {"yas": "50", "boy": "165", "kilo": "80", "Sex": "0", "GenHlth": "3", "HighBP": "1", "HighChol": "0",
                  "HeartDiseaseorAttack": "0", "Stroke": "0", "DiffWalk": "0", "PhysActivity": "1", "anahtar": anahtar}
        olc("Ön tarama ve kayıt", lambda: site.post("/tarama", data=tarama))
        olc("Ölçüm formu", lambda: site.get("/olcum"))
        olc("Tahmin ve kayıt", lambda: site.post("/tahmin", data=veri))
        olc("Sonuç ekranı", lambda: site.get("/sonuc/1"))
        olc("Geçmiş (200 kayıt)", lambda: site.get("/gecmis"))
