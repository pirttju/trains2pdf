# trains2pdf

Tekee rautateiden kaukoliikenteen aikataulukirjat (PDF, suomi ja ruotsi) Digitrafficin GTFS-syötteestä.

## Käyttö

Ohjelmassa käytetään IBM Plex Sans -fonttia (https://www.ibm.com/plex/). Lataa fontit `@ibm/plex-sans` ja `@ibm/plex-sans-condensed` (https://github.com/IBM/plex/releases), ja sijoita `.ttf`-tiedostot `./fonts`-hakemistoon.

Python-kirjastojen asennus ja käyttö:

```bash
pip install -r requirements.txt
python main.py                                   # molemmat kielet, oletuskausi
python main.py --start 2026-12-13 --end 2027-06-27 --lang fi --outdir out
python main.py --gtfs data/gtfs.zip --routes routes.json --style oma_tyyli.json --output aikataulu_{lang}.pdf --notes 2
python -m pytest -q tests                        # testit
```

Ilman `--start`/`--end`-valitsimia kirja alkaa tästä päivästä (tai syötteen alusta, jos se on
myöhemmin) ja päättyy seuraavaa aikataulumuutosta edeltävään päivään, joten myöhempiä päiviä ei
tulosteta. Menneet päivät jätetään pois, jotta ne eivät näy poikkeuksina.

### Komentorivivalitsimet

| Valitsin                   | Oletus                                       | Kuvaus                                                                                                                                                                                                                                                                                                                                                                       |
| -------------------------- | -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--gtfs POLKU`             | `gtfs-passenger-stops.zip`                   | Polku Digitrafficin GTFS-zip-tiedostoon.                                                                                                                                                                                                                                                                                                                                     |
| `--routes POLKU`           | `routes.json` (skriptin hakemistossa)        | Polku taulukkomäärittelyjen JSON-tiedostoon.                                                                                                                                                                                                                                                                                                                                 |
| `--style POLKU`            | `style.json` (skriptin hakemistossa)         | Polku ulkoasumäärittelyjen JSON-tiedostoon. Tiedosto voi olla täydellinen kopio tiedostosta `style.json` tai osittainen ylikirjoitus, joka yhdistetään oletustyylin päälle.                                                                                                                                                                                                  |
| `-o`, `--output MALLI`     | `taskuaikataulu_{LANG}.pdf`                  | Tuloste-PDF:n tiedostonimi tai nimimalli. Tukee paikkamerkkejä `{lang}` (pienet kirjaimet, esim. `fi`) ja `{LANG}` (isot kirjaimet, esim. `FI`). Jos kieliä luodaan useita ilman paikkamerkkejä, tiedostopäätteen eteen lisätään `_{LANG}` (päätteeksi tulee `.pdf`, jos se puuttuu). Jos arvo sisältää hakemistopolun, sitä käytetään suoraan valitsimen `--outdir` sijaan. |
| `--start VVVV-KK-PP`       | Automaattinen (tämä päivä tai syötteen alku) | Kirjan aikakauden ensimmäinen päivä (mukaan lukien).                                                                                                                                                                                                                                                                                                                         |
| `--end VVVV-KK-PP`         | Automaattinen (seuraava aikataulumuutos)     | Kirjan aikakauden viimeinen päivä (mukaan lukien). Ilman valitsinta päättyy seuraavaa `calendar.txt`:n suurta aikataulunvaihdosta edeltävään päivään (enintään syötteen `feed_end_date`).                                                                                                                                                                                    |
| `--lang KIELI [KIELI ...]` | `fi sv`                                      | Käännettävät kielet (yksi tai useampi). Sallitut arvot: `fi`, `sv`.                                                                                                                                                                                                                                                                                                          |
| `--outdir HAKEMISTO`       | `.`                                          | Hakemisto luotaville PDF-tiedostoille (luodaan automaattisesti, jos sitä ei ole).                                                                                                                                                                                                                                                                                            |
| `--map POLKU`              | `map.path` tyylitiedostosta (`map/map.svg`)  | Polku reittikartan SVG-tiedostoon. Ohittaa tyylitiedoston `map.path`-asetuksen; jos tiedostoa ei löydy (tai `map.path` on `null` eikä `--map`-valitsinta anneta), karttasivu jätetään pois.                                                                                                                                                                                  |
| `--notes N`                | `0`                                          | Kirjan loppuun lisättävien viivoitettujen muistiinpanosivujen määrä.                                                                                                                                                                                                                                                                                                         |

## Kirjan rakenne

Kirja koostuu eri sivuista seuraavasti:

- kansi,
- sisällys,
- merkkien selitykset,
- reittikartta,
- asemien luettelo,
- aikataulukot, ja
- muistiinpanoja (valinnainen).

Sivunumerot lasketaan ennen piirtämistä, joten sisällys on kirjan alussa ja osoittaa oikeille sivuille.

## Ulkoasu

Ulkoasu on mitoitettu klassisen noin vuosina 1992-2014 käytössä olleen VR:n aikataulukirjan mallin mukaan. Kaikki sivukoot (`page.width_cm`, `page.height_cm`), marginaalit, fontit, mitat, värit, logot ja alaviitemerkinnät määritellään tiedostossa `style.json` (ladataan moduulilla `style_config.py`).

Valitsimella `--style POLKU` voi ottaa käyttöön oman JSON-tyylitiedoston. Sen ei tarvitse sisältää kaikkia asetuksia: riittää, että se määrittelee vain muutettavat kohdat, jotka yhdistetään tiedoston `style.json` päälle. Suhteelliset tiedostopolut (`cover.image_path`, `map.path`, `logos.dir`, `logos.files`, `fonts.dir`, `fonts.files`) ratkaistaan sen JSON-tiedoston hakemiston suhteen, jossa ne on määritelty.

Asetusten `cover.image_path`, `map.path` tai `logos.recolor` arvoksi voi asettaa `null`, jolloin kansikuva, oletuskarttasivu tai logojen uudelleenväritys kytketään pois päältä.

### Alaviitemerkintöjen tyyli

Oletuksena alaviitemerkit piirretään punareunaisina ympyröinä (`"circle"`). Vaihtoehtona on perinteinen aikataulukirjojen tyyli: tummat neliöt valkoisella tekstillä (`"square"`) sekä sarakkeen vasenta reunaa pitkin kulkeva aalto- tai kaariviiva junan ensimmäisen ja viimeisen aikarivin merkintöjen välillä.

| Asetus                                | Arvot / Oletus                          | Kuvaus                                                                                                                                                    |
| ------------------------------------- | --------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `exceptions.footnote_style`           | `"circle"` (oletus), `"square"`         | Alaviitemerkin muoto otsikossa, taulukon alaviiteluettelossa, merkkien selityksissä ja sarakkeen reunamerkinnöissä.                                       |
| `exceptions.footnote_square_size`     | `5.4`                                   | Neliömerkin sivun pituus pisteinä (pt).                                                                                                                   |
| `exceptions.footnote_line_style`      | `"none"` (oletus), `"wavy"`, `"curved"` | Junasarakkeen vasempaan reunaan piirrettävä viiva ensimmäisen ja viimeisen aikarivin välille (`wavy` = aaltoviiva, `curved` = vasemmalle kaartuva kaari). |
| `exceptions.footnote_line_width`      | `0.65`                                  | Viivan paksuus pisteinä (pt).                                                                                                                             |
| `exceptions.footnote_line_amplitude`  | `1.1`                                   | Aallon tai kaaren vaakasuuntainen poikkeama pisteinä (pt).                                                                                                |
| `exceptions.footnote_line_wavelength` | `8.0`                                   | Yhden täyden aallon likimääräinen korkeus pisteinä (`wavy`-tilassa).                                                                                      |
| `exceptions.footnote_line_inset`      | `0.0`                                   | Viivan ja reunamerkintöjen vaakasiirto sarakkeen vasemmasta reunasta (pt).                                                                                |
| `colors.footnote_mark_bg`             | `"#221F1F"`                             | Neliömerkin taustaväri.                                                                                                                                   |
| `colors.footnote_mark_text`           | `"#FFFFFF"`                             | Neliömerkin tekstiväri.                                                                                                                                   |
| `colors.footnote_line`                | `"#221F1F"`                             | Aalto- tai kaariviivan väri.                                                                                                                              |

### Esimerkki osittaisesta tyylitiedostosta

`oma_tyyli.json`:

```json
{
  "colors": {
    "banner_bg": "#9EC5E6",
    "cover_title_bg": "#0055A5"
  },
  "exceptions": {
    "footnote_style": "square",
    "footnote_line_style": "wavy"
  },
  "logos": {
    "recolor": null
  }
}
```

Käyttö:

```bash
python main.py --style oma_tyyli.json
```

## Taulukon säännöt

- **Suunta:** junan pysähdykset sovitetaan taulukon asemajärjestykseen (pisin kasvava osajono `stop_sequence`-järjestyksessä). Vastakkaiseen suuntaan kulkeva juna ei siksi koskaan osu kahdelle asemalle.
- **Mukaan otettavat junat:** junan on pysähdyttävä taulukon suunnassa vähintään kahdella eri `filter_stations`-asemalla. Jos lista on tyhjä, kaikki taulukon asemat lasketaan.
- **Ajat:** tallennetaan minuutteina vuoron liikennepäivän keskiyöstä, myös yli 24:00.
- **Kulkupäivät:** lasketaan todellisista päivämääristä (`calendar` + `calendar_dates`). Samat ajat ajavat junaversiot yhdistetään samaan sarakkeeseen.
  - Viikonpäivä tulee mukaan, kun juna kulkee vähintään puolena kyseisistä viikonpäivistä.
  - Poikkeavaksi katsotaan juna, jonka kulusta vähintään 3 ja yli 10 % päivistä poikkeaa, sekä juna, joka kulkee enintään kahtena päivänä. Ne saavat alaviitteen: voimassaolojaksot (viikon tai pidempi tauko katkaisee jakson), lihavoidut viikonpäivät sekä "ei"- ja "myös"-päivät, esim. "21.10.-12.12. **M-S**, ei 3.11., 4.11.".
- **Tulo- ja lähtörivit:** kun asemalla on sekä tulo- että lähtörivi, lähtöasemalta lähtevällä junalla on vain lähtöaika ja määräasemalle saapuvalla vain tuloaika.
- **`|` (ohittaa pysähtymättä):** merkitään vain, jos asema on enintään 20 km päässä junan reitistä (asemien koordinaattien perusteella). Muuten juna on kulkenut toista rataa (merkitään `:`).
- **Liityntärivit** (`is_connection`): rivillä näkyy myöhäisin juna, joka saapuu seuraavan pääaseman riville vähintään `min_transfer_minutes` ja enintään `max_transfer_wait_minutes` ennen pääjunan lähtöä _jokaisena_ sen kulkupäivänä. Jos pääjuna itse tulee liityntäasemalta, rivillä näkyy sen oma aika.
- **Järjestys:** sarakkeet järjestetään arvioidun taulukon alkuaseman lähtöajan mukaan (vuorokausi alkaa klo 03). Kesken taulukon aamulla lähtevät junat tulevat siksi alkuun. Jos kahdella junalla on aika samalla rivillä, ne ovat aina ensimmäisen yhteisen rivin aikojen mukaisessa järjestyksessä, vaikka arvio (esim. tavallista hitaammalla junalla) antaisi toisen järjestyksen.

## Junatyyppien tunnukset

- **IC:** InterCity-symboli tiedostosta `logos/IC.svg` (Wikimedia Commons `File:InterCity.svg`). Se piirretään vektorina ja yksivärisenä (`logos.recolor` tiedostossa `style.json`, oletuksena `#1A1A1A`) junanumeron korkeudella peruslinjalle, myös merkkien selityksiin. Jos tiedosto puuttuu tai `svglib` ei ole asennettu, tilalla on sisäänrakennettu musta "IC"-merkki.
- **S ja SP:** paksulla kursiivilla.
- **Muut tyypit** (PYO, HDM, H, R, M …): junanumeron fontilla ja samassa koossa. Jos tunnus ei mahdu kokonaan sarakkeeseen, sitä kavennetaan vaakasuunnassa, mutta korkeus pysyy samana.

Omia symboleja voi lisätä kansioon `logos/` nimillä `<TYYPPI>.svg`, `.png` tai `.jpg` (esim. `S.svg`, `PYO.png`). Bittikarttakuvissa valkoinen tausta muutetaan läpinäkyväksi ja kuva rajataan. Kaikissa muodoissa värit piirretään asetuksen `logos.recolor` mukaisena (jos `null`, alkuperäiset värit säilytetään).

## Palvelut

Kirjaan merkitään vain palvelut, jotka GTFS-syöte kertoo:

- polkupyörän kuljetus (`bikes_allowed`)
- pyörätuolipaikka, jos syötteessä on `wheelchair_accessible = 1` (Digitrafficissa ei tällä hetkellä ole).

Lisäksi jokaiselle yöjunalle (PYO) merkitään makuuvaunu, koska kaikissa VR:n yöjunissa on makuuvaunut. Ravintolavaunuja ei merkitä, koska syötteessä ei ole niistä tietoa. Vaunuluokka on "2" yöjunilla (PYO), kiskobusseilla (HDM) sekä taajama- ja lähijunilla, mutta muilla "1 2".

## Aikataulutaulukot

Taulukot ja niiden asemarivit on luettu tiedostoon `routes.json`, ja se sisältää esimääritetyt etäisyydet, tulo- ja lähtörivit sekä yhteysjunien rivit.

Erillisellä työkalulla `routes.json` voidaan tehdä uudelleen alkuperäisestä PDF:stä:

```bash
python tools/booklet_to_routes.py 2007-1_aikataulukirja_fin.pdf <gtfs-kansio>
```

**Mitä junia taulukkoon otetaan:** jokaisella taulukolla on oma rataosuutensa (`filter_groups`). Juna otetaan mukaan, kun se pysähtyy taulukon suunnassa vähintään kahdella saman osuuden asemalla.

**Taajamajunat:** taajama- ja lähijunien poimintaa mukaan taulukkoon säädellään `include_commuter`-asetuksella.

**Yhteysjunien rivit** (punaiset):

- ilman .o-merkkiä = liityntä: lähtöaika asemalta, jolta tuleva juna ehtii vaihtoasemalle ennen pääjunan lähtöä
- .o-merkillä = jatkoyhteys: saapumisaika asemalle, jolle jatketaan vaihtoasemalta pääjunan tulon jälkeen.

**Erot esikuvaan:**

- Lakkautetut asemat (esim. Lievestuore, Laihia, Vika) ja linja-autopysäkit on jätetty pois.
- Ulkomaan taulukot A, B, D ja E (Pietari, Moskova, Tukholma) eivät tällä hetkellä ole mukana. Venäjän junaliikenne on keskeytetty, eikä laivayhteyksiä ole GTFS-syötteessä.
