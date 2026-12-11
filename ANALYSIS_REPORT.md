# Analyse du firmware BK7252 — caméra V720/A9 (Naxclow)

**Cible analysée** : `dumps/firmware_full.bin` (dump UART BootROM, flash `0x11000`→`0x200000`, 2 027 520 octets, CRC32 vérifié OK lors du dump)
**Contexte** : matériel possédé par l'utilisateur, recherche défensive/éducative sur un dispositif IoT personnel.

## 1. Méthode

1. **Dépaquetage Beken** : `uartprogram -p` a produit `firmware_full.bin.unpackage.bin` (1 904 576 octets). Comparaison confirmée : le binaire brut contient des en-têtes/CRC16 insérés périodiquement qui coupent les chaînes de caractères en plein milieu (ex. `apiWF/ApiSysDevices/a9bindingAppDevic41e`), alors que le binaire dépaqueté donne des chaînes propres et complètes (`/app/api/ApiSysDevices/a9bindingAppDevice?...`). **Toute l'analyse ci-dessous porte sur le binaire dépaqueté.**
2. **Triage** (`triage.py` du skill reverse-engineering) : type non magique (image brute, attendu pour du bare-metal), entropie 3.99/8.0 (code+texte, pas de compression/chiffrement global), table des vecteurs ARM confirmée en tête de fichier.
3. **Extraction de chaînes** propre (regex ASCII imprimable, 6143 chaînes sur le binaire dépaqueté) → `dumps/strings_unpackage.txt`.

Hashes du dump brut : `md5 cfe591e9d5bfa2dc476aebd8c0c575fb` / `sha256 2f6d41394b76e82dc34eb9aad61d559a790d95ff08a152fe9e0f0a0e7d253d49`.

## 2. Identification du firmware

- **RTOS** : RT-Thread, bannière de boot trouvée : `RT-Thread Operating System / %d.%d.%d build %s` avec date de build **`Dec 1 2022`** (cohérent avec la chaîne `202212011602` trouvée ailleurs = 2022-12-01 16:02), copyright `2006-2018 rt-thread team`.
- **Chip** : `BK7231BT-01` (famille Beken, cohérent avec le BK7252 de la caméra — même lignée BK72xx).
- **SDK WiFi** : pile dérivée de `hostapd`/`wpa_supplicant` (`Copyright (c) 2003-2015, Jouni Malinen <j@w1.fi>`), driver `beken wlan hw init`.
- **Réseau** : pile **lwIP 2.0.2** (`rt-thread/components/net/lwip-2.0.2/...`).
- **Stockage** : **littlefs** (chaînes `lfs_debug`, `lfs_error`) pour la config, + FAT32 pour la carte SD (chaînes `MSDOS5.0`, `NO NAME`).
- **Vendor/app** : marque **NAXCLOW** (`NAXCLOW`, domaines `v720.naxclow.com` / `v720.p2p.naxclow.com`), modèle firmware **`A9_X4_V12`**.

## 3. IoCs réseau / cloud

| Type | Valeur | Contexte |
|---|---|---|
| Domaine (API HTTP) | `v720.naxclow.com` | Toutes les requêtes `POST /app/api/...` (binding, alertes, config) |
| Domaine (P2P/MQTT) | `v720.p2p.naxclow.com` | Utilisé avec `tcp://%s:%d` pour la connexion MQTT |
| IP publique | `20.240.159.229` | Plage Microsoft Azure — probable relais/CDN cloud Naxclow |
| IP locale (test/debug) | `192.168.3.236:1883` | **Hardcodée dans une chaîne de test MQTT** (voir §5) — réseau de dev du fabricant, pas exploitable à distance |
| IP par défaut softAP caméra | `192.168.169.1` | IP de la caméra en mode point d'accès (pairing) |
| Exemples `ifconfig` (aide shell) | `192.168.1.30` / `192.168.1.1` / `255.255.255.0` | Texte d'aide de la commande `ifconfig`, pas une config réelle |
| Port MQTT | `1883` (non chiffré) | Pas de `8883`/TLS trouvé utilisé par défaut ; une chaîne avertit : `"please enable mqtt tls support!"` → **TLS MQTT semble désactivé par défaut** |

**Important** : les IoCs que tu avais listés à vérifier (`39.108.213.21`, `70.39.122.210`, port `29840`) **ne sont présents nulle part** dans ce dump — ni dans les chaînes brutes ni dépaquetées. Soit ils proviennent d'une autre version de firmware/app, soit d'une résolution DNS dynamique de `v720.naxclow.com` à un autre moment. Je ne les confirme pas comme appartenant à ce binaire.

## 4. API cloud (inventaire, usage reconnaissance uniquement)

Endpoints HTTP trouvés en clair (hôte = `v720.naxclow.com`, pas de HTTPS visible dans les chaînes) :
- `POST /app/api/ApiSysDevices/a9bindingAppDevice` — binding caméra ↔ compte app
- `POST /app/api/ApiSysDevicesBatch/confirm`, `/registerDevices`
- `POST /app/api/ApiServer/getA9ConfCheck`
- `POST /app/api/ApiAlertRecord/a9SendAlert`, `/a9SendAlertV1`

