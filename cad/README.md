# Remi — 3D model baze (v1) za Bambu Lab P1S

Parametarski model u Sculta-Pipe (v0.4.7). Svi delovi su provereni `--strict`
(watertight, `WT=ok NM=0`), a sklop je proveren `clearance` merama.

## Delovi za štampanje (4 kom)

| Fajl (print orijentacija) | Opis | Dimenzije (mm) | Masa (PETG, ~) |
|---|---|---|---|
| `out/print/remi_base_print.stl` | deck + bočne stene (nosači motora) + nosač HC-SR04 + rupe | 150 × 90 × 27 | ~60 g |
| `out/print/remi_neck_print.stl` | vrat + sedlo za glavu (R33.3) + kanal za rebro | 40 × 32 × 19.9 | ~8 g |
| `out/print/remi_head_print.stl` | tubus Ø66/Ø59.2 za 1.85C-BOX + prednji lip + rebro | Ø66 × 58 | ~28 g |
| `out/print/remi_caster_print.stl` | zadnji kuglični točkić (socket za kuglicu Ø15) | Ø32 × 40 | ~10 g |

Sirovi STL-ovi u koordinatama sklopa: `out/remi_*.stl`.
Izvorni modeli: `remi_base.sculta`, `remi_neck.sculta`, `remi_head.sculta`, `remi_caster.sculta`.
Sklop/provera: `remi_assembly.sculta`; render sa referentnim delovima: `remi_preview.sculta`.

## Orijentacija za štampu

- **base_print** — već obrnuta (deck na ploči), bez supporta. Jedini most je polica
  nosača HC-SR04 (podupiru je vođice i zadnji zid).
- **head_print** — prednje lice (lip) na ploči, tubus stoji uspravno, bez supporta.
- **neck_print** — prirubnica na ploči, stub gore, bez supporta.
- **caster_print** — dno čašice na ploči, stub gore, bez supporta.

**Brim:** prema pravilu za P1S — na ove pločaste delove **ne stavljati brim**
(velike ravne površine). Ako se ipak nešto odlepljuje, prvo očistiti PEI / podići
temperaturu; brim samo na mali zaseban deo ako baš treba.

## Podešavanja štampe (P1S, Bambu PETG HF, 0.4 mm dizna, Textured PEI)

- Sloj 0.16 mm, zidovi 3, gyroid infill 20 %, tree support **isključen** (nije potreban).
- Prvi sloj: 245 °C / krevet 80 °C, **brzina prvog sloja 30 mm/s** (i infill prvog sloja 30).
- Ostali slojevi: 245 °C / 80 °C, ventilator max 30 %, prva 3 sloja 0 %.
- `first_layer_flow_ratio` 1.05, `z_hop` 0.8 (Auto Lift), `brim_type = no_brim`.

## Sklapanje

1. **Motori**: TT motor (osovina ka spolja) ubaci u bočnu stenu sa unutrašnje strane;
   dve M3×30 upuštena šrafa kroz stenu i menjač, matice sa unutrašnje strane.
   Leva osovina na Y=+42.5, desna na Y=-42.5 (rupe na X=-20.75, Z=23.7 i 41.3).
2. **Točkovi** Ø65 na Ø5.5 double-D osovinu (spoljna strana stene, zazor 0.5 mm).
3. **Kuglični točkić**: kuglicu Ø15 ubaci odozgo u čašicu; nosač prišrafi na deck
   sa 3× M3×8 odozgo (pozicija X=-58, Y=0, 3 rupe na R=13).
4. **Baterija**: 2S 18650 paket (držač ~78×41×21) ispod deck-a (X 14–56, Y ±39),
   provuci dve Velcro trake 8 mm kroz proreze (X=12.5 i 58.5, Y=±20).
5. **Vrat**: prirubnicu na deck (X 17–57, Y ±16), 4× M3×10 odozgo u pilote u deck-u.
6. **Glava**: 1.85C-BOX (ili tubus sa BOX-om) ubaci sa zadnje strane tubusa; lice
   nalegne na prednji lip. Tubus spusti u sedlo vrata i provuci M3×35 kroz vrat
   i rebro glave (matice sa druge strane).
7. **HC-SR04**: pločicu gurni odozdo/napred između vođica do zadnjeg zida (transduceri
   prolaze kroz otvore ka napred); pinovi u zarezu zadnjeg zida.
8. **TB6612 + žice**: driver zalepi dvostrukom trakom/Dual Lock-om na deck (zadnji
   deo, X −70…+10), žice kroz zadnji otvoren prostor; GND glave i baze spojiti.

## Ključne mere i tolerancije

- Točkovi Ø65 → osovina na Z=32.5; deck Z 44–48.
- TT motor: 70×22.5×18.5, osovina Ø5.5 double-D (±0.5 mm varijacije klonova);
  zato su rupe za šrafove Ø3.4 (M3) + upuštenje Ø6.2×3.3, a izlaz osovine Ø7.2.
- Glava: BOX Ø58 × 51.1 → tubus Ø66/Ø59.2 (0.6 mm radijalni zazor), lip Ø55.6 (2.6 mm
  upušteno lice), zazor u sedlu 0.3 mm; rebro 8×4 u kanalu 8.6×4.4 (0.2–0.3 mm).
- Kuglica Ø15 u ležištu R7.65 (0.15 mm zazor), ispada 4.5 mm ispod rima čašice.

## Šta je provereno (Sculta 0.4.7)

- Svi delovi: `WT=ok, NM=0, B=0`, `components=1`.
- Sklop: `head↔neck` min 0.2 mm (rebro/kanal), `ball↔caster` 0.15 mm,
  `head↔BOX` 0 mm (lice na lipu — kontakt), `motor↔base` 0 mm (naleganje),
  `wheel↔base` 0.5 mm, `wheel↔motor` 0.2 mm (osovina u rupi Ø6).
- Preseci: base z=45.5 (deck: 12 loop-ova — 4 proreza + 7 rupa + obod),
  z=30 (5 loop-ova: stene, vođice, zadnji zid), z=38 (3 loop-a).
- STL izvezen i ponovo proveren (inspect): watertight, 1 komad.

## Poznati kompromisi / sledeće

- Nema modelovanog nosača za TB6612 (lepak/Dual Lock na deck).
- Prekidač i konektor za punjenje nisu izbušeni u zidovima — provući kroz zadnji
  otvoreni prostor ili dodati rupe u v2.
- BOX je modelovan kao cilindar Ø58×51.1 (kao na Waveshare crtežu); ako stigne
  sa blago drugačijim oblikom, tubus ima 0.6 mm zazora.
- V1 nema servo za glavu (fiksno gleda napred).
