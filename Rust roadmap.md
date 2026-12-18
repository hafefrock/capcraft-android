# CapCraft — Roadmap Lengkap Mesin Rust & Build Otomatis GitHub

Dokumen ini menjadi panduan menyeluruh dari **build Rust otomatis di GitHub Actions (tanpa memasukkan `.so` manual)** hingga **roadmap pengembangan fitur maksimal untuk mesin Rust** (GPU `wgpu`, AI Vision, Audio/Speech, serta ekspansi animasi teks, efek, dan transisi).

> **Legenda:** `[x]` = sudah diverifikasi ada di repo. `[ ]` = belum. Setiap centang harus bisa dicek di isi repo atau log Actions, bukan sekadar rencana.
> **Terakhir diselaraskan dengan isi repo: 2026-12-18** (audit ulang terhadap `main` di commit `8dd1ae9`: ke-12 commit merge yang dikutip ada di riwayat, 13 simbol JNI diekspor dan 13 `external fun` di Kotlin, 6 crate engine di `RUST/Cargo.toml`, 128 + 122 paket efek, `RUST/Cargo.lock` 4.272 baris `version = 4`, struktur job workflow sesuai; sesudahnya ditambah PR #13).

---

## 0. Kondisi Baseline Saat Ini (Sudah Tersambung di Kotlin)

Jembatan JNI di Kotlin (`app/src/main/java/io/github/artcraftandroid/capcraft/core/NativeRustBridge.kt`) memanggil **12 fungsi** dari `libconcat_android.so` untuk `arm64-v8a` & `armeabi-v7a`. Library mengekspor **13 simbol**: yang ke-13, `nativeEngineInfo`, adalah uji penautan mesin; ia dideklarasikan di Kotlin dan dipanggil sekali di thread latar saat library dimuat (hasilnya hanya dicatat ke log debug). Sumber Rust-nya ada di `RUST/crates/concat-android/src/` (`lib.rs` dan `speech.rs`).

| Domain | Simbol JNI di `NativeRustBridge.kt` | Capability ID | Lokasi Pemakaian di Kotlin |
| :--- | :--- | :--- | :--- |
| Info Engine | `nativeVersion`, `nativeCapabilitiesJson` | — | `NativeRustBridge.kt` |
| Vision Cutout | `nativeCutoutMask`, `nativeApplyBrush` | `vision.cutout.selfie`, `vision.brush.mask` | `CutoutMasks.kt`, `MediaTools.kt` |
| Vision Motion | `nativeTrackCameraMotion` | `vision.camera.motion` | `MediaTools.kt` (`track`, `cameraTrack`, `stabilize`) |
| Vision Optical Flow (*) | `nativeEstimateOpticalFlow` | `vision.optical-flow.motion` | `NativeRustBridge.estimateOpticalFlow` |
| Vision Enhance | `nativeEnhanceFrame` | `vision.enhance.real-esrgan` | `NativeRustBridge.enhanceBitmap` (klip gambar) |
| Media FFmpeg | `nativeProbeMedia`, `nativeDecodeMediaFrame` | `media.ffmpeg.probe`, `media.ffmpeg.software-decode-frame` | `MediaProbeAndThumbs.kt` (pelengkap & fallback) |
| Speech STT | `nativeWhisperTranscribe` | `speech.whisper.offline-captions` | `MediaTools.kt` + `SpeechModels.kt` |
| Speech TTS | `nativeKokoroTts` | `speech.kokoro.tts-wav` | `MediaTools.kt` + `SpeechModels.kt` |
| Voice Denoise | `nativeDenoisePcm` | `speech.gtcrn.voice-denoise-wav` | `MediaTools.kt` + `PlaybackEngine.kt` |

(*) Saat ini `nativeEstimateOpticalFlow` memakai `Tracker` yang sama dengan `nativeTrackCameraMotion` (satu transformasi similaritas per pasangan frame). Ini **belum** optical flow padat/blok.

> **Aturan kompatibilitas proyek Android yang wajib dijaga:**
> `namespace = "io.github.artcraftandroid.capcraft"`, `applicationId = "com.aistudio.capcraft.krmvqx"`, `minSdk = 29`, `compileSdk = 36`, `targetSdk = 36`. Jangan ubah `signingConfigs` atau `debug.keystore*`, dan selalu jaga sinkronisasi budget RAM dengan `AutoAdaptiveGovernor.kt` serta `trimMemory(level)` di `Models.kt`.

### Status Integrasi Native Rust & Backlog GitHub (`MESIN RUST`)
*(Fitur Android/Kotlin murni — Media3 Transformer fallback, ML Kit Pose/Face/Retouch, Motion Blur & Deflicker, Tipografi Teks Pro, AGSL `RuntimeShader`, dan `rive-android` — sudah ada di modul Kotlin; sisa item di bawah adalah pekerjaan Rust/NDK di GitHub Actions.)*

- [x] **Bridge Rust Vision, Media & Speech (`NativeRustBridge.kt` ↔ `libconcat_android.so`)**:
  - 12 simbol JNI tersambung di Kotlin dan diekspor di Rust, dengan fallback Kotlin bila library gagal dimuat.
  - Library native (`libconcat_android.so`, `libonnxruntime.so`, `libsherpa-onnx-c-api.so`, `libc++_shared.so`) untuk `arm64-v8a` & `armeabi-v7a` **dibuat oleh GitHub Actions dan dibungkus ke APK**; folder `app/src/main/jniLibs/` sengaja tidak di-commit (commit `c40e099`).
- [ ] **Tambahan Simbol JNI yang Masih Perlu Dikerjakan**:
  - [x] `nativeEstimateOpticalFlow` (diekspor, masih versi tracker — lihat Tahap 3).
  - [x] `nativeEnhanceFrame` (diekspor dari `concat-vision/enhance.rs`).
  - [x] `nativeEngineInfo` (diekspor, dideklarasikan di Kotlin, dan terbukti jalan di HP; lihat Tahap 2).
  - [ ] Ekspor JNI pose/face/retouch.
  - [ ] Ekspor JNI deflicker.
- [ ] **Opsi Native Performa Tinggi**:
  - `resvg` / `ThorVG` (akselerator opsional untuk render SVG kompleks di CPU/Rust).
  - `Google Oboe` (playback audio C++ ultra-low-latency & monitoring rekaman suara).
  - `wgpu-3D / Rend3` (jika seluruh kompositor dipindahkan ke pipeline Rust `concat-render` penuh).

---

## 1. Tahap 1 — Build Rust Penuh di GitHub (Tanpa Upload `.so` Manual)

**Status: selesai.** Workspace yang di-build ada di **`RUST/`**: 5 crate di dalam foldernya (`concat-core`, `concat-project`, `concat-vision`, `concat-media`, `concat-android`), ditambah 6 crate engine dari `src/` yang menjadi anggota lewat path (`concat-effects`, `concat-render`, `concat-export`, `concat-text`, `concat-host`, `concat-speech`). Tiga crate lain di `src/` (`concat-project`, `concat-media`, `concat-vision`) adalah salinan identik dari yang ada di `RUST/crates/`; yang dipakai build adalah salinan di `RUST/`. `src/` sendiri tidak punya `Cargo.toml` root dan tidak membutuhkannya.

- [x] **Workspace root `RUST/Cargo.toml` + `RUST/Cargo.lock`**: `resolver = "3"`, edition 2024, `[workspace.dependencies]` (termasuk `ort` `load-dynamic`), dan `[profile.release]` mobile (`opt-level = 3`, `lto = "thin"`, `codegen-units = 1`, `panic = "abort"`, `strip = "symbols"`).
- [x] **`concat-core` dan `concat-android`** ada di `RUST/crates/`; `concat-android` menghasilkan `libconcat_android.so` dengan 13 simbol JNI.
- [x] **Dukungan ABI 32-bit `armeabi-v7a` (Redmi A3)**: `armv7-linux-androideabi` ada di workflow, dan `RUST/build-android.sh` membangun FFmpeg statis untuk kedua target.
- [x] **Workflow otomatis `.github/workflows/android-rust-2job.yml`** (nama workflow "Android Rust bridge"). Job `rust`: Rust 1.93.1 + NDK 27.2.12479018, pemeriksaan `Cargo.lock` terbaru (`cargo metadata --locked`), ambil Sherpa-ONNX (`RUST/fetch-sherpa-android.sh`), build kedua ABI (`RUST/build-android.sh`), verifikasi 13 simbol JNI, laporan ukuran library native di ringkasan run, `cargo test` untuk `concat-core`/`concat-project`/`concat-vision`/`concat-effects`/`concat-render`/`concat-text`, dan langkah "Compile-check engine crates for Android" (meng-compile `concat-export`, `concat-host`, dan `concat-speech` bersama `concat-android` untuk kedua ABI). Job `engine-tests` (paralel dengan `rust`): memasang FFmpeg 8.1.2 dari conda-forge (`mamba-org/setup-micromamba`) dan renderer Vulkan perangkat lunak (`mesa-vulkan-drivers`, lavapipe), lalu dua perintah `cargo test --locked --no-fail-fast`: `concat-render` dan `concat-export` dengan `CONCAT_REQUIRE_GPU=1` (gagal keras, tidak melewati, bila adapter hilang), serta `concat-media`/`concat-host`/`concat-speech` tanpa kewajiban GPU; langkah gagal bila salah satunya gagal. Job `apk` (setelah `rust` dan `engine-tests`): mengambil library dari artifact `jni-libs`, cache Gradle (`gradle/actions/setup-gradle@v4`), build `:app:assembleDebug` dengan ulang otomatis sampai 3 kali hanya bila gagal karena unduhan, cek 4 library ada di APK untuk kedua ABI dan tanpa `x86_64`, lalu upload artifact `capcraft-android-rust-debug` (APK). Job `update-lock` (hanya manual, dengan `update_lock` dicentang): membuat ulang `RUST/Cargo.lock` dengan toolchain yang sama dan meng-commit-nya ke branch.
- [x] **Run Actions terbaru hijau** (dikonfirmasi pengguna setelah commit `5a07374`, 2026-12-11; di PR #1 sampai #13 setelah tiap perubahan; dan di `main` setelah workflow dua job dipasang, 2026-12-12).
- [x] **Verifikasi `nm` di workflow mencakup seluruh 13 simbol JNI** (12 sejak commit `5a07374`; `nativeEngineInfo` ditambah di PR #7, run hijau).
- [x] **Workflow dipisah jadi dua job**: `rust` untuk semua push/PR, `apk` hanya untuk push ke `main` dan run manual (commit `ccc537a`; `android-rust.yml` lama dihapus di `a29742d`). Konsekuensi: masalah yang hanya muncul saat mengemas APK (termasuk kompilasi Kotlin) baru terlihat lewat run manual di branch atau setelah merge ke `main`, bukan di run PR otomatis.
- [x] **Perkuat job `apk` terhadap gangguan jaringan Gradle** (PR #13, merge `a8f0ec2`): plugin `org.jetbrains.kotlin.plugin.compose` 2.3.21 sempat gagal terunduh dua kali di dua hari berbeda (run PR #6 dan run manual PR #8), keduanya hijau setelah run ulang. Kini ada cache Gradle dan ulang otomatis sampai 3 kali **hanya untuk kegagalan unduhan** (plugin tidak ditemukan, `Could not resolve/GET`, timeout, koneksi terputus, status 429/5xx); galat lain, mis. kompilasi Kotlin, langsung gagal. Logika ulang diuji dengan `gradlew` palsu untuk tiga skenario (unduhan gagal lalu sukses → sukses di percobaan ke-3; galat kompilasi → tidak diulang; unduhan gagal terus → menyerah setelah 3). Run manual di branch: ketiga job hijau, `apk` sekitar 4 menit. Catatan jujur: run itu hijau di percobaan pertama, jadi perilaku ulang belum pernah terpicu oleh gangguan sungguhan.
- [x] **`RUST/Cargo.lock` diperbarui dan dijaga** (PR #10, merge `e463ade`): lockfile yang di-commit sebelumnya belum mencakup dependensi crate engine (lock berubah 1.892 baris saat dicoba lokal; CI meregenerasinya tiap run sehingga versi bisa bergeser). Kini lock dibuat dengan toolchain CI (Rust 1.93.1) lewat tombol `update_lock`, berisi 4.272 baris (`version = 4`), terverifikasi lulus `cargo metadata --locked` baik di CI maupun lokal (Rust 1.100.1). Langkah pertama job `rust` kini gagal bila dependensi berubah tanpa lock; perbaikannya cukup menjalankan workflow manual dengan `update_lock` dicentang. Catatan: langkah build lain (`build-android.sh`, `cargo test` di job `rust`, compile-check) belum memakai `--locked` sendiri; pemeriksaan di awal job yang menjaganya.
- [x] **Toolchain Rust lokal untuk verifikasi sebelum CI** (2026-12-14): Rust 1.100.1 dipasang di lingkungan kerja lewat conda-forge (`micromamba`), sehingga `cargo test -p concat-effects -p concat-render` bisa dijalankan dan diukur sebelum push (dipakai di PR #9 dan #10). Pada 2026-12-16 ditambah FFmpeg 8.1, `libclang`, dan toolchain C++/cmake sehingga tes `concat-media`/`concat-export`/`concat-host`/`concat-speech` juga bisa dijalankan lokal. Pada 2026-12-17 ditambah lavapipe (`mesa-vulkan-drivers` lewat `apt`), sehingga tes GPU kini benar-benar menggambar di lokal dengan `CONCAT_REQUIRE_GPU=1`. Pelajaran yang sudah terbukti: tanpa driver Vulkan, tes GPU melewati diri dan hasil "lulus" lokal untuk jalur gambar tidak bisa dipercaya; empat tes `concat-export` yang menggambar baru ketahuan gagal di CI sampai lavapipe dipasang.
- [ ] **Bersihkan sisa kerja** (terverifikasi 2026-12-18):
  - [x] `.github/workflows/apply-lazy-shaders.yml` sudah dihapus dari `main` (commit `ce4fca5`, oleh pemilik repo). Folder `patches/` (berisi `lazy-shaders.py`) boleh dibiarkan sebagai dokumentasi, atau dihapus.
  - [ ] Tujuh cabang yang sudah digabung masih ada: `rust-engine-info`, `rust-engine-probe`, `rust-engine-tests`, `rust-gpu-tests`, `rust-lazy-shaders`, `rust-lockfile`, `ci-apk-retry`. Aman dihapus (tombol "Delete branch" di halaman PR masing-masing).
  - [ ] Peringatan cargo `unused workspace dependency concat-speech` (`RUST/Cargo.toml` baris 35): tidak ada crate di workspace yang bergantung pada `concat-speech`. Hilang sendiri saat `concat-android` memakainya, atau hapus entri itu bila tidak jadi.
  - Catatan: cabang `dev` yang ada di awal pekerjaan ini sudah tidak ada di repo (tidak dihapus oleh sesi ini).

> **Catatan penting `jniLibs`:** pastikan hanya ada **satu versi `libc++_shared.so` per ABI** di `app/src/main/jniLibs/<abi>/` agar task Gradle `mergeDebugJniLibFolders` tidak bentrok.

---

## 2. Tahap 2 — Mengaktifkan Pipeline GPU & Export Penuh (`concat-render` + `concat-export`)

Saat ini Kotlin masih merender preview/export melalui `GpuSceneRenderer.kt` dan `FrameCompositor.kt`. Seluruh crate engine (`concat-render` dengan kompositor `wgpu`, `concat-export`, `concat-effects`, `concat-text`, `concat-host`, `concat-speech`) **sudah masuk workspace `RUST/`, terkompilasi untuk Android, dan tesnya jalan di CI (jalur GPU dibuktikan di lavapipe)**. `concat-effects`, `concat-export`, dan `concat-render` kini juga **tertaut ke dalam `libconcat_android.so` dan terbukti termuat di HP** (Redmi A3, `armeabi-v7a`), tetapi belum ada fungsi mesin yang dipakai aplikasi.

- [x] **Prasyarat: masukkan crate engine dari `src/` ke workspace `RUST/`**, satu crate per PR, dan pastikan tiap crate lulus `cargo test`/`cargo check` di Actions. Caranya: kode tetap di `src/crates/<crate>` (tidak disalin), lalu `RUST/Cargo.toml` menambah `../src/crates/<crate>` ke `members` dan `[workspace.dependencies]`, dan manifest crate diberi `workspace = "../../../RUST"` di `[package]`. Dependensi ke crate lain di manifest harus `.workspace = true`, bukan `path = "../..."` (itu menunjuk salinan duplikat di `src/`). **Sebelum tiap crate, cek riwayat git untuk file yang terhapus oleh commit `064f725`** (`Cargo.toml`, `build.rs`, folder aset) dan pulihkan dari sana. Urutan dependensi (dari `src/Cargo.lock`):
  - [x] `concat-effects` (PR #1, merge `c7b92d7`): `Cargo.toml` dipulihkan dari `1c029a8`, `build.rs` dari `64f381a^`, dan folder `packages/` (128 paket `concat.*` + 122 paket `capcraft.*`) dari `c2428d3`. `cargo test -p concat-effects` ikut di workflow dan run hijau.
  - [x] `concat-render` (PR #2, merge `bf1982b`): 10 file crate utuh sejak `c2428d3`, tidak ada yang dipulihkan. Menambah `wgpu` 30 dan `pollster` 0.4 ke `[workspace.dependencies]`. Tesnya jalan di CI; sejak PR #12 tes GPU-nya benar-benar menggambar di lavapipe (job `engine-tests`, `CONCAT_REQUIRE_GPU=1`), sedangkan di job `rust` (tanpa driver Vulkan) tes GPU masih melewati diri.
  - [x] `concat-export` (PR #3, merge `6e5f514`): 5 file crate utuh sejak `c2428d3`. Bug manifest diperbaiki: `concat-project` sebelumnya menunjuk salinan duplikat di `src/`, kini dari workspace. Di-compile untuk `arm64-v8a` dan `armeabi-v7a` lewat langkah "Compile-check engine crates for Android" (run hijau), yang sekaligus membuktikan `wgpu` 30 dan `concat-render` terkompilasi untuk Android. Sejak PR #11 tesnya (47) jalan di CI lewat job `engine-tests`; empat tes yang menggambar (monitor/preview) sempat gagal karena runner tanpa driver Vulkan dan hijau setelah lavapipe dipasang; sejak PR #12 GPU wajib untuk crate ini.
  - [x] `concat-text` (PR #4, merge `e68ab0d`): 91 file (15 MB font) identik dengan `c2428d3`, tidak ada yang dipulihkan. Seluruh dependensinya pure Rust (`fontdb`, `rustybuzz`, `ttf-parser`, `tiny-skia`, dll.). `cargo test -p concat-text` ikut di workflow dan run hijau, jadi tesnya benar-benar jalan di CI.
  - [x] `concat-host` (PR #5, merge `caf2a8b`): file crate identik dengan `c2428d3`, tidak ada yang dipulihkan. Membawa dependensi baru `cpal` (audio), `rustls` + `ring`, dan `ureq`; semuanya terkompilasi untuk kedua ABI Android lewat langkah compile-check (run hijau). Sejak PR #11 tesnya jalan di CI (job `engine-tests`, tanpa kewajiban GPU; lihat item kartu di bawah); lokal: 162 lulus, 3 diabaikan.
  - [x] `concat-speech` (PR #6, merge `abde1d9`): file crate identik dengan `c2428d3`. Bergantung pada `concat-host` dan `concat-media`; memakai `whisper-rs` (fitur default, menyatu dengan `concat-android` yang `default-features = false`) dan `sherpa-onnx` `shared`. Terkompilasi untuk kedua ABI lewat compile-check (run hijau, setelah run ulang karena gangguan jaringan di langkah Gradle). Sejak PR #11 tesnya jalan di CI (job `engine-tests`); lokal: 13 lulus, 2 diabaikan. Fitur `chatterbox` tetap mati.
- [x] **Jalankan tes `concat-export`, `concat-host`, `concat-speech`, dan `concat-media` di CI** (PR #11, merge `1e4c9f3`): job `engine-tests` memasang FFmpeg 8.1.2 dari conda-forge dan lavapipe, lalu menjalankan `cargo test --locked --no-fail-fast` untuk keempat crate; run hijau (sekitar 6 menit, paralel dengan `rust`). Hasil lokal sebelum CI: `concat-media` 152 lulus/2 diabaikan, `concat-export` 47, `concat-host` 162/3 diabaikan, `concat-speech` 13/2 diabaikan.
- [x] **Uji jalur GPU di CI** (PR #12, merge `f27836b`): lavapipe terpasang di job `engine-tests` dan `concat-render` serta `concat-export` dites dengan `CONCAT_REQUIRE_GPU=1`, jadi kompositor `wgpu` terbukti menggambar atau gagal keras bila adapter hilang. Lokal dengan lavapipe + kewajiban yang sama: `concat-render` 109 lulus/1 diabaikan, `concat-export` 47 lulus; run CI hijau. Catatan: PR ini sempat merah satu kali karena `concat-host` ikut diwajibkan (lihat item kartu di bawah), lalu diperbaiki dengan memisahkan perintah tes.
- [ ] **14 paket `capcraft.*` tidak punya tabel `[card]`, jadi kartu katalognya tidak menampilkan apa-apa**: tes `concat-host` `cards::tests::every_card_draws_and_shows_its_package_at_work` gagal (terbukti lokal dan di CI) bila GPU diwajibkan, dengan daftar paket: `adjust-plus`, `feather-edge`, `straighten`, `outline`, `fade-in`, `flash-in`, `iris-in`, `blur-in`, `zoom-out`, `fade-out`, `flash-out`, `iris-out`, `blur-out`, `zoom-away`. Paket bawaan lain yang bawaannya tampak "tidak berbuat apa-apa" memakai `[card]` untuk menentukan keadaan yang diperagakan (16 paket `concat.*` punya, 0 paket `capcraft.*`). Untuk sementara tes `concat-host` dijalankan tanpa kewajiban GPU (tes kartu melewati diri di adapter perangkat lunak). Perbaikan: beri tiap paket `[card]` yang menampilkan keadaannya, dan uji di lingkungan lokal dengan lavapipe; `outline` butuh mask cutout sehingga lebih rumit. Kerjakan saat kartu katalog benar-benar dipakai (fitur antarmuka desktop; belum dipakai aplikasi Android).
- [x] **Uji kelayakan: `concat-android` menautkan mesin ke dalam `libconcat_android.so`** (PR #7, merge `289e416`): `concat-android` bergantung pada `concat-effects` dan `concat-export` (membawa `concat-render`/`wgpu`), dengan satu fungsi JNI baru `nativeEngineInfo` (versi engine, jumlah paket efek, dan bukti `concat_export::render` tertaut). Run hijau; simbol terverifikasi di kedua ABI. Ukuran setelah penautan (byte): `arm64-v8a` `libconcat_android.so` 31.438.088, `libonnxruntime.so` 21.684.880, `libsherpa-onnx-c-api.so` 4.456.784, `libc++_shared.so` 1.794.776; `armeabi-v7a` `libconcat_android.so` 23.047.556, `libonnxruntime.so` 15.027.384, `libsherpa-onnx-c-api.so` 3.195.748, `libc++_shared.so` 1.301.936. Catatan: belum ada ukuran sebelum penautan sebagai pembanding.
- [x] **Hubungkan `nativeEngineInfo` ke Kotlin dan jalankan di HP** (PR #8, merge `441f263`): `NativeRustBridge.kt` mendeklarasikan `nativeEngineInfo()` dan memanggilnya sekali di thread latar berprioritas rendah setelah library dimuat. Hasil log debug di Redmi A3 (Xiaomi 23129RN51X, MT6765, `armeabi-v7a`, RAM 3765 MB, Android 16, tier `CONSTRAINED`): `engine linked: {"effect_packages":250,"export_linked":true,"version":"0.2.8"} in 4505 ms`. Artinya mesin termuat di perangkat, ke-250 paket efek terbaca, tidak ada crash, dan pratinjau tetap berjalan sekitar 30 fps.
- [x] **Percepat pemuatan katalog efek di perangkat lemah** (PR #9, merge `7d68afd`): shader bawaan kini dikompilasi saat pertama dipakai (`Slot<T>` di `catalogue.rs`), bukan saat katalog dibangun; paket dari folder tetap dikompilasi saat dimuat supaya paket buruk ditolak saat pemasangan, dan tes baru `every_built_in_shader_compiles` mengompilasi semua shader bawaan supaya shader rusak tak bisa lolos. Terukur di desktop (rilis): membangun katalog 282 ms → 5,6 ms; mengompilasi ke-201 shader sesuai permintaan 267 ms. **Terukur di Redmi A3: `in 4505 ms` → `in 49 ms`** (log 2026-12-14), tanpa crash dan pratinjau tetap 30 fps.
- [ ] **Kompilasi shader saat dipakai: ukur dan jauhkan dari thread UI**: biaya kompilasi shader tidak hilang, hanya dipindah ke pemakaian pertama (≈267 ms untuk ke-201 shader di desktop; sekitar 16 kali lebih lambat di HP ini, jadi perkiraan kasar ≈4 detik bila semuanya dipakai sekaligus, sekitar 20 ms per shader). Saat efek mulai dipakai di editor: kompilasi di thread latar atau prakompilasi shader yang ada di proyek saat dibuka, dan catat waktu per efek di log.
- [ ] **Zero-Copy Preview via `ANativeWindow` / `Surface`**
  - Ekspor handle surface Android (`ANativeWindow_fromSurface`) dari `SurfaceView` / `TextureView` ke `wgpu` di `concat-render`.
  - Menghilangkan penyalinan `ByteArray` RGBA bolak-balik lewat JNI sehingga preview timeline 1080p/4K, LUT `.cube`, blend mode, dan transisi shader berjalan di GPU.
- [ ] **Export Penuh di Rust (`concat-export` + `concat-media/encode.rs`)**
  - Pakai `concat-export` (`flatten.rs`, `chains.rs`, `resolve.rs`) + FFmpeg (`--enable-jni --enable-mediacodec`) agar hasil export MP4/GIF identik dengan preview. Saat ini JNI hanya probe dan decode satu frame; transcoding penuh belum diekspor (`!json.contains("media.transcode")` di test). `concat-android` sudah bergantung pada `concat-export` (PR #7); langkah berikutnya: simbol JNI untuk export.
- [ ] **Smart Prefetch & Disk/RAM Cache (`concat-media/prefetch.rs` & `pool.rs`)**
  - Sambungkan `trimMemory(level)` dari Android (`Models.kt`) ke buffer pool Rust agar HP RAM 3–4 GB (`DeviceTier.CONSTRAINED`) tetap aman dari OOM.

---

## 3. Tahap 3 — Memaksimalkan Fitur AI Vision & Audio/Speech Nyata

- [ ] **AI Video Upscaler / HD Enhance**
  - [x] JNI `nativeEnhanceFrame` (model ONNX dari file, faktor 1/2/4, campuran `strength`) via `concat-vision/enhance.rs`.
  - [x] Kotlin memakainya untuk klip gambar, dengan unduh dan verifikasi model.
  - [ ] Pemakaian untuk klip video (frame demi frame) dan pengukuran memori di tier `CONSTRAINED`.
- [ ] **Akselerasi Hardware NPU/GPU untuk ONNX (`NNAPI` / Vulkan EP)**
  - `RUST/Cargo.toml` memakai `ort` dengan `load-dynamic` + `api-27` tanpa fitur `nnapi`. Daftarkan Execution Provider hardware dengan fallback otomatis ke CPU agar **Cutout**, **GTCRN Denoise**, dan **Upscaler** lebih cepat.
- [ ] **Body Effects (`BodyEffects.kt`) & Retouch Wajah Nyata**
  - Tambahkan model ONNX ringan di `concat-vision` (MoveNet/BlazePose + Face Landmark) agar efek tubuh menempel presisi.
- [ ] **Optical Flow Padat SIMD NEON untuk `Motion Blur`, `Slow-Mo`, & `Deflicker`**
  - Simbol JNI sudah ada, tetapi isinya masih estimasi transformasi tunggal. Implementasikan flow blok/padat dengan NEON agar `motionBlur`, `smoothSlowMotion`, dan `removeFlicker` memproses antar-frame secara nyata.
- [ ] **Expressive Speech & Voice Cloning (`concat-speech/src/chatterbox.rs`)**
  - Crate `concat-speech` sudah di workspace `RUST/` (fitur `chatterbox` mati: model sekitar satu gigabyte tidak untuk HP). Kokoro saat ini lewat `concat-android/src/speech.rs` dengan Sherpa-ONNX; pindahkan ke `concat-speech` bila diinginkan.
- [ ] **Audio Ultra-Low-Latency dengan Google Oboe (`concat-media/audio.rs` & `scrub.rs`)**
  - Hubungkan graph audio Rust ke Oboe (`AAudio` / `OpenSL ES`) agar scrubbing, monitoring rekaman, EQ, reverb, dan time-stretch tanpa glitch. Catatan: `concat-host` memakai `cpal`, yang di Android memakai Oboe juga.
  - Bukti kebutuhan dari log HP: `AudioTrack stereo underruns=39` (2026-12-13) dan `=18` (2026-12-14) selama pemutaran sekitar 35 detik di Redmi A3. Angkanya berbeda antar-run dan penyebabnya belum diselidiki.

---

## 4. Tahap 4 — Memperbanyak Animasi Teks, Efek Visual, Transisi, & Aset Modular

Arsitektur `concat-effects` dan `concat-text` (di `src/`) disiapkan agar konten kreatif bisa ditambah terus tanpa membongkar mesin inti. Semua crate engine sudah masuk workspace `RUST/`; `concat-effects` sudah tertaut ke library native dan terbukti termuat di HP (250 paket, 49 ms), sedangkan `concat-text` menunggu penghubungannya ke `concat-android`/JNI (Tahap 2).

### A. Memperbanyak Efek & Transisi (`concat-effects/src/catalogue.rs` + `shader.rs`)
- [ ] **Tambah Paket Shader WGSL Baru**:
  - Efek 1-input (`effect.wgsl`): *CRT/Analog VHS, Halation Film, Lens Flare, Radial/Zoom Blur, Glitch RGB Split, Kaleidoscope, Tilt-Shift, Neon Edge, Fisheye, Motion Trails*.
  - Transisi 2-input (`[transition]` + `progress`): *Whip Pan, Zoom In/Out Blur, Ink Bleed, Luma Wipe, Glitch Cut, Page Curl, Spin/Swirl, Light Leak Burn*.
- [ ] **Sistem Unduh Paket Efek / LUT On-Demand (`Catalogue::load_dir`)**:
  - Sambungkan `load_dir()` ke Android (`EngineEnv.modelsDir` atau folder `effects/`) untuk merilis efek, filter, LUT, dan transisi baru dari server/GitHub Releases tanpa update APK.
- [ ] **Expression Animation (`concat-effects/src/expr.rs`)**:
  - Manfaatkan evaluator ekspresi untuk efek yang berdenyut mengikuti *beat* dari `detectBeats(...)`.

### B. Memperbanyak Animasi Teks Pro (`concat-text` + `TextPanels.kt`)
`concat-text` membawa `rustybuzz`, `fontdb`, `ttf-parser`, `unicode-bidi`, `unicode-linebreak`, dan `tiny-skia`:
- [ ] **Animasi Per-Kata & Per-Karakter (In / Out / Loop)**: *Typewriter, Word Pop, Bounce In, Wave Loop, Split Reveal, Glitch Shake, Neon Flicker, Rubber Stretch*.
- [ ] **Teks Mengikuti Kurva / Path SVG** (outline glyph `ttf-parser` + kurva Bezier).
- [ ] **Efek Karaoke Otomatis Tersinkron Whisper**:
  - `nativeWhisperTranscribe` saat ini hanya mengembalikan segmen (`start`, `end`, `text`). Tambahkan timestamp level kata, lalu sorot kata aktif saat playback dan export.

### C. Vektor, Stiker, & 3D Lanjutan
- [ ] **Render SVG Kompleks di Rust (`concat-media/svg.rs` / `resvg`)**.
- [ ] **Integrasi Rive (`.riv`)** untuk template lower-third, intro/outro, dan stiker interaktif. (Dependensi `rive-android` sudah masuk di sisi Kotlin; belum diverifikasi sebagai fitur lengkap.)
- [ ] **Template Video Lengkap (`concat-effects/src/template.rs`)**: transisi, LUT, beat-marker, dan teks animasi dalam satu ketukan.

---

## 5. Checklist Ringkas Sebelum Naik Rilis Penuh

- [ ] **Verifikasi 16 KB Page Alignment**: semua `.so` di `jniLibs/arm64-v8a` (`libconcat_android.so`, `libonnxruntime.so`, `libsherpa-onnx-c-api.so`, `libc++_shared.so`) lulus cek alignment `16384` (syarat Google Play Android 15+). Tambahkan sebagai langkah verifikasi di workflow.
- [ ] **Uji `CONSTRAINED` Tier (`AutoAdaptiveGovernor`)**: ukur memori puncak saat `wgpu` + `Whisper` + `GTCRN` + `Cutout` + `Enhance` dipakai bergantian di perangkat RAM 3–4 GB.
- [ ] **Fallback Aman Tetap Dijaga**: pertahankan fallback Kotlin (`MediaCodec`/`GpuSceneRenderer`/`TextToSpeech`) bila build berjalan di ABI yang belum dikompilasi (mis. emulator `x86_64`; saat ini APK memang tanpa `x86_64`).
