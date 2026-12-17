# KAPO

KAPO je online trhovisko, kde ľudia predávajú a kupujú použité veci. Kupujúci môže hľadať vlastnými slovami alebo podľa fotky, predávajúci pridá inzerát s fotkami a obe strany sa dohodnú v chate. Kúpu potvrdzuje predávajúci a tovar sa dá poslať cez Packetu alebo GLS.

Projekt je vo fáze lokálnej verzie **Alpha**: celá aplikácia beží na vašom počítači v Dockeri. Produkčné nasadenie ani skutočné platby zatiaľ neexistujú a kontrola prostredia ich pri štarte odmietne.

## Obsah

- [Čo už funguje](#čo-už-funguje)
- [Rýchle spustenie vo Windowse](#rýchle-spustenie-vo-windowse)
- [Dva demo scenáre](#dva-demo-scenáre)
- [Video](#video)
- [Reflexia](#reflexia)
- [Použitie AI](#použitie-ai)
- [Ľahšie režimy](#ľahšie-režimy)
- [Voliteľné nastavenia](#voliteľné-nastavenia)
- [Architektúra](#architektúra)
- [Kde čo nájdete](#kde-čo-nájdete)
- [Vývoj a zmeny](#vývoj-a-zmeny)
- [Testy a kontroly](#testy-a-kontroly)
- [Riešenie problémov](#riešenie-problémov)
- [Prispievanie a licencia](#prispievanie-a-licencia)
- [Ďalšia dokumentácia](#ďalšia-dokumentácia)
- [Nepovinné podklady](#nepovinné-podklady)

## Čo už funguje

Rozhranie je v slovenčine a angličtine, so svetlou aj tmavou témou.

| Oblasť | Čo môže používateľ urobiť | Čo na to treba |
| --- | --- | --- |
| Katalóg | Prehliadať kategórie a inzeráty, hľadať podľa názvu alebo lokality. Funguje aj bez účtu. | Základné spustenie |
| Účet | Registrovať sa, overiť e-mail, obnoviť heslo, upraviť profil, uložiť obľúbené inzeráty | Základné spustenie. Prihlásenie cez Google potrebuje vlastné údaje OAuth. |
| Asistent vyhľadávania | Hľadať v rozhovore, spresňovať filtre, vrátiť sa k histórii a uložiť si upozornenie na nové inzeráty | Základné spustenie. Opis potreby vlastnými slovami a hľadanie fotkou potrebujú lokálne AI modely. |
| Predaj | Pripraviť koncept s fotkami, odoslať ho na kontrolu a spravovať svoje inzeráty | Zverejnenie potrebuje model na moderovanie. |
| Chat | Písať si o inzeráte, posielať fotky, dokumenty a nálepky | Doručenie správ potrebuje model na moderovanie. |
| Žiadosť o kúpu | Požiadať o jeden kus s doručením. Predávajúci žiadosť prijme alebo odmietne. | Prístupové údaje Packety alebo GLS. Bez nich sa doprava neponúka. |
| Hodnotenia | Ohodnotiť predávajúceho po dokončenej kúpe alebo osobnom odbere | Dokončená objednávka alebo konverzácia |
| Správa | Riešiť frontu moderovania (`/review-queue`) a spory (`/operations/disputes`) | Účet s oprávnením personálu |

Pri žiadosti o kúpu sa v aplikácii **neplatí**. Služba Commerce už obsahuje aj košík, platbu a ochranu kupujúceho, ale iba s testovacím poskytovateľom platieb a webové rozhranie na ne zatiaľ nevedie. Aukcie a automatické vyjednávanie patria do neskoršieho vydania.

## Rýchle spustenie vo Windowse

Toto je hlavný postup. Spustí celú verziu Alpha na `http://localhost:8080`.

### 1. Pripravte si nástroje

| Nástroj | Verzia |
| --- | --- |
| Docker Desktop | Spustený, s Linux kontajnermi |
| PowerShell | 7 (príkaz `pwsh`) |
| Node.js | 24 |
| Python | 3.13 |
| uv | CI používa 0.13.7 |
| Git for Windows | `core.autocrlf` nastavené na `true` |

Pre celý profil počítajte približne s 8 jadrami CPU a 16 GB RAM. Voľné musia byť porty 8080, 8025, 1025, 5432, 8333, 19092 a 11434.

### 2. Stiahnite projekt a zostavte frontend

```powershell
git clone -c core.autocrlf=true https://github.com/SabsdoUA/KAPO.git
cd KAPO
npm --prefix frontend ci
```

Port 8080 doručuje schválené zostavenie z priečinka `artifacts/frontend-active/`, ktorý nie je v Gite. V novom klone ho vytvorte zo zdrojov:

```powershell
Push-Location frontend
npx vite build --outDir ../artifacts/frontend-active
Pop-Location
npm --prefix frontend run build
```

Posledný príkaz nič nezostavuje. Porovná súbory s odtlačkami v [approved-build.sha256](frontend/approved-build.sha256) a pri zhode vypíše `Approved frontend verified`.

### 3. Spustite Alpha

Všetky ďalšie príkazy spúšťajte z koreňového priečinka repozitára.

```powershell
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply
```

Bootstrap vytvorí `.env` s náhodnými lokálnymi kľúčmi, zostaví obrazy, spustí migrácie a počká na zdravé služby. Nič nemusíte vypĺňať. Dá sa spustiť opakovane, existujúce nastavenia a dáta zachová. Prvé spustenie trvá dlhšie, lebo sťahuje obrazy.

Úspešný štart sa končí riadkom `Entry point ready at http://localhost:8080`.

### 4. Stiahnite model na moderovanie

Inzeráty aj správy v chate kontroluje pred zverejnením malý lokálny model. Stačí ho stiahnuť raz, má približne 520 MB:

```powershell
docker exec kapo-local-ollama-1 ollama pull qwen3:0.6b
```

Bez neho funguje prehliadanie aj účty, ale inzerát sa nezverejní a správa v chate sa nedoručí.

### 5. Overte, že to funguje

```powershell
Invoke-RestMethod http://localhost:8080/health/ready
```

Odpoveď má obsahovať `status` s hodnotou `ready`. Potom si prejdite prvý scenár:

1. Otvorte http://localhost:8080. Kategórie sú pripravené, ale **katalóg je v novej inštalácii prázdny**.
2. Zaregistrujte sa na `/sign-up`. Stačí vymyslená adresa.
3. Overovací e-mail otvorte v lokálnej schránke Mailpit na http://localhost:8025 a kliknite na odkaz.
4. Prihláste sa a na `/sell` pridajte prvý inzerát.

Vždy používajte presne `http://localhost:8080`, nie `127.0.0.1`. Prihlásenie, nahrávanie fotiek a Google závisia od tejto adresy.

Ak chcete hneď vidieť ukážkové inzeráty a hotové účty, prejdite na [dva demo scenáre](#dva-demo-scenáre).

## Dva demo scenáre

Scenáre bežia v testovacom stacku na http://localhost:18080. Má vlastné databázy, vymyslené účty, ukážkové inzeráty a simulovaných dopravcov. Nepotrebuje AI model ani spustenú Alpha, stačia kroky [1](#1-pripravte-si-nástroje) a [2](#2-stiahnite-projekt-a-zostavte-frontend):

```powershell
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply -TestStack
```

Hotový štart ohlási riadok `Entry point ready at http://localhost:18080`. E-mail a heslo kupujúceho si vypíšte takto:

```powershell
Get-Content artifacts/test-stack/identity-fixture-credentials.json | ConvertFrom-Json | Where-Object role -eq buyer
```

Prihláste sa na http://localhost:18080/sign-in a rozhranie nechajte v slovenčine.

> **Predbežné:** výber scenárov vychádza zo stavu aplikácie a čaká na potvrdenie autorom podľa scenárov z cvičenia 4.

### Hlavný scenár: nájsť vec a požiadať o kúpu

Kupujúci hľadá turistický batoh do 50 €.

1. Na úvodnej stránke napíšte asistentovi `turistický batoh do 50 €` a stlačte Enter.
2. V sekcii *Zodpovedajúce ponuky* otvorte *Turistický batoh s výbavou* za 45 €.
3. Zvoľte **Kúpiť**.
4. Vyberte *Výdajné miesto Packeta*, do hľadania miesta napíšte `Košice`, vyberte výsledok a doplňte vymyslené meno a priezvisko.
5. Skontrolujte súhrn s cenou dopravy a odošlite žiadosť o kúpu.

Výsledok: otvorí sa detail objednávky, ktorá čaká na potvrdenie predajcom. Nič sa neplatí a nevzniká skutočná zásielka.

Na jeden inzerát môže mať kupujúci iba jednu otvorenú žiadosť. Pred opakovaním sa prihláste ako `seller-one`, v *Správach* otvorte žiadosť a zvoľte **Odmietnuť**.

### Problémový scenár: rozpočet, do ktorého sa nič nezmestí

Kupujúci si nastaví príliš nízky limit.

1. Zvoľte **Nové vyhľadávanie** (ikona plus pri asistentovi) a napíšte `turistický batoh do 20 €`.
2. Aplikácia ukáže *0 presných zhôd*, najbližšiu ponuku v časti *Alternatívy mimo filtrov* s dôvodom *Nespĺňa cenový strop* a asistent navrhne vyšší limit.
3. Zvoľte **Zvýšiť limit na 45 €** alebo odpovedzte `áno`.

Výsledok: hľadaný výraz zostane zachovaný, zmení sa iba cena a batoh sa presunie medzi zodpovedajúce ponuky. Odtiaľ pokračuje hlavný scenár od kroku 2.

Oba scenáre sa dajú prejsť iba klávesnicou a fungujú aj na šírke mobilu (overené na 1440 × 900 a 390 × 844).

## Video

> **Chýba:** odkaz na video (najviac 3 minúty, YouTube). Doplní ho autor po nahratí. Rovnaký odkaz patrí aj do Moodle.

## Reflexia

Porovnanie vychádza z [opisu pôvodného prototypu](spec-kit/reference-figma/README.md), histórie Gitu a prechodu oboma scenármi. Výsledky testovania prototypu s používateľmi v repozitári nie sú, preto sa na ne text neodvoláva.

**Výsledok.** Pôvodný prototyp ukazoval obrazovky Domov, Detail, Kategórie, Obľúbené, Moje vyhľadávania, Predať predmet a prihlásenie nad vymyslenými dátami. Správy a nákupy v ňom nemali návrh a inzerát sa nedal zverejniť. Implementovaná verzia prejde celú cestu od hľadania po žiadosť o kúpu, ktorú predajca potvrdí alebo odmietne.

**Čo sa ukázalo ako nesprávne.** V prototype sa pri hľadaní bez výsledku otvorilo dialógové okno *Žiadne výsledky*. Používateľa iba zastavilo a neukázalo, prečo sa nič nenašlo ani čo zmeniť. Teraz výsledky ostávajú na stránke: aplikácia ukáže blízke ponuky, pri každej uvedie nesplnenú podmienku a navrhne úpravu.

Ani prvá verzia tejto úpravy nebola správna. Asistent sa spýtal „chceš zvýšiť limit na 45 €?“, ale odpoveď „áno“ spustil ako hľadanie výrazu „áno“ a pôvodnú požiadavku stratil. Návrh má preto vlastné tlačidlo a kladná odpoveď ho potvrdí. Na mobile navyše ilustrácia asistenta odsúvala odpoveď a výsledky mimo obrazovky, preto sa po začatí rozhovoru skryje.

Zmenil sa aj pohľad na odkladanie vecí. Počas vývoja pribudol vedľa Obľúbených nákupný košík. Dve miesta na to isté sa ukázali ako zbytočné, preto ostali iba Obľúbené a kúpa sa začína priamo tlačidlom **Kúpiť**.

**Čo ostáva nevyriešené.** Kúpa sa končí žiadosťou bez platby, čo môže byť pre kupujúceho nečakané. Nevieme ani, či ľudia rozumejú rozdielu medzi *Zodpovedajúcimi ponukami* a *Alternatívami mimo filtrov*. Implementovaná verzia zatiaľ nebola testovaná s používateľmi.

**Ďalšia iterácia.** Oba scenáre treba vyskúšať s ľuďmi, ktorí KAPO nepoznajú, a sledovať, či si po prázdnom výsledku všimnú tlačidlo na zvýšenie limitu a či vedia, že odoslaním žiadosti ešte nezaplatili. Podľa toho upravíme názvy sekcií a text žiadosti.

## Použitie AI

**Použitie AI:** Áno

**Nástroje:** Claude (Claude Code), Codex, Gemini, Figma Make

**Účely:**

- Claude Code: návrh a písanie frontendu, služieb, testov a dokumentácie. Pri príprave tohto odovzdania aj audit požiadaviek, oprava problémového scenára, ukážkový inzerát, návrh scenárov, scenár videa a znenie tohto README vrátane reflexie a tejto deklarácie.
- Codex: úpravy rozhrania, správ predajcovi a upozornení na uložené vyhľadávania, animácie a údržba repozitára.
- Gemini: ilustrácie s kapybarou.
- Figma Make: pôvodný projekt referenčného prototypu.

**Kritické posúdenie:** Návrhy AI sme neprijímali automaticky. Dva príklady:

- **Odmietnuté:** Claude Code vytvoril nákupný košík s vlastnou položkou v menu a tlačidlom *Pridať do košíka*. Autor ho dal 11. 12. 2026 odstrániť, lebo na odkladanie inzerátov majú slúžiť iba Obľúbené. Priama kúpa zostala zachovaná a stará adresa `/cart` vedie na Obľúbené.
- **Zmenené:** karta upozornení v nastaveniach vypisovala všetky uložené vyhľadávania. Jej výška sa menila a rozťahovala susednú kartu, hoci sa vyhľadávania spravujú na vlastnej stránke. Autor ju dal 15. 12. 2026 nahradiť pevnými nastaveniami: e-mail, frekvencia a upozornenia v aplikácii.

AI výstupy nie sú dôkazom o používateľoch. Výsledky automatických kontrol hovoria iba o funkčnosti a technickej prístupnosti.

Modely, ktoré bežia priamo v KAPO (asistent vyhľadávania a moderovanie), sú súčasťou produktu a s tvorbou odovzdania nesúvisia.

## Ľahšie režimy

| Potrebujem | Čo spustiť |
| --- | --- |
| Skontrolovať iba kód frontendu | `npm --prefix frontend ci`, potom `npm --prefix frontend run check:bundle`. Netreba Docker ani `.env`. |
| Vyskúšať vyhľadávanie pre hostí bez Dockeru | Natívny režim so SQLite, bez účtov a predaja. Postup je v [lokálnej príručke](spec-kit/docs/local-development.md#native-guest-discovery). |
| Spustiť iba infraštruktúru | `pwsh -File scripts/dev/bootstrap.ps1 -Profile infra` spustí PostgreSQL, Kafku, úložisko S3 a Mailpit. |

## Voliteľné nastavenia

Nastavenia sú v súbore `.env`, ktorý vytvorí bootstrap. Po zmene ho spustite znova. Súbor nikdy neukladajte do Gitu.

| Funkcia | Nastavenie |
| --- | --- |
| Google prihlásenie | `GOOGLE_CLIENT_ID` a `GOOGLE_CLIENT_SECRET`. V Google Cloud zaregistrujte adresu `http://localhost:8080/api/v1/auth/google/callback`. |
| Skutočné e-maily k účtom | `LIVE_EMAIL_ENABLED=true`, `SMTP_USERNAME` a `SMTP_PASSWORD`. Predvolene všetko končí v Mailpite. |
| Doprava | Spustite `pwsh -File scripts/dev/configure-carriers.ps1`. Skript sa opýta na údaje Packety a GLS, reštartuje Alpha a overí prístup bez vytvorenia zásielky. |
| AI vyhľadávanie | Modely pre Ollamu podľa [lokálnej príručky](spec-kit/docs/local-development.md#run-local-semantic-search) |

Upravujte existujúce riadky. Duplicitný alebo neznámy kľúč kontrola prostredia odmietne. Napríklad sémantické vyhľadávanie zapnete takto:

```dotenv
AI_SEARCH_OLLAMA_URL=http://ollama:11434
AI_SEARCH_EMBEDDING_MODEL=bge-m3
```

```powershell
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply
docker exec kapo-local-ollama-1 ollama pull bge-m3
docker exec kapo-local-ai-search-1 python -m django index_embeddings
```

Všetky modely bežia lokálne. Keď nie sú nastavené alebo neodpovedajú, vyhľadávanie použije offline parser a fulltext.

## Architektúra

```mermaid
flowchart LR
    Browser[Prehliadač] -->|localhost:8080| Gateway
    Gateway --> Identity
    Gateway --> Marketplace
    Gateway --> Search[AI/Search]
    Gateway --> Moderation
    Gateway --> Messaging
    Gateway --> Commerce
    Gateway --> Notifications
    Marketplace <--> Kafka
    Moderation <--> Kafka
    Search <--> Kafka
    Kafka --> Notifications
    Search --> Ollama
    Moderation --> Ollama
    Commerce --> Carriers[Packeta / GLS]
```

**Frontend** je aplikácia v React 19 a Vite. **Gateway** je jediný vstup z prehliadača: doručuje frontend, smeruje povolené cesty `/api`, overuje relácie a CSRF a podpisuje požiadavky pre služby. Vlastnú databázu nemá.

Za ním je sedem služieb v Pythone 3.13 a Django 5.2 (ASGI):

| Služba | Zodpovednosť |
| --- | --- |
| Identity | Účty, prihlásenie, profily a oprávnenia |
| Marketplace | Kategórie, inzeráty, fotky, katalóg a obľúbené |
| AI/Search | Rozhovory asistenta, index, uložené vyhľadávania a pomoc pri predaji |
| Moderation | Kontrola inzerátov a správ, fronta pre personál |
| Messaging | Konverzácie, prílohy a systémový chat KAPO |
| Commerce | Žiadosti o kúpu, doprava, spory a hodnotenia |
| Notifications | E-maily a upozornenia |

Dáta sú uložené takto:

- **PostgreSQL 17 s pgvector:** každá služba má vlastnú databázu. Služby nečítajú cudzie tabuľky, volajú sa podpísaným HTTP na `/internal/v1/*`.
- **Kafka:** udalosti o inzerátoch, moderovaní a zhodách uložených vyhľadávaní.
- **SeaweedFS (S3):** fotky inzerátov.
- **Redis:** krátkodobá cache kategórií.

## Kde čo nájdete

| Cesta | Obsah |
| --- | --- |
| [frontend/src/app/](frontend/src/app) | Stránky, smerovanie ([Alpha.tsx](frontend/src/app/Alpha.tsx)) a klient API |
| [frontend/src/features/](frontend/src/features) | Väčšie oblasti: vyhľadávanie, správy, objednávky, moderovanie |
| [backend/](backend) | Gateway a služby, každá v `backend/<služba>/kapo/` |
| [packages/contracts/](packages/contracts) | Kontrakty HTTP a udalostí, z ktorých sa generujú typy pre frontend |
| [packages/service-support/](packages/service-support) | Spoločný kód služieb |
| [infrastructure/](infrastructure) | Docker Compose a Dockerfile |
| [scripts/](scripts) | Spustenie, nastavenie, testy a balenie zdrojov |
| [tests/](tests) | Testy `unit`, `contract`, `integration` a `e2e` |
| [spec-kit/](spec-kit) | Špecifikácia, rozhodnutia a technická dokumentácia |
| `artifacts/` | Lokálne kľúče, zostavenie frontendu a výsledky testov. Nie je v Gite. |

Každá služba je samostatný Django projekt s názvom `kapo`, preto nikdy neinštalujte dve do jedného prostredia Pythonu.

## Vývoj a zmeny

**Frontend.** Pri spustenej Alpha zapnite Vite so živým obnovením na http://localhost:5173:

```powershell
npm --prefix frontend run test:serve
```

Požiadavky na `/api` smerujú na port 8080. Prihlásenie, zmeny účtu a predaj skúšajte na porte 8080. Príkaz `npm --prefix frontend run dev` na úpravy nepoužívajte, zobrazuje schválené zostavenie, nie zdrojový kód.

Zmena frontendu sa na porte 8080 ukáže až po novom zostavení, aktualizácii manifestu odtlačkov a obnovení služby `gateway`. Postup opisuje [AGENTS.md](AGENTS.md#local-development).

**Backend.** Kontajnery sa samy neobnovujú. Po zmene Pythonu spustite znova bootstrap z [kroku 3](#3-spustite-alpha).

**API.** Kontrakt meňte spolu s kódom a potom obnovte typy:

```powershell
npm --prefix frontend run api:generate
npm --prefix frontend run api:check
```

## Testy a kontroly

Tieto kontroly nepotrebujú Docker, iba Node.js 24, uv a nainštalované závislosti frontendu:

```powershell
pwsh -File scripts/test/check.ps1 -Suite static
pwsh -File scripts/test/check.ps1 -Suite unit
pwsh -File scripts/test/check.ps1 -Suite contract
```

Sada `static` zahŕňa lint, formátovanie, typy, testy frontendu a audit závislostí. Rovnaké tri sady spúšťa [CI](.github/workflows/ci.yml) pri každom pushi a pull requeste. Výsledky sú v `artifacts/<sada>/`.

Jeden test v Pythone spustíte takto:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_gateway.py
```

### Testovací stack

Integračné a end-to-end testy používajú oddelený stack `kapo-test` s vlastnými databázami. Beží popri Alpha na http://localhost:18080, Mailpit má na porte 18025. Obsahuje ukážkové inzeráty a účty, ktorých heslá uloží do `artifacts/test-stack/identity-fixture-credentials.json`.

```powershell
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply -TestStack
.\.venv\Scripts\python.exe scripts/test/alpha_smoke.py --origin http://127.0.0.1:18080
```

Skript `alpha_smoke.py` iba číta. Overí katalóg, stránkovanie, chyby a adresy stránok. Potrebuje aspoň 12 inzerátov, preto na prázdnej Alpha zlyhá.

Integračné testy a testy v prehliadači:

```powershell
pwsh -File scripts/test/check.ps1 -Suite integration
node frontend/node_modules/@playwright/test/cli.js install chromium
$env:KAPO_E2E_LIVE_IDENTITY = '1'
$env:KAPO_E2E_LIVE_SUPPLY = '1'
pwsh -File scripts/test/check.ps1 -Suite e2e
```

Bez týchto dvoch premenných sa testy proti živému stacku preskočia.

## Riešenie problémov

Najprv zistite, ktorá služba nebeží, a pozrite si jej záznam:

```powershell
docker ps -a --filter name=kapo-local-
docker logs --tail 100 kapo-local-gateway-1
```

| Príznak | Príčina a riešenie |
| --- | --- |
| `Approved frontend verification failed` | Zostavenie chýba alebo nesedí s manifestom. Zopakujte [krok 2](#2-stiahnite-projekt-a-zostavte-frontend). Pri chybe `file has changed` v súbore `.svg` skontrolujte `git config core.autocrlf`, konce riadkov menia odtlačky. |
| `Docker Linux Engine is not available` | Spustite Docker Desktop a prepnite ho na Linux kontajnery. |
| Port je obsadený | Proces nájdete cez `Get-NetTCPConnection -LocalPort 8080 -State Listen`. |
| Inzerát sa nezverejní alebo chat hlási, že správu nemožno skontrolovať | Overte model: `docker exec kapo-local-ollama-1 ollama list`. Má obsahovať `qwen3:0.6b`. |
| `Static suite requires Node 24` | Prepnite Node.js na verziu 24. |
| Úprava frontendu nie je na porte 8080 | Je to očakávané, pozrite [Vývoj a zmeny](#vývoj-a-zmeny). |

Problémy so štartom neriešte mazaním dát. Príkazy `docker compose down -v` a `docker volume prune` môžu zmazať lokálne databázy a fotky.

## Prispievanie a licencia

Pred prvou zmenou si prečítajte [AGENTS.md](AGENTS.md). Napriek názvu platí pre ľudí aj AI agentov: opisuje štruktúru kódu, povinné kontroly a pravidlá.

- Pred pull requestom spustite sady `static`, `unit` a `contract`. Pri zmene rozhrania aj súvisiace testy Playwright.
- Texty rozhrania upravujte v slovenčine aj angličtine.
- Do Gitu nepatrí `.env`, `artifacts/`, databázy ani nahrané súbory.

Repozitár zatiaľ neobsahuje súbor s licenciou. Podmienky použitia kódu si overte u autora.

## Ďalšia dokumentácia

Dokumentácia v `spec-kit/` je prevažne v angličtine.

- [Lokálny vývoj](spec-kit/docs/local-development.md): nastavenia, AI modely a overovanie
- [Architektúra](spec-kit/docs/architecture.md): tok požiadaviek, vlastníctvo dát a endpointy
- [Chat](spec-kit/docs/decisions/listing-chat.md) a [žiadosti o kúpu s dopravou](spec-kit/docs/decisions/single-item-ordering.md): pravidlá a API týchto oblastí
- [Rozsah MVP](spec-kit/docs/decisions/mvp-scope-2026-12.md), [špecifikácia](spec-kit/specs/001-kapo-marketplace/spec.md) a [stav úloh](spec-kit/specs/001-kapo-marketplace/tasks.md): čo je schválené a čo ešte chýba

Príručky architektúry a lokálneho vývoja na niektorých miestach ešte uvádzajú Messaging a Commerce ako neaktívne. V profile s `-Supply` už obe služby bežia, zapája ich [orders.yml](infrastructure/compose/orders.yml).

## Nepovinné podklady

Táto časť nie je povinnou súčasťou odovzdania.

### Zmeny oproti prototypu

| Problém alebo zistenie | Vykonaná zmena | Zdroj rozhodnutia | Stav overenia |
| --- | --- | --- | --- |
| Prázdne hľadanie končilo dialógom bez ďalšieho kroku | Alternatívy s dôvodom a návrhom úpravy priamo vo výsledkoch | Porovnanie s [opisom prototypu](spec-kit/reference-figma/README.md) | Automatické testy v prehliadači, bez používateľov |
| Odpoveď „áno“ na návrh asistenta stratila pôvodné hľadanie | Tlačidlo **Zvýšiť limit** a spracovanie kladnej odpovede | Prechod problémovým scenárom | [search-session.spec.ts](tests/e2e/search-session.spec.ts), bez používateľov |
| Na mobile ilustrácia zakrývala odpoveď asistenta | Ilustrácia sa po začatí rozhovoru skryje | Prechod scenárom na šírke 390 px | [search-session.spec.ts](tests/e2e/search-session.spec.ts), bez používateľov |
| Automatické ukladanie konceptu inzerátu | Koncept sa uloží iba tlačidlom alebo pri odoslaní | Rozhodnutie autora Q-001 v [rozsahu MVP](spec-kit/docs/decisions/mvp-scope-2026-12.md) | Automatické testy, bez používateľov |

### Dizajnový jazyk KAPO

Prototyp používa vlastný dizajnový jazyk, nie Material Design, Apple HIG ani Bootstrap. Vychádza z návrhu vo [Figme](https://www.figma.com/design/DqxBNWcOisanqw0IGguGTq/Untitled) a zo schválených [základov dizajnu](spec-kit/specs/001-kapo-marketplace/project-design.md#13-detailed-figma-design-system--approved). Vzhľad preberá zo značky: teplé tmavé plochy, krémový text a karamelový akcent z loga a ilustrácií.

| Oblasť | Pravidlo |
| --- | --- |
| Typografia | Inter. Deväť veľkostí od 0,75 do 2,25 rem, rezy 500, 600 a 650. |
| Farby | Pomenované podľa účelu: plochy, text, čiary, akcent a stavy. Karamelový akcent patrí hlavnej akcii, výberu a zameraniu. Svetlá a tmavá téma menia iba hodnoty. |
| Rozostupy | Šesť stupňov od 0,25 do 1,5 rem |
| Rozloženie | Nad 1050 px navigácia, obsah a asistent vedľa seba. Pod touto hranicou je asistent nad obsahom alebo pod ním, do 660 px je všetko v jednom stĺpci. |
| Tvary | Zaoblenie od 0,375 do 1 rem, štítky majú tvar kapsuly. Tiene majú iba plávajúce vrstvy. |
| Pohyb | 120 až 240 ms. Pri nastavení `prefers-reduced-motion` sa vypne. |

Základné stavy komponentov:

| Stav | Tlačidlo | Pole |
| --- | --- | --- |
| Predvolený | Hlavné, obrysové, tiché alebo nebezpečné | Plocha s tenkým okrajom |
| Kurzor | Zmena pozadia | Výraznejší okraj |
| Zameranie | Karamelový obrys 2 px | Karamelový okraj a svetelný lem |
| Nedostupný | Znížené krytie, akcia sa nespustí | Znížené krytie |
| Prebieha alebo chyba | `aria-busy` a text typu „Odosielam…“ | Červený okraj a správa pri poli |

Vypočítaný kontrast textu a stavových farieb na paneloch a kartách je v oboch témach najmenej 4,9 : 1, text hlavného tlačidla má najmenej 4,7 : 1. Požiadavka WCAG AA pre bežný text je 4,5 : 1.

Hodnoty sú v [tokens.css](frontend/src/styles/tokens.css), štýly komponentov v [components.css](frontend/src/styles/components.css) a spoločné komponenty v [components/](frontend/src/components). Iné knižnice komponentov projekt nepoužíva. Vlastné farby mimo tokenov zostali hlavne pri prvkoch nad fotkami a ilustráciami a pri tlačidle Google.
