"""
Sistem Pakar Deteksi Risiko Penipuan Online
Metode : Forward Chaining + Certainty Factor (CF)
Author : Lovable Generator

Cara kerja:
- Pengguna memilih gejala-gejala yang teramati dan derajat keyakinannya (CF user).
- Setiap gejala memiliki CF pakar terhadap hipotesis tertentu.
- CF gabungan tiap gejala = CF_user * CF_pakar.
- Beberapa gejala dikombinasikan dengan rumus:
    CFcombine(a,b) = a + b*(1-a)        jika keduanya >= 0
                   = a + b*(1+a)        jika keduanya <  0
                   = (a+b)/(1-min(|a|,|b|))   jika berbeda tanda
- Hipotesis dengan CF tertinggi menjadi kesimpulan.
"""

from flask import Flask, render_template, request

app = Flask(__name__)

# ---------- Basis Pengetahuan ----------
HYPOTHESES = {
    "H1": "Penipuan Phishing (pencurian kredensial)",
    "H2": "Penipuan Belanja Online (toko/produk palsu)",
    "H3": "Penipuan Investasi / Skema Ponzi",
    "H4": "Penipuan Social Engineering (rekayasa sosial)",
}

# Daftar gejala (kode, deskripsi, pertanyaan)
SYMPTOMS = [
    ("G01", "Link mencurigakan / domain mirip resmi",
            "Apakah Anda menerima link yang tampak mirip situs resmi tetapi domainnya aneh?"),
    ("G02", "Permintaan kode OTP / password",
            "Apakah pihak tersebut meminta kode OTP, password, atau PIN Anda?"),
    ("G03", "Email/SMS minta login ulang akun",
            "Apakah ada email/SMS yang meminta Anda login ulang atau verifikasi akun?"),
    ("G04", "Harga jauh di bawah pasaran",
            "Apakah harga produk yang ditawarkan jauh lebih murah dari harga pasaran?"),
    ("G05", "Penjual menolak rekber / COD",
            "Apakah penjual menolak menggunakan rekening bersama / marketplace resmi?"),
    ("G06", "Akun penjual baru & sedikit ulasan",
            "Apakah akun penjual terlihat baru dengan sedikit/tanpa ulasan?"),
    ("G07", "Janji keuntungan tetap & tinggi",
            "Apakah ditawarkan keuntungan tetap yang tinggi (mis. 10%/bulan) tanpa risiko?"),
    ("G08", "Skema ajak teman / referral berjenjang",
            "Apakah skema mengandalkan perekrutan member baru untuk dapat untung?"),
    ("G09", "Tekanan untuk segera transfer",
            "Apakah Anda ditekan agar segera transfer / mengambil keputusan?"),
    ("G10", "Mengaku pihak resmi (bank/kurir/polisi)",
            "Apakah pelaku mengaku sebagai pegawai bank, kurir, atau aparat?"),
    ("G11", "Mengirim file APK / aplikasi tidak resmi",
            "Apakah Anda diminta menginstal file APK atau aplikasi dari luar Play Store?"),
    ("G12", "Meminta data pribadi (KTP, foto selfie)",
            "Apakah diminta data pribadi seperti KTP atau foto selfie memegang KTP?"),
]

# Aturan: (gejala) -> {hipotesis: CF_pakar}
RULES = {
    "G01": {"H1": 0.9, "H4": 0.4},
    "G02": {"H1": 0.95, "H4": 0.7},
    "G03": {"H1": 0.85},
    "G04": {"H2": 0.9},
    "G05": {"H2": 0.85},
    "G06": {"H2": 0.7},
    "G07": {"H3": 0.95},
    "G08": {"H3": 0.85},
    "G09": {"H4": 0.7, "H2": 0.4, "H3": 0.4},
    "G10": {"H4": 0.9, "H1": 0.5},
    "G11": {"H1": 0.8, "H4": 0.6},
    "G12": {"H1": 0.7, "H2": 0.5, "H4": 0.5},
}

