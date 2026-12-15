"""Model ile ilgili her şey burada: değerleri kontrol et, tahmin yap, nedenini açıkla."""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap

# Formdaki alanlar: (sütun adı, ekranda görünen ad, birim, en az, en çok, zorunlu mu)
ALANLAR = [
    ("Glucose", "Kan şekeri (glikoz testinin 2. saati)", "mg/dL", 40, 400, True),
    ("BMI", "Vücut kitle indeksi", "kg/m²", 10, 80, True),
    ("Age", "Yaş", "yıl", 21, 100, True),
    ("BloodPressure", "Küçük tansiyon (diyastolik)", "mm Hg", 20, 150, False),
    ("Insulin", "İnsülin (2. saat)", "µU/mL", 5, 900, False),
    ("SkinThickness", "Deri kıvrım kalınlığı", "mm", 5, 100, False),
    ("Pregnancies", "Gebelik sayısı", "adet", 0, 20, False),
    ("DiabetesPedigreeFunction", "Soy geçmişi skoru", "puan", 0.05, 2.5, False),
]
KISA_AD = {
    "Glucose": "Kan şekeri", "BMI": "Vücut kitle indeksi", "Age": "Yaş",
    "BloodPressure": "Tansiyon", "Insulin": "İnsülin", "SkinThickness": "Deri kalınlığı",
    "Pregnancies": "Gebelik sayısı", "DiabetesPedigreeFunction": "Soy geçmişi",
}

# Model bir kez yüklenir, her tahminde tekrar kullanılır
_kayit = joblib.load(Path(__file__).parent / "diyabet_model.joblib")
MODEL, RF, ESIK, SUTUNLAR = (_kayit[k] for k in ("model", "rf", "esik", "sutunlar"))
_aciklayici = shap.TreeExplainer(RF[-1])


def degerleri_kontrol_et(form):
    """Formdan gelen yazıları sayıya çevirir. (değerler, hatalar) döndürür."""
    degerler, hatalar = {}, {}
    for sutun, ad, birim, en_az, en_cok, zorunlu in ALANLAR:
        yazi = form.get(sutun, "").strip().replace(",", ".")
        if not yazi:
            degerler[sutun] = None          # boş bırakılan ölçüm, medyanla doldurulacak
            if zorunlu:
                hatalar[sutun] = "Bu alan zorunlu."
            continue
        try:
            sayi = float(yazi)
        except ValueError:
            hatalar[sutun] = "Lütfen bir sayı yazın."
            continue
        if not en_az <= sayi <= en_cok:     # "nan" ve "inf" de burada elenir
            hatalar[sutun] = f"{en_az} ile {en_cok} arasında olmalı."
        elif sutun in ("Age", "Pregnancies") and sayi != int(sayi):
            hatalar[sutun] = "Tam sayı yazın."
        else:
            degerler[sutun] = sayi
    return degerler, hatalar


def tahmin_et(degerler):
    """Risk yüzdesini ve her ölçümün etkisini hesaplar."""
    kisi = pd.DataFrame([degerler], columns=SUTUNLAR).astype(float)
    risk = float(MODEL.predict_proba(kisi)[0, 1])

    shap_degeri = np.asarray(_aciklayici.shap_values(RF[:2].transform(kisi)))
    etkiler = shap_degeri.reshape(len(SUTUNLAR), 2)[:, 1]   # 1 = diyabetli sınıfı

    # Sadece kullanıcının girdiği ölçümleri göster, en etkiliden başla
    liste = [{"ad": KISA_AD[s], "etki": float(e)} for s, e in zip(SUTUNLAR, etkiler)
             if degerler.get(s) is not None]
    liste.sort(key=lambda x: abs(x["etki"]), reverse=True)
    return {"risk": risk, "riskli": risk >= ESIK, "etkiler": liste}
