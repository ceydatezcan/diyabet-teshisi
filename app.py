"""Web uygulaması: hangi adrese girilince hangi sayfa açılacak."""
import re
import secrets
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, session, url_for

import tarama as tr
import veritabani as vt
from tahmin import ALANLAR, ESIK, degerleri_kontrol_et, tahmin_et

MODEL_ADI = "Kalibre edilmiş Random Forest"
TARAMA_MODELI = "Gradient Boosting, uyarlanabilir sorular (ön tarama)"

app = Flask(__name__)
app.config.update(
    SECRET_KEY=secrets.token_hex(32),
    SESSION_COOKIE_SAMESITE="Lax",
    VERITABANI=str(Path(__file__).parent / "tahminler.db"),
)
vt.kur(app.config["VERITABANI"])


@app.before_request
def formu_dogrula():
    """Form gerçekten bizim sayfamızdan mı gönderildi? (CSRF koruması)"""
    session.setdefault("anahtar", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("anahtar") != session["anahtar"]:
        abort(400, "Sayfanın süresi doldu. Geri dönüp sayfayı yenileyin ve tekrar deneyin.")


@app.template_filter("tarih")
def tarih(yazi):
    return datetime.fromisoformat(yazi).strftime("%d.%m.%Y %H:%M")


@app.template_filter("yuzde")
def yuzde(risk):
    """0.806 -> %81. Çok küçük riskler %0 görünmesin diye ayrıca yazılır."""
    return "%1'den az" if risk < 0.01 else f"%{round(risk * 100)}"


def kodu_al(hatalar):
    kod = request.form.get("kod", "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9-]{0,12}", kod):
        hatalar["kod"] = "En çok 12 karakter; harf (İngilizce), rakam ve tire kullanın."
    return kod


def olcume_uygun(tarama):
    """Ölçüm modeli sadece 21 yaş ve üstü kadınların verisiyle eğitildi."""
    return tarama["Sex"] == 0 and tarama["yas"] >= 21


@app.get("/")
def ana_sayfa():
    return render_template("ana.html")


# ---- 1. aşama: ön tarama ----
@app.route("/tarama", methods=["GET", "POST"])
def tarama():
    """Önce temel bilgiler, sonra sonuç netleşene kadar her sayfada bir soru."""
    if request.method == "GET":
        return render_template("tarama.html", tr=tr, form={}, hatalar={}, soru=None)
    cevaplar, hatalar, soru, sonuc = tr.ilerle(request.form)
    kod = kodu_al(hatalar)
    if hatalar or soru:
        if "kod" in hatalar:          # kod ilk sayfada yazılır, oraya dönülür
            soru = None
        return render_template("tarama.html", tr=tr, form=request.form, hatalar=hatalar, soru=soru,
                               sira=list(tr.SIRA).index(soru) + 4 if soru else None), 400 if hatalar else 200
    yeni_id = vt.tarama_kaydet(app.config["VERITABANI"], kod, cevaplar, sonuc, TARAMA_MODELI, tr.ESIK)
    return redirect(url_for("tarama_sonucu", tarama_id=yeni_id), 303)


@app.get("/tarama/<int:tarama_id>")
def tarama_sonucu(tarama_id):
    kayit = vt.tarama_getir(app.config["VERITABANI"], tarama_id)
    if kayit is None:
        abort(404, "Bu numarada bir tahmin yok.")
    return render_template("tarama_sonuc.html", sonuc=kayit, uygun=olcume_uygun(kayit))


# ---- 2. aşama: ölçümlerle değerlendirme ----
@app.get("/olcum")
def form():
    """Ön taramadan gelindiyse yaş, vücut kitle indeksi ve kod hazır doldurulur."""
    onceki = vt.tarama_getir(app.config["VERITABANI"], request.args.get("tarama", 0, type=int))
    dolu = {}
    if onceki and olcume_uygun(onceki):
        dolu = {"Age": onceki["yas"], "BMI": onceki["BMI"], "kod": onceki["kod"], "tarama_id": onceki["id"]}
    return render_template("form.html", alanlar=ALANLAR, form=dolu, hatalar={})


@app.post("/tahmin")
def tahmin():
    degerler, hatalar = degerleri_kontrol_et(request.form)
    kod = kodu_al(hatalar)
    if hatalar:
        return render_template("form.html", alanlar=ALANLAR, form=request.form, hatalar=hatalar), 400
    onceki = vt.tarama_getir(app.config["VERITABANI"], request.form.get("tarama_id", 0, type=int))
    yeni_id = vt.kaydet(app.config["VERITABANI"], kod, degerler, tahmin_et(degerler), MODEL_ADI, ESIK,
                        tarama_id=onceki["id"] if onceki else None)
    return redirect(url_for("sonuc", tahmin_id=yeni_id), 303)


@app.get("/sonuc/<int:tahmin_id>")
def sonuc(tahmin_id):
    kayit = vt.getir(app.config["VERITABANI"], tahmin_id)
    if kayit is None:
        abort(404, "Bu numarada bir tahmin yok.")
    return render_template("sonuc.html", sonuc=kayit)


# ---- Geçmiş ----
@app.get("/gecmis")
def gecmis():
    aranan = request.args.get("kod", "").strip().upper()
    yol = app.config["VERITABANI"]
    return render_template("gecmis.html", taramalar=vt.tarama_listele(yol, aranan),
                           kayitlar=vt.listele(yol, aranan), aranan=aranan)


@app.post("/sil/<int:tahmin_id>")
def sil(tahmin_id):
    if not vt.sil(app.config["VERITABANI"], tahmin_id):
        abort(404, "Bu numarada bir tahmin yok.")
    return redirect(url_for("gecmis"), 303)


@app.post("/tarama/sil/<int:tarama_id>")
def tarama_sil(tarama_id):
    if not vt.tarama_sil(app.config["VERITABANI"], tarama_id):
        abort(404, "Bu numarada bir tahmin yok.")
    return redirect(url_for("gecmis"), 303)


@app.errorhandler(400)
@app.errorhandler(404)
def hata(e):
    mesaj = e.description if e.code == 400 or "tahmin" in e.description else "Böyle bir sayfa yok."
    return render_template("hata.html", mesaj=mesaj), e.code


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
