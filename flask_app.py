"""KantongPlan - Sistem rekomendasi perencanaan uang bulanan mahasiswa."""
import math
from flask import Flask, request, render_template_string

app = Flask(__name__)

HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"]
# proporsi default (persen dari uang bulanan)
PROP = {"kos":   {"makan": .40, "kos": .25, "kuliah": .07, "lain": .08},
        "rumah": {"makan": .35, "kos": .05, "kuliah": .10, "lain": .15}}


def rp(x):
    return "Rp " + f"{x:,.0f}".replace(",", ".")


def angka(nama, default):
    """Ambil angka dari form; kalau kosong/salah pakai default."""
    try:
        return float(request.form.get(nama, "").strip())
    except ValueError:
        return default


def regresi(y):
    """Regresi linear sederhana y = a + b*x, return prediksi bulan berikutnya."""
    n = len(y)
    x = list(range(n))
    mx, my = sum(x) / n, sum(y) / n
    b = sum((x[i] - mx) * (y[i] - my) for i in range(n)) / sum((xi - mx) ** 2 for xi in x)
    a = my - b * mx
    return b, a + b * n


def buat_pie(items):
    """Pie chart SVG tanpa library. items = [(nama, nilai, warna)]."""
    total = sum(v for _, v, _ in items)
    if total <= 0:
        return ""
    ang, svg = -math.pi / 2, '<svg viewBox="-1.1 -1.1 2.2 2.2" width="220" class="tuing" style="display:block;margin:auto">'
    for _, v, c in items:
        if v <= 0:
            continue
        f = v / total
        if f > 0.9999:
            svg += f'<circle r="1" fill="{c}"/>'
            continue
        a2 = ang + f * 2 * math.pi
        besar = 1 if f > .5 else 0
        svg += (f'<path d="M0 0 L{math.cos(ang)} {math.sin(ang)} A1 1 0 {besar} 1 '
                f'{math.cos(a2)} {math.sin(a2)}Z" fill="{c}" stroke="#fff" stroke-width=".03"/>')
        ang = a2
    svg += "</svg>"
    legend = "".join(f'<div><span class="dot" style="background:{c}"></span>{n}: <b>{rp(v)}</b> '
                     f'({round(v / total * 100)}%)</div>' for n, v, c in items if v > 0)
    return svg + f'<div class="legend">{legend}</div>'


