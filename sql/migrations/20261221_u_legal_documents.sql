-- =====================================================================
-- Migration 20261221_u_legal_documents.sql  (Domain U - S&K & Disclaimer)
-- Idempotent: safe to run more than once.
--
-- Isi dokumen disimpan sebagai HTML di settings (bisa diubah dari CMS):
--   legal_terms_html       Syarat & Ketentuan
--   legal_disclaimer_html  Disclaimer
-- Versi dokumen = settings.updated_at (berubah tiap isi diubah).
-- PDF dibuat server dari HTML ini (GET /api/legal/{doc}/pdf).
--
-- Persetujuan saat registrasi dicatat di users:
--   terms_accepted_at / terms_version
--   disclaimer_accepted_at / disclaimer_version
--
-- Isi default di bawah adalah TEMPLATE — tinjau bersama penasihat hukum
-- sebelum dipakai resmi.
-- =====================================================================

-- ── Kolom persetujuan di users ──
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users'
                      AND COLUMN_NAME = 'terms_accepted_at');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE users ADD COLUMN terms_accepted_at DATETIME NULL, ADD COLUMN terms_version VARCHAR(20) NULL, ADD COLUMN disclaimer_accepted_at DATETIME NULL, ADD COLUMN disclaimer_version VARCHAR(20) NULL',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- ── Dokumen default ──
