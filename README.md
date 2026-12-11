# 👁️ V720-Recon : Reverse Engineering Caméra IoT A9 (Beken BK7252)

![Status](https://img.shields.io/badge/Status-Firmware_Alternatif_Flash%C3%A9-success.svg)
![Target](https://img.shields.io/badge/Target-Beken_BK7252-blue.svg)
![Category](https://img.shields.io/badge/Category-Hardware_Hacking_%7C_Network_%7C_Firmware-green.svg)

> ⚠️ **AVERTISSEMENT IMPORTANT :**
>
> Ce projet documente une démarche d'ingénierie inversée (Reverse Engineering) sur du matériel m'appartenant.
> L'ouverture, la modification matérielle (micro-soudures) et l'interception de flux réseau annulent la garantie de l'appareil et peuvent le rendre inutilisable (brick).
> 👉 Ce dépôt est à but strictement **éducatif** et de recherche en cybersécurité IoT.

---

## 🚀 Présentation

**V720-Recon** est un projet d'analyse matérielle, réseau et firmware ciblant une caméra de surveillance "low-cost" (modèle générique A9, PCB `A9_B V1.3_220516`, pilotée par l'application propriétaire V720/NAXCLOW).

L'objectif initial était d'extraire le flux vidéo en local (RTSP/HTTP) pour l'intégrer dans un écosystème domotique respectueux de la vie privée. Face à une architecture logicielle fermée, le projet a traversé **quatre phases** : interception réseau (MITM), démontage matériel (Teardown), extraction du firmware via accès bas niveau (UART), puis **remplacement du firmware d'usine par un firmware alternatif open-source servant du RTSP en local**.

---

## 🔬 1. Analyse Réseau (Software)

Pour comprendre l'architecture de communication, une attaque **Man-in-the-Middle (MITM)** a été configurée via un point d'accès Wi-Fi monitoré, isolant le trafic de la caméra.

### Outils & Méthodologie :
* **Sniffing :** Wireshark sur interface réseau virtuelle (Hotspot Windows).
* **Isolation :** Séparation du flux caméra (`192.168.137.52`) et client mobile (`192.168.137.176`).

### 📊 Découvertes clés (Preuves par capture) :
* **P2P Cloud Relay :** Absence totale de flux vidéo diffusé en local. La caméra agit comme un client qui "pousse" ses données vers l'extérieur.
* **Télémétrie MQTT :** Utilisation du protocole MQTT pour la signalisation ("Je suis en ligne") vers des serveurs hébergés en Asie (ex: `39.108.213.21`).
* **Tunneling TCP :** Le flux vidéo est encapsulé et chiffré dans un tunnel TCP (Port `29840`) pointant directement vers des fermes de serveurs cloud (ex: `70.39.122.210`). L'application cliente récupère l'image depuis ce serveur tiers, et non depuis la caméra.

---

## 🛠️ 2. Ingénierie Matérielle (Hardware Teardown)

Face au verrouillage Cloud, l'investigation s'est portée sur le PCB (Circuit Imprimé) pour y chercher des vecteurs d'attaque physiques.

### Composants identifiés :
* 🧠 **SoC (System on Chip) :** `BEKEN BK7252UQ68` (Microcontrôleur multimédia ARM9 intégrant Wi-Fi/Bluetooth).
* ⚡ **Gestion Alimentation :** LTH7 (Contrôleur de charge Lithium) & AT2H8 (Régulateur LDO 3.3V).
* ⏱️ **Horloge :** Oscillateur à quartz 26 MHz.
* 💾 **Mémoire :** **Embedded Flash**. Aucune mémoire SPI Flash externe de type SOP8 n'est présente : la mémoire est intégrée directement dans le die du processeur Beken pour réduire les coûts.
* 📷 **Capteur caméra :** HI704 (identifié par recoupement avec le projet `bk7252-cam`, voir §4).

---

## ⚡ 3. Hardware Hacking : Dump complet du firmware via UART

L'absence de puce mémoire externe rendant le dumping SPI traditionnel impossible, une attaque par **Port Série (UART)** a été mise en place pour parler directement au Bootloader (BootROM) du SoC Beken.

### Câblage
* **Adaptateur :** CH341A en mode UART (cavalier 2-3), avec **diviseur de tension 1 kΩ/2 kΩ** sur la ligne CH341 TX → Beken RX (le CH341 sort du 5V, le Beken attend du 3.3V).
* **Alimentation :** caméra alimentée séparément (le CH341 ne fournit pas le courant nécessaire au module Wi-Fi).
* Détail complet : [`tools/CABLAGE_CH341.md`](tools/CABLAGE_CH341.md).

### Le vrai obstacle : ce n'est pas une console série, c'est un protocole de download
Les pads `U1_TX`/`U2_TX` n'émettent **aucun log de boot en clair** — juste un transitoire `0x00` de ~2ms au power-on. La puce n'imprime rien : il faut lui **parler** avec le protocole de téléchargement du BootROM Beken (framing façon HCI Bluetooth : `01 e0 fc <len> <cmd> ...` / réponse `04 0e <len> 01 e0 fc ...`).

Découverte clé en comparant avec le projet de référence [`tuya-cloudcutter/bk7231tools`](https://github.com/tuya-cloudcutter/bk7231tools) : le BK7252 n'implémente que le sous-ensemble **`BASIC_BEKEN`** du protocole — `LinkCheck`, `Reboot`, `SetBaudRate`, `CheckCRC`, `FlashWrite(4K)`, `FlashRead4K`, `FlashErase`. Pas de `ReadBootVersion`, pas de `StayRom`, pas de `GetFlashMID` — ce qui explique plusieurs heures de sondes qui ne répondaient jamais.

### Mode opératoire du dump
1. Outil utilisé : fork patché de [`OpenBekenIOT/hid_download_py`](https://github.com/OpenBekenIOT/hid_download_py) (écriture incrémentale secteur par secteur + retries + coupe-circuit après échecs consécutifs, pour ne jamais perdre un dump de plusieurs heures à cause d'un seul glitch UART).
2. Le handshake `LinkCheck` n'accroche que dans une fenêtre très courte au power-on : il a fallu **power-cycler manuellement la caméra en rythme** (de 444 à plus de 4000 tentatives selon les runs) pendant qu'un script Python tapait `LinkCheck` en boucle. Une petite fenêtre Tkinter (`tools/reset_metronome.py`) affiche le rythme à suivre et bascule en bleu "ACCROCHÉ !" avec une barre de progression dès que la liaison est établie.
3. Adresse `0x0` (zone bootloader) protégée/instable → le dump exploitable démarre à `0x11000` (zone "app" standard).
4. **Résultat : dump complet de 0x11000 à 0x200000 (≈2 Mo), intégrité vérifiée par CRC32.**

### Analyse du firmware extrait
Dépaquetage (retrait du CRC16 Beken), extraction de chaînes et triage complet dans **[`ANALYSIS_REPORT.md`](ANALYSIS_REPORT.md)**. Points marquants :
* OS **RT-Thread** (build déc. 2022), pile réseau **lwIP 2.0.2**, stockage **littlefs**.
* Marque derrière l'app V720 : **NAXCLOW** (cloud `v720.naxclow.com` / `v720.p2p.naxclow.com`), MQTT non chiffré par défaut.
* Une **console shell RT-Thread (finsh/msh) complète est compilée dans le firmware**, sans authentification détectée dans les chaînes — accès local potentiel via UART, piste non encore validée en direct.
* Aucun serveur RTSP local dans le firmware d'usine : le streaming passe entièrement par le relais cloud propriétaire (cohérent avec la phase 1).

---

## 🔁 4. Remplacement par un firmware alternatif open-source (RTSP local, sans cloud)

Plutôt que de patcher le firmware propriétaire, la zone "app" a été **entièrement remplacée** par le firmware open-source **[`Apache02/bk7252-cam`](https://github.com/Apache02/bk7252-cam)** (FreeRTOS, écrit sans le SDK vendeur, licence MIT), qui sert directement le flux vidéo en **RTSP local** (`rtsp://<ip-caméra>/`) et expose une page de configuration web (`http://192.168.4.1/` en mode point d'accès).

### Procédure suivie
1. **Backup officiel obligatoire** de la zone "app" d'usine via l'outil `uartreader --segment app` du projet (conservé dans les outils — le firmware d'usine est donc restaurable à tout moment).
2. **Flash** de `camera-A9_B_V1_3-v0.5.0_crc.bin` via `uartprogram --segment app`, sur le même montage UART que pour le dump.
3. Le bootloader d'usine est conservé intact (lui seul permet de reflasher via UART) : seule l'application est remplacée, donc **aucun risque de brick irréversible**.
4. **Résultat : flash réussi, CRC vérifié ("Write Successful").**

### Point de vigilance identifié
D'après les `known_issues.md` du projet amont : en mode point d'accès, le flux coupe après quelques minutes et la puce chauffe (calibration RF non faite, radio jamais au repos). **En mode station (caméra rejoignant le Wi-Fi domestique), le flux a été testé stable plusieurs minutes.** → à faire systématiquement pour un usage surveillance réel.

---

## 🗺️ Roadmap & Statut

- [x] Analyse réseau et validation du verrouillage Cloud.
- [x] Teardown matériel et identification du SoC Beken.
- [x] Mise en place de l'accès physique UART (Soudures + diviseur de tension).
- [x] Reverse engineering du protocole BootROM (`BASIC_BEKEN`).
- [x] Dump complet du firmware (2 Mo, CRC vérifié).
- [x] Analyse du firmware (RT-Thread, cloud NAXCLOW, shell finsh) — voir `ANALYSIS_REPORT.md`.
- [x] Backup + flash du firmware alternatif `bk7252-cam` (RTSP local).
- [ ] **En pause :** le module caméra physique a été égaré pendant le remontage — à retrouver avant de poursuivre.
- [ ] Validation du flux RTSP en mode station (Wi-Fi domestique) sur plusieurs minutes.
- [ ] Intégration dans une Raspberry Pi Zero comme brique d'un NVR local.
- [ ] (Exploratoire) Tester l'accès shell finsh/msh via UART2 une fois le firmware d'usine restauré pour test.

---

## 📂 Contenu du dépôt

* [`tools/`](tools) — scripts maison : détection de port (`detect_port.py`), brute-force de baud rate (`baud_scan.py`), moniteur série (`serial_monitor.py`), capture de boot (`boot_capture.py`), fenêtre métronome de power-cycling avec statut en direct (`reset_metronome.py`), fiche de câblage CH341A (`CABLAGE_CH341.md`).
* [`dumps/`](dumps) — dump brut (`firmware_full.bin`), dépaqueté (`.unpackage.bin`), chaînes extraites (`strings_*.txt`).
* [`ANALYSIS_REPORT.md`](ANALYSIS_REPORT.md) — analyse détaillée du firmware (IoCs, API cloud, pistes d'accès local).

---

## 📸 Galerie

<p>
  <img src="/IMG/IMG_8683.jpeg" alt="Photo du PCB + pattes soudées" width="400">
  <img src="/cam_avec_resistance.jpeg" alt="Carte mère avec diviseur de tension (résistances)" width="400">
  <img src="/cam_sans_resistance.jpeg" alt="Carte mère sans résistances" width="400">
</p>

---

## 🙏 Crédits

* [`OpenBekenIOT/hid_download_py`](https://github.com/OpenBekenIOT/hid_download_py) — outil UART BootROM à l'origine du dump.
* [`tuya-cloudcutter/bk7231tools`](https://github.com/tuya-cloudcutter/bk7231tools) — référence protocole Beken ayant permis de comprendre le sous-ensemble `BASIC_BEKEN`.
* [`Apache02/bk7252-cam`](https://github.com/Apache02/bk7252-cam) — firmware alternatif open-source flashé sur la caméra (RTSP local).

---
**Auteur :** Houssem-Eddine0
**Outils :** Wireshark, CH341A, PuTTY, Python, Fer à souder, Patience.