def hitung():
    uang = angka("uang", 1_500_000)
    harga = angka("harga", 10_000)
    dp = angka("darurat", 10) / 100
    p = PROP[request.form.get("tinggal", "kos")]
    # kolom kosong -> otomatis dari proporsi
    C = {k: angka("c_" + k, round(uang * p[k], -3)) for k in p}
    wajib, darurat = sum(C.values()), dp * uang
    sisa = uang - wajib
    dana_ojol = max(0, sisa - darurat)

    kuliah = request.form.getlist("kuliah")
    malam = set(request.form.getlist("malam")) & set(kuliah)
    pagi = set(request.form.getlist("pagi")) & set(kuliah)
    padat = set(request.form.getlist("padat")) & set(kuliah)

    # perjalanan + skor prioritas
    trip = []
    for i, h in enumerate(HARI):
        if h not in kuliah:
            continue
        tp = 2 if h in padat else 0
        trip.append({"hari": h, "arah": "berangkat", "skor": (2 if h in pagi else 0) + tp, "u": i * 2})
        trip.append({"hari": h, "arah": "pulang", "skor": (3 if h in malam else 1) + tp, "u": i * 2 + 1})
    trip.sort(key=lambda t: (-t["skor"], t["u"]))

    kuota = min(int(dana_ojol // harga), len(trip) * 4)
    per_minggu, ekstra = kuota // 4, kuota % 4
    jadwal = trip[:per_minggu]
    kandidat = trip[per_minggu] if ekstra and per_minggu < len(trip) else None
    tabung = max(0, dana_ojol - kuota * harga)
    status = "Defisit" if sisa < 0 else ("Waspada" if sisa < .2 * uang else "Aman")

    # prediksi regresi linear
    pred = kuota_pred = None
    try:
        y = [float(s) for s in request.form.get("riwayat", "").split(",") if s.strip()]
        if len(y) >= 2:
            tren, pred = regresi(y)
            kuota_pred = min(int(max(0, uang - pred - darurat) // harga), len(trip) * 4)
    except ValueError:
        pass

    # saran yang mengelaborasikan hasil hitungan
    saran = []
    if status == "Defisit":
        terbesar = max(C, key=C.get)
        saran.append(f"Pengeluaran wajibmu {rp(wajib)} ({round(wajib / uang * 100)}% uang bulanan) melebihi "
                     f"uang yang ada sebesar {rp(-sisa)}. Mulai kurangi pos terbesar: {terbesar}.")
    elif status == "Waspada":
        saran.append(f"Sisa uangmu {rp(sisa)} ({round(sisa / uang * 100)}%), di bawah batas aman 20%. "
                     "Catat pengeluaran tiap minggu agar tidak habis sebelum akhir bulan.")
    else:
        saran.append(f"Sisa uangmu {rp(sisa)} ({round(sisa / uang * 100)}%), aman! Setelah dana darurat "
                     f"{rp(darurat)}, ada {rp(dana_ojol)} untuk transport.")
    if kuota == 0:
        saran.append("Dana transport belum cukup untuk ojol. Coba jalan kaki, angkutan umum, atau nebeng teman.")
    else:
        saran.append(f"Dengan {rp(harga)} per naik, dana {rp(dana_ojol)} cukup untuk {int(dana_ojol // harga)} "
                     f"perjalanan, kebutuhan maksimalmu {len(trip) * 4}. Dipakai {kuota}x, diprioritaskan "
                     "untuk pulang malam, berangkat pagi, dan hari padat.")
    if tabung > 0:
        saran.append(f"Ada {rp(tabung)} yang tidak terpakai. Sebaiknya ditabung.")
    if pred is not None:
        if pred > wajib:
            saran.append(f"Prediksi pengeluaran bulan depan ({rp(pred)}) lebih tinggi dari anggaran wajibmu "
                         f"({rp(wajib)}), selisih {rp(pred - wajib)}. Kuota ojol bisa turun dari {kuota}x "
                         f"menjadi {kuota_pred}x. Tekan pengeluaran dari sekarang.")
        else:
            saran.append(f"Prediksi pengeluaran bulan depan ({rp(pred)}) masih di bawah anggaran wajibmu "
                         f"({rp(wajib)}). Pertahankan kebiasaan ini.")

    warning = ""
    if wajib + darurat > uang:
        warning = (f"Total pos + dana darurat {rp(wajib + darurat)} melebihi uang bulananmu {rp(uang)} "
                   f"sebesar {rp(wajib + darurat - uang)}. Kurangi salah satu pos ya!")

    pie = buat_pie([("🍜 Makan", C["makan"], "#ff6fa5"), ("🏠 Kos", C["kos"], "#ffa6c9"),
                    ("📚 Kuliah", C["kuliah"], "#c58bff"), ("🎀 Lainnya", C["lain"], "#8ec5ff"),
                    ("🛟 Dana darurat", darurat, "#ffcf5c"), ("🛵 Dana ojol", dana_ojol, "#5fd3a5")])
    return {"kuota": kuota, "status": status, "jadwal": jadwal, "ekstra": ekstra, "kandidat": kandidat,
            "pie": pie, "saran": saran, "warning": warning, "pred": pred, "kuota_pred": kuota_pred,
            "C": C}


HTML = """
<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>KantongPlan</title>
<style>
:root{--p:#ff6fa5;--pd:#e0447f;--pl:#ffe3ee;--bg:#fff5f9;--tx:#4a2a3a}
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,sans-serif;background:var(--bg);color:var(--tx)}
.wrap{max-width:560px;margin:auto;padding:16px}
header{text-align:center}h1{margin:6px 0;color:var(--pd)}
.card{background:#fff;border-radius:20px;padding:16px;margin:14px 0;box-shadow:0 4px 14px #ff6fa533;border:2px solid var(--pl)}
.card h2{margin:0 0 10px;font-size:1.1rem;color:var(--pd)}
label{display:block;font-size:.85rem;margin:8px 0 2px}
input[type=text],input[type=number],select{width:100%;padding:10px;border:2px solid var(--pl);border-radius:12px;font-size:1rem}
.row{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.cb{display:inline-block;border:2px solid var(--pl);border-radius:999px;padding:5px 10px;margin:3px 2px;font-size:.85rem}
.cb input{margin-right:4px;accent-color:var(--p)}
.tuing{animation:tuing 2.4s infinite}
@keyframes tuing{0%,60%,100%{transform:translateY(0)}10%{transform:translateY(-14px) scale(1.08,.94)}20%{transform:translateY(0) scale(.94,1.08)}30%{transform:translateY(-6px)}40%{transform:translateY(0)}}
button{width:100%;background:var(--p);color:#fff;border:0;border-radius:16px;padding:12px;font-size:1rem;font-weight:700;margin-top:10px}
button:active{transform:scale(1.1,.9)}
.warn{background:#fff0c9;border:2px solid #ffc94a;border-radius:12px;padding:10px;margin:8px 0}
.big{text-align:center;font-size:2.4rem;color:var(--pd);font-weight:800}
.status{display:inline-block;border-radius:999px;padding:4px 14px;font-weight:700;color:#fff}
.Aman{background:#3cb878}.Waspada{background:#f0a020}.Defisit{background:#e04050}
.legend div{display:flex;align-items:center;gap:8px;font-size:.88rem;margin:3px 0}
.dot{width:14px;height:14px;border-radius:50%}
li{margin:5px 0;font-size:.92rem}small{color:#9a6a80}
</style></head><body><div class="wrap">
<header><h1><span class="tuing" style="display:inline-block">👛</span> KANTONGPLAN</h1>
<small>Sistem rekomendasi perencanaan uang bulanan mahasiswa</small></header>

<form method="post">
<div class="card"><h2>💰 1. Uang bulananmu</h2>
<label>Uang bulanan (Rp)</label>
<input type="number" name="uang" value="{{ f.get('uang','1500000') }}" min="0">
<div class="row">
 <div><label>Tempat tinggal</label><select name="tinggal">
  <option value="kos" {{ 'selected' if f.get('tinggal')=='kos' }}>Ngekos</option>
  <option value="rumah" {{ 'selected' if f.get('tinggal')=='rumah' }}>Di rumah</option></select></div>
 <div><label>Dana darurat (%)</label><input type="number" name="darurat" value="{{ f.get('darurat','10') }}"></div>
</div>
<small>Kosongkan pos di bawah = diisi otomatis. Isi angka kalau mau edit sendiri.</small>
<div class="row">
 <div><label>🍜 Makan</label><input type="number" name="c_makan" value="{{ f.get('c_makan','') }}" placeholder="otomatis"></div>
 <div><label>🏠 Kos</label><input type="number" name="c_kos" value="{{ f.get('c_kos','') }}" placeholder="otomatis"></div>
 <div><label>📚 Kuliah/buku</label><input type="number" name="c_kuliah" value="{{ f.get('c_kuliah','') }}" placeholder="otomatis"></div>
 <div><label>🎀 Lainnya</label><input type="number" name="c_lain" value="{{ f.get('c_lain','') }}" placeholder="otomatis"></div>
</div></div>

<div class="card"><h2>🛵 2. Jadwal kuliah</h2>
<label>Harga sekali naik ojol (Rp)</label>
<input type="number" name="harga" value="{{ f.get('harga','10000') }}">
{% for nama, judul in [('kuliah','Hari kuliah'),('malam','Pulang malam'),('pagi','Berangkat sebelum 07.00'),('padat','Jadwal padat')] %}
<label>{{ judul }}</label>
{% for h in hari %}<label class="cb"><input type="checkbox" name="{{ nama }}" value="{{ h }}"
 {{ 'checked' if h in pilih[nama] }}>{{ h }}</label>{% endfor %}
{% endfor %}</div>

<div class="card"><h2>🔮 3. Prediksi (regresi linear)</h2>
<label>Total pengeluaran bulan-bulan lalu, urut dari terlama (pisah koma)</label>
<input type="text" name="riwayat" value="{{ f.get('riwayat','1050000, 1100000, 1180000, 1220000') }}">
<small>Minimal 2 bulan. Sistem mencari tren lalu memprediksi bulan depan.</small></div>

<button class="tuing">✨ Buat rencanaku!</button>
</form>

{% if r %}
{% if r.warning %}<div class="warn">⚠️ {{ r.warning }}</div>{% endif %}
<div class="card"><h2>📊 Ringkasan</h2><div class="big">{{ r.kuota }}x</div>
<div style="text-align:center">kuota naik ojol per bulan<br><br>
<span class="status {{ r.status }}">{{ r.status }}</span></div></div>

<div class="card"><h2>🥧 Pembagian uang bulanan</h2>{{ r.pie|safe }}</div>

<div class="card"><h2>🗓️ Jadwal ojol mingguan</h2>
{% if r.jadwal %}<ul>{% for p in r.jadwal %}<li><b>{{ p.hari }}</b>, {{ p.arah }} (skor {{ p.skor }})</li>{% endfor %}</ul>
{% else %}<p>Belum ada jatah mingguan.</p>{% endif %}
{% if r.ekstra and r.kandidat %}<small>Tambahan {{ r.ekstra }}x sebulan, misalnya {{ r.kandidat.hari }} ({{ r.kandidat.arah }}).</small>{% endif %}</div>

{% if r.pred %}<div class="card"><h2>🔮 Prediksi bulan depan</h2>
<div class="big" style="font-size:1.6rem">{{ rupiah(r.pred) }}</div>
<p style="text-align:center">Kuota ojol bulan depan jika tren berlanjut: <b>{{ r.kuota_pred }}x</b></p></div>{% endif %}

<div class="card"><h2>💡 Saran untukmu</h2><ul>{% for s in r.saran %}<li>{{ s }}</li>{% endfor %}</ul></div>
{% endif %}
<p style="text-align:center"><small>KantongPlan • Tugas Sistem Rekomendasi</small></p>
</div></body></html>
"""


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        f = request.form
        pilih = {k: set(f.getlist(k)) for k in ["kuliah", "malam", "pagi", "padat"]}
        r = hitung()
    else:
        f, r = {"tinggal": "kos"}, None
        pilih = {"kuliah": set(HARI[:5]), "malam": set(), "pagi": set(), "padat": set()}
    return render_template_string(HTML, f=f, r=r, hari=HARI, pilih=pilih, rupiah=rp)


if __name__ == "__main__":
    app.run(debug=True)