Payloads JSON observés (reporting d'état device → app, format `{"code":%d,"target":"%s","content":{...}}`), incluant `wifiName`, `devPower`, `sdDevStatus`, `mirrorFlip`, `IrLed`, `moveAlert`, `version`. Paramètres de requêtes signées avec `random`, `token`, `secret`, `userKey` — un mécanisme de signature existe (`getSign`, `sign_netConfSignInit_n`, `sign_readFlashDEVICE_id`) mais **son algorithme n'est pas confirmé par les chaînes seules** (nécessite Ghidra, voir §7).

## 5. Accès local potentiel — le plus intéressant pour toi

### Shell RT-Thread (finsh/msh) compilé et actif
Le firmware embarque une **console interactive complète** (`finsh`, `tshell`, bannière `RT-Thread shell commands:`), avec des commandes standard : `ps`, `ls`, `cat`, `cd`, `rm`, `mkdir`, `mkfs`, `df`, `ifconfig`, `list_thread`, `list_device`, etc., **plus une commande vendor personnalisée `__cmd_naxc_deb`**.

- **Aucune chaîne de login/mot de passe n'a été trouvée** associée à ce shell (pas de `login:`, pas de `passwd`) → à confirmer en direct, mais ça suggère un accès **non authentifié** si on arrive à atteindre la console.
- Le projet a déjà deux UART câblés (U1/U2). Le test précédent sur ces pads n'a capturé que des transitoires `0x00` au power-on — mais ça a été testé **avant** qu'on sache utiliser le bon protocole/timing. Une fois le BootROM quitté et le firmware réel démarré, finsh écoute probablement sur un des deux UART à un baud standard (souvent 115200).

**Piste concrète #1** : rebrancher sur U1 ou U2 à 115200 baud **après démarrage complet** (pas juste au power-on), taper `Entrée` et chercher un prompt `msh >`. Si ça répond → accès shell local complet, sans dépendre du cloud Naxclow.

### Pas de flux local natif trouvé
Aucune chaîne `RTSP`, `ONVIF`, ni serveur RTSP local détectée. Le streaming vidéo semble transiter par le canal P2P cloud (`v720.p2p.naxclow.com`) plutôt que par un serveur RTSP exposé localement. L'enregistrement est **local sur carte SD** (`/sd/%Y/%m/%d.avi` + catalogue XML), donc la vidéo existe en local, mais pas de protocole de streaming local standard identifié dans les chaînes.

## 6. Secrets / identifiants

Aucun identifiant cloud en clair trouvé (pas de clé API, pas de mot de passe WiFi par défaut en dur). Quelques chaînes proches des routines de signature méritent un suivi en Ghidra :
- `34974033A`, `vew4jd` (chaînes courtes, proches de `getSign`/`A9_X4_V12` dans le binaire — nature non confirmée : pourrait être un sel, une clé de build, ou juste une donnée de test)
- `getSign=01000001` (nom=valeur, probablement un flag de config plutôt qu'un secret)

Constantes crypto repérées par le triage (table CRC32, S-box AES inverse, tables MD5/SHA-1) — normal pour une pile WiFi WPA2 + TLS MQTT optionnel, pas en soi un red flag.

## 7. Ce que fait vraiment la caméra (résumé)

Caméra WiFi RT-Thread sur SoC Beken BK72xx, qui : se connecte en WiFi (WPA2), s'enregistre auprès du cloud `naxclow.com` (binding par QR/code), reporte son état et ses alertes de mouvement via HTTP + MQTT (non chiffré par défaut) vers ce même cloud, stocke ses enregistrements vidéo localement sur carte SD, et diffuse le flux live via un canal P2P propriétaire relié au cloud plutôt qu'en RTSP local. Une console de debug RT-Thread complète est compilée dans le firmware, probablement accessible sans authentification via UART.

## 8. Pistes concrètes pour la suite

1. **Essayer le shell finsh en direct** (gratuit, non destructif) : rebrancher UART1 ou UART2 à 115200 baud, caméra alimentée normalement (pas en BootROM), et chercher le prompt `msh >`. Si accessible → exploration du filesystem, des threads, et potentiellement désactivation du reporting cloud ou export du flux vidéo localement, sans aucun patch binaire.
2. **Ghidra sur le binaire dépaqueté** (`firmware_full.bin.unpackage.bin`), chargé en raw binary ARM à l'adresse de base `0x11000` (celle du dump), en partant de la table de vecteurs en tête de fichier — pour confirmer l'algorithme de signature cloud (`getSign`) et localiser précisément le code P2P/streaming (pour évaluer si un patch binaire pourrait rediriger ou désactiver le cloud sans casser le flux vidéo).
3. **Si l'objectif est "zéro dépendance cloud"** : vu que le streaming live passe par le P2P propriétaire et pas par un RTSP local, le chemin le plus réaliste reste celui déjà prévu dans la roadmap du projet — flasher un firmware alternatif type OpenIPC (si le portage existe pour ce SoC/cette caméra) plutôt que de patcher ce firmware stock.

## Fichiers produits

- `dumps/firmware_full.bin.unpackage.bin` — firmware dépaqueté (CRC Beken retiré)
- `dumps/strings_full.txt` — chaînes du binaire brut (8154 lignes)
- `dumps/strings_unpackage.txt` — chaînes du binaire dépaqueté, propre (6143 lignes) — **référence principale**
