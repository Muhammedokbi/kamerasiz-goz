"use strict";
/* Kamerasız Göz — paneller, sinyal monitörü, olaylar, alarm, bağlantı.
   Veri: /akis (Server-Sent Events, saniyede 10 paket). 3D sahne sahne.js'te. */
const $ = id => document.getElementById(id);
const KG = window.KG = window.KG || {};
const RENK = { bekle: "#a1a1a8", kal: "#a1a1a8", bos: "#30d158", var: "#5ac8fa", hareket: "#ff9f0a", guclu: "#ff6a00",
  dusme: "#e82127", acil: "#e82127", hareketsiz: "#e82127", kalibrasyon: "#a1a1a8", cikis: "#5ac8fa" };
const VITES = { bos: "bos", var: "var", hareketsiz: "var", hareket: "hareket", guclu: "hareket", dusme: "dusme", acil: "dusme" };
const OLAY_AD = { bos: "Oda boş", var: "Odada biri var", hareket: "Hareket algılandı", dusme: "Düşme algılandı", acil: "Kişi kalkamadı",
  hareketsiz: "Uzun süredir hareketsiz", kal: "Kalibrasyon başladı", kalibrasyon: "Kalibrasyon tamamlandı", cikis: "Odadan çıkış algılandı" };
const VARLIK_YAZI = { bekle: "—", kal: "ölçülüyor", bos: "Yok", var: "Biri var", hareket: "Biri var", guclu: "Biri var",
  dusme: "Biri var · yerde", acil: "Biri var · yerde", hareketsiz: "Biri var · kıpırdamıyor" };
const ALARM = new Set(["dusme", "acil", "hareketsiz"]);
const VARSAYILAN_AYAR = { oda: [5, 4, 2.6], verici: [0.7, 2, 0.9], alici: [4, 2, 0.9], tasiyici: 51, fs: 100 };
const app = $("app"), kok = document.documentElement;
const DOSYADAN = location.protocol === "file:";

const sinirla = (v, a, b) => Math.min(b, Math.max(a, v));
const kacis = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const saatStr = () => new Date().toLocaleTimeString("tr-TR", { hour12: false });
const sureStr = s => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const eksi = (v, b = 1) => (v < -1e-9 ? "−" : "") + Math.abs(v).toFixed(b);
function yaz(id, v) { const e = $(id); if (e && e.textContent !== v) e.textContent = v; }

/* ------------------------------------------------------------ küçük yardımcılar */
let bildirimZaman = 0;
function bildir(metin, tur = "", sure = 4500) {
  const b = $("bildirim"); b.className = "bildirim " + tur; b.textContent = metin; b.hidden = false;
  clearTimeout(bildirimZaman); bildirimZaman = setTimeout(() => { b.hidden = true; }, sure);
}
function tuval(c) {  // çözünürlüğü yalnızca boyut değişince ayarla
  const dpr = Math.min(window.devicePixelRatio || 1, 2), w = c.clientWidth, h = c.clientHeight;
  if (c._w !== w || c._h !== h || c._dpr !== dpr) { c.width = Math.max(1, Math.round(w * dpr)); c.height = Math.max(1, Math.round(h * dpr)); c._w = w; c._h = h; c._dpr = dpr; }
  const x = c.getContext("2d"); x.setTransform(dpr, 0, 0, dpr, 0, 0); x.clearRect(0, 0, w, h);
  return [x, w, h];
}

/* ------------------------------------------------------------ sinyal monitörü */
const YAZI = "11px 'Segoe UI', system-ui, sans-serif";
const KENAR = { sol: 40, sag: 62 };   // iki grafiğin eksenleri hizalı olsun
function cerceve(x, l, t, pw, ph) { x.strokeStyle = "rgba(255,255,255,.5)"; x.lineWidth = 1; x.strokeRect(Math.round(l) + .5, Math.round(t) + .5, Math.round(pw), Math.round(ph)); }

