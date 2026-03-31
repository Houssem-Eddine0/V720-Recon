# 👁️ V720-Recon : Reverse Engineering Caméra IoT A9

![Status](https://img.shields.io/badge/Status-Work_in_Progress-orange.svg)
![Target](https://img.shields.io/badge/Target-Beken_BK7252-blue.svg)
![Category](https://img.shields.io/badge/Category-Hardware_Hacking_%7C_Network-green.svg)

> ⚠️ **AVERTISSEMENT IMPORTANT :**
>
> Ce projet documente une démarche d'ingénierie inversée (Reverse Engineering) sur du matériel m'appartenant.
> L'ouverture, la modification matérielle (micro-soudures) et l'interception de flux réseau annulent la garantie de l'appareil et peuvent le rendre inutilisable (brick).
> 👉 Ce dépôt est à but strictement **éducatif** et de recherche en cybersécurité IoT.

---

## 🚀 Présentation

**V720-Recon** est un projet d'analyse matérielle et réseau ciblant une caméra de surveillance "low-cost" (modèle générique A9, pilotée par l'application propriétaire V720).

L'objectif initial était d'extraire le flux vidéo en local (RTSP/HTTP) pour l'intégrer dans un écosystème domotique respectueux de la vie privée. Face à une architecture logicielle fermée, le projet a évolué vers une **analyse offensive complète** : interception réseau (MITM), démontage matériel (Teardown), et extraction de firmware via accès bas niveau (UART).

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
* 🧠 **SoC (System on Chip) :** `BEKEN BK7252UQN68` (Microcontrôleur multimédia ARM9 intégrant Wi-Fi/Bluetooth).
* ⚡ **Gestion Alimentation :** LTH7 (Contrôleur de charge Lithium) & AT2H8 (Régulateur LDO 3.3V).
* ⏱️ **Horloge :** Oscillateur à quartz 26 MHz.
* 💾 **Mémoire :** **Embedded Flash**. (Découverte majeure : aucune mémoire SPI Flash externe de type SOP8 n'est présente, la mémoire est intégrée directement dans le die du processeur Beken pour réduire les coûts).

---

## ⚡ 3. Hardware Hacking : L'Exploit UART

L'absence de puce mémoire externe rendant le dumping SPI traditionnel impossible, une attaque par **Port Série (UART)** a été mise en place pour attaquer directement le *Bootloader* du SoC Beken.

### Mode opératoire :
1. **Micro-soudure :** Identification et pontage sur les Test Pads exposés au dos du PCB (`U1_TX`, `U1_RX`, `GND`).
2. **Interfaçage matériel :** Détournement d'un programmateur **CH341A** configuré en mode Convertisseur Série/TTL (Cavaliers sur pins 2-3).
3. **Ségrégation d'alimentation :** Alimentation autonome de la caméra via USB externe pour éviter l'effondrement de tension du CH341A lors de l'activation du modem Wi-Fi Beken.
4. **Écoute passive :** Interception du trafic série via `PuTTY`.

> **Statut actuel :** *The Matrix is open.* La connexion physique TX/RX est validée (réception de logs binaires bruts). Phase de *Baud Rate Brute-forcing* en cours (test des fréquences spécifiques Beken : 1.5M, 2M, 74880 bauds) pour désynchroniser le signal et obtenir le log d'amorçage RT-Thread en texte clair.

---

## 🗺️ Roadmap & Prochaines Étapes

- [x] Analyse réseau et validation du verrouillage Cloud.
- [x] Teardown matériel et identification du SoC Beken.
- [x] Mise en place de l'accès physique UART (Soudures + TTL).
- [ ] **En cours :** Détermination du Baud Rate exact du bootloader.
- [ ] Dumping complet du firmware binaire via `bk7231tools` / `hid_download_py`.
- [ ] Analyse binaire avec `binwalk` (Extraction du système de fichiers).
- [ ] (Optionnel) Injection d'un firmware open-source (type OpenIPC) pour activer un serveur RTSP local.

---

## 📸 Galerie

*(Ajoute ici tes photos : capture Wireshark, macro du circuit imprimé, et photo de ton montage avec le fer à souder et le CH341A).*

---
**Auteur :** [Ton Nom/Pseudo]
**Outils :** Wireshark, CH341A, PuTTY, Fer à souder, Patience.