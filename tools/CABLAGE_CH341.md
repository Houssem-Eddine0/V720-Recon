# Câblage CH341A ↔ Beken BK7252 (mode UART)

> Fiche de sécurité + branchement pour la phase écoute **et** dump avec un CH341A seul.

## 1. Mettre le CH341A en mode Série (UART)

- Déplacer le **cavalier** de la position EEPROM/SPI vers **UART** (sur les black boards : pins **2-3** du header de mode, comme noté dans le README).
- En mode UART, seules les broches **TXD**, **RXD**, **GND** (et éventuellement 3V3/5V) sont utiles.

## 2. ⚠️ Le piège : TXD du CH341A sort à ~5V

Le BK7252 est en **3,3 V**. Envoyer du 5V sur sa broche RX (`U1_RX`) peut, à terme, dégrader le SoC.
→ On met un **diviseur de tension** uniquement sur la ligne **CH341_TX → Beken_RX**.

```
CH341A TXD ----[ R1 = 1 kΩ ]----+---- U1_RX (Beken, 3.3V)
                                |
                             [ R2 = 2 kΩ ]
                                |
                               GND
```

Résultat : 5V × (2k / (1k+2k)) ≈ **3,3 V**. ✅
(Si tu n'as que des 1kΩ : 1k série + 2×1k en parallèle non... garde 1k/2k. À défaut, 1kΩ série seul « passe » souvent mais le diviseur est plus propre.)

L'autre sens (**Beken_TX → CH341_RX**) ne pose pas de problème : 3,3 V lu comme niveau haut par le CH341. Fil direct.

## 3. Branchement complet (croisé TX↔RX)

| CH341A (UART) | Fil | Beken BK7252 (test pads dos PCB) |
|---|---|---|
| TXD | → **via diviseur 1k/2k** → | `U1_RX` |
| RXD | ← fil direct ← | `U1_TX` |
| GND | ↔ | `GND` |
| 3V3 / 5V | **NE PAS connecter** | — (voir §4) |

## 4. Alimentation séparée (critique)

Comme écrit dans le README : **ne pas** alimenter la caméra par le CH341A.
Le pic de courant à l'allumage du Wi-Fi Beken fait s'effondrer le 5V du CH341 → reset en boucle.
- Alimente la caméra par son **USB externe / batterie**.
- Le CH341A ne fournit **que** TX/RX/GND. La **masse doit être commune** entre les deux (GND relié des deux côtés).

## 5. Ordre d'allumage pour capter le boot log

1. CH341A branché au PC (port COM détecté).
2. Lancer le scan : `py tools/baud_scan.py <COMx> --full`
3. **Pendant** le scan, couper puis rétablir l'alim de la caméra → le bootloader réémet son log d'amorçage, que le scanner capte au bon baud.

## 6. ⚠️ Limite connue du CH341A en UART

Le CH341A « black board » est peu fiable **au-dessus de ~230400 bauds** en UART.
Si le log Beken est à 1,5M / 2M, la capture peut être corrompue même au bon baud.
- D'abord viser **115200** (console la plus courante) et les bauds bas.
- Si rien de lisible n'apparaît aux bauds bas mais que le volume d'octets est fort aux hauts bauds → c'est le signe que le CH341 sature : un **CP2102/CH340/FTDI** deviendra nécessaire pour cette cible précise.
