"""Ön tarama: kan testi istemeyen sorularla diyabet / prediyabet riskini tahmin eder.

Sorular kişiye göre değişir. Önce yaş, cinsiyet, boy ve kilo alınır. Sonra sorular en çok
bilgi verenden başlayarak tek tek sorulur. Risk belirgin biçimde düşük (%6'nın altı) veya
yüksek (%25 ve üstü) çıktığında sorular biter; çünkü kalan sorular sonucu artık nadiren değiştirir.
"""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap

EVET_HAYIR = [("1", "Evet"), ("0", "Hayır")]

# Her zaman sorulan temel bilgiler: (ad, soru, birim, en az, en çok)
SAYILAR = [
    ("yas", "Yaşınız", "yıl", 18, 110),
    ("boy", "Boyunuz", "cm", 120, 220),
    ("kilo", "Kilonuz", "kg", 30, 250),
]
CINSIYET = ("Sex", "Cinsiyetiniz", [("0", "Kadın"), ("1", "Erkek")])

# Tek tek sorulan sorular. Sıra, eğitim verisinde en çok katkı verenden en aza doğrudur.
SORULAR = {
    "GenHlth": ("Genel sağlığınızı nasıl değerlendirirsiniz?",
                [("1", "Mükemmel"), ("2", "Çok iyi"), ("3", "İyi"), ("4", "Orta"), ("5", "Kötü")]),
    "HighBP": ("Bir sağlık çalışanı size yüksek tansiyonunuz olduğunu söyledi mi?", EVET_HAYIR),
    "HighChol": ("Bir sağlık çalışanı size yüksek kolesterolünüz olduğunu söyledi mi?", EVET_HAYIR),
    "HeartDiseaseorAttack": ("Kalp krizi geçirdiniz mi veya kalp damar hastalığınız var mı?", EVET_HAYIR),
    "DiffWalk": ("Yürürken veya merdiven çıkarken ciddi güçlük yaşıyor musunuz?", EVET_HAYIR),
    "Stroke": ("Hiç felç (inme) geçirdiniz mi?", EVET_HAYIR),
    "PhysActivity": ("Son 30 günde işiniz dışında fiziksel aktivite yaptınız mı?", EVET_HAYIR),
}
KISA_AD = {
    "HighBP": "Yüksek tansiyon", "HighChol": "Yüksek kolesterol", "BMI": "Vücut kitle indeksi", "Age": "Yaş",
    "GenHlth": "Genel sağlık", "DiffWalk": "Yürüme güçlüğü", "HeartDiseaseorAttack": "Kalp hastalığı",
    "Stroke": "Felç", "PhysActivity": "Fiziksel aktivite", "Sex": "Cinsiyet",
}

_kayit = joblib.load(Path(__file__).parent / "tarama_model.joblib")
MODELLER, ADIMLAR = _kayit["modeller"], _kayit["adim"]      # ADIMLAR[k]: k soru cevaplanınca kullanılan bilgiler
ESIK, ALT, UST = _kayit["esik"], _kayit["alt"], _kayit["ust"]
SIRA = ADIMLAR[-1][len(ADIMLAR[0]):]                         # tek tek sorulan soruların sırası
assert list(SIRA) == list(SORULAR)
EN_COK_SORU = 3 + len(SIRA)                                  # yaş, cinsiyet, boy-kilo + 7 soru = 10
_aciklayicilar = [shap.TreeExplainer(m) for m in MODELLER]


def yas_grubu(yas):
    """Veri setinde yaş 13 gruba ayrılmış: 1 = 18-24, 2 = 25-29, ..., 13 = 80 ve üstü."""
    return 1 if yas < 25 else min(13, (yas - 25) // 5 + 2)


def temel_bilgileri_kontrol_et(form):
    """Yaş, boy, kilo ve cinsiyeti kontrol eder. (cevaplar, hatalar) döndürür."""
    cevaplar, hatalar = {}, {}
    for ad, _, _, en_az, en_cok in SAYILAR:
        try:
            sayi = float(form.get(ad, "").strip().replace(",", "."))
        except ValueError:
            hatalar[ad] = "Lütfen bir sayı yazın."
            continue
        if not en_az <= sayi <= en_cok:
            hatalar[ad] = f"{en_az} ile {en_cok} arasında olmalı."
        elif ad == "yas" and sayi != int(sayi):
            hatalar[ad] = "Tam sayı yazın."
        else:
            cevaplar[ad] = int(sayi) if ad == "yas" else sayi
    if form.get("Sex") in ("0", "1"):
        cevaplar["Sex"] = int(form["Sex"])
    else:
        hatalar["Sex"] = "Bir seçenek işaretleyin."
    if not hatalar:
        cevaplar["BMI"] = round(cevaplar["kilo"] / (cevaplar["boy"] / 100) ** 2, 1)
        if not 12 <= cevaplar["BMI"] <= 98:      # modelin eğitildiği aralık
            hatalar["kilo"] = "Boy ve kilo birbiriyle uyuşmuyor, kontrol edin."
    return cevaplar, hatalar


def tara(cevaplar, kac_soru=len(SIRA)):
    """İlk `kac_soru` soruyu bilen modelle riski ve her cevabın etkisini hesaplar."""
    bilgiler = ADIMLAR[kac_soru]
    satir = {**cevaplar, "Age": yas_grubu(cevaplar["yas"]), "BMI": round(cevaplar["BMI"])}
    kisi = pd.DataFrame([satir])[bilgiler]
    risk = float(MODELLER[kac_soru].predict_proba(kisi)[0, 1])
    etkiler = np.asarray(_aciklayicilar[kac_soru].shap_values(kisi)).reshape(-1)
    liste = [{"ad": KISA_AD[s], "etki": float(e)} for s, e in zip(bilgiler, etkiler)]
    liste.sort(key=lambda x: abs(x["etki"]), reverse=True)
    return {"risk": risk, "riskli": risk >= ESIK, "etkiler": liste, "soru_sayisi": 3 + kac_soru}


def ilerle(form):
    """Gelen cevaplara bakıp ya sıradaki soruyu ya da sonucu verir.

    Döndürür: (cevaplar, hatalar, sıradaki soru, sonuç). Sıradaki soru ile sonuçtan biri None'dır.
    Formda daha sonraki soruların cevapları olsa bile sonuç netleştiği yerde durulur.
    """
    cevaplar, hatalar = temel_bilgileri_kontrol_et(form)
    if hatalar:
        return cevaplar, hatalar, None, None
    for k, ad in enumerate(SIRA):
        if k >= 1:
            sonuc = tara(cevaplar, k)
            if sonuc["risk"] < ALT or sonuc["risk"] >= UST:     # sonuç netleşti
                return cevaplar, {}, None, sonuc
        deger = form.get(ad)
        gecerli = [d for d, _ in SORULAR[ad][1]]
        if deger is None:                                         # henüz sorulmadı
            if form.get("soru") == ad:
                hatalar[ad] = "Bir seçenek işaretleyin."
            return cevaplar, hatalar, ad, None
        if deger not in gecerli:
            return cevaplar, {ad: "Bir seçenek işaretleyin."}, ad, None
        cevaplar[ad] = int(deger)
    return cevaplar, {}, None, tara(cevaplar)


def cevaplari_kontrol_et(form):
    """Bütün cevaplar bir arada verildiğinde (testler ve performans ölçümü için) kullanılır."""
    cevaplar, hatalar, soru, _ = ilerle(form)
    if soru and not hatalar:
        hatalar[soru] = "Bu soru cevaplanmadı."
    return cevaplar, hatalar