// 1) Hareket skoru: son 20 sn, eşik (1×) ve güçlü/ani (4×) çizgileri, eşiğin üstü turuncu
function skorCiz(d) {
  const [x, w, h] = tuval($("seri"));
  const l = KENAR.sol, t = 6, pw = w - l - KENAR.sag, ph = h - t - 20;
  if (pw < 60 || ph < 24) return;
  const s = d.seri || [], guclu = d.guclu || 4, n = 200;
  let enB = 0; for (const v of s) if (v > enB) enB = v;
  const tavan = Math.max(guclu * 1.375, enB * 1.1);
  const X = sn => l + (sn + 20) / 20 * pw, Y = v => t + ph - Math.min(v, tavan) / tavan * ph;
  x.font = YAZI; x.lineWidth = 1; x.strokeStyle = "rgba(255,255,255,.08)"; x.fillStyle = "#a1a1a8";
  x.textAlign = "right"; x.textBaseline = "middle";
  for (let v = 0; v <= tavan + 1e-9; v += tavan > 11 ? 4 : 2) {
    const yy = Math.round(Y(v)) + .5; x.beginPath(); x.moveTo(l, yy); x.lineTo(l + pw, yy); x.stroke(); x.fillText(String(v), l - 6, yy);
  }
  x.textAlign = "center"; x.textBaseline = "top";
  for (let sn = -20; sn <= 1e-9; sn += pw > 560 ? 2.5 : 5) {
    const xx = Math.round(X(sn)) + .5; x.beginPath(); x.moveTo(xx, t); x.lineTo(xx, t + ph); x.stroke(); x.fillText(eksi(sn), xx, t + ph + 5);
  }
  x.setLineDash([5, 4]); x.strokeStyle = "rgba(255,255,255,.7)";
  x.beginPath(); x.moveTo(l, Math.round(Y(1)) + .5); x.lineTo(l + pw, Math.round(Y(1)) + .5); x.stroke();
  x.setLineDash([2, 3]); x.strokeStyle = "rgba(232,33,39,.85)";
  x.beginPath(); x.moveTo(l, Math.round(Y(guclu)) + .5); x.lineTo(l + pw, Math.round(Y(guclu)) + .5); x.stroke();
  x.setLineDash([]);
  x.textAlign = "left"; x.textBaseline = "bottom";
  x.fillStyle = "#c7c7cc"; x.fillText("eşik", l + 6, Y(1) - 2);
  x.fillStyle = "#ff5a60"; x.fillText("güçlü / ani", l + 6, Y(guclu) - 2);
  if (s.length > 1) {
    const dx = pw / (n - 1), x0 = l + pw - (s.length - 1) * dx, px = i => x0 + i * dx;
    x.save(); x.beginPath(); x.rect(l, t, pw, Y(1) - t); x.clip();          // yalnızca eşiğin üstü
    x.beginPath(); x.moveTo(px(0), Y(1)); s.forEach((v, i) => x.lineTo(px(i), Y(v))); x.lineTo(px(s.length - 1), Y(1)); x.closePath();
    x.fillStyle = "rgba(255,159,10,.45)"; x.fill(); x.restore();
    x.beginPath(); s.forEach((v, i) => (i ? x.lineTo(px(i), Y(v)) : x.moveTo(px(i), Y(v))));
    x.strokeStyle = "#22d3ee"; x.lineWidth = 2.2; x.lineJoin = "round"; x.stroke();
    const son = s[s.length - 1];
    x.font = "600 13px 'Segoe UI', system-ui, sans-serif"; x.textBaseline = "middle"; x.fillStyle = son >= 1 ? "#ff9f0a" : "#22d3ee";
    x.fillText(son.toFixed(2), l + pw + 8, sinirla(Y(son), t + 8, t + ph - 8));
  }
  cerceve(x, l, t, pw, ph);
}

