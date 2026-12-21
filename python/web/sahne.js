"use strict";
/* Kamerasız Göz — 3D oda sahnesi (three.js r149, yerel dosya).
   panel.js son veriyi window.KG.son'a yazar; bu dosya her karede onu okuyup çizer. */
(function () {
  const KG = window.KG = window.KG || {};
  const RENK = { bekle: 0x9a9aa1, kal: 0x9a9aa1, bos: 0x30d158, var: 0x5ac8fa, hareket: 0xff9f0a, guclu: 0xff6a00, dusme: 0xe82127, acil: 0xe82127, hareketsiz: 0xe82127 };
  const AZ_HAREKET = !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
  const S = {};
  const sinirla = (v, a, b) => Math.min(b, Math.max(a, v));
  const yumusak = (a, b, k) => a + (b - a) * k;

  // Kenarlardan parlayan yarı saydam kabuk (algılama bölgesi)
  const RIM_V = `varying vec3 vN; varying vec3 vV;
    void main() { vec4 mv = modelViewMatrix * vec4(position, 1.0);
      vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }`;
  const RIM_F = `uniform vec3 renk; uniform float guc; uniform float us; varying vec3 vN; varying vec3 vV;
    void main() { float f = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), us); gl_FragColor = vec4(renk, f * guc); }`;
  // Hologram insan: kenar parlaması + tarama çizgileri + yukarı akan bant
  const HOLO_V = `varying vec3 vN; varying vec3 vV; varying float vY;
    void main() { vec4 wp = modelMatrix * vec4(position, 1.0); vY = wp.y; vec4 mv = viewMatrix * wp;
      vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }`;
  const HOLO_F = `uniform vec3 renk; uniform float opak; uniform float zaman; varying vec3 vN; varying vec3 vV; varying float vY;
    void main() {
      float f = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), 1.7);
      float tarama = 0.84 + 0.16 * sin(vY * 120.0 - zaman * 4.0);
      float bant = 1.0 - smoothstep(0.0, 0.035, abs(fract(vY * 0.55 - zaman * 0.3) - 0.5));
      float a = ((0.16 + 0.84 * f) * tarama + bant * 0.35) * opak;
      gl_FragColor = vec4(renk * (0.6 + 0.9 * f + bant * 0.5), a); }`;
  // Düşmede yükselen ışık sütunu
  const ISIN_V = `varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
  const ISIN_F = `uniform vec3 renk; uniform float guc; varying vec2 vUv;
    void main() { gl_FragColor = vec4(renk, pow(1.0 - vUv.y, 1.6) * guc); }`;

  function tuvalDoku(w, h, ciz, srgb = true) {
    const c = document.createElement("canvas"); c.width = w; c.height = h;
    ciz(c.getContext("2d"), w, h);
    const t = new THREE.CanvasTexture(c);
    if (srgb) t.encoding = THREE.sRGBEncoding;
    return t;
  }
  const radyal = (duraklar) => tuvalDoku(256, 256, (x) => {
    const g = x.createRadialGradient(128, 128, 0, 128, 128, 128);
    duraklar.forEach(([o, r]) => g.addColorStop(o, r)); x.fillStyle = g; x.fillRect(0, 0, 256, 256);
  });

  function etiket(metin, renk, boy) {
    const c = document.createElement("canvas"); c.width = 512; c.height = 112;
    const x = c.getContext("2d");
    x.font = "700 42px 'Segoe UI', sans-serif"; x.textAlign = "center"; x.textBaseline = "middle";
    x.shadowColor = renk; x.shadowBlur = 14;
    if ("letterSpacing" in x) x.letterSpacing = "10px";
    x.fillStyle = renk; x.fillText(metin, 256, 58);
    const t = new THREE.CanvasTexture(c); t.encoding = THREE.sRGBEncoding;
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthWrite: false, depthTest: false }));
    s.scale.set(1.0 * boy, 0.22 * boy, 1); s.renderOrder = 10;
    return s;
  }

  function hata(mesaj) {
    const e = document.getElementById("glHata");
    if (e) { e.textContent = mesaj; e.hidden = false; }
  }

  function kur(ayar) {
    if (typeof THREE === "undefined") return hata("3D kütüphanesi yüklenemedi (web/three.min.js).");
    RK = {}; for (const k in RENK) RK[k] = new THREE.Color(RENK[k]);
    KIRMIZI = new THREE.Color(0xff2a30); CAMGOB = new THREE.Color(0x5ac8fa); SICAK = new THREE.Color(0xffc58a);
    const [W, D, H] = ayar.oda;
    // config: x,y zemin, z yukarı  ->  three: x, z zemin, y yukarı (oda merkezi orijinde)
    const v = p => new THREE.Vector3(p[0] - W / 2, p[2], p[1] - D / 2);
    const tx = v(ayar.verici), rx = v(ayar.alici);
    const rx2 = v(ayar.alici2 || [2.8, 0.4, 0.9]);
    const orta = tx.clone().add(rx).multiplyScalar(0.5);
    const yon = rx.clone().sub(tx); const L = yon.length(); yon.normalize();
    const yan = new THREE.Vector3().crossVectors(yon, new THREE.Vector3(0, 1, 0)).normalize();
    const ust = new THREE.Vector3().crossVectors(yan, yon).normalize();
    const aci = -Math.atan2(yon.z, yon.x);
    const yon2 = rx2.clone().sub(tx); const L2 = yon2.length(); yon2.normalize();
    const yan2 = new THREE.Vector3().crossVectors(yon2, new THREE.Vector3(0, 1, 0)).normalize();
    const ust2 = new THREE.Vector3().crossVectors(yan2, yon2).normalize();

    let r;
    try {
      r = new THREE.WebGLRenderer({ canvas: document.getElementById("gl"), antialias: true, alpha: true, powerPreference: "high-performance" });
    } catch (e) { return hata("Bu bilgisayarda 3D görünüm açılamadı (WebGL)."); }
    r.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    r.setClearColor(0x000000, 0);
    r.outputEncoding = THREE.sRGBEncoding;
    const sc = new THREE.Scene();
    sc.fog = new THREE.Fog(0x000000, 11, 28);
    const cam = new THREE.PerspectiveCamera(36, 1, 0.05, 80);
    sc.add(new THREE.HemisphereLight(0xd6deff, 0x050507, 0.65));
    const k1 = new THREE.DirectionalLight(0xffffff, 0.85); k1.position.set(3, 7, 4); sc.add(k1);
    const k2 = new THREE.DirectionalLight(0x3e6ae1, 0.6); k2.position.set(-5, 3, -4); sc.add(k2);
    S.nokta = radyal([[0, "rgba(255,255,255,1)"], [.2, "rgba(255,255,255,.85)"], [.5, "rgba(255,255,255,.22)"], [1, "rgba(255,255,255,0)"]]);
    const yumusakIz = radyal([[0, "rgba(255,255,255,.6)"], [.55, "rgba(255,255,255,.2)"], [1, "rgba(255,255,255,0)"]]);

    // geniş zemin: oda çevresinde karanlığa iner
    const dis = new THREE.Mesh(new THREE.CircleGeometry(18, 96), new THREE.MeshBasicMaterial({
      map: radyal([[0, "#17191f"], [.3, "#0b0c0f"], [1, "#000000"]]), depthWrite: false }));
    dis.rotation.x = -Math.PI / 2; dis.position.y = -0.003; sc.add(dis);

    // oda zemini: 50 cm ızgara, 1 m çizgiler daha belirgin
    const px = 160;
    const izgara = tuvalDoku(Math.round(W * px), Math.round(D * px), (x, w, h) => {
      x.fillStyle = "#0e0f13"; x.fillRect(0, 0, w, h);
      const cizgi = (x1, y1, x2, y2, a) => { x.strokeStyle = `rgba(255,255,255,${a})`; x.lineWidth = 1.5; x.beginPath(); x.moveTo(x1, y1); x.lineTo(x2, y2); x.stroke(); };
      for (let m = 1; m < W * 2; m++) { const X = m * px / 2; cizgi(X, 0, X, h, m % 2 ? .045 : .1); }
      for (let m = 1; m < D * 2; m++) { const Y = m * px / 2; cizgi(0, Y, w, Y, m % 2 ? .045 : .1); }
      x.strokeStyle = "rgba(255,255,255,.28)"; x.lineWidth = 4; x.strokeRect(2, 2, w - 4, h - 4);
    });
    izgara.anisotropy = r.capabilities.getMaxAnisotropy();
    const zemin = new THREE.Mesh(new THREE.PlaneGeometry(W, D), new THREE.MeshBasicMaterial({ map: izgara }));
    zemin.rotation.x = -Math.PI / 2; sc.add(zemin);

    // duvarlar: kameraya bakan (görüşü kapatan) duvarlar gizlenir, arkadakiler görünür
    const alfa = tuvalDoku(4, 256, (x) => {
      const g = x.createLinearGradient(0, 0, 0, 256); g.addColorStop(0, "#202020"); g.addColorStop(1, "#ffffff");
      x.fillStyle = g; x.fillRect(0, 0, 4, 256);
    }, false);
    S.duvarlar = [];
    const duvar = (gen, poz, rotY, n) => {
      const m = new THREE.MeshBasicMaterial({ color: 0x1c1f28, transparent: true, opacity: 0, alphaMap: alfa, side: THREE.DoubleSide, depthWrite: false });
      const me = new THREE.Mesh(new THREE.PlaneGeometry(gen, H), m); me.position.copy(poz); me.rotation.y = rotY; sc.add(me);
      const ke = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(gen, H)),
        new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0 }));
      ke.position.copy(poz); ke.rotation.y = rotY; sc.add(ke);
      S.duvarlar.push({ m, km: ke.material, n });
    };
    duvar(D, new THREE.Vector3(-W / 2, H / 2, 0), Math.PI / 2, new THREE.Vector3(-1, 0, 0));
    duvar(D, new THREE.Vector3(W / 2, H / 2, 0), -Math.PI / 2, new THREE.Vector3(1, 0, 0));
    duvar(W, new THREE.Vector3(0, H / 2, -D / 2), 0, new THREE.Vector3(0, 0, -1));
    duvar(W, new THREE.Vector3(0, H / 2, D / 2), Math.PI, new THREE.Vector3(0, 0, 1));

    // ESP32 kartları: ayak, kart, metal kalkan, LED ışıltısı, zemin halkası, etiket
    const cihaz = (p, renk, ad) => {
      const g = new THREE.Group(); g.position.set(p.x, 0, p.z); g.rotation.y = aci;
      const metal = new THREE.MeshStandardMaterial({ color: 0x2c2d33, metalness: .7, roughness: .35 });
      const ayak = new THREE.Mesh(new THREE.CylinderGeometry(.011, .011, p.y, 12), metal); ayak.position.y = p.y / 2; g.add(ayak);
      const taban = new THREE.Mesh(new THREE.CylinderGeometry(.08, .095, .014, 40), metal); taban.position.y = .007; g.add(taban);
      const kart = new THREE.Mesh(new THREE.BoxGeometry(.13, .012, .056), new THREE.MeshStandardMaterial({ color: 0x15171c, metalness: .3, roughness: .5 }));
      kart.position.y = p.y + .006; g.add(kart);
      const kalkan = new THREE.Mesh(new THREE.BoxGeometry(.05, .008, .042), new THREE.MeshStandardMaterial({ color: 0xa7adb8, metalness: .9, roughness: .25 }));
      kalkan.position.set(.025, p.y + .016, 0); g.add(kalkan);
      const led = new THREE.Mesh(new THREE.SphereGeometry(.009, 12, 8), new THREE.MeshBasicMaterial({ color: renk }));
      led.position.set(-.04, p.y + .016, .015); g.add(led);
      const hale = new THREE.Sprite(new THREE.SpriteMaterial({ map: S.nokta, color: renk, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
      hale.scale.setScalar(.22); hale.position.copy(led.position); g.add(hale);
      const halka = new THREE.Mesh(new THREE.RingGeometry(.13, .142, 64), new THREE.MeshBasicMaterial({
        color: renk, transparent: true, opacity: .55, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }));
      halka.rotation.x = -Math.PI / 2; halka.position.y = .004; g.add(halka);
      sc.add(g);
      const yz = etiket(ad, "#" + new THREE.Color(renk).getHexString(), 1.35); yz.position.set(p.x, p.y + .38, p.z); sc.add(yz);
      return hale;
    };
    S.haleTx = cihaz(tx, 0x5ac8fa, "VERİCİ");
    S.haleRx = cihaz(rx, 0x30d158, "ALICI 1");
    S.rx2Grup = new THREE.Group(); sc.add(S.rx2Grup);
    const ustSc = sc;
    S.haleRx2 = (() => {
      const g = new THREE.Group(); g.position.set(rx2.x, 0, rx2.z); g.rotation.y = -Math.atan2(yon2.z, yon2.x);
      const metal = new THREE.MeshStandardMaterial({ color: 0x2c2d33, metalness: .7, roughness: .35 });
      const ayak = new THREE.Mesh(new THREE.CylinderGeometry(.011, .011, rx2.y, 12), metal); ayak.position.y = rx2.y / 2; g.add(ayak);
      const taban = new THREE.Mesh(new THREE.CylinderGeometry(.08, .095, .014, 40), metal); taban.position.y = .007; g.add(taban);
      const kart = new THREE.Mesh(new THREE.BoxGeometry(.13, .012, .056), new THREE.MeshStandardMaterial({ color: 0x15171c, metalness: .3, roughness: .5 }));
      kart.position.y = rx2.y + .006; g.add(kart);
      const led = new THREE.Mesh(new THREE.SphereGeometry(.009, 12, 8), new THREE.MeshBasicMaterial({ color: 0xbf5af2 }));
      led.position.set(-.04, rx2.y + .016, .015); g.add(led);
      const hale = new THREE.Sprite(new THREE.SpriteMaterial({ map: S.nokta, color: 0xbf5af2, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
      hale.scale.setScalar(.22); hale.position.copy(led.position); g.add(hale);
      const halka = new THREE.Mesh(new THREE.RingGeometry(.13, .142, 64), new THREE.MeshBasicMaterial({
        color: 0xbf5af2, transparent: true, opacity: .55, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }));
      halka.rotation.x = -Math.PI / 2; halka.position.y = .004; g.add(halka);
      S.rx2Grup.add(g);
      const yz = etiket("ALICI 2", "#bf5af2", 1.35); yz.position.set(rx2.x, rx2.y + .38, rx2.z); S.rx2Grup.add(yz);
      return hale;
    })();
    const cizgi2 = new THREE.Line(new THREE.BufferGeometry().setFromPoints([tx, rx2]), new THREE.LineBasicMaterial({
      color: 0xbf5af2, transparent: true, opacity: .28, blending: THREE.AdditiveBlending, depthWrite: false }));
    S.rx2Grup.add(cizgi2); S.cizgi2Mat = cizgi2.material;
    const orta2 = tx.clone().add(rx2).multiplyScalar(0.5);
    const mesafe2 = etiket(`${L2.toFixed(1)} m`, "#bf5af2", 0.95);
    mesafe2.position.set(orta2.x - yan2.x * 0.55, .06, orta2.z - yan2.z * 0.55); S.rx2Grup.add(mesafe2);
    const ortaRx = rx.clone().add(rx2).multiplyScalar(0.5);
    const mesafeRx = etiket(`${rx.distanceTo(rx2).toFixed(1)} m`, "#9a9aa1", 0.9);
    mesafeRx.position.set(ortaRx.x + 0.32, .06, ortaRx.z); S.rx2Grup.add(mesafeRx);
    const N2 = 100;
    S.par2 = { N: N2, faz: new Float32Array(N2), aci: new Float32Array(N2), rho: new Float32Array(N2) };
    for (let i = 0; i < N2; i++) { S.par2.faz[i] = i / N2; S.par2.aci[i] = (i * 2.399963) % (Math.PI * 2); S.par2.rho[i] = .25 + .75 * Math.sqrt(Math.random()); }
    S.par2Geo = new THREE.BufferGeometry();
    S.par2Geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(N2 * 3), 3));
    S.par2Mat = new THREE.PointsMaterial({ map: S.nokta, color: 0xbf5af2, size: .065, transparent: true, opacity: .85, blending: THREE.AdditiveBlending, depthWrite: false });
    const noktalar2 = new THREE.Points(S.par2Geo, S.par2Mat); noktalar2.frustumCulled = false; S.rx2Grup.add(noktalar2);
    S.r2 = Math.sqrt(0.125 * L2 / 4);
    S.rx2Grup.visible = false;
    void ustSc;
    const mesafe = etiket(`${L.toFixed(1)} m`, "#9a9aa1", 1.0);
    mesafe.position.set(orta.x + yan.x * 1.05, .06, orta.z + yan.z * 1.05); sc.add(mesafe);

    // sinyal hattı + 1. Fresnel bölgesinde akan parçacıklar (2.4 GHz, λ ≈ 12.5 cm)
    const cizgi = new THREE.Line(new THREE.BufferGeometry().setFromPoints([tx, rx]), new THREE.LineBasicMaterial({
      color: 0x5ac8fa, transparent: true, opacity: .3, blending: THREE.AdditiveBlending, depthWrite: false }));
    sc.add(cizgi); S.cizgiMat = cizgi.material;
    const N = 140;
    S.par = { N, faz: new Float32Array(N), aci: new Float32Array(N), rho: new Float32Array(N) };
    for (let i = 0; i < N; i++) { S.par.faz[i] = i / N; S.par.aci[i] = (i * 2.399963) % (Math.PI * 2); S.par.rho[i] = .25 + .75 * Math.sqrt(Math.random()); }
    S.parGeo = new THREE.BufferGeometry();
    S.parGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(N * 3), 3));
    S.parMat = new THREE.PointsMaterial({ map: S.nokta, color: 0x5ac8fa, size: .07, transparent: true, opacity: .95, blending: THREE.AdditiveBlending, depthWrite: false });
    const noktalar = new THREE.Points(S.parGeo, S.parMat); noktalar.frustumCulled = false; sc.add(noktalar);
    S.r1 = Math.sqrt(0.125 * L / 4);

    // algılama bölgesi: elipsoit kabuk + bölgeyi tarayan halka
    const a = L / 2 + .15, b = .7, c = .6;
    S.kabukMat = new THREE.ShaderMaterial({ uniforms: { renk: { value: new THREE.Color(0x30d158) }, guc: { value: .4 }, us: { value: 2.4 } },
      vertexShader: RIM_V, fragmentShader: RIM_F, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending });
    const kabuk = new THREE.Mesh(new THREE.SphereGeometry(1, 72, 36), S.kabukMat);
    kabuk.scale.set(a, c, b); kabuk.position.copy(orta); kabuk.rotation.y = aci; sc.add(kabuk);
    const cember = []; for (let i = 0; i <= 96; i++) { const t = i / 96 * Math.PI * 2; cember.push(new THREE.Vector3(Math.cos(t), Math.sin(t), 0)); }
    S.taramaMat = new THREE.LineBasicMaterial({ color: 0x30d158, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false });
    S.tarama = new THREE.Line(new THREE.BufferGeometry().setFromPoints(cember), S.taramaMat);
    S.tarama.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), yon); sc.add(S.tarama);

    // zemindeki bölge izi + kişinin altındaki ışıltı
    const izG = new THREE.Group(); izG.position.set(orta.x, .003, orta.z); izG.rotation.y = aci; sc.add(izG);
    S.izMat = new THREE.MeshBasicMaterial({ map: yumusakIz, color: 0x30d158, transparent: true, opacity: .2, blending: THREE.AdditiveBlending, depthWrite: false });
    const iz = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), S.izMat); iz.rotation.x = -Math.PI / 2; iz.scale.set(a * 1.1, b * 1.5, 1); izG.add(iz);
    const elips = []; for (let i = 0; i <= 128; i++) { const t = i / 128 * Math.PI * 2; elips.push(new THREE.Vector3(Math.cos(t) * a, 0, Math.sin(t) * b)); }
    S.elipsMat = new THREE.LineBasicMaterial({ color: 0x30d158, transparent: true, opacity: .5, blending: THREE.AdditiveBlending, depthWrite: false });
    izG.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(elips), S.elipsMat));
    S.tabanMat = new THREE.MeshBasicMaterial({ map: yumusakIz, color: 0x5ac8fa, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false });
    S.taban = new THREE.Mesh(new THREE.PlaneGeometry(1.1, 1.1), S.tabanMat); S.taban.rotation.x = -Math.PI / 2; S.taban.position.set(orta.x, .005, orta.z); sc.add(S.taban);

    // düşme efektleri: ışık sütunu + yayılan halkalar
    S.isinMat = new THREE.ShaderMaterial({ uniforms: { renk: { value: new THREE.Color(0xe82127) }, guc: { value: 0 } },
      vertexShader: ISIN_V, fragmentShader: ISIN_F, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide });
    const isin = new THREE.Mesh(new THREE.CylinderGeometry(.04, .5, H, 48, 1, true), S.isinMat);
    isin.position.set(orta.x, H / 2, orta.z); sc.add(isin); S.isin = isin;
    S.soklar = [0, 1, 2].map(() => {
      const m = new THREE.MeshBasicMaterial({ color: 0xe82127, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide });
      const me = new THREE.Mesh(new THREE.RingGeometry(.95, 1, 96), m); me.rotation.x = -Math.PI / 2; me.position.set(orta.x, .006, orta.z); sc.add(me);
      return me;
    });

    // kişi: hattı dik kesecek yöne bakar, düşünce hattın üstüne boylu boyunca uzanır
    S.adam = manken(); S.adam.grup.position.set(orta.x, 0, orta.z); S.adam.grup.rotation.y = aci; sc.add(S.adam.grup);

    Object.assign(S, { r, sc, cam, tx, rx, rx2, orta, yon, yan, ust, yon2, yan2, ust2, L, L2, a, b, c, W, D, aci,
      renk: new THREE.Color(0x9a9aa1), parRenk: new THREE.Color(0x5ac8fa), sonEtkilesim: -1e9, kaos: 0, kaos2: 0, gor: 0, yat: 0, faz: 0, sal: 0 });
    S.kamera = { az: 1.12, el: .44, mesafe: 9, hedef: new THREE.Vector3(0, .55, 0) };
    S.hedefAn = S.kamera.hedef.clone(); S.mesafeAn = 9; S.zoomlandi = false;
    S.dusmeOdak = new THREE.Vector3(orta.x, .35, orta.z);
    kontrol(r.domElement);
    const boyutla = () => {
      const k = r.domElement.parentElement.getBoundingClientRect();
      r.setSize(k.width, k.height, false); cam.aspect = k.width / Math.max(1, k.height);
      // oda biraz sağa-aşağı çizilir; sol üstteki durum yazısı sahneyle çakışmasın
      if (k.width > 700) cam.setViewOffset(k.width, k.height, -k.width * .07, -k.height * .07, k.width, k.height);
      else cam.clearViewOffset();
      cam.updateProjectionMatrix();
      if (!S.zoomlandi) S.kamera.mesafe = sigMesafe();
    };
    new ResizeObserver(boyutla).observe(r.domElement.parentElement); boyutla();
    S.varsayilan = { az: S.kamera.az, el: S.kamera.el };
    S.mesafeAn = S.kamera.mesafe;
    requestAnimationFrame(kare);
  }

  function manken() {
    const mat = new THREE.ShaderMaterial({ uniforms: { renk: { value: new THREE.Color(0x5ac8fa) }, opak: { value: 0 }, zaman: { value: 0 } },
      vertexShader: HOLO_V, fragmentShader: HOLO_F, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending });
    const grup = new THREE.Group(), govdeG = new THREE.Group(); grup.add(govdeG);
    const kapsul = (r, l) => new THREE.Mesh(new THREE.CapsuleGeometry(r, l, 8, 20), mat);
    const govde = kapsul(.16, .42); govde.position.y = 1.2; govde.scale.z = .72; govdeG.add(govde);
    const kalca = kapsul(.14, .12); kalca.rotation.z = Math.PI / 2; kalca.position.y = .92; kalca.scale.y = .8; govdeG.add(kalca);
    const bas = new THREE.Mesh(new THREE.SphereGeometry(.115, 28, 20), mat); bas.position.y = 1.67; bas.scale.set(.92, 1.05, 1); govdeG.add(bas);
    const boyun = kapsul(.05, .07); boyun.position.y = 1.52; govdeG.add(boyun);
    function uzuv(x, y, r1, l1, r2, l2) {
      const omuz = new THREE.Group(); omuz.position.set(x, y, 0);
      const ustP = kapsul(r1, l1); ustP.position.y = -(l1 / 2 + r1); omuz.add(ustP);
      const dirsek = new THREE.Group(); dirsek.position.y = -(l1 + r1 * 2); omuz.add(dirsek);
      const alt = kapsul(r2, l2); alt.position.y = -(l2 / 2 + r2); dirsek.add(alt);
      govdeG.add(omuz); return { omuz, dirsek };
    }
    return { grup, govdeG, govde, mat,
      kolS: uzuv(-.235, 1.45, .05, .22, .043, .22), kolD: uzuv(.235, 1.45, .05, .22, .043, .22),
      bacakS: uzuv(-.095, .9, .07, .3, .058, .3), bacakD: uzuv(.095, .9, .07, .3, .058, .3) };
  }

  function kontrol(c) {
    let sur = null;
    const dokun = () => { S.sonEtkilesim = performance.now(); };
    c.addEventListener("pointerdown", e => { sur = { x: e.clientX, y: e.clientY }; c.setPointerCapture(e.pointerId); dokun(); });
    c.addEventListener("pointermove", e => {
      if (!sur) return;
      S.kamera.az -= (e.clientX - sur.x) * .006;
      S.kamera.el = sinirla(S.kamera.el + (e.clientY - sur.y) * .004, .06, 1.35);
      sur = { x: e.clientX, y: e.clientY }; dokun();
    });
    const birak = () => { sur = null; };
    c.addEventListener("pointerup", birak); c.addEventListener("pointercancel", birak);
    c.addEventListener("wheel", e => {
      e.preventDefault(); S.zoomlandi = true;
      S.kamera.mesafe = sinirla(S.kamera.mesafe * (1 + e.deltaY * .001), 2.5, 20); dokun();
    }, { passive: false });
    c.addEventListener("dblclick", () => {
      S.zoomlandi = false; S.kamera.az = S.varsayilan.az; S.kamera.el = S.varsayilan.el; S.kamera.mesafe = sigMesafe();
    });
  }

  // odanın tamamı görünsün diye kamera uzaklığı (ekran oranına göre)
  function sigMesafe() {
    const k = S.r.domElement.parentElement.getBoundingClientRect();
    const tanY = Math.tan(S.cam.fov * Math.PI / 360), tanX = tanY * k.width / Math.max(1, k.height);
    return sinirla(Math.hypot(S.W, S.D) / 2 / Math.min(tanX, tanY * 1.25) * 1.3, 6, 18);
  }

  let RK, KIRMIZI, CAMGOB, SICAK;
  let onceki = performance.now(), dusmeBas = null;

  function kare(t) {
    requestAnimationFrame(kare);
    const dt = Math.min(.05, Math.max(0, (t - onceki) / 1000)); onceki = t;
    const sn = t / 1000;
    const veri = KG.son || {};
    const d = veri.durum || "bekle";
    const skor = Math.max(0, veri.skor || 0);
    const hareketli = d === "hareket" || d === "guclu";
    const yerde = d === "dusme" || d === "acil";
    const durgun = d === "hareketsiz";            // duruşu bilinmiyor: ayakta ama kırmızı nabız
    const sadeceVar = d === "var" || durgun;
    const goster = hareketli || yerde || sadeceVar;
    const hedefRenk = RK[d] || RK.bekle;
    const k = 1 - Math.pow(.001, dt), kY = 1 - Math.pow(.05, dt);
    S.renk.lerp(hedefRenk, k);
    S.parRenk.lerp(goster ? hedefRenk : CAMGOB, k);

    // kamera: boştayken çok yavaş döner; alarmda kişiye yaklaşır
    const kam = S.kamera;
    if (!AZ_HAREKET && !yerde && t - S.sonEtkilesim > 6000) kam.az += dt * .035;
    S.mesafeAn = yumusak(S.mesafeAn, yerde ? kam.mesafe * .8 : kam.mesafe, kY);
    S.hedefAn.lerp(yerde ? S.dusmeOdak : kam.hedef, kY);
    const m = S.mesafeAn, cam = S.cam;
    cam.position.set(S.hedefAn.x + m * Math.cos(kam.el) * Math.cos(kam.az), S.hedefAn.y + m * Math.sin(kam.el), S.hedefAn.z + m * Math.cos(kam.el) * Math.sin(kam.az));
    cam.lookAt(S.hedefAn);

    // duvarlar (bebek evi görünümü)
    const cl = Math.hypot(cam.position.x, cam.position.z) || 1;
    for (const w of S.duvarlar) {
      const op = sinirla(-(w.n.x * cam.position.x + w.n.z * cam.position.z) / cl * 1.8, 0, 1);
      w.m.opacity = yumusak(w.m.opacity, op * .5, k); w.km.opacity = yumusak(w.km.opacity, op * .16, k);
    }

    // sinyal parçacıkları: harekette dalgalanır ve saçılır
    S.kaos = yumusak(S.kaos, hareketli ? sinirla(skor / 3, .3, 1.6) : yerde ? .12 : sadeceVar ? .06 : 0, k);
    const P = S.parGeo.attributes.position.array, par = S.par, hiz = .2 + S.kaos * .15, zz = AZ_HAREKET ? 0 : sn;
    for (let i = 0; i < par.N; i++) {
      const u = (par.faz[i] + zz * hiz) % 1, zarf = Math.sin(Math.PI * u), ac = par.aci[i] + zz * .5;
      const rr = S.r1 * par.rho[i] * zarf * (1 + S.kaos * .6 * Math.sin(u * 22 - zz * 7 + i));
      const sap = S.kaos * .06 * zarf;
      const cx = Math.cos(ac) * rr + (Math.random() - .5) * sap, cy = Math.sin(ac) * rr * .85 + (Math.random() - .5) * sap;
      const s = u * S.L;
      P[i * 3] = S.tx.x + S.yon.x * s + S.yan.x * cx + S.ust.x * cy;
      P[i * 3 + 1] = S.tx.y + S.yon.y * s + S.yan.y * cx + S.ust.y * cy;
      P[i * 3 + 2] = S.tx.z + S.yon.z * s + S.yan.z * cx + S.ust.z * cy;
    }
    S.parGeo.attributes.position.needsUpdate = true;
    S.parMat.color.copy(S.parRenk); S.cizgiMat.color.copy(S.parRenk);

    // 2. Alıcı (RX2) hattı ve parçacıkları
    const rx2Aktif = !!(veri.rx2 && veri.rx2.aktif);
    S.rx2Grup.visible = rx2Aktif;
    if (rx2Aktif) {
      const skor2 = Math.max(0, veri.rx2.skor || 0);
      S.kaos2 = yumusak(S.kaos2, skor2 > 1 ? sinirla(skor2 / 3, .3, 1.6) : goster ? .08 : 0, k);
      const P2 = S.par2Geo.attributes.position.array, par2 = S.par2, hiz2 = .2 + S.kaos2 * .15;
      for (let i = 0; i < par2.N; i++) {
        const u = (par2.faz[i] + zz * hiz2) % 1, zarf = Math.sin(Math.PI * u), ac = par2.aci[i] + zz * .5;
        const rr = S.r2 * par2.rho[i] * zarf * (1 + S.kaos2 * .6 * Math.sin(u * 22 - zz * 7 + i));
        const sap = S.kaos2 * .06 * zarf;
        const cx = Math.cos(ac) * rr + (Math.random() - .5) * sap, cy = Math.sin(ac) * rr * .85 + (Math.random() - .5) * sap;
        const s = u * S.L2;
        P2[i * 3] = S.tx.x + S.yon2.x * s + S.yan2.x * cx + S.ust2.x * cy;
        P2[i * 3 + 1] = S.tx.y + S.yon2.y * s + S.yan2.y * cx + S.ust2.y * cy;
        P2[i * 3 + 2] = S.tx.z + S.yon2.z * s + S.yan2.z * cx + S.ust2.z * cy;
      }
      S.par2Geo.attributes.position.needsUpdate = true;
      S.haleRx2.scale.setScalar(.2 * (1 + .06 * Math.cos(sn * 3)));
    }

    // bölge kabuğu, tarama halkası, zemin izi
    const kGuc = yerde ? .9 + .3 * Math.sin(sn * 6) : hareketli ? .45 + Math.min(skor, 5) * .1 : sadeceVar ? .5 + .1 * Math.sin(sn * 1.6) : .35;
    S.kabukMat.uniforms.guc.value = yumusak(S.kabukMat.uniforms.guc.value, kGuc, k);
    S.kabukMat.uniforms.renk.value.copy(S.renk);
    const us = (zz * (hareketli ? .55 : .22)) % 1, xs = (us - .5) * S.L, rs = Math.sqrt(Math.max(0, 1 - xs * xs / (S.a * S.a)));
    S.tarama.position.copy(S.tx).addScaledVector(S.yon, us * S.L);
    S.tarama.scale.set(Math.max(.001, S.b * rs), Math.max(.001, S.c * rs), 1);
    S.taramaMat.opacity = Math.sin(Math.PI * us) * (yerde ? .15 : .5); S.taramaMat.color.copy(S.renk);
    const izOp = yerde ? .35 + .15 * Math.sin(sn * 5) : hareketli ? .2 + Math.min(skor, 4) * .05 + .04 * Math.sin(sn * 8) : .16;
    S.izMat.opacity = yumusak(S.izMat.opacity, izOp, k); S.izMat.color.copy(S.renk); S.elipsMat.color.copy(S.renk);
    const nab = 1 + .06 * Math.sin(sn * 3);
    S.haleTx.scale.setScalar(.2 * nab); S.haleRx.scale.setScalar(.2 * (2 - nab));

    // kişi (hologram) ve tahmini 2B konum takibi
    const A = S.adam;
    const hedefX = veri.konum ? (veri.konum.x - S.W / 2) : S.orta.x;
    const hedefZ = veri.konum ? (veri.konum.y - S.D / 2) : S.orta.z;
    const dx = hedefX - A.grup.position.x, dz = hedefZ - A.grup.position.z;
    A.grup.position.x = yumusak(A.grup.position.x, hedefX, kY);
    A.grup.position.z = yumusak(A.grup.position.z, hedefZ, kY);
    if (hareketli && Math.hypot(dx, dz) > 0.04) {
      const hedefYon = Math.atan2(dx, dz);
      let fark = hedefYon - A.grup.rotation.y;
      while (fark > Math.PI) fark -= Math.PI * 2;
      while (fark < -Math.PI) fark += Math.PI * 2;
      A.grup.rotation.y += fark * Math.min(1, dt * 6);
    }
    S.taban.position.x = A.grup.position.x; S.taban.position.z = A.grup.position.z;
    S.isin.position.x = A.grup.position.x; S.isin.position.z = A.grup.position.z;
    S.soklar.forEach(me => { me.position.x = A.grup.position.x; me.position.z = A.grup.position.z; });
    S.dusmeOdak.set(A.grup.position.x, .35, A.grup.position.z);
    S.gor = yumusak(S.gor, goster ? (durgun ? .7 + .3 * Math.sin(sn * 4) : sadeceVar ? .62 : 1) : 0, Math.min(1, kY * 1.6));
    A.grup.visible = S.gor > .01;
    A.mat.uniforms.opak.value = S.gor;
    A.mat.uniforms.zaman.value = zz;
    A.mat.uniforms.renk.value.lerp(yerde || durgun ? KIRMIZI : hareketli ? SICAK : CAMGOB, k);
    // düşme: hızlanarak devrilir, küçük bir sekme; kalkış yavaş
    if (yerde && dusmeBas === null) dusmeBas = sn;
    if (!yerde) dusmeBas = null;
    let sekme = 0;
    if (dusmeBas !== null) {
      const p = sinirla((sn - dusmeBas) / .75, 0, 1);
      S.yat = Math.max(S.yat, p * p);
      sekme = Math.sin(sinirla((sn - dusmeBas - .75) / .3, 0, 1) * Math.PI) * .06;
    } else S.yat = yumusak(S.yat, 0, kY);
    A.govdeG.rotation.x = -S.yat * Math.PI / 2 + sekme;
    A.govdeG.position.z = S.yat * .85; A.govdeG.position.y = S.yat * .13;
    // yürüme döngüsü ve nefes
    S.sal = yumusak(S.sal, hareketli ? (d === "guclu" ? .7 : .55) : 0, k);
    S.faz += dt * (d === "guclu" ? 9 : 5.5) * (hareketli ? 1 : 0);
    const sf = Math.sin(S.faz), sal = S.sal;
    A.kolS.omuz.rotation.x = sf * sal; A.kolD.omuz.rotation.x = -sf * sal;
    A.bacakS.omuz.rotation.x = -sf * sal * .9; A.bacakD.omuz.rotation.x = sf * sal * .9;
    A.bacakS.dirsek.rotation.x = Math.max(0, sf) * sal; A.bacakD.dirsek.rotation.x = Math.max(0, -sf) * sal;
    A.kolS.dirsek.rotation.x = -.2 - Math.abs(sf) * sal * .4; A.kolD.dirsek.rotation.x = -.2 - Math.abs(sf) * sal * .4;
    A.grup.position.y = Math.abs(Math.sin(S.faz)) * .025 * (sal / .55);
    const nefes = sadeceVar || yerde ? Math.sin(sn * 1.7) * .02 : 0;
    A.govde.scale.set(1 + nefes, 1, .72 * (1 + nefes));

    S.tabanMat.color.copy(A.mat.uniforms.renk.value);
    S.tabanMat.opacity = S.gor * (yerde ? .75 : .35);
    S.taban.scale.set(1 + S.yat * .25, 1 + S.yat * 1.3, 1);

    // düşme: ışık sütunu + yayılan halkalar
    S.isinMat.uniforms.guc.value = yumusak(S.isinMat.uniforms.guc.value, yerde ? .5 + .2 * Math.sin(sn * (d === "acil" ? 9 : 5)) : 0, k);
    S.soklar.forEach((me, i) => {
      const f = (sn * (d === "acil" ? .9 : .6) + i / 3) % 1;
      me.scale.setScalar(.25 + f * 2.2);
      me.material.opacity = yerde ? (1 - f) * .6 : yumusak(me.material.opacity, 0, k);
    });

    S.r.render(S.sc, cam);
  }

  window.Sahne = { kur };
})();
