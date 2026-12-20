# Finnish wording to check (FI3)

One list for the operator: every Finnish text named by an open "Wording pass" point in
`docs/TODO.md`, `docs/items/` and the PRs they cite (#168, #174, #179, #184, #189, #193, #225,
#231), and the new texts of FI3 and FI4. 126 rows, as they read in the app on 2026-12-20. FI3 changed no
Finnish wording that was there before.

**How to use it:** read the 14 rows marked **?** first; each has an alternative. For any row, write
the text you want. Everything you do not mention stays as it is.

Words in braces are filled in by the app. "a / b" is the text for one and for several. The texts live
in `frontend/lib/i18n/fi.ts`, except the areas (`lib/fridge.ts`), the locations (`lib/stock.ts`), the shop
names, a missing shop or date and how a receipt was read (`lib/receipts.ts`), and the Gone headline
(`lib/gone.ts`).

Not here, because no list named them: the 14 category names (#220), and the Finnish product names,
which are data and are corrected on each product's sheet.

## Everywhere

| Finnish | English | Where | Doubt and alternative |
| --- | --- | --- | --- |
| kpl, tl, rkl | pcs, tsp, tbsp | units: products page and sheet, receipt, and now (FI3) the shopping list and the list generator |  |
| S-ryhmä, K-ryhmä | S-group, K-group | the shop on receipts, an item's sheet and a product's sheet; new in FI4 |  |
| Tätä sivua ei löytynyt. | This page could not be found. | the page for a wrong address; new in FI3 |  |
| Takaisin jääkaapille | Back to the fridge | its link to the fridge; new in FI3 |  |
| **?** Toiminnot: {name} | More for {name} | read aloud only: the "…" button on a tile; new in FI3 | "Lisää: {name}" is closer to the English, but also means "Add" |

## Red banner when an action fails

| Finnish | English | Where | Doubt and alternative |
| --- | --- | --- | --- |
| {toiminto} epäonnistui | {action} failed | the sentence the words below go into (not itself on a list, shown for context) |  |
| Toiminto | An action | an action with no name of its own |  |
| Lisäys | Add | adding to the shopping list |  |
| Pikalisäys | Quick add | Quick Add |  |
| Tallennus | Save | saving an item or a product |  |
| Tyhjennys | Clear | clearing the expired items |  |
| **?** Käyttö | Consume | using an item up | "Käyttö epäonnistui" can read as "usage failed"; alternative "Käytetyksi merkitseminen" |
| Palautus | Bring back | bringing a grey tile back |  |
| Poisto | Delete | deleting an item |  |
| Kumoaminen | Undo | the header's Undo |  |
| Ostetuksi merkitseminen | Bought | ticking a shopping item |  |
| Poisto | Remove | removing a shopping item |  |
| Ostettujen tyhjennys | Clear bought | clearing the bought items |  |
| Listan luonti | Generate | generating the list |  |

## Fridge and area pages

| Finnish | English | Where | Doubt and alternative |
| --- | --- | --- | --- |
| **?** Komero | Pantry | the location choice on the item sheet and the add sheet | the same place is "Kuivamuona" in the fridge view, see the next line; alternative "Kuivakaappi" for both |
| **?** Kuivamuona | Pantry | the area in the fridge view | alternative "Kuivakaappi" |
| Kastikkeet | Sauces & condiments | the area in the fridge view |  |
| Liha ja kala | Meat & fish | the area in the fridge view |  |
| Kohteen {name} palautus epäonnistui | Could not bring back {name} | toast, when a grey tile cannot be brought back |  |

## Item sheet

| Finnish | English | Where | Doubt and alternative |
| --- | --- | --- | --- |
| **?** Heitä pois | Mark as gone | button | "Heitä pois" sounds like an order to throw it away; alternative "Merkitse heitetyksi" |
| Kuitti {store}, {date}: {line} | From {store}, {date}: {line} | where the item came from, with the printed line |  |
| Kuitti {store}, {date} | From {store}, {date} | the same without a line |  |
| **?** Kuitti Tuntematon kauppa, päivää ei luettu | From Unknown store, date not read | the same when the shop and the date were not read | a capital letter in mid-sentence; alternative "Kuitti, kauppaa ja päivää ei luettu" |
| {name} säilyy nyt {count} päivän / {name} säilyy nyt {count} päivää | {name} now keeps {count} day / {name} now keeps {count} days | toast after a corrected date |  |
| Päiväys tallennettu vain tälle · {name} on avattu | Date saved for this item only · {name} is opened | toast after a corrected date |  |
| Päiväys tallennettu vain tälle · {name} on pakastimessa | Date saved for this item only · {name} is in the freezer | toast after a corrected date |  |
| Päiväys tallennettu vain tälle · tuotteella {name} ei ole ostopäivää | Date saved for this item only · {name} has no purchase date | toast after a corrected date |  |

## Shopping list

| Finnish | English | Where | Doubt and alternative |
| --- | --- | --- | --- |
| **?** Autom. | Auto | badge on an item the kitchen added itself | alternative "Automaattinen", or the 🔁 sign alone |
| Luo ostoslista | Generate shopping list | button and the sheet's title |  |
| Lähteet | Sources | read aloud only: the two choices below |  |
| Vähissä | Low stock | choice |  |
| Loppumassa pian | Running out soon | choice |  |
| Valitse vähintään yksi lähde. | Choose at least one source. | when neither is chosen |  |
| loppuu ~{date} | runs out ~{date} | after the amount on a line |  |
| yksikköä ei voi muuntaa | the unit cannot be converted | after the name of a product left out |  |

## Gone

| Finnish | English | Where | Doubt and alternative |
| --- | --- | --- | --- |
| **?** Heitit pois {x}/{y} asiaa ({z} %) | You threw away {x} of {y} things ({z} %) | the headline | "asiaa" is vague and the slash is read as a fraction; alternative "Heitit pois {x} tuotetta {y} tuotteesta ({z} %)" |
| **?** Historian lataus epäonnistui. | Could not load the history. | instead of the list and the waste rate, when they cannot be loaded; new in FI3 | "Historia" is not a word used on this screen, whose title is "Käytetty"; alternative "Tietojen lataus epäonnistui." |

## Receipt review

| Finnish | English | Where | Doubt and alternative |
| --- | --- | --- | --- |
| Lisää puuttuva tuote | Add a missed item | button and sheet title |  |
| Uusi tuote | New product | the sheet for a missed item, as in Quick Add |  |
| Kategoria | Category | the same sheet |  |
| Sijainti | Location | the same sheet |  |
| Viimeinen käyttöpäivä | Expiry | the same sheet |  |
| Takaisin | Back | the same sheet |  |
| Lisää | Add | the same sheet |  |
| arvio | auto | chip: the product was matched by a guess |  |
| tiedossa | known | chip: the product was already known |  |
| {count} kotitaloustuote ·  / {count} kotitaloustuotetta ·  | {count} household item ·  / {count} household items ·  | the non-food lines folded away |  |
| Tämä on {label}. | It was {label}. | how the receipt was read; {label} is one of the next three |  |
| Tämä on {label}, joten nimet ovat kuitin mukaisia eikä mitään luokiteltu. | It was {label}, so names are as printed and nothing was categorised. | the same, when no model read it |  |
| **?** luettu mallilla | read by the model | {label} | "mallilla" may not say what model; alternative "tekoälyn lukema", and then "tekoälyn kuvasta lukema" and "luettu ilman tekoälyä" in the next two |
| luettu mallilla kuvasta | read by the model from the image | {label} |  |
| luettu ilman mallia | read without the model | {label} |  |
| {count}/{total} | {count} of {total} | first part of "3/12 riviä jäi lukematta mallilta — …" |  |
| rivi / riviä | line / lines | second part |  |
| **?** jäi lukematta mallilta — se on palautettu alla, tarkista se. / jäi lukematta mallilta — ne on palautettu alla, tarkista ne. | was not read by the model — it is recovered below, please check it. / were not read by the model — they are recovered below, please check them. | third part | "jäi lukematta mallilta" is stiff; alternative for the whole sentence "Malli ei lukenut {count}/{total} riviä — ne on palautettu alla, tarkista ne." (a small code change) |
| {count} rivi jäi lukematta — katso kuitin teksti. / {count} riviä jäi lukematta — katso kuitin teksti. | {count} line could not be read — see the receipt text. / {count} lines could not be read — see the receipt text. | when lines are missing altogether |  |
| Tuotteet ovat yhteensä {sum}, mutta kuitin loppusumma on {total} — jotain saattaa puuttua. | The items add up to {sum} but the receipt total is {total} — something may be missing. | when the sums do not agree |  |
| Mallin vastauksessa oli {count} käyttökelvoton rivi. / Mallin vastauksessa oli {count} käyttökelvotonta riviä. | The model's answer had {count} unusable entry. / The model's answer had {count} unusable entries. | when the model's answer had bad lines |  |
| Yritä lukea se uudelleen. Jos se ei auta, ota kuitista uusi kuva. | Try reading it again. If that does not help, take a new photo of the receipt. | under "Tätä kuittia ei voitu lukea." |  |

## Receipts: the audit page

| Finnish | English | Where | Doubt and alternative |
| --- | --- | --- | --- |
| **?** Kotitaloustuote | Household | chip on a non-food line | "Kotitaloustuote" is official; alternative "Ei ruokaa" or "Muu kuin ruoka" |

## Scan

| Finnish | English | Where | Doubt and alternative |
| --- | --- | --- | --- |
| Lähetä / Lähetä {count} kuittia | Upload / Upload {count} receipts | button, one or several files |  |
| Kauppa ja päivä, jos annettu, koskevat kaikkia tiedostoja. | The store and date, if given, apply to every file. | under the store and the date |  |
| Lähetetään {current}/{total} | Uploading {current} of {total} | while sending |  |
| Tulokset | Results | heading of the result list |  |
| Lähetetty | Uploaded | a file in that list |  |
| Jo lähetetty aiemmin | Already here | a file sent before |  |
| Epäonnistui: {message} | Failed: {message} | a file that failed |  |
| Kaikki kuitit | All receipts | link after sending |  |
| Jaettuja tiedostoja ei voitu lisätä jonoon (ei kuittitiedosto tai liian suuri). Valitse ne tästä. | The shared files could not be queued (not a receipt type, or too large). Try picking them here. | after a failed share from the phone |  |

## Products page

| Finnish | English | Where | Doubt and alternative |
| --- | --- | --- | --- |
| **?** Arvioi oletusarvot | Estimate the guesses | button | says "estimate the defaults", but they are replaced by estimates; alternative "Arvioi puuttuvat säilyvyysajat" |
| , joista {count} käyttää yhä kategorian oletusta | , {count} still using a category default | after the number of products |  |
| {days} · kategorian oletus | {days} · from the category | under a product: nobody has set its shelf life |  |
| {days} · itse asetettu | {days} · you set this | under a product: the cook set it |  |
| {days} · arvio | {days} · estimated | under a product: the model estimated it |  |
| {category} ({min}-{max} pv) | {category} ({min}-{max} days) | the category and its usual range |  |
| tavallisen vaihteluvälin ulkopuolella: {range} | outside the usual range for {range} | warning in the shelf-life check |  |
| lähellä lyhintä: {range} | near the shortest for {range} | warning in the shelf-life check |  |
| lähellä pisintä: {range} | near the longest for {range} | warning in the shelf-life check |  |
| , {count} tuotteen päiväys päivitetty | , {count} item re-dated / , {count} items re-dated | end of the toast after saving estimates |  |

## Product sheet

| Finnish | English | Where | Doubt and alternative |
| --- | --- | --- | --- |
| Muokkaa: {name} | Edit {name} | title |  |
| Säilyy | Keeps for | field |  |
| päivää avaamattomana | days, sealed | its hint |  |
| Avattuna | Once opened | field |  |
| Pakastettuna | Once frozen | field |  |
| Vähimmäismäärä | Minimum stock | field |  |
| Yksikkö | Counted in | field |  |
| Tyhjä, kunnes ehdotetaan tai kirjoitetaan tähän; englanniksi näytetään aina perusnimi | Blank until proposed, or typed here; English shows the canonical name either way | hint under an empty Finnish name |  |
| **?** Pidä kanonisena | Keep as canonical | button, development build only | "kanoninen" is a technical word; alternative "Pidä vakiokuvakkeena", and then "Vakiokuvake ✓" and "Vakiokuvakkeet" in the next two |
| Kanoninen ✓ | Canonical ✓ | the same button when on |  |
| Kanoniset kuvakkeet | Canonical icons | the matching heading in Settings |  |
| Luo uudelleen | Regenerate | button |  |
| Tunnistettavat nimet | Matching names | heading of the names that find this product |  |
| nimi | name | badge on a name |  |
| oma | yours | badge on a name |  |
| arvio | auto | badge on a name |  |
| tiedossa | known | badge on a name |  |

## Error messages, on any screen

| Finnish | English | Where | Doubt and alternative |
| --- | --- | --- | --- |
| Tätä ei enää ole. Se on ehkä poistettu toisella laitteella. | This is no longer here. It may have been removed on another device. | something deleted meanwhile |  |
| Tätä on jäljellä vähemmän kuin näytöllä näkyi. Tarkista ja yritä uudelleen. | There is less of this left than the screen showed. Check it and try again. | using up an item |  |
| Tällainen on jo olemassa. Käytä sitä tai valitse toinen nimi. | There is already one like this. Use that one, or pick another name. | a name that is taken |  |
| Tätä ei voi poistaa, koska se on vielä käytössä. | This cannot be deleted while something still uses it. | no screen uses it today |  |
| Tämä on heitetty pois. Palauta se ensin Käytetty-sivulla. | This was thrown away. Put it back first, on the Gone page. | using up an item thrown away |  |
| Jotain on muuttunut sen jälkeen, joten mitään ei kumottu. | Something newer has happened since, so nothing was undone. | Undo |  |
| Valittua tuotetta ei enää ole. Valitse toinen tuote. | The chosen product no longer exists. Pick another one. | adding an item, splitting, confirming a receipt |  |
| Uusi tuote tarvitsee kategorian. Valitse kategoria. | A new product needs a category. Pick one. | a new product |  |
| Nimi on liian pitkä. Lyhennä nimeä. | The name is too long. Make it shorter. | product names |  |
| Kuvakkeiden luontia ei ole määritetty tällä palvelimella. Valitse sen sijaan emoji. | Icon generation is not configured on this server. Pick an emoji instead. | product sheet, icon |  |
| Tuotteella näkyy emoji. Valitse ensin "Ei emojia". | This product shows an emoji. Choose "No emoji" first. | product sheet, icon |  |
| Vahvistettavaa emojia ei enää ole. | There is no emoji waiting to be confirmed any more. | product sheet and products page, emoji |  |
| Tätä tiedostotyyppiä ei voi lukea. Käytä PDF-tiedostoa tai kuvaa. | This file type cannot be read. Use a PDF or a picture. | scan |  |
| Tiedosto on liian suuri. Käytä pienempää kuvaa tai PDF-tiedostoa. | The file is too large. Use a smaller picture or PDF. | scan |  |
| Tämä kuitti on jo täällä. Etsi se kuittiluettelosta. | This receipt is already here. Find it in the receipt list. | scan |  |
| Kuitti odottaa jo lukemista tai sitä luetaan. Odota hetki. | This receipt is already waiting or being read. Give it a moment. | receipt |  |
| Kuitti on jo luettu. Avaa se uudelleen ja tarkista se. | This receipt has already been read. Open it again to review it. | receipt |  |
| Tämä kuitti on jo lisätty varastoon. | This receipt has already been added to your stock. | receipt |  |
| Kuittia ei voi nyt tarkistaa. Avaa se uudelleen, niin näet syyn. | This receipt cannot be reviewed now. Open it again to see why. | receipt |  |
| Kuitti on muuttunut sen jälkeen, kun avasit sen. Avaa se uudelleen. | The receipt has changed since you opened it. Open it again. | receipt |  |
| Vihje on liian pitkä. Lyhennä vihjettä. | The hint is too long. Make it shorter. | receipt, icon |  |
| Tekoälymalliin ei saada nyt yhteyttä. Yritä hetken päästä uudelleen. | The AI model cannot be reached right now. Try again in a moment. | reading a line again |  |
| Tekoälymalli ei vastannut ajoissa. Yritä uudelleen. | The AI model did not answer in time. Try again. | reading a line again |  |
| Tekoälymalli ei antanut käyttökelpoista vastausta. Yritä uudelleen, ehkä vihjeen kanssa. | The AI model gave no usable answer. Try again, perhaps with a hint. | reading a line again |  |
| Palvelin ei hyväksynyt tätä laitetta. Tarkista palvelimen asetukset. | The server did not accept this device. Check the server settings. | any, when the access token is wrong |  |