// 2) Ham veri: 51 taşıyıcı × son 10 sn, ortalamaya göre değişim (RdBu: beyaz = sabit)
const RDBU = ["#053061", "#2166ac", "#4393c3", "#92c5de", "#d1e5f0", "#f7f7f7", "#fddbc7", "#f4a582", "#d6604d", "#b2182b", "#67001f"];
const ISI_ARALIK = 30;   // ±0,30 değişim = tam renk
const LUT = (() => {
  const c = RDBU.map(r => [1, 3, 5].map(i => parseInt(r.substr(i, 2), 16))), t = new Uint8ClampedArray(81 * 3);
  for (let v = -40; v <= 40; v++) {
    const p = (sinirla(v / ISI_ARALIK, -1, 1) + 1) / 2 * (c.length - 1), i0 = Math.min(c.length - 2, Math.floor(p)), f = p - i0, o = (v + 40) * 3;
    for (let k = 0; k < 3; k++) t[o + k] = c[i0][k] + (c[i0 + 1][k] - c[i0][k]) * f;
  }
  return t;
})();
let isiKaynak = null, isiImza = "";
function isiCiz(isi) {
  const T = isi.length, K = isi[0].length;
  if (!isiKaynak) isiKaynak = document.createElement("canvas");
  if (isiKaynak.width !== T || isiKaynak.height !== K) { isiKaynak.width = T; isiKaynak.height = K; }
  const xk = isiKaynak.getContext("2d"), img = xk.createImageData(T, K), px = img.data;
  for (let r = 0; r < K; r++) {
    const j = K - 1 - r;   // 0. taşıyıcı altta (eski ekrandaki gibi)
    for (let c = 0; c < T; c++) {
      const o = (sinirla(isi[c][j] | 0, -40, 40) + 40) * 3, i = (r * T + c) * 4;
      px[i] = LUT[o]; px[i + 1] = LUT[o + 1]; px[i + 2] = LUT[o + 2]; px[i + 3] = 255;
    }
  }
  xk.putImageData(img, 0, 0);
  const [x, w, h] = tuval($("isi"));
  const l = KENAR.sol, t = 4, pw = w - l - KENAR.sag, ph = h - t - 32;
  if (pw < 60 || ph < 24) return;
  x.imageSmoothingEnabled = false; x.drawImage(isiKaynak, l, t, pw, ph);
  cerceve(x, l, t, pw, ph);
  x.font = YAZI; x.fillStyle = "#a1a1a8"; x.textAlign = "right"; x.textBaseline = "middle";
  for (const j of [0, 20, 40]) if (j < K) x.fillText(String(j), l - 6, t + ph - (j + .5) / K * ph);
  x.save(); x.translate(10, t + ph / 2); x.rotate(-Math.PI / 2); x.textAlign = "center"; x.fillText("taşıyıcı", 0, 0); x.restore();
  x.textAlign = "center"; x.textBaseline = "top";
  for (let sn = -10; sn <= 1e-9; sn += 2) x.fillText(eksi(sn, 0), l + (sn + 10) / 10 * pw, t + ph + 4);
  x.fillStyle = "#c7c7cc"; x.textBaseline = "bottom"; x.fillText("Zaman (sn)", l + pw / 2, h);
  const cx = l + pw + 12, g = x.createLinearGradient(0, t, 0, t + ph);   // renk çubuğu
  RDBU.slice().reverse().forEach((r, i) => g.addColorStop(i / (RDBU.length - 1), r));
  x.fillStyle = g; x.fillRect(cx, t, 10, ph); x.strokeStyle = "rgba(255,255,255,.5)"; x.strokeRect(cx + .5, t + .5, 10, ph);
  x.fillStyle = "#a1a1a8"; x.textAlign = "left"; x.textBaseline = "middle";
  for (const v of [.2, 0, -.2]) {
    const yy = t + (1 - (v * 100 / ISI_ARALIK + 1) / 2) * ph;
    x.fillRect(cx + 10, Math.round(yy), 3, 1); x.fillText(eksi(v), cx + 16, yy);
  }
}

/* ------------------------------------------------------------ paneller */
function olcu(id, v) {
  const e = $(id);
  e.style.width = (sinirla(v / 3, 0, 1) * 100).toFixed(1) + "%";
  e.classList.toggle("ustte", v >= 1);
  yaz(id + "N", v.toFixed(1));
}

let aiImza = "";
function aiCiz(d) {
  const el = $("ai");
  if (!d.ai) {
    const imza = "yok:" + (d.model_notu || "");
    if (imza === aiImza) return;
    aiImza = imza; yaz("aiYazi", "kural tabanlı");
    el.innerHTML = `<div class="ai-bos"><p>${kacis(d.model_notu || "Henüz eğitilmiş model yok")}. Şu an karar kurallarla veriliyor.</p>
      <p><code>kayit_topla.py</code> → <code>egit.py</code> sonrası her sınıfın olasılığı burada görünür.</p></div>`;
    return;
  }
  const P = d.ai.P, k = P.indexOf(Math.max(...P)), imza = "m:" + d.ai.siniflar.join("|");
  if (imza !== aiImza) {
    aiImza = imza;
    el.innerHTML = d.ai.siniflar.map(ad => `<div class="ai-satir"><span>${kacis(ad)}</span><div class="yol"><div class="dolu"></div></div><span>0</span></div>`).join("");
  }
  yaz("aiYazi", `${d.ai.model} · ${d.ai.siniflar[k]} %${Math.round(P[k] * 100)}`);
  [...el.children].forEach((satir, i) => {
    satir.classList.toggle("secili", i === k);
    satir.classList.toggle("tehlike", d.ai.kodlar[i] === "dusme" && P[i] >= .7);
    satir.querySelector(".dolu").style.width = (P[i] * 100).toFixed(0) + "%";
    satir.lastElementChild.textContent = Math.round(P[i] * 100);
  });
}

