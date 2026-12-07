# SETUP-LOG — BAND Desktop di VM ini (Linux headless)

Tanggal: 7 Des 2026, ±19:40–20:05 WIB. Mesin: Ubuntu 24.04 (noble) x86_64, headless, tanpa DISPLAY (dipakai `xvfb-run`).
Folder unduhan & alat: `~/workspace/tools/band/`.

## Yang diunduh (dari downloads.band.ai resmi)

| Berkas | Ukuran | Isi |
|---|---|---|
| `jam-amd64.deb` | 18.596.476 byte | Paket `band-desktop` 0.6.2 — aplikasi desktop saja (`/usr/bin/band-desktop` + sumber daya `/usr/lib/Band`) |
| `band-amd64.deb` | 53.535.760 byte | Paket `band` 0.6.2 — `/usr/bin/band` (CLI), `/usr/bin/jam`, `/usr/bin/jamd` (daemon) |

Catatan penting: panduan resmi menyebut CLI/daemon "dibundel" aplikasi, tetapi .deb Linux 0.6.2
ternyata hanya berisi aplikasi desktop dan menyatakan `Depends: band`. Paket `band` terpisah ada di
folder unduhan yang sama (`downloads.band.ai/desktop/latest/linux/band-amd64.deb`) dan wajib dipasang
sendiri; tanpa itu aplikasi menyala tetapi daemon tidak bisa spawn (`could not spawn daemon jamd=...
No such file or directory`, "Band CLI was not found in the desktop bundle or on PATH").

## Yang terpasang dan terverifikasi

- Dependensi sistem via apt: `libwebkit2gtk-4.1-0` (2.52.6) + `libayatana-appindicator3-1` dan dependensinya — terpasang bersih.
  (Jalur apt biasa macet di mirror `mirror.cogentco.com` yang menggantung; update dijalankan sekali dengan
  sumber khusus `azure.archive.ubuntu.com` saja, setelah itu install normal jalan.)
- `dpkg -l`: `band 0.6.2` = ii, `band-desktop 0.6.2` = ii (keduanya terpasang resmi via dpkg, bukan sekadar ekstrak;
  salinan ekstrak `dpkg-deb -x` tetap disimpan di `~/workspace/tools/band/extracted/` sebagai cadangan).
- `band --version` → `band 0.6.2`; `jamd --version` → `0.6.2`.
- Runtime coding-agent: **OpenCode 1.19.6** (`npm install -g opencode-ai`, terpasang di `/usr/bin/opencode`, `opencode --version` terverifikasi).
  OpenCode adalah salah satu runtime yang didukung BAND Desktop (dideteksi dari PATH di Settings > Integrations).

## Readiness (dijalankan dan dilihat sendiri)

Aplikasi dijalankan headless: `xvfb-run -a /usr/bin/band-desktop` — jendela utama tampil di display virtual,
aplikasi men-spawn daemon dari `/usr/bin/jamd`, log: `desktop daemon startup health health=Healthy`.
Aplikasi + daemon **dibiarkan menyala** di VM ini.

`band daemon status` →
```
daemon running (v0.6.2)
```

`band doctor` (ringkasan) →
```
[ok]   daemon reachable (v0.6.2)
[ok]   deployment app.band.ai (CompiledCloud)
[warn] no accounts configured — run `band init`
[info] no peers; tidak ada live runtime yang bisa di-probe
```

`band preflight` (ringkasan) →
```
[ok]   Band 0.6.2
[ok]   daemon running (v0.6.2)
[ok]   terminal CLI: /usr/bin/band (v0.6.2)
[FAIL] Band account: record not found; configure with `band init`
[FAIL] Claude Code integration: not installed (wajar — runtime yang dipasang di sini OpenCode, bukan Claude Code)
→ not ready: dua baris FAIL di atas
```

## Blocker yang tersisa (jujur, belum selesai)