INSERT IGNORE INTO settings (`key`, `value`, `type`, `description`) VALUES
('legal_terms_html',
'<h1>Syarat &amp; Ketentuan Keanggotaan Prime Fit</h1>
<p>Syarat &amp; Ketentuan ini (selanjutnya disebut <b>&quot;Ketentuan&quot;</b>) merupakan perjanjian yang sah dan mengikat antara pengelola Prime Fit (selanjutnya disebut <b>&quot;Pengelola&quot;</b>) dengan setiap orang yang mendaftar, membeli layanan, dan/atau menggunakan aplikasi maupun fasilitas Prime Fit (selanjutnya disebut <b>&quot;Anggota&quot;</b>).</p>
<p>Dengan mencentang kotak persetujuan pada saat pendaftaran, membeli paket, atau menggunakan fasilitas, Anggota menyatakan telah membaca, memahami, dan menyetujui seluruh isi Ketentuan ini. Apabila Anggota tidak menyetujui sebagian atau seluruh Ketentuan, Anggota diminta untuk tidak melanjutkan pendaftaran maupun penggunaan layanan.</p>

<h2>Pasal 1 &mdash; Definisi</h2>
<p>Dalam Ketentuan ini, istilah-istilah berikut memiliki arti sebagai berikut:</p>
<ol>
<li><b>Aplikasi</b> adalah aplikasi seluler Prime Fit beserta seluruh fitur dan layanan di dalamnya.</li>
<li><b>Akun</b> adalah akun pribadi Anggota yang terdaftar di Aplikasi menggunakan alamat email yang telah diverifikasi.</li>
<li><b>Fasilitas</b> adalah area latihan, peralatan, ruang kelas, ruang ganti, loker, dan seluruh sarana lain di setiap cabang Prime Fit.</li>
<li><b>Membership</b> adalah hak akses Anggota untuk menggunakan Fasilitas selama masa berlaku atau kuota kunjungan tertentu.</li>
<li><b>Paket Kelas</b> adalah paket berisi sejumlah kredit untuk mengikuti kelas kelompok sesuai jadwal.</li>
<li><b>Paket Personal Trainer (PT)</b> adalah paket berisi sejumlah sesi latihan bersama trainer yang ditunjuk.</li>
<li><b>Transaksi</b> adalah setiap pembelian produk, Membership, Paket Kelas, Paket PT, atau layanan lain, baik melalui Aplikasi maupun di kasir.</li>
<li><b>Check-in</b> adalah pencatatan kehadiran Anggota di cabang melalui kode QR, pengenalan wajah, kamera CCTV, atau kasir.</li>
</ol>

<h2>Pasal 2 &mdash; Pendaftaran dan Akun</h2>
<ol>
<li>Calon Anggota wajib berusia minimal 17 (tujuh belas) tahun. Calon Anggota di bawah usia tersebut hanya dapat mendaftar dengan persetujuan dan pendampingan orang tua atau wali.</li>
<li>Anggota wajib memberikan data yang benar, lengkap, dan terkini, termasuk nama, alamat email, dan nomor telepon, serta memperbaruinya apabila terjadi perubahan.</li>
<li>Satu Akun hanya untuk satu orang. Akun, Membership, dan paket bersifat pribadi serta tidak dapat dipinjamkan, dijual, atau dialihkan kepada pihak lain.</li>
<li>Anggota bertanggung jawab penuh atas kerahasiaan password, kode OTP, dan PIN, serta atas seluruh aktivitas yang dilakukan melalui Akunnya.</li>
<li>Anggota wajib segera memberi tahu Pengelola apabila mengetahui atau menduga adanya penggunaan Akun tanpa izin.</li>
<li>Pengelola berhak menolak pendaftaran, menangguhkan, atau menutup Akun yang terbukti menggunakan data palsu atau melanggar Ketentuan ini.</li>
</ol>

<h2>Pasal 3 &mdash; Membership</h2>
<ol>
<li>Membership berlaku sejak tanggal aktivasi sampai tanggal berakhir atau sampai kuota kunjungan habis, sesuai jenis Membership yang dibeli.</li>
<li>Apabila Anggota membeli Membership baru saat Membership sebelumnya masih aktif, Membership baru dimulai setelah Membership sebelumnya berakhir.</li>
<li>Membership hanya dapat dibekukan (freeze) sesuai batas maksimal hari yang ditetapkan Pengelola dan diajukan sebelum masa freeze dimulai.</li>
<li>Masa berlaku yang tidak digunakan, termasuk karena Anggota tidak datang, tidak dapat diperpanjang, diuangkan, atau dialihkan, kecuali ditentukan lain oleh Pengelola.</li>
<li>Apabila tersedia fitur perpanjangan otomatis, Anggota dapat mengaktifkan atau menonaktifkannya melalui Aplikasi sebelum Membership berakhir.</li>
</ol>

<h2>Pasal 4 &mdash; Paket Kelas dan Paket Personal Trainer</h2>
<ol>
<li>Kredit Paket Kelas dan sesi Paket PT berlaku sampai tanggal kedaluwarsa yang tertera di Aplikasi. Kredit atau sesi yang tidak digunakan sampai tanggal tersebut dinyatakan hangus.</li>
<li>Booking kelas dibuka paling cepat sesuai batas hari yang ditetapkan di Aplikasi dan bergantung pada ketersediaan kuota peserta.</li>
<li>Pembatalan booking kelas atau sesi PT hanya dapat dilakukan paling lambat sesuai batas jam sebelum jadwal dimulai sebagaimana tertera di Aplikasi. Pembatalan yang melewati batas tersebut atau ketidakhadiran tanpa pembatalan (no-show) dianggap sebagai sesi terpakai.</li>
<li>Paket PT berlaku untuk trainer yang dipilih saat pembelian. Penggantian trainer hanya dapat dilakukan atas persetujuan Pengelola.</li>
<li>Pengelola berhak mengubah jadwal, ruangan, instruktur, atau membatalkan kelas karena alasan operasional. Dalam hal kelas dibatalkan oleh Pengelola, kredit Anggota akan dikembalikan.</li>
</ol>

<h2>Pasal 5 &mdash; Harga, Pembayaran, dan Batas Waktu</h2>
<ol>
<li>Harga yang berlaku adalah harga yang tercantum di Aplikasi atau di kasir pada saat Transaksi dibuat, termasuk pajak dan biaya layanan yang ditampilkan dalam ringkasan pembayaran.</li>
<li>Pembayaran dapat dilakukan melalui metode yang tersedia, antara lain tunai di kasir, transfer, QRIS, kartu, atau dompet digital.</li>
<li>Transaksi yang dibuat melalui Aplikasi wajib dibayar dan dikonfirmasi dalam batas waktu yang ditampilkan. Transaksi yang tidak dibayar sampai batas waktu tersebut akan dibatalkan secara otomatis.</li>
<li>Untuk pembayaran non-tunai, Anggota wajib mengunggah bukti pembayaran yang sah. Layanan baru aktif setelah pembayaran diverifikasi oleh Pengelola.</li>
<li>Pengelola berhak menolak Transaksi apabila bukti pembayaran tidak valid, tidak sesuai nominal, atau diduga palsu.</li>
<li>Invoice setiap Transaksi dapat diunduh melalui Aplikasi dan merupakan bukti Transaksi yang sah.</li>
</ol>

<h2>Pasal 6 &mdash; Promo dan Voucher</h2>
<ol>
<li>Promo dan voucher berlaku sesuai syarat masing-masing, antara lain periode berlaku, minimum pembelian, jenis item, batas penggunaan, dan ketentuan khusus member.</li>
<li>Promo atau voucher yang dinyatakan tidak dapat digabung tidak dapat digunakan bersama promo atau voucher lain pada item yang sama.</li>
<li>Promo dan voucher tidak dapat diuangkan, ditukar, atau dialihkan kepada pihak lain.</li>
<li>Pengelola berhak membatalkan potongan harga yang diperoleh melalui penyalahgunaan, kecurangan, atau pelanggaran syarat promo.</li>
</ol>

<h2>Pasal 7 &mdash; Pengembalian Dana (Refund)</h2>
<ol>
<li>Pada prinsipnya, pembayaran yang telah diterima tidak dapat dikembalikan, kecuali dalam keadaan tertentu yang disetujui Pengelola, misalnya kesalahan transaksi atau layanan yang tidak dapat diberikan oleh Pengelola.</li>
<li>Nominal refund dihitung secara proporsional berdasarkan pemakaian, antara lain sisa masa Membership, kredit kelas yang belum terpakai, atau sesi PT yang belum digunakan.</li>
<li>Produk yang telah dibuka, dikonsumsi, atau rusak karena pemakaian tidak dapat dikembalikan.</li>
<li>Dengan diprosesnya refund, layanan terkait dari Transaksi tersebut beserta booking yang akan datang dibatalkan, dan kuota promo atau voucher yang digunakan dipulihkan.</li>
<li>Refund hanya dapat diproses oleh Pengelola yang berwenang dan dikembalikan melalui metode yang disepakati.</li>
</ol>

<h2>Pasal 8 &mdash; Check-in dan Akses Cabang</h2>
<ol>
<li>Setiap kunjungan wajib melakukan Check-in melalui metode yang tersedia di cabang. Pengelola berhak menolak akses Anggota yang tidak memiliki Membership atau paket aktif.</li>
<li>Kode QR Check-in bersifat pribadi dan tidak boleh dibagikan. Penyalahgunaan kode QR milik Anggota lain merupakan pelanggaran berat.</li>
<li>Anggota yang mendaftarkan data wajah menyetujui penggunaannya untuk Check-in otomatis melalui perangkat atau kamera CCTV di cabang.</li>
<li>Akses ke cabang lain mengikuti jenis Membership dan ketentuan cabang masing-masing.</li>
<li>Anggota wajib mematuhi jam operasional cabang yang ditetapkan Pengelola.</li>
</ol>

<h2>Pasal 9 &mdash; Tata Tertib Penggunaan Fasilitas</h2>
<ol>
<li>Anggota wajib mengenakan pakaian dan alas kaki olahraga yang sopan, bersih, dan aman.</li>
<li>Anggota wajib menggunakan peralatan sesuai petunjuk, mengembalikan peralatan ke tempatnya, dan membersihkan peralatan setelah digunakan.</li>
<li>Anggota dilarang membawa senjata, minuman beralkohol, obat-obatan terlarang, atau barang berbahaya ke area cabang.</li>
<li>Anggota dilarang merokok, termasuk rokok elektrik, di seluruh area dalam cabang.</li>
<li>Anggota wajib menjaga ketertiban, kebersihan, dan sikap saling menghormati, serta dilarang melakukan pelecehan, intimidasi, atau tindakan yang mengganggu Anggota lain.</li>
<li>Pengambilan foto atau video yang menampilkan Anggota lain tanpa izin yang bersangkutan dilarang.</li>
<li>Anggota bertanggung jawab atas kerusakan Fasilitas yang disebabkan oleh kelalaian atau kesengajaannya dan wajib mengganti kerugian tersebut.</li>
<li>Kegiatan pelatihan berbayar oleh pihak di luar trainer resmi Prime Fit tidak diperbolehkan tanpa izin tertulis Pengelola.</li>
</ol>

<h2>Pasal 10 &mdash; Perlindungan Data Pribadi</h2>
<ol>
<li>Pengelola mengumpulkan dan memproses data pribadi Anggota, antara lain identitas, kontak, riwayat Transaksi, riwayat Check-in, data kesehatan yang diisi secara sukarela, serta data wajah apabila Anggota mendaftarkannya.</li>
<li>Data pribadi digunakan untuk menyelenggarakan layanan, memproses Transaksi, mencatat kehadiran, menjaga keamanan, mengirim notifikasi layanan, dan meningkatkan kualitas layanan.</li>
<li>Pengelola tidak menjual data pribadi Anggota dan tidak membagikannya kepada pihak ketiga tanpa persetujuan Anggota, kecuali kepada mitra pemrosesan yang membantu penyelenggaraan layanan atau apabila diwajibkan oleh peraturan perundang-undangan.</li>
<li>Pengelola menerapkan langkah keamanan yang wajar untuk melindungi data pribadi dari akses, perubahan, atau pengungkapan tanpa izin.</li>
<li>Anggota berhak mengakses, memperbarui, dan meminta penghapusan data pribadi tertentu, termasuk data wajah, melalui Aplikasi atau dengan menghubungi Pengelola, sepanjang tidak bertentangan dengan kewajiban penyimpanan data menurut peraturan yang berlaku.</li>
</ol>

<h2>Pasal 11 &mdash; Komunikasi dan Notifikasi</h2>
<ol>
<li>Anggota menyetujui menerima pemberitahuan terkait layanan melalui Aplikasi, email, atau nomor telepon yang terdaftar, antara lain status pembayaran, pengingat jadwal, dan perubahan layanan.</li>
<li>Pemberitahuan yang dikirim ke alamat email atau ke Aplikasi Anggota dianggap telah diterima oleh Anggota.</li>
</ol>

<h2>Pasal 12 &mdash; Penangguhan dan Pengakhiran</h2>
<ol>
<li>Pengelola berhak memberikan teguran, menangguhkan akses, atau mengakhiri keanggotaan Anggota yang melanggar Ketentuan ini, tata tertib cabang, atau peraturan perundang-undangan.</li>
<li>Dalam hal keanggotaan diakhiri karena pelanggaran berat, sisa masa Membership atau paket tidak dapat dikembalikan.</li>
<li>Anggota dapat mengakhiri keanggotaan dengan menghubungi Pengelola. Pengakhiran atas permintaan Anggota tidak dengan sendirinya menimbulkan hak atas refund, kecuali sesuai Pasal 7.</li>
</ol>

<h2>Pasal 13 &mdash; Keadaan Kahar (Force Majeure)</h2>
<p>Pengelola tidak bertanggung jawab atas kegagalan atau keterlambatan pemberian layanan yang disebabkan oleh keadaan di luar kendali yang wajar, antara lain bencana alam, kebakaran, banjir, wabah penyakit, kebijakan pemerintah, gangguan listrik atau jaringan, kerusuhan, dan keadaan serupa. Dalam keadaan tersebut, Pengelola akan berupaya memberikan kompensasi yang wajar, misalnya perpanjangan masa berlaku.</p>

<h2>Pasal 14 &mdash; Perubahan Ketentuan</h2>
<ol>
<li>Pengelola dapat mengubah Ketentuan ini sewaktu-waktu. Versi terbaru beserta tanggal berlakunya selalu dapat dilihat dan diunduh melalui menu Profil di Aplikasi.</li>
<li>Penggunaan layanan setelah tanggal berlakunya perubahan dianggap sebagai persetujuan Anggota atas Ketentuan yang telah diubah.</li>
</ol>

<h2>Pasal 15 &mdash; Hukum yang Berlaku dan Penyelesaian Sengketa</h2>
<ol>
<li>Ketentuan ini diatur dan ditafsirkan berdasarkan hukum Negara Republik Indonesia.</li>
<li>Setiap perselisihan yang timbul akan diselesaikan terlebih dahulu secara musyawarah untuk mufakat dalam waktu 30 (tiga puluh) hari sejak perselisihan diberitahukan.</li>
<li>Apabila musyawarah tidak mencapai kesepakatan, para pihak sepakat menyelesaikan perselisihan melalui pengadilan negeri di wilayah cabang tempat Anggota terdaftar.</li>
</ol>

<h2>Pasal 16 &mdash; Ketentuan Lain</h2>
<ol>
<li>Apabila terdapat ketentuan yang dinyatakan tidak sah atau tidak dapat dilaksanakan, ketentuan lainnya tetap berlaku sepenuhnya.</li>
<li>Ketentuan ini merupakan satu kesatuan dengan Disclaimer dan Pernyataan Risiko, tata tertib cabang, serta syarat khusus promo yang berlaku.</li>
<li>Pertanyaan, keluhan, atau permintaan terkait Ketentuan ini dapat disampaikan melalui kasir cabang atau kontak resmi yang tercantum di Aplikasi.</li>
</ol>

<hr>
<h3>Pernyataan Persetujuan</h3>
<p>Dengan mencentang kotak persetujuan pada Aplikasi, Anggota menyatakan telah membaca, memahami, dan menyetujui seluruh isi Syarat &amp; Ketentuan ini secara sadar dan tanpa paksaan, serta tunduk pada setiap perubahannya di kemudian hari.</p>',
'string', 'Syarat & Ketentuan (HTML) — ditampilkan saat registrasi & di profil member'),
('legal_disclaimer_html',
'<h1>Disclaimer dan Pernyataan Penerimaan Risiko</h1>
<p>Dokumen ini (selanjutnya disebut <b>&quot;Pernyataan&quot;</b>) merupakan bagian yang tidak terpisahkan dari Syarat &amp; Ketentuan Keanggotaan Prime Fit. Pernyataan ini wajib dibaca dengan saksama oleh setiap Anggota sebelum menggunakan Fasilitas, mengikuti kelas, atau berlatih bersama Personal Trainer.</p>
<p>Aktivitas kebugaran dan olahraga pada dasarnya mengandung risiko. Dengan mencentang kotak persetujuan, Anggota menyatakan memahami risiko tersebut dan menerima seluruh isi Pernyataan ini.</p>

<h2>Pasal 1 &mdash; Pernyataan Kondisi Kesehatan</h2>
<ol>
<li>Anggota menyatakan berada dalam kondisi sehat jasmani dan rohani serta layak melakukan aktivitas fisik, termasuk latihan beban, kardio, dan kelas kelompok.</li>
<li>Anggota menyatakan tidak mengetahui adanya kondisi medis yang dapat membahayakan dirinya apabila melakukan aktivitas fisik, atau telah memperoleh izin dari dokter untuk berolahraga.</li>
<li>Anggota yang memiliki atau pernah memiliki kondisi berikut wajib berkonsultasi dengan dokter sebelum berlatih dan memberi tahu trainer atau staf:
<ul>
<li>penyakit jantung, nyeri dada, atau tekanan darah tinggi maupun rendah;</li>
<li>diabetes, asma, epilepsi, atau gangguan pernapasan;</li>
<li>cedera atau gangguan tulang, sendi, otot, dan tulang belakang;</li>
<li>riwayat operasi dalam 12 (dua belas) bulan terakhir;</li>
<li>sedang hamil atau dalam masa pemulihan setelah melahirkan;</li>
<li>kondisi medis lain atau sedang mengonsumsi obat yang memengaruhi kemampuan fisik.</li>
</ul>
</li>
<li>Anggota bertanggung jawab memperbarui informasi kesehatan di Aplikasi atau kepada staf apabila terjadi perubahan kondisi kesehatan.</li>
</ol>

<h2>Pasal 2 &mdash; Risiko Aktivitas Latihan</h2>
<ol>
<li>Anggota memahami bahwa aktivitas latihan dapat menimbulkan risiko, antara lain kelelahan, kram, keseleo, nyeri otot, cedera sendi atau tulang, pingsan, gangguan jantung, dan dalam keadaan sangat jarang dapat berakibat fatal.</li>
<li>Risiko tersebut dapat timbul dari intensitas latihan yang berlebihan, teknik yang tidak tepat, kondisi tubuh Anggota, maupun interaksi dengan Anggota lain di area latihan.</li>
<li>Anggota secara sadar dan sukarela memilih untuk berpartisipasi dalam aktivitas latihan serta menerima risiko yang melekat pada aktivitas tersebut.</li>
</ol>

<h2>Pasal 3 &mdash; Kewajiban Anggota Saat Berlatih</h2>
<ol>
<li>Melakukan pemanasan sebelum dan pendinginan setelah berlatih.</li>
<li>Berlatih sesuai kemampuan dan tidak memaksakan diri melampaui batas fisik.</li>
<li>Menggunakan peralatan sesuai petunjuk penggunaan dan meminta bantuan staf atau trainer apabila belum memahami cara penggunaannya.</li>
<li>Menggunakan pendamping (spotter) untuk latihan beban berat.</li>
<li>Segera menghentikan latihan dan memberi tahu staf apabila mengalami pusing, mual, nyeri dada, sesak napas, jantung berdebar tidak wajar, atau rasa tidak nyaman lainnya.</li>
<li>Memastikan kecukupan cairan tubuh dan tidak berlatih dalam keadaan sakit, sangat lelah, atau di bawah pengaruh alkohol maupun obat-obatan.</li>
</ol>

<h2>Pasal 4 &mdash; Program Latihan dan Saran Trainer</h2>
<ol>
<li>Program latihan, saran nutrisi, dan arahan dari trainer atau instruktur bersifat umum untuk tujuan kebugaran dan bukan merupakan diagnosis, terapi, atau nasihat medis.</li>
<li>Hasil latihan, seperti penurunan berat badan atau peningkatan massa otot, berbeda pada setiap orang dan tidak dijamin oleh Pengelola maupun trainer.</li>
<li>Anggota wajib menginformasikan kondisi kesehatan dan cedera kepada trainer agar program dapat disesuaikan. Pengelola tidak bertanggung jawab atas akibat yang timbul dari informasi yang tidak disampaikan.</li>
</ol>

<h2>Pasal 5 &mdash; Pembatasan Tanggung Jawab</h2>
<ol>
<li>Sepanjang diizinkan oleh peraturan perundang-undangan, Pengelola, staf, dan trainer tidak bertanggung jawab atas cedera, sakit, atau kerugian yang timbul akibat:
<ul>
<li>kelalaian atau kesalahan Anggota sendiri;</li>
<li>penggunaan peralatan yang tidak sesuai petunjuk;</li>
<li>pelanggaran tata tertib cabang atau arahan staf;</li>
<li>kondisi kesehatan Anggota yang tidak diinformasikan;</li>
<li>tindakan Anggota lain atau pihak ketiga.</li>
</ul>
</li>
<li>Ketentuan pada ayat 1 tidak menghapus tanggung jawab Pengelola atas kerugian yang terbukti disebabkan oleh kelalaian berat atau kesengajaan Pengelola.</li>
</ol>

<h2>Pasal 6 &mdash; Pertolongan Pertama dan Tindakan Darurat</h2>
<ol>
<li>Dalam keadaan darurat, Anggota memberikan izin kepada staf untuk memberikan pertolongan pertama dan menghubungi layanan medis atau kontak darurat yang terdaftar di Aplikasi.</li>
<li>Biaya perawatan medis, ambulans, dan rumah sakit yang timbul menjadi tanggung jawab Anggota.</li>
<li>Anggota dianjurkan mengisi kontak darurat dan catatan kesehatan di menu Profil Aplikasi.</li>
</ol>

<h2>Pasal 7 &mdash; Barang Pribadi dan Loker</h2>
<ol>
<li>Anggota bertanggung jawab penuh atas barang pribadi yang dibawa ke cabang.</li>
<li>Pengelola tidak bertanggung jawab atas kehilangan, pencurian, atau kerusakan barang pribadi, termasuk barang yang disimpan di loker.</li>
<li>Anggota dianjurkan untuk tidak membawa barang berharga dan selalu mengunci loker yang digunakan.</li>
<li>Barang yang tertinggal lebih dari 7 (tujuh) hari dapat diserahkan, disumbangkan, atau dimusnahkan oleh Pengelola.</li>
</ol>

<h2>Pasal 8 &mdash; Kamera Pengawas (CCTV) dan Dokumentasi</h2>
<ol>
<li>Area cabang diawasi kamera CCTV untuk keperluan keamanan, keselamatan, dan Check-in otomatis.</li>
<li>Rekaman CCTV hanya digunakan untuk keperluan operasional dan keamanan, disimpan dalam jangka waktu terbatas, dan hanya dapat diakses oleh pihak yang berwenang atau atas permintaan aparat penegak hukum.</li>
<li>Pengelola dapat melakukan dokumentasi kegiatan untuk keperluan informasi dan promosi. Anggota yang tidak bersedia tampil dalam dokumentasi tersebut dapat menyampaikannya kepada staf.</li>
</ol>

<h2>Pasal 9 &mdash; Anggota di Bawah Umur</h2>
<p>Bagi Anggota yang belum berusia 17 (tujuh belas) tahun, orang tua atau wali yang memberikan persetujuan menyatakan turut memahami dan menerima seluruh isi Pernyataan ini, serta bertanggung jawab atas pengawasan Anggota selama berada di cabang.</p>

<h2>Pasal 10 &mdash; Keberlakuan</h2>
<ol>
<li>Pernyataan ini berlaku sejak Anggota menyetujuinya dan tetap berlaku selama Anggota menggunakan layanan dan Fasilitas Prime Fit.</li>
<li>Pengelola dapat memperbarui Pernyataan ini sewaktu-waktu. Versi terbaru selalu dapat dilihat dan diunduh melalui menu Profil di Aplikasi.</li>
</ol>

<hr>
<h3>Pernyataan Anggota</h3>
<p>Dengan mencentang kotak persetujuan pada Aplikasi, Anggota menyatakan bahwa:</p>
<ol>
<li>Anggota telah membaca dan memahami seluruh isi Pernyataan ini;</li>
<li>informasi kesehatan yang diberikan adalah benar;</li>
<li>Anggota berpartisipasi dalam aktivitas latihan atas kehendak sendiri dan menerima risiko yang melekat padanya; dan</li>
<li>persetujuan ini diberikan secara sadar, sukarela, dan tanpa paksaan dari pihak mana pun.</li>
</ol>',
'string', 'Disclaimer (HTML) — ditampilkan saat registrasi & di profil member');