function sinyal(d) {
  const hz = d.hz || 0;
  const rx2 = d.rx2 || {};
  yaz("sHz", String(Math.round(hz))); yaz("bHz", rx2.aktif ? `${Math.round(hz)}+${Math.round(rx2.hz || 0)} Hz` : `${Math.round(hz)} Hz`);
  yaz("sHz2", rx2.aktif ? String(Math.round(rx2.hz || 0)) : "yok");
  const hb = $("sHzCubuk"); hb.style.width = sinirla(hz, 0, 100) + "%";
  hb.style.background = hz >= 85 ? "var(--yesil)" : hz >= 50 ? "var(--turuncu)" : "var(--kirmizi)";
  const rssi = d.rssi, n = rssi == null ? 0 : rssi >= -55 ? 4 : rssi >= -65 ? 3 : rssi >= -75 ? 2 : 1;
  yaz("sRssi", rssi != null ? String(Math.round(rssi)) : "—");
  document.querySelectorAll(".cubuklar").forEach(c => {
    [...c.children].forEach((i, j) => i.classList.toggle("dolu", j < n));
    c.classList.toggle("zayif", n > 0 && n <= 1);
  });
  const kn = d.konum;
  yaz("sKonum", kn ? kn.bolge : "—");
  const kayitli = new Set(d.konum_noktalar || []);
  document.querySelectorAll(".konumTus button").forEach(b => b.classList.toggle("kayitli", kayitli.has(b.dataset.nokta)));
  const k = d.kal || {};
  yaz("sKal", k.aktif ? "kalibrasyon sürüyor" : k.zaman ? `kalibrasyon ${k.zaman}` : "kalibrasyon —");
  const notEl = $("sahneNot");
  if (notEl) {
    const mod = kn && kn.yontem === "parmak_izi" ? "Parmak izi + Fiziksel" : "Fiziksel model";
    const satir1 = rx2.aktif
      ? (kn ? `2 Alıcı (${mod}) · Konum: ${kacis(kn.bolge)} (${kn.x.toFixed(1)}, ${kn.y.toFixed(1)} m)` : "2 Alıcı Aktif (RX1 + RX2) · 2B Konum Takibi Hazır")
      : "Tek Alıcı Modu · 2B konum için 3. ESP32'yi (rx2_alici) USB'ye tak";
    const yeni = `${satir1}<br>Sürükle: döndür · Tekerlek: yakınlaştır · Çift tık: sıfırla`;
    if (notEl._son !== yeni) { notEl._son = yeni; notEl.innerHTML = yeni; }
  }
}

let ipucuImza = "";
function ipuclari(d) {
  const L = [], k = d.kal || {};
  if (k.uyari && !k.aktif) L.push("Kalibrasyon sırasında hareket vardı. Odayı boşaltıp <b>Kalibre et</b>'e bas.");
  if (d.durum === "bekle" || !d.hz) L.push("Vericiden paket gelmiyor. Verici kartın takılı olduğunu ve ışığının yanıp söndüğünü kontrol et.");
  else if (d.hz < 60) L.push(`Paket hızı düşük (${Math.round(d.hz)} Hz). Vericiyi bilgisayara ya da şarj adaptörüne tak, kartları yaklaştır.`);
  if (d.rssi != null && d.rssi < -75) L.push(`Sinyal zayıf (${Math.round(d.rssi)} dBm). Kartları yaklaştır, antenler birbirine baksın.`);
  if (d.sahte_sahne) L.push(`Sahte veri · sahne: ${kacis(d.sahte_sahne)}`);
  const imza = L.join("|");
  if (imza === ipucuImza) return;
  ipucuImza = imza;
  const e = $("ipucu"); e.hidden = !L.length; e.innerHTML = L.map(s => `<p>${s}</p>`).join("");
}