CF_USER_CHOICES = [
    ("0.0",  "Tidak"),
    ("0.2",  "Mungkin (sedikit)"),
    ("0.4",  "Cukup yakin"),
    ("0.6",  "Yakin"),
    ("0.8",  "Sangat yakin"),
    ("1.0",  "Pasti"),
]

# ---------- Fungsi Inference ----------
def cf_combine(a, b):
    if a >= 0 and b >= 0:
        return a + b * (1 - a)
    if a < 0 and b < 0:
        return a + b * (1 + a)
    return (a + b) / (1 - min(abs(a), abs(b)))

def kategori(cf):
    if cf < 0.2:  return ("Sangat Rendah", "very-low")
    if cf < 0.4:  return ("Rendah", "low")
    if cf < 0.6:  return ("Sedang", "medium")
    if cf < 0.8:  return ("Tinggi", "high")
    return ("Sangat Tinggi", "very-high")

def saran(cf):
    if cf < 0.4:
        return "Risiko penipuan rendah, tetap berhati-hati dan verifikasi sumber informasi."
    if cf < 0.6:
        return "Indikasi penipuan cukup berarti — verifikasi melalui kanal resmi sebelum bertindak."
    if cf < 0.8:
        return "Risiko tinggi! Hentikan transaksi/komunikasi dan laporkan ke pihak berwenang."
    return "Sangat berisiko penipuan! JANGAN transfer/kirim data. Blokir & laporkan segera."

def inference(user_inputs):
    """user_inputs: dict {kode_gejala: cf_user}"""
    contributions = {h: [] for h in HYPOTHESES}  # untuk trace
    cf_h = {h: 0.0 for h in HYPOTHESES}

    for kode, cf_user in user_inputs.items():
        if cf_user <= 0:
            continue
        rule = RULES.get(kode, {})
        for h, cf_pakar in rule.items():
            cf = cf_user * cf_pakar
            contributions[h].append({
                "kode": kode, "cf_user": cf_user,
                "cf_pakar": cf_pakar, "cf": round(cf, 3)
            })
            cf_h[h] = cf_combine(cf_h[h], cf)

    ranked = sorted(cf_h.items(), key=lambda x: -x[1])
    return cf_h, ranked, contributions

@app.route("/", methods=["GET", "POST"])
def index():
    result = None
    if request.method == "POST":
        user_inputs = {}
        for kode, _, _ in SYMPTOMS:
            val = request.form.get(kode, "0.0")
            try:
                user_inputs[kode] = float(val)
            except ValueError:
                user_inputs[kode] = 0.0

        cf_h, ranked, contributions = inference(user_inputs)
        top_code, top_cf = ranked[0]
        kat, kelas = kategori(top_cf)

        # gejala yang dipilih (cf>0)
        gejala_terpilih = []
        for kode, desc, _ in SYMPTOMS:
            if user_inputs[kode] > 0:
                gejala_terpilih.append({"kode": kode, "desc": desc, "cf": user_inputs[kode]})

        result = {
            "ranked": [{"kode": k, "nama": HYPOTHESES[k], "cf": round(v, 3)} for k, v in ranked],
            "top": {"kode": top_code, "nama": HYPOTHESES[top_code],
                    "cf": round(top_cf, 3), "kategori": kat, "kelas": kelas,
                    "saran": saran(top_cf)},
            "contributions": {
                k: contributions[k] for k, v in ranked if contributions[k]
            },
            "gejala_terpilih": gejala_terpilih,
            "user_inputs": user_inputs,
        }
    return render_template("index.html",
                           symptoms=SYMPTOMS,
                           cf_choices=CF_USER_CHOICES,
                           hypotheses=HYPOTHESES,
                           result=result)

@app.route("/about")
def about():
    return render_template("about.html",
                           symptoms=SYMPTOMS, hypotheses=HYPOTHESES, rules=RULES)

if __name__ == "__main__":
    app.run(debug=True, port=5001)
