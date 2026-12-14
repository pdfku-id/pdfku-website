# PDFKu — Website alat PDF

PDFKu adalah aplikasi Flask untuk mengolah PDF dengan antarmuka responsif bernuansa merah-putih, terinspirasi pola navigasi layanan PDF populer tanpa menyalin merek atau asetnya.

## Fitur yang tersedia
- Gabungkan PDF
- Pisahkan PDF berdasarkan rentang halaman
- Kompres dasar PDF (hasil bergantung pada isi file; bukan kompres tingkat lanjut)
- PDF ke Word (DOCX)
- Word ke PDF (memerlukan LibreOffice; sudah disiapkan di Dockerfile)
- JPG/PNG/WebP ke PDF
- PDF ke JPG (ZIP berisi gambar setiap halaman)
- Putar PDF
- Tambah nomor halaman
- Hapus halaman berdasarkan nomor atau rentang (contoh: 2,4-6)
- Tambah watermark teks pada setiap halaman

## Menjalankan di Windows
1. Ekstrak ZIP.
2. Buka CMD pada folder `pdfku_website` (folder yang berisi `app.py`).
3. Buat lingkungan virtual (disarankan): `py -m venv .venv`
4. Aktifkan: `.venv\\Scripts\\activate`
5. Instal paket: `python -m pip install -r requirements.txt`
6. Jalankan: `python app.py`
7. Buka `http://127.0.0.1:5000`.

## Menyiapkan hosting online

Proyek sudah dilengkapi `Dockerfile`, `Procfile`, dan `render.yaml` untuk memudahkan deployment. Untuk layanan publik, gunakan hosting yang mendukung Docker dan penyimpanan sementara, lalu:
1. Buat repository Git di GitHub dan unggah isi folder `pdfku_website`.
2. Buat layanan web dari repository tersebut pada penyedia hosting yang mendukung Docker.
3. Atur health check ke `/health`.
4. Tambahkan domain dan aktifkan HTTPS melalui penyedia hosting.

Catatan biaya: file `render.yaml` menggunakan paket `starter` sebagai contoh konfigurasi berbayar; periksa harga dan ketentuan terbaru sebelum membuat layanan. Jangan menganggap hosting sudah aktif hanya karena file konfigurasi tersedia.

## Catatan keamanan dan operasional sebelum dibuka untuk publik
- Maksimum unggahan saat ini 100 MB per permintaan.
- Gunakan HTTPS, pembatasan request/rate limit, pemindaian file, dan pemantauan server sebelum menerima file publik dalam jumlah besar.
- File input diproses dalam memori atau direktori sementara yang dibersihkan setelah permintaan selesai. Jangan menambahkan penyimpanan permanen tanpa kebijakan retensi dan penghapusan.
- Aplikasi belum memiliki akun pengguna, pembayaran, iklan, OCR, atau kompresi tingkat lanjut.
- Jangan jalankan Flask development server (`debug=True`) untuk produksi. Gunakan Gunicorn/Docker seperti konfigurasi di atas.
- Hasil konversi PDF ke Word bergantung pada struktur PDF; PDF hasil pindai memerlukan OCR agar teks dapat dikenali.