/* ------------------------------------------------------------ kalibrasyon */
let kalToplam = 0, kalOnceki = false, kalIstek = false;
function kalibrasyon(d) {
  const k = d.kal || {}, aktif = !!k.aktif || d.durum === "kal", btn = $("kalBtn");
  $("kalib").hidden = !aktif;
  if (aktif) {
    const kalan = k.kalan || 0; kalToplam = Math.max(kalToplam, kalan, 1);
    yaz("kalSayi", String(Math.ceil(kalan)));
    $("kalHalka").style.strokeDashoffset = (339.3 * (kalan / kalToplam)).toFixed(1);
    btn.disabled = true; yaz("kalBtn", "Kalibre ediliyor");
  } else {
    if (kalOnceki && k.zaman) {
      if (k.uyari) bildir("Kalibrasyonda hareket vardı · odayı boşaltıp tekrar kalibre et", "uyari", 9000);
      else bildir(`Kalibrasyon tamamlandı · eşik ${k.esik != null ? k.esik.toFixed(2) : "—"}`, "", 5000);
    }
    kalToplam = 0;
    if (!kalIstek) { btn.disabled = DOSYADAN; yaz("kalBtn", "Kalibre et"); }
  }
  kalOnceki = aktif;
}
async function kalibreEt() {
  if (DOSYADAN || $("kalBtn").disabled) return;
  kalIstek = true; $("kalBtn").disabled = true; yaz("kalBtn", "Başlatılıyor");
  try { const r = await fetch("/kalibre", { method: "POST" }); if (!r.ok) throw new Error(String(r.status)); }
  catch (e) { bildir("Kalibrasyon başlatılamadı · sunucuya ulaşılamıyor", "hata"); }
  finally { setTimeout(() => { kalIstek = false; if (!(KG.son && KG.son.kal && KG.son.kal.aktif)) { $("kalBtn").disabled = false; yaz("kalBtn", "Kalibre et"); } }, 1500); }
}

/* ------------------------------------------------------------ alarm ve ses */
let alarmBas = null, ses = false, actx = null, sonBip = 0;
function alarm(d) {
  const varMi = ALARM.has(d.durum);
  app.classList.toggle("alarmda", varMi); app.classList.toggle("acil", d.durum === "acil");
  $("alarm").hidden = !varMi;
  if (!varMi) { alarmBas = null; return; }
  if (alarmBas === null) alarmBas = performance.now();
  const gecen = (performance.now() - alarmBas) / 1000;
  const hs = d.hareketsiz_sn != null ? d.hareketsiz_sn : gecen + 2, limit = d.kalkamadi_sn || 15;
  yaz("alarmSure", sureStr(gecen));
  if (d.durum === "hareketsiz") {
    yaz("alarmBaslik", "UZUN SÜREDİR HAREKETSİZ");
    yaz("alarmNot", `Odada biri var ama ${Math.round(hs)} sn'dir hiç kıpırdamıyor · kontrol edin`);
    $("alarmIlerleme").style.width = "100%";
  } else if (d.durum === "acil") {
    yaz("alarmBaslik", "KİŞİ KALKAMADI");
    yaz("alarmNot", `${Math.round(hs)} sn'dir hareket yok · hemen kontrol edin`);
    $("alarmIlerleme").style.width = "100%";
  } else {
    yaz("alarmBaslik", "DÜŞME ALGILANDI");
    yaz("alarmNot", `${Math.round(hs)} sn hareketsiz · ${Math.ceil(Math.max(0, limit - hs))} sn içinde kalkmazsa acil durum`);
    $("alarmIlerleme").style.width = (sinirla(hs / limit, 0, 1) * 100).toFixed(1) + "%";
  }
  if (ses && actx && performance.now() - sonBip > (d.durum === "acil" ? 900 : 1800)) { sonBip = performance.now(); bip(d.durum === "acil"); }
}
function bip(acil, guc = .22) {
  const t = actx.currentTime;
  [0, .18].forEach((o, i) => {
    const osc = actx.createOscillator(), g = actx.createGain();
    osc.type = "sine"; osc.frequency.value = acil ? (i ? 1320 : 990) : (i ? 880 : 660);
    g.gain.setValueAtTime(.0001, t + o); g.gain.exponentialRampToValueAtTime(guc, t + o + .02); g.gain.exponentialRampToValueAtTime(.0001, t + o + .16);
    osc.connect(g).connect(actx.destination); osc.start(t + o); osc.stop(t + o + .18);
  });
}
function sesDegistir() {
  ses = !ses;
  if (ses) {
    try { actx = actx || new (window.AudioContext || window.webkitAudioContext)(); actx.resume(); bip(false, .12); }
    catch (e) { ses = false; }
  }
  $("sesBtn").setAttribute("aria-pressed", String(ses));
  $("sesBtn").title = ses ? "Alarm sesi açık (S)" : "Alarm sesi kapalı (S)";
  bildir(ses ? "Alarm sesi açık · düşmede uyarı çalar" : "Alarm sesi kapalı", "", 2200);
}
function tamEkran() {
  if (!document.fullscreenElement) { const p = document.documentElement.requestFullscreen && document.documentElement.requestFullscreen(); p && p.catch(() => {}); }
  else if (document.exitFullscreen) document.exitFullscreen();
}
document.addEventListener("fullscreenchange", () => $("tamBtn").setAttribute("aria-pressed", String(!!document.fullscreenElement)));

