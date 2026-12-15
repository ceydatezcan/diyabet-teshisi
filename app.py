"""Web uygulaması: hangi adrese girilince hangi sayfa açılacak."""
import re
import secrets
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, session, url_for

import veritabani as vt
from tahmin import ALANLAR, ESIK, degerleri_kontrol_et, tahmin_et

MODEL_ADI = "Kalibre edilmiş Random Forest"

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


@app.get("/")
def form():
    return render_template("form.html", alanlar=ALANLAR, form={}, hatalar={})


@app.post("/tahmin")
def tahmin():
    degerler, hatalar = degerleri_kontrol_et(request.form)
    kod = request.form.get("kod", "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9-]{0,12}", kod):
        hatalar["kod"] = "En çok 12 karakter; harf (İngilizce), rakam ve tire kullanın."
    if hatalar:
        return render_template("form.html", alanlar=ALANLAR, form=request.form, hatalar=hatalar), 400
    yeni_id = vt.kaydet(app.config["VERITABANI"], kod, degerler, tahmin_et(degerler), MODEL_ADI, ESIK)
    return redirect(url_for("sonuc", tahmin_id=yeni_id), 303)


@app.get("/sonuc/<int:tahmin_id>")
def sonuc(tahmin_id):
    kayit = vt.getir(app.config["VERITABANI"], tahmin_id)
    if kayit is None:
        abort(404, "Bu numarada bir tahmin yok.")
    return render_template("sonuc.html", sonuc=kayit)


@app.get("/gecmis")
def gecmis():
    aranan = request.args.get("kod", "").strip().upper()
    return render_template("gecmis.html", kayitlar=vt.listele(app.config["VERITABANI"], aranan), aranan=aranan)


@app.post("/sil/<int:tahmin_id>")
def sil(tahmin_id):
    if not vt.sil(app.config["VERITABANI"], tahmin_id):
        abort(404, "Bu numarada bir tahmin yok.")
    return redirect(url_for("gecmis"), 303)


@app.errorhandler(400)
@app.errorhandler(404)
def hata(e):
    mesaj = e.description if e.code == 400 or "tahmin" in e.description else "Böyle bir sayfa yok."
    return render_template("hata.html", mesaj=mesaj), e.code


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
