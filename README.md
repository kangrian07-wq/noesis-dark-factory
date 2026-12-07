# Noesis Dark Factory — Persiapan Dark Factory Hackathon (BAND × Starfield Labs)

Status pendaftaran: **Approved** di Starfield Labs (4 Des 2026).
Hadiah total $3.500 (BAND $750/$500/$250 + Starfield small-model $1.000/$600/$400).
Tugas rahasia dibuka sekitar **12 Des 2026**. Kick-off **14 Des 17:00 UTC (15 Des 00:00 WIB)**.
Submisi tutup **21 Des 17:00 UTC (22 Des 00:00 WIB)**.

## Isi folder ini

- `FACTORY.md` — desain pabriknya: 4 kursi agen, alur tahap, protokol serah-terima, aturan keras.
- `mandates/` — berkas mandat generik tiap kursi (syarat lomba: generik, tanpa detail tugas):
  - `01-lead.md` — perencana dan penjaga tahap
  - `02-builder.md` — pembangun
  - `03-tester.md` — pemeriksa buta (tes ditulis dari kriteria, sebelum melihat kode)
  - `04-auditor.md` — satu-satunya pemberi vonis terima/tolak
- `room-export/` — tempat menaruh ekspor room BAND Desktop hasil kerja pabrik (syarat submisi).
- `practice-runs/` — catatan latihan sebelum kick-off.

## Yang sudah siap

- [x] Terdaftar dan Approved di Starfield Labs
- [x] FACTORY.md tertulis
- [x] 4 berkas mandat generik tertulis (syarat minimal 3 kursi)
- [x] Repo GitHub publik LIVE: https://github.com/kangrian07-wq/noesis-dark-factory (semua berkas terunggah dan terverifikasi 7 Des 2026)

## Yang masih harus dikerjakan

### Langkah Baginda (sekali jalan)
- [x] Buat akun BAND gratis di https://app.band.ai (tanpa kartu) — SELESAI 7 Des 2026 19:36 WIB, akun Brillian Fikhra Andrian (kangrian07@gmail.com), akun personal tanpa workspace bernama; dashboard web tidak memuat pembuatan kursi (kursi dibuat di BAND Desktop)
- [x] Buat repo GitHub **publik** kosong bernama `noesis-dark-factory` di akun kangrian07-wq — SELESAI dibuat Baginda 7 Des 2026 19:36 WIB

### Langkah Noesis (setelah dua langkah di atas)
- [x] Unduh dan pasang BAND Desktop + CLI + plugin coding-agent, jalankan readiness check-nya — SELESAI 7 Des 2026 di VM ini: band-desktop 0.6.2 + band CLI/jamd 0.6.2 terpasang via dpkg, daemon BERJALAN (`band daemon status` → daemon running v0.6.2; doctor: daemon + deployment [ok]), runtime OpenCode 1.19.6 terpasang. Detail + blocker di `SETUP-LOG.md`. Yang belum: sign-in akun BAND di mesin ini (`band init` / wizard, langkah bersama Baginda) dan auth model untuk OpenCode
- [ ] Buat 4 kursi agen di BAND Desktop, tempel isi `mandates/` sebagai mandat tiap kursi
- [ ] Hubungkan model open-weight kecil lewat API (strategi small-model untuk hadiah Starfield)
- [x] Dorong folder ini ke repo publik
- [ ] Satu latihan penuh (practice run) dengan tugas contoh sebelum 14 Des, dicatat di `practice-runs/`

## Syarat submisi (dari halaman resmi, jangan sampai kena diskualifikasi)

- Minimal 3 kursi agen coding di BAND Desktop, masing-masing dengan berkas mandat sendiri.
- Mandat wajib generik: tanpa jalur endpoint, nama field, kode error, atau detail tugas apa pun.
- Satu repo GitHub publik yang bisa di-clone juri tanpa akun BAND; isinya mandat, FACTORY.md, dan ekspor room.
- Video maksimal 5 menit **wajib** memuat rekaman room BAND Desktop; tanpa itu diskualifikasi.
- Layanan harus bisa dibangun dan jalan dari kontainer bersih **tanpa jaringan keluar**; tidak jalan = skor nol.
- Formulir submisi: nama tim, nama proyek, deskripsi, presentasi PDF, video demo (tautan YouTube atau unggahan), repo publik.
