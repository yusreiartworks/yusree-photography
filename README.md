# Yusree Photography

Galeri yang mengambil gambar dari satu folder Google Drive, meletakkan watermark
secara automatik, dan memaparkannya di GitHub Pages. Gambar asal tidak diterbitkan.

- **Tambah gambar:** masukkan ke dalam folder Drive. Laman disemak setiap jam.
- **Buang gambar:** keluarkan dari folder Drive.
- **Kemas kini segera:** Actions > Kemas kini galeri > Run workflow.
- **Album:** buat subfolder; namanya menjadi nama album.
- **Tajuk:** nama fail menjadi tajuk, kecuali nama kamera seperti DSCF9999.

## Pembetulan cahaya automatik

Setiap gambar diukur sebelum dipaparkan, berdasarkan kecerahan wajah. Gambar yang elok
**tidak disentuh**. Hanya gambar yang jelas terlebih cahaya, terlalu gelap, ada bayang keras
atau warnanya terlalu pekat dibetulkan. Fail asal di Drive tidak berubah.

Untuk menentukannya sendiri, tambah tanda pada nama fail (atau Description) di Drive:

- `#asal`: jangan sentuh gambar ini. Contoh: `DSCF1234 #asal.jpg`
- `#betulkan`: betulkan juga masalah yang ringan.

Tanda ini tidak dipaparkan di laman. Bahagian yang sudah putih sepenuhnya tidak boleh
dipulihkan daripada JPEG; ia hanya dilembutkan.

## Gambar pilihan

Setiap gambar dinilai pada teknik: rule of thirds, ruang kepala, fokus pada mata, cahaya dan
latar. Gambar yang lulus mendapat bingkai bercahaya. Rupa model tidak dinilai.

- `#pilihan` pada nama fail: jadikan gambar pilihan. `#bukan`: jangan jadikan pilihan.
- Semasa galeri dibuka, satu gambar pilihan muncul sebagai pop up. Ia bergilir setiap hari.
- Laporan kemahiran: buka alamat galeri dengan `#laporan` di hujungnya. Ia tidak dipautkan
  di laman, tetapi sesiapa yang tahu alamatnya boleh membukanya.

## Persediaan sekali sahaja

1. Google Cloud Console: cipta projek, aktifkan Google Drive API, cipta service
   account (tanpa sebarang role), kemudian cipta kunci JSON untuknya.
2. Kongsi folder Drive dengan e-mel service account itu sebagai **Viewer** sahaja.
   Jangan guna "Anyone with the link".
3. GitHub: Settings > Secrets and variables > Actions, tambah dua secret:
   `GDRIVE_SA_KEY` (seluruh isi fail JSON) dan `DRIVE_FOLDER_ID` (bahagian akhir
   pautan folder).
4. GitHub: Settings > Pages > Source: **GitHub Actions**.

GitHub mematikan jadual dalam repositori awam yang tiada aktiviti selama 60 hari.
Jika itu berlaku, hidupkan semula di halaman Actions.