1. **Sign-in akun BAND di mesin ini belum dilakukan.** Desktop sedang berhenti di setup wizard (langkah Sign in to Band)
   dan CLI meminta `band init`. Ini langkah bersama Baginda (masuk akun BAND lewat browser) — sengaja TIDAK
   dikerjakan dalam sesi pemasangan ini. Akibatnya: kursi agen belum bisa dibuat dan room belum ada.
2. **OpenCode belum punya akses model.** OpenCode terpasang dan jalan, tetapi belum ada penyedia model yang
   masuk (auth penyedia belum diatur). Tidak ada API key yang dimasukkan dalam sesi ini; pengaturan kredensial
   model adalah langkah terpisah bersama Baginda.
3. **4 kursi agen belum dibuat** — menunggu sign-in (blocker 1). Berkas mandatnya sudah siap di `mandates/`.
4. Baris preflight "Claude Code integration: not installed" bukan kegagalan untuk rencana kita (runtime = OpenCode),
   tetapi bila nanti ingin memakai Claude Code sebagai runtime tambahan, plugin `band plugin install` baru bisa jalan setelah Claude Code terpasang.

## Update 7 Des ~20:25 WIB — sign-in done, runtime hunt
- `band init` device flow completed: whoami = Brillian Fikhra Andrian @kangrian07; doctor shows 1 account OK after jamd restart.
- Seat creation via OpenCode FAILED: peer timed out connecting. Root cause chain: OpenCode has no provider auth; its built-in free models (opencode/*) all answer FreeUsageLimitError (global free limit reached tonight, verified by direct API calls).
- Gemini CLI 0.72.1 installed as alternative runtime; Google OAuth code flow completed twice but the CLI then dropped the OAuth credentials and fell back to asking for a Gemini API key (settings selectedType flipped to gemini-api-key, oauth_creds.json removed). Not pursued further tonight.
- Antigravity CLI (agy 1.5.21) already present and signed in on this VM (answered a test prompt OK). BAND provider `antigravity-acp` (Band-managed 1.4.0, 336 MB) downloading; seats to be created on the Antigravity ACP transport once installed.

## Update 7 Des ~20:37 WIB — seat creation blocked on BAND realtime websocket
- Antigravity provider `antigravity-acp` installed (Band-managed 1.4.0). `agy` itself verified working and signed in.
- Seat creation attempted on BOTH transports (opencode, then acp/antigravity): both end with "timed out waiting for peer dark-factory-fc8be66c to connect".
- Daemon log shows the cause: the BAND room-feed websocket repeatedly fails with "ws connect: received corrupt message of type InvalidContentType" and backs off up to 300 s, while plain HTTPS to app.band.ai/auth.band.ai returns 200. Reading: REST works through this VM's egress proxy, the realtime websocket does not, so local peers cannot attach to the BAND hub from this VM.
- Everything else is ready: account + machine sign-in, daemon, providers, mandate files, public repo. Next options: retry on a different network path (e.g. run the factory seats from the Box machine), or retest later in case the proxy path changes.

## Update 7 Des ~20:48 WIB — Box route also blocked at peer connect
- Box (Ubuntu 24.04, US network) fully set up: band+jam 0.6.2, daemon running, device sign-in completed (whoami Brillian @kangrian07, same account id), repo cloned to ~/work/noesis-dark-factory, antigravity-acp provider installed in ~7 s.
- Seat creation on Box (acp/antigravity) failed the SAME way as on the VM: "timed out waiting for peer to connect"; peer log Starting → Reconnecting ×5 → Stopped.
- Box daemon log adds the clearer error: room-feed websocket fails with "Network is unreachable (os error 101)" while plain HTTPS to app.band.ai returns 200. On the VM the same feed failed with "received corrupt message of type InvalidContentType". Both sandboxes break the BAND realtime socket; REST works, the hub socket peers need does not.
- Box hibernated after the attempt (credit burn stopped). Box write tools added for this task removed again; the earlier Zendesk widening left untouched.
- Conclusion tonight: seats cannot be created from either machine until BAND's realtime socket works from a sandboxed network. Retry at the 12 Dec task reveal (and/or try the Desktop GUI room flow in Box, which uses the same daemon). All other prep is done and pushed.
