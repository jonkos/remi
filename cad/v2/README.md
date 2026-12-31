# Remi — 3D model baze v2 (2× NEMA17 pancake, direktni pogon) za P1S

Parametarski model u Sculta-Pipe 0.4.7. Svi delovi `--strict` watertight.
Razlika u odnosu na v1 (TT motori): viši deck (Z 58–62), nosači za NEMA17
(rupe 31×31 M3 + pilot Ø22.6), točkovi Ø70 (osovina Z=35), baterija na deck-u.

## Delovi za štampanje (4 kom)

| Fajl (print orijentacija) | Opis | Dimenzije (mm) |
|---|---|---|
| `out/print/remi_v2_base_print.stl` | deck + bočne stene sa NEMA17 rupama + nosač HC-SR04 | 150 × 90 × 48 |
| `out/print/remi_v2_neck_print.stl` | vrat + sedlo za glavu (R33.3) | 40 × 32 × 11.9 |
| `out/print/remi_v2_head_print.stl` | tubus Ø66/Ø59.2 za 1.85C-BOX + lip + rebro | Ø66 × 58 |
| `out/print/remi_v2_caster_print.stl` | zadnji kuglični točkić (kuglica Ø15) | Ø32 × 54 |
| `out/print/remi_v2_wheel_print.stl` | točak Ø70 × 20 za NEMA17 (2 kom), žleb za gumu, 2× M3 set-šraf | Ø70 × 20 |

Izvorni modeli: `remi_v2_base.sculta`, `remi_v2_neck.sculta`, `remi_v2_head.sculta`,
`remi_v2_caster.sculta`. Sklop/provera: `remi_v2_assembly.sculta`;
render: `remi_v2_preview.sculta` (referentni delovi: NEMA17, točkovi, baterija, glava, kuglica).

## Orijentacija za štampu

- **base_print** — obrnuta (deck na ploči), bez supporta. Polica nosača HC-SR04 je
  jedini most (podupiru je vođice i zadnji zid).
- **head_print** — prednji lip na ploči, tubus uspravno, bez supporta.
- **neck_print** — prirubnica na ploči, bez supporta.
- **caster_print** — dno čašice na ploči, stub gore, bez supporta.
- **wheel_print** — unutrašnja strana (web) na ploči, osa gore, bez supporta; 3 zida + gyroid 20 %.

**Brim:** ne stavljati na ove pločaste delove (P1S pravilo). Bez supporta.

## Podešavanja štampe (P1S, Bambu PETG HF, 0.4 mm, Textured PEI)

Sloj 0.16, zidovi 3, gyroid 20 %; prvi sloj 245 °C / krevet 80 °C, brzina prvog
sloja **30 mm/s** (i infill prvog sloja 30), flow 1.05, z-hop 0.8, ventilator max
30 % (prva 3 sloja 0 %), `no_brim`, bez supporta.

## Sklapanje (v2)

1. **NEMA17**: motor (osovina ka spolja) prisloni na unutrašnju stranu bočne stene
   (pilot Ø22.5 ulazi u udubljenje Ø22.6); pričvrsti sa **4× M3×6** sa spoljne
   strane kroz zid u navoj motora (31×31, rupe na (±15.5, Z=19.5 i 50.5)).
   Leva osovina na Y=+42.5, desna na Y=−42.5, osa Z=35.
2. **Točkovi Ø70 (štampani)** — unutrašnja strana (web) ka motoru, na osovinu Ø5
   (provrt Ø5.15); 2× M3 set-šraf (grub) sa donje strane huba stegni na osovinu
   (ako je osovina okrugla, turpijom napravi malu ravan preko 3–4 mm dužine — set-šrafi
   je onda drže bez klizanja). U žleb na gazećem sloju možeš staviti gumenu traku
   (stara guma od bicikla, 4 mm) za bolji grip. Unutrašnja strana točka na Y=46.
   Zazor točak↔stena 1.0 mm; točak↔osovina 0.075 mm (klizni).
3. **Kuglični točkić**: kuglica Ø15 u čašicu (ulazi odozgo); nosač na deck sa
   **3× M3×8** odozgo (rupe na R=13 oko X=−58, Y=0).
4. **Vrat**: prirubnica na deck (X 17–57, Y ±16), **4× M3×10** odozgo u pilote.
5. **Glava**: 1.85C-BOX ubaci sa zadnje strane tubusa; tubus spusti u sedlo vrata
   i provuci **M3×35 + maticu** kroz vrat i rebro.
6. **Baterija**: 3S (ili 2S) paket na deck iza glave (X −75…+7, Y ±45); učvrsti sa
   2 Velcro trake oko paketa (Dual Lock/obostrana traka na deck).
   Dimenzije 3S držača (~78×60×21) staju na deck.
7. **HC-SR04**: pločicu gurni između vođica do zadnjeg zida (transduceri ka napred,
   centar Z=35); pinovi u zarezu.

## Ključne mere i tolerancije

- Točkovi Ø70 (štampani Ø70×20) → osovina Z=35; deck Z 58–62; ukupna visina ~137 mm.
- NEMA17: 42.3×42.3, telo ~21.5, osovina Ø5×24, rupe 31×31 M3, pilot Ø22.5.
  Ako tvoj pancake ima telo do ~25 mm i osovinu 20–24 mm — i dalje se uklapa.
- Glava: BOX Ø58×51.1 → tubus Ø66/Ø59.2 (0.6 zazor), lip Ø55.6, sedlo R33.3
  (0.3 zazor), rebro 8×4 u kanalu 8.6×4.4 (0.2–0.3).
- Kuglica Ø15 u ležištu R7.65 (0.15 zazor).
- Točak: bbox Ø70×20, V=23,013 cm³ (≈29 g PETG na 100 %; sa 20 % infill ~20–24 g).

## Provereno (Sculta)

- Svi delovi: `WT=ok, NM=0, B=0`, `components=1`.
- Sklop: `head↔neck` 0.2 mm (rebro/kanal), `ball↔caster` 0.15, `head↔BOX` 0
  (lice na lipu — kontakt), `motor↔base` 0 (naleganje flanše), `wheel↔base` 1.0,
  `wheel↔motor` 0.075 (osovina Ø5 vs provrt Ø5.15), `battery↔base` 0 (na deck-u),
  `battery↔head` 1.0, `battery↔neck` 10.0. Nema `PART_INTERSECTION`.

## Napomene

- Nema modelovanog nosača drajvera (TMC2209/DRV8825): stavi na deck (Dual Lock)
  ili u kutijicu; isto za BMS/buck.
- Nema rupa za prekidač/punjenje na zidovima (provuci kroz zadnji otvoreni deo).
- Firmware: motori se sada voze STEP/DIR (umesto PWM) — taj deo firmware-a
  treba zameniti (2× STEP, 2× DIR, 1× zajednički ENABLE = 5 GPIO + 2 za HC-SR04).
