# Makine Öğrenmesiyle Diyabet Teşhisi ve Risk Tahmini

Sakarya Üniversitesi Bilgisayar Mühendisliği, BSM401 Tasarım Çalışması

Hazırlayan: Ceyda Tezcan | Danışman: Prof. Dr. Nejat Yumuşak

## Amaç
Diyabet riskini iki adımda değerlendirmek. Sistem tanı koymaz, riskli kişiyi kan testine ve hekime yönlendirir.

1. **Ön tarama:** Kan testi gerektirmeyen, kişiye göre değişen sorular (en çok 10, ortalama 5,7). Sonuç netleşince sorular biter.
2. **Ölçümlerle değerlendirme:** Test sonucu olan, 21 yaş ve üstü kadınlar için

## Veri setleri
- **CDC Diabetes Health Indicators:** 253.680 kişi (ön tarama modeli)
- **Pima Indians Diabetes:** 768 kişi (ölçüm modeli)

## Test sonuçları
| Model | Karar eşiği | Duyarlılık | Kesinlik | Doğruluk | ROC-AUC |
|---|---|---|---|---|---|
| Ön tarama, 10 soru (Gradient Boosting) | 0,13 | 0,808 | 0,293 | 0,701 | 0,822 |
| Ön tarama, uyarlanabilir (ortalama 5,7 soru) | 0,13 | 0,807 | 0,292 | 0,701 | - |
| Ölçüm (Random Forest) | 0,33 | 0,815 | 0,579 | 0,727 | 0,816 |

## Dosyalar
- `diyabet_teshisi.ipynb`: Pima deneyleri
- `cdc_on_tarama.ipynb`: CDC deneyleri
- `soru_azaltma.ipynb`: soru sayısının azaltılması ve uyarlanabilir tarama
- `app.py`, `tarama.py`, `tahmin.py`, `veritabani.py`: web uygulaması
- `test_uygulama.py`, `performans.py`: testler ve süre ölçümü

## Çalıştırma (Python 3.13)
1. `py -3.13 -m venv ortam`
2. `ortam\Scripts\activate`
3. `pip install -r requirements.txt`
4. `python app.py` ve tarayıcıda http://127.0.0.1:5000

Testler: `python -m pytest -q` (45 test)

## Sınırlılıklar
Modeller Türkiye verisiyle sınanmamıştır. Ön tarama modeli 45 yaş altındaki riskli kişilerin yarısından fazlasını kaçırmaktadır.

## Araçlar
Python, Pandas, Scikit-learn, imbalanced-learn, XGBoost, SHAP, FLAML, Matplotlib, Seaborn, Flask, SQLite, pytest, Google Colab
