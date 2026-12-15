# Makine Öğrenmesiyle Diyabet Teşhisi ve Risk Tahmini



Sakarya Üniversitesi Bilgisayar Mühendisliği, BSM401 Tasarım Çalışması

Hazırlayan: Ceyda Tezcan



## Amaç

Kişinin sağlık ölçümlerinden diyabet riskini tahmin etmek. Sistem tanı koymaz, ön değerlendirme sunar.



## Veri seti

Pima Indians Diabetes: 768 kişi, 8 ölçüm, 1 sonuç (diyabetli / sağlıklı)



## Yapılanlar
- [x] Veri analizi ve grafikler
- [x] İlk model (Lojistik Regresyon)
- [x] Eksik veri yöntemlerinin karşılaştırılması
- [x] Sınıf dengeleme (SMOTE)
- [x] Veri sızıntısı deneyi
- [x] 7 modelin karşılaştırılması ve ayarları
- [x] Kalibrasyon ve karar eşiği
- [x] Kararların açıklanması (SHAP)
- [x] Web uygulaması ve veritabanı
- [x] Testler ve performans ölçümü

## Çalıştırma (Python 3.13)
1. `py -3.13 -m venv ortam`
2. `ortam\Scripts\activate`
3. `pip install -r requirements.txt`
4. `python app.py` ve tarayıcıda http://127.0.0.1:5000


## Araçlar

Python, Pandas, Scikit-learn, imbalanced-learn, XGBoost, Matplotlib, Seaborn, Google Colab, Flask, SQLite, SHAP, pytest