/* ------------------------------------------------------------ olay kaydı */
// Durum titremesini kayda dökmemek için: bir durum 1,5 sn sürünce kaydedilir (düşme ve kalibrasyon hemen).
const olaylar = [], gorulen = new Set();
let aday = null, adayT = 0, sonKod = null, olayDegisti = true;
function olayEkle(kod, saat) {
  olaylar.unshift({ kod, ad: OLAY_AD[kod] || kod, saat: saat || saatStr(), yeni: true });
  if (olaylar.length > 40) olaylar.pop();
  olayDegisti = true;
}
function olaylariIsle(d) {
  for (const o of (d.olaylar || []).slice().reverse()) {
    if (o.kod !== "kalibrasyon" && o.kod !== "cikis") continue;
    const a = o.saat + o.kod;
    if (!gorulen.has(a)) { gorulen.add(a); olayEkle(o.kod, o.saat); }
  }
  const kod = d.durum === "guclu" ? "hareket" : d.durum;
  if (kod !== "bekle") {
    const simdi = performance.now();
    if (kod !== aday) { aday = kod; adayT = simdi; }
    const hemen = ALARM.has(kod) || kod === "kal";
    if (kod !== sonKod && (hemen || simdi - adayT >= 1500)) { sonKod = kod; olayEkle(kod); }
  }
  if (olayDegisti) olayCiz();
}
function olayCiz() {
  olayDegisti = false;
  const ul = $("olaylar");
  if (!olaylar.length) { ul.innerHTML = '<li class="bos-liste">Henüz olay yok</li>'; return; }
  ul.innerHTML = olaylar.map(o => `<li class="o-${o.kod}${o.yeni ? " yeni" : ""}" style="--r:${RENK[o.kod] || "#6e6e76"}"><time>${o.saat}</time><span>${kacis(o.ad)}</span></li>`).join("");
  olaylar.forEach(o => { o.yeni = false; });
}

