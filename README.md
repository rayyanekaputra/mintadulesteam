# mintadulesteam

![overview](docs/demo/overview.gif)

## what is this

**mintadulesteam** copies your installed steam games from one linux pc to another over your local network. no redownload, no usb drive, no waiting on steam servers. pick a pc, pick some games, done.

### the name

its bahasa indonesia. **"minta dong steam"** basically means "can i have it, via steam?" lol. its what you say to your friend when they already have the game and you dont wanna download 80 gb again. "minta dule" is the lazy way to say "minta dulu" = "lemme have it first".

### why

steam backup is ass. restoring from it almost always ends up redownloading everything because of some integrity check stuff. copying the files yourself with rsync works way better, but thats annoying and not something normal gamers wanna do in a terminal. so this app does the rsync part for you, the right way, with a nice interactive ui.

works with native steam and flatpak steam, any combo. linux for now, a windows gui is planned for later.

[bahasa indonesia di bawah ↓](#bahasa-indonesia)

---

## install

![install](docs/demo/install.gif)

### the easy way (just download it)

1. grab `mintadulesteam-linux-x86_64` from the releases page
2. open a terminal where you downloaded it and run:

```sh
chmod +x mintadulesteam-linux-x86_64
./mintadulesteam-linux-x86_64
```

thats it. no python, no nothing.

want to run it from anywhere? move it into your path:

```sh
mkdir -p ~/.local/bin
mv mintadulesteam-linux-x86_64 ~/.local/bin/mintadulesteam
```

now just type `mintadulesteam`.

### with uv (if youre a nerd)

```sh
uv tool install git+<repo-url>
mintadulesteam
```

### you also need

- `rsync` and `ssh` on both pcs. dont worry, the app checks this every time it starts and tells you the exact command to install whatever is missing (or installs it for you).

---

## use

![usage](docs/demo/usage.gif)

you need two pcs on the same network. one has the game, one wants it.

### step 1: on the other pc (only once)

run mintadulesteam and pick **make this pc reachable**. it turns on ssh, opens the firewall if needed, then shows you:

```
pc name:   desktop-rumah
address:   192.168.1.20
username:  rayyan
```

remember those, youll type them on the first pc.

> steam deck: switch to desktop mode first. the `deck` user has no password by default, so run `passwd` once in konsole.

### step 2: on your pc

run mintadulesteam and pick what you want:

- **get games from another pc**: you want their games
- **send games to another pc**: you want to give them yours

then just follow along:

1. type the other pc address + username (first time only, it gets saved)
2. first time it asks for that pcs password once. after that its passwordless
3. pick the games (space to select, type to search, enter to go)
4. pick where they go, if you have more than one steam folder
5. wait for the progress bar
6. it asks if you want to recheck the integrity. its optional and slower, say no if you trust it
7. open steam and play

### good to know

- **close steam** on the pc thats receiving games. the app tells you if its still open
- **wifi dropped?** it retries 3 times by itself. if it still fails, just run it again. it asks if you want to continue where it stopped
- **already have an older version?** it only sends the changes, kinda like a lan update
- **already have the same version?** its shown greyed out with the reason, nothing to copy
- a half copied game is never shown in steam, so nothing breaks if it stops midway
- steam might do a quick check on first launch. thats normal

---

## bahasa indonesia

**minta dong steam** = "minta dong, lewat steam?" lol. kalimat yang biasa diomongin ke temen yang udah punya gamenya biar ga usah download 80 gb lagi. "minta dule" itu cara males buat bilang "minta dulu".

copy game steam yang udah keinstall dari satu pc linux ke pc lain lewat jaringan. ga perlu download ulang. backup bawaan steam itu jelek, selalu minta download ulang, jadi app ini copy filenya dengan cara yang bener.

bisa steam native atau flatpak, campur juga bisa.

### install

**cara gampang:** download `mintadulesteam-linux-x86_64` dari halaman releases, terus jalanin di terminal:

```sh
chmod +x mintadulesteam-linux-x86_64
./mintadulesteam-linux-x86_64
```

udah, gitu doang. ga perlu python.

biar bisa dipanggil dari mana aja:

```sh
mkdir -p ~/.local/bin
mv mintadulesteam-linux-x86_64 ~/.local/bin/mintadulesteam
```

**pake uv:** `uv tool install git+<repo-url>` terus jalanin `mintadulesteam`.

kedua pc butuh `rsync` sama `ssh`. tenang, appnya ngecek tiap dibuka dan ngasih tau perintah installnya (atau langsung installin).

### cara pake

butuh dua pc di jaringan yang sama. satu punya gamenya, satu lagi mau minta.

**langkah 1: di pc satunya (sekali aja)**

buka mintadulesteam, pilih **make this pc reachable**. ssh dinyalain, firewall dibuka kalo perlu, terus muncul nama pc, alamat ip sama username. catet itu.

> steam deck: masuk desktop mode dulu. user `deck` belum ada password, jadi jalanin `passwd` sekali di konsole.

**langkah 2: di pc kamu**

buka mintadulesteam, pilih:

- **get games from another pc**: minta game dari pc lain
- **send games to another pc**: kirim game kamu ke pc lain

terus ikutin aja:

1. ketik alamat + username pc satunya (cuma pertama kali, abis itu kesimpen)
2. pertama kali bakal minta password pc itu sekali. abis itu ga perlu lagi
3. pilih game (spasi buat milih, ketik buat nyari, enter buat lanjut)
4. pilih tujuannya, kalo folder steam kamu lebih dari satu
5. tunggu progress barnya
6. ditanya mau cek ulang integritas atau ngga. opsional dan lebih lama, pilih no kalo udah yakin
7. buka steam, main

**perlu tau:**

- **tutup steam** di pc yang nerima game
- **wifi putus?** dicoba ulang 3 kali otomatis. kalo masih gagal, buka lagi appnya, nanti ditanya mau lanjutin atau ngga
- **udah punya versi lama?** cuma perubahannya yang dikirim
- **udah punya versi yang sama?** gamenya keliatan abu abu, ga ada yang perlu dicopy
- game yang belum selesai dicopy ga bakal muncul di steam, jadi aman
- steam mungkin ngecek bentar pas pertama dibuka. itu normal

---

for the nerdy stuff see [TECHNICAL.md](TECHNICAL.md). created by rayyanekaputra and opus 5.5.
