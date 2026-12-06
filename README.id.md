# mintadulesteam

![overview](docs/demo/overview.gif)

[read in english](README.md)

> [!IMPORTANT]
> **kita ga nyentuh akun steam kamu.** ga ada login, password, token, ga ada yang dikirim ke internet. appnya cuma baca file daftar game lokal punya steam (nama game, ukuran, versi) biar tau apa yang mau dicopy, terus copy file game kamu antar dua pc kamu sendiri lewat jaringan. udah, gitu doang.
>
> kalo parno, cek aja repo ini pake agent. aku pake claude.

## apa ini

copy game steam yang udah keinstall dari satu pc linux ke pc lain lewat jaringan. ga perlu download ulang. backup bawaan steam jelek, jadi app ini pake cara rsync dengan tampilan interaktif yang simpel. bisa steam native atau flatpak.

namanya dari dialek makassar **"minta dule"**, artinya **"minta dulu"** lol.

## install

![install](docs/demo/install.gif)

### 1. cara yang disaranin

download `mintadulesteam-linux-x86_64` dari halaman releases, terus:

```sh
chmod +x mintadulesteam-linux-x86_64
mkdir -p ~/.local/bin
mv mintadulesteam-linux-x86_64 ~/.local/bin/mintadulesteam
mintadulesteam
```

ga perlu python, semuanya udah di dalem.

### 2. cara python

butuh [uv](https://docs.astral.sh/uv/):

```sh
uv tool install git+<repo-url>
mintadulesteam
```

kedua pc juga butuh `rsync` sama `ssh`. tenang, appnya ngecek tiap dibuka dan ngasih tau perintah installnya (atau langsung installin).

## cara pake

![usage](docs/demo/usage.gif)

butuh dua pc di jaringan yang sama. satu punya gamenya, satu lagi mau minta.

```text
di pc satunya (sekali aja)
  1. buka mintadulesteam
  2. pilih "make this pc reachable"
  3. catet nama pc, alamat sama username yang muncul

di pc kamu
  1. buka mintadulesteam
  2. pilih "get games from another pc" (nerima) atau "send games to another pc" (ngirim)
  3. ketik alamat + username pc satunya (cuma pertama kali, abis itu kesimpen)
  4. ketik password pc itu sekali (cuma pertama kali)
  5. pilih game: spasi buat milih, ketik buat nyari, enter buat lanjut
  6. pilih tujuannya (cuma ditanya kalo folder steam kamu lebih dari satu)
  7. tunggu progress barnya
  8. cek ulang integritas? opsional dan lebih lama, pilih no kalo udah yakin
  9. buka steam, main
```

### perlu tau

- tutup steam di pc yang nerima game
- steam deck: masuk desktop mode, terus jalanin `passwd` sekali karena user `deck` belum ada password
- wifi putus? dicoba ulang 3 kali. masih gagal? buka lagi appnya, pilih "continue it"
- udah punya versi lama? cuma perubahannya yang dikirim
- udah punya versi yang sama? gamenya abu abu, ga ada yang perlu dicopy
- game yang belum selesai dicopy ga bakal muncul di steam, jadi aman
- steam mungkin ngecek bentar pas pertama dibuka. itu normal

---

bagian teknis (bahasa inggris): [TECHNICAL.md](TECHNICAL.md). dibuat oleh rayyanekaputra dan opus 5.5.