/* ------------------------------------------------------------ veri toplama */
const SINIF_IPUCU = {
  bos: "Odada kimse olmasın, sen de dışarı çık.",
  normal: "Günlük hareket yap: yürüme, oturma, uzanma, eğilip yerden bir şey alma, ani durma.",
  yurume: "Kartların arasında ve çevresinde normal yürü.",
  oturma: "Ayaktan sandalyeye otur.",
  yatma: "Ayaktan yere ya da yatağa yavaşça uzan.",
  dusme: "MİNDERE düş, sonra hareketsiz kal. Çeşitlendir: kayarak, öne, yana, geriye, bayılır gibi yavaş çökerek.",
  diger: "Yürüyüp aniden dur, eğilip yerden bir şey al, sandalyeye hızlı çök.",
};
let kayitFaz = null;
function kayitSiniflari(liste) {
  const sec = $("kSinif");
  sec.innerHTML = (liste || []).map(([k, ad]) => `<option value="${kacis(k)}">${kacis(ad)}</option>`).join("");
  const ip = () => yaz("kIpucu", SINIF_IPUCU[sec.value] || "");
  sec.addEventListener("change", ip); ip();
}
$("kayitForm").addEventListener("submit", async e => {
  e.preventDefault();
  if (DOSYADAN) return;
  try { actx = actx || new (window.AudioContext || window.webkitAudioContext)(); actx.resume(); } catch (_) {}
  const govde = { sinif: $("kSinif").value, kisi: $("kKisi").value, oda: $("kOda").value, adet: +$("kAdet").value || 10 };
  try {
    const r = await fetch("/kayit", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(govde) });
    const j = await r.json();
    if (!j.ok) bildir(j.hata || "Kayıt başlatılamadı", "hata");
  } catch (_) { bildir("Kayıt başlatılamadı · sunucuya ulaşılamıyor", "hata"); }
});
$("kpDur").addEventListener("click", () => fetch("/kayit/dur", { method: "POST" }).catch(() => {}));
function tekBip(f, sure = .25) {
  if (!actx) return;
  const t = actx.currentTime, o = actx.createOscillator(), g = actx.createGain();
  o.frequency.value = f; g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(.25, t + .02); g.gain.exponentialRampToValueAtTime(.0001, t + sure);
  o.connect(g).connect(actx.destination); o.start(t); o.stop(t + sure + .02);
}
function kayit(d) {
  const k = d.kayit || {}, p = $("kayitPerde");
  $("kBaslat").disabled = !!k.aktif || DOSYADAN;
  yaz("kBaslat", k.aktif ? "Kayıt sürüyor" : "Kaydı başlat");
  if (k.sonuc) $("kSonuc").innerHTML = k.sonuc.map(s => `<span class="${s.tamam ? "" : "kotu"}">#${s.no} ${s.hz} Hz${s.tamam ? "" : " ⚠"}</span>`).join("");
  if (k.faz !== kayitFaz) {
    if (k.faz === "kayit") tekBip(1046); else if (kayitFaz === "kayit") tekBip(523);
    if (k.faz === "bitti" && kayitFaz) bildir(`${k.adet} deneme kaydedildi · ${k.klasor || "veri"}`, "", 7000);
    if (k.faz === "hata") bildir(`Kayıt hatası: ${k.mesaj || ""}`, "hata", 8000);
    kayitFaz = k.faz;
  }
  const goster = !!k.aktif && ["geri", "kayit", "ara"].includes(k.faz);
  p.hidden = !goster;
  if (!goster) return;
  p.classList.toggle("kayit", k.faz === "kayit");
  yaz("kpUst", `${(k.ad || "").toLocaleUpperCase("tr-TR")} · DENEME ${k.i}/${k.adet}`);
  yaz("kpSayi", k.faz === "kayit" ? "BAŞLA" : String(Math.ceil(k.kalan || 0)));
  yaz("kpNot", k.faz === "geri" ? `Hazırlan. ${SINIF_IPUCU[k.sinif] || ""}` : k.faz === "kayit" ? `${SINIF_IPUCU[k.sinif] || ""} · ${Math.ceil(k.kalan || 0)} sn` : "Bitti. Yerine dön.");
  const toplam = k.faz === "geri" ? 3 : k.faz === "kayit" ? 6 : 4;
  $("kpCubuk").style.width = (sinirla(1 - (k.kalan || 0) / toplam, 0, 1) * 100).toFixed(0) + "%";
}

/* ------------------------------------------------------------ ana güncelleme */
function guncelle(d) {
  KG.son = d;
  if (app.dataset.durum !== d.durum) { app.dataset.durum = d.durum; kok.style.setProperty("--durum", RENK[d.durum] || RENK.bekle); }
  yaz("baslik", d.baslik || ""); yaz("alt", d.alt || "");
  document.querySelectorAll("#vites span").forEach(s => s.classList.toggle("aktif", VITES[d.durum] === s.dataset.d));
  yaz("skorSayi", (d.skor || 0).toFixed(1));
  yaz("varlikYazi", VARLIK_YAZI[d.durum] || "—");
  olcu("oHareket", d.skor || 0); olcu("oMikro", d.mikro || 0); olcu("oProfil", d.profil || 0);
  skorCiz(d);
  if (d.isi && d.isi.length) {
    const imza = d.isi.length + ":" + d.isi[d.isi.length - 1].join(",");
    if (imza !== isiImza) { isiImza = imza; isiCiz(d.isi); }
  }
  aiCiz(d); sinyal(d); kalibrasyon(d); alarm(d); olaylariIsle(d); ipuclari(d); kayit(d);
}

