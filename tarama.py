"""Ön tarama: kan testi istemeyen 10 soruyla diyabet / prediyabet riskini tahmin eder."""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap

EVET_HAYIR = [("1", "Evet"), ("0", "Hayır")]

# Sayı yazılan sorular: (ad, soru, birim, en az, en çok)
SAYILAR = [
    ("yas", "Yaşınız", "yıl", 18, 110),
    ("boy", "Boyunuz", "cm", 120, 220),
    ("kilo", "Kilonuz", "kg", 30, 250),
]
# Seçmeli sorular: (modeldeki sütun adı, soru, seçenekler)
SECMELI = [
    ("Sex", "Cinsiyetiniz", [("0", "Kadın"), ("1", "Erkek")]),
    ("GenHlth", "Genel sağlığınızı nasıl değerlendirirsiniz?",
     [("1", "Mükemmel"), ("2", "Çok iyi"), ("3", "İyi"), ("4", "Orta"), ("5", "Kötü")]),
    ("HighBP", "Bir sağlık çalışanı size yüksek tansiyonunuz olduğunu söyledi mi?", EVET_HAYIR),
    ("HighChol", "Bir sağlık çalışanı size yüksek kolesterolünüz olduğunu söyledi mi?", EVET_HAYIR),
    ("HeartDiseaseorAttack", "Kalp krizi geçirdiniz mi veya kalp damar hastalığınız var mı?", EVET_HAYIR),
    ("Stroke", "Hiç felç (inme) geçirdiniz mi?", EVET_HAYIR),
    ("DiffWalk", "Yürürken veya merdiven çıkarken ciddi güçlük yaşıyor musunuz?", EVET_HAYIR),
    ("PhysActivity", "Son 30 günde işiniz dışında fiziksel aktivite yaptınız mı?", EVET_HAYIR),
]
KISA_AD = {
    "HighBP": "Yüksek tansiyon", "HighChol": "Yüksek kolesterol", "BMI": "Vücut kitle indeksi", "Age": "Yaş",
    "GenHlth": "Genel sağlık", "DiffWalk": "Yürüme güçlüğü", "HeartDiseaseorAttack": "Kalp hastalığı",
    "Stroke": "Felç", "PhysActivity": "Fiziksel aktivite", "Sex": "Cinsiyet",
}

_kayit = joblib.load(Path(__file__).parent / "tarama_model.joblib")
MODEL, ESIK, SORULAR = _kayit["model"], _kayit["esik"], _kayit["sorular"]
_aciklayici = shap.TreeExplainer(MODEL)


def yas_grubu(yas):
    """Veri setinde yaş 13 gruba ayrılmış: 1 = 18-24, 2 = 25-29, ..., 13 = 80 ve üstü."""
    return 1 if yas < 25 else min(13, (yas - 25) // 5 + 2)


def cevaplari_kontrol_et(form):
    """Formdaki cevapları sayıya çevirir. (cevaplar, hatalar) döndürür."""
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
    for ad, _, secenekler in SECMELI:
        if form.get(ad) in [deger for deger, _ in secenekler]:
            cevaplar[ad] = int(form[ad])
        else:
            hatalar[ad] = "Bir seçenek işaretleyin."
    if not hatalar:
        cevaplar["BMI"] = round(cevaplar["kilo"] / (cevaplar["boy"] / 100) ** 2, 1)
        if not 12 <= cevaplar["BMI"] <= 98:      # modelin eğitildiği aralık
            hatalar["kilo"] = "Boy ve kilo birbiriyle uyuşmuyor, kontrol edin."
    return cevaplar, hatalar


def tara(cevaplar):
    """Riski ve her cevabın etkisini hesaplar."""
    satir = {**cevaplar, "Age": yas_grubu(cevaplar["yas"]), "BMI": round(cevaplar["BMI"])}
    kisi = pd.DataFrame([satir])[SORULAR]
    risk = float(MODEL.predict_proba(kisi)[0, 1])
    etkiler = np.asarray(_aciklayici.shap_values(kisi)).reshape(-1)
    liste = [{"ad": KISA_AD[s], "etki": float(e)} for s, e in zip(SORULAR, etkiler)]
    liste.sort(key=lambda x: abs(x["etki"]), reverse=True)
    return {"risk": risk, "riskli": risk >= ESIK, "etkiler": liste}