/* ------------------------------------------------------------ bağlantı */
let sonVeri = 0;
const acilis = performance.now();
function baglan() {
  const es = new EventSource("/akis");
  es.onmessage = e => {
    let d; try { d = JSON.parse(e.data); } catch (_) { return; }
    if (!d || !d.durum) return;
    sonVeri = performance.now(); guncelle(d);
  };
}
function perde(tur) {
  const p = $("perde");
  if (!tur) { p.hidden = true; return; }
  if (p.dataset.tur !== tur) {
    p.dataset.tur = tur;
    if (tur === "dosya") {
      yaz("perdeBaslik", "Canlı veri için sunucu gerekli");
      $("perdeMetin").innerHTML = "Bu sayfa doğrudan dosyadan açıldı. Proje klasöründeki <code>BASLAT.bat</code> dosyasına çift tıkla; arayüz tarayıcıda kendiliğinden açılır. Sunucu zaten çalışıyorsa aşağıdaki düğmeye bas.";
      $("perdeLink").hidden = false;
    } else {
      yaz("perdeBaslik", "Sunucuya bağlanılamıyor");
      $("perdeMetin").innerHTML = "<code>csi_web.py</code> kapanmış olabilir. Proje klasöründeki <code>BASLAT.bat</code> ile yeniden başlat. Bağlantı kendiliğinden yeniden denenecek.";
      $("perdeLink").hidden = true;
    }
  }
  p.hidden = false;
}
function tazelik() {
  if (DOSYADAN) return;
  const canli = performance.now() - sonVeri < 2500;
  const b = $("baglanti"); b.classList.toggle("canli", canli); b.classList.toggle("kopuk", !canli && sonVeri > 0);
  yaz("bYazi", canli ? "Canlı" : sonVeri ? "Bağlantı koptu" : "Bağlanıyor");
  perde(!canli && (sonVeri > 0 || performance.now() - acilis > 4000) ? "kopuk" : null);
}

/* ------------------------------------------------------------ başlangıç */
let tik = false;
setInterval(() => {
  yaz("saat", saatStr());
  const d = KG.son, al = d && ALARM.has(d.durum);
  tik = !tik; document.title = al && tik ? `⚠ ${d.baslik}` : "Kamerasız Göz";
  tazelik();
}, 1000);
yaz("saat", saatStr());
$("kalBtn").addEventListener("click", kalibreEt);
document.querySelectorAll(".konumTus button").forEach(btn => {
  btn.addEventListener("click", async () => {
    const nokta = btn.dataset.nokta;
    try {
      const r = await fetch("/konum/ogret", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ nokta }) });
      const j = await r.json();
      if (j.ok) bildir(`${btn.textContent} konumu kaydedildi!`, "", 3000);
      else bildir(j.hata || "Kaydedilemedi", "uyari", 4000);
    } catch (_) { bildir("Sunucuya ulaşılamadı", "hata"); }
  });
});
$("konumSifirla").addEventListener("click", async () => {
  try { await fetch("/konum/sifirla", { method: "POST" }); bildir("Öğretilen konum noktaları sıfırlandı", "", 2500); }
  catch (_) {}
});
$("sesBtn").addEventListener("click", sesDegistir);
$("tamBtn").addEventListener("click", tamEkran);
document.addEventListener("keydown", e => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || (e.target.closest && e.target.closest("input, textarea, select"))) return;
  const t = e.key.toLowerCase();
  if (t === "k") kalibreEt(); else if (t === "f") tamEkran(); else if (t === "s") sesDegistir();
});
olayCiz();
if (DOSYADAN) {
  perde("dosya"); $("kalBtn").disabled = true; $("kBaslat").disabled = true;
  if (window.Sahne) Sahne.kur(VARSAYILAN_AYAR);
} else {
  fetch("/ayar").then(r => r.json()).catch(() => VARSAYILAN_AYAR)
    .then(a => {
      a = a && a.oda ? a : VARSAYILAN_AYAR;
      kayitSiniflari(a.siniflar || [["bos", "Boş"], ["yurume", "Yürüme"], ["oturma", "Oturma"], ["yatma", "Yatma"], ["dusme", "DÜŞME"], ["diger", "Diğer"]]);
      yaz("tgYazi", a.telegram ? "Telegram açık" : "Telegram kapalı");
      if (window.Sahne) Sahne.kur(a);
      baglan();
    });
}
