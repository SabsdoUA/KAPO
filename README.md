# KAPO – trhovisko s AI vyhľadávaním

KAPO je online trhovisko pre nákup a predaj použitých vecí. Kupujúci hľadá vlastnými slovami alebo fotkou, predávajúci pridá inzerát s pomocou AI, obe strany si píšu v chate a tovar sa dá objednať s doručením cez Packetu alebo GLS. Všetky AI modely bežia lokálne (Ollama), bez cloudového API.

Hlavná lokálna verzia (Alpha) beží na **http://localhost:8080**.

## Obsah

- [Technológie](#technológie)
- [Architektúra](#architektúra)
- [Funkcie](#funkcie)
  - [Registrácia, prihlásenie a Google](#registrácia-prihlásenie-a-google)
  - [E-maily a SMTP](#e-maily-a-smtp)
  - [Katalóg, kategórie a filtrovanie](#katalóg-kategórie-a-filtrovanie)
  - [AI vyhľadávanie (asistent KAPO)](#ai-vyhľadávanie-asistent-kapo)
  - [Vyhľadávanie podľa obrázka](#vyhľadávanie-podľa-obrázka)
  - [Uložené vyhľadávania a upozornenia](#uložené-vyhľadávania-a-upozornenia)
  - [Predaj a AI pomocník pri inzeráte](#predaj-a-ai-pomocník-pri-inzeráte)
  - [Moderovanie](#moderovanie)
  - [Chat medzi kupujúcim a predávajúcim](#chat-medzi-kupujúcim-a-predávajúcim)
  - [Objednávky, Packeta a GLS](#objednávky-packeta-a-gls)
  - [Hodnotenia predávajúcich](#hodnotenia-predávajúcich)
  - [Profil, obľúbené a nastavenia](#profil-obľúbené-a-nastavenia)
  - [Jazyky a témy](#jazyky-a-témy)
- [Použitie AI](#použitie-ai)
- [Spustenie lokálne](#spustenie-lokálne)
- [Nasadenie zmien na localhost:8080](#nasadenie-zmien-na-localhost8080)
- [Testy a kontroly](#testy-a-kontroly)
- [Štruktúra repozitára](#štruktúra-repozitára)
- [Dokumentácia](#dokumentácia)
- [Bezpečnosť a tajné údaje](#bezpečnosť-a-tajné-údaje)

## Technológie

| Vrstva | Technológia |
| --- | --- |
| Frontend | React 19, Vite, React Router, TanStack Query, TypeScript |
| Backend | Python 3.13, Django 5.2 (ASGI), samostatná mikroslužba pre každú doménu |
| Databázy | PostgreSQL 17 s pgvector, jedna databáza na službu |
| Udalosti | Apache Kafka (outbox/inbox medzi službami) |
| Cache | Redis (cache kategórií) |
| Súbory | SeaweedFS (S3 kompatibilné úložisko fotiek) |
| E-mail | Mailpit lokálne, voliteľne Gmail SMTP |
| AI | Ollama: Qwen3 / Qwen3.5, BGE-M3, SmolVLM |
| Prevádzka | Docker Compose, PowerShell 7 skripty, GitHub Actions |
| Testy | pytest, Playwright, ruff, mypy, ESLint |

## Architektúra

```mermaid
flowchart LR
    Browser[React prehliadač] -->|localhost:8080| Gateway
    Gateway --> Identity
    Gateway --> Marketplace
    Gateway --> AI[AI/Search]
    Gateway --> Moderation
    Gateway --> Messaging
    Gateway --> Commerce
    Gateway --> Notifications
    Marketplace <--> Kafka
    Moderation <--> Kafka
    AI --> Kafka
    Kafka --> Notifications
    Messaging -->|kontrola správ| Moderation
    AI --> Ollama
    Moderation --> Ollama
    Commerce --> Carriers[Packeta / GLS]
    Notifications --> SMTP[Mailpit / Gmail SMTP]
```

| Služba | Priečinok | Zodpovednosť |
| --- | --- | --- |
| Gateway | `backend/gateway/` | Jediný vstup na :8080. Doručuje schválený frontend, smeruje `/api`, rieši relácie, CSRF a podpisuje kontext pre služby. Nemá databázu. |
| Identity | `backend/identity/` | Účty, heslá, Google OAuth, overenie e-mailu, obnova hesla, profily, avatary, preferencie, oprávnenia. |
| Marketplace | `backend/marketplace/` | Kategórie, koncepty inzerátov, fotky, publikovanie, katalóg, obľúbené, zobrazenia, prehľad predávajúceho. |
| AI/Search | `backend/ai-search/` | Konverzačné vyhľadávanie, embeddingy, vyhľadávanie fotkou, história, uložené vyhľadávania, pomocník pri predaji. |
| Moderation | `backend/moderation/` | Kontrola inzerátov aj správ v chate, pravidlá zakázaného tovaru, fronta pre moderátorov. |
| Messaging | `backend/messaging/` | Konverzácie, prílohy, systémový chat KAPO, pripnutie, stlmenie a blokovanie. |
| Commerce | `backend/commerce/` | Objednávky, doprava (Packeta, GLS), testovacie platby, ochrana kupujúceho, spory, hodnotenia. |
| Notifications | `backend/notifications/` | E-maily, schránka upozornení, doručovanie zhôd uložených vyhľadávaní. |

Každá služba vlastní svoje dáta (žiadne spoločné tabuľky ani SQL joiny medzi službami). Služby sa volajú podpísanými `/internal/v1/*` požiadavkami a cez Kafka udalosti. Podrobný popis a zoznam endpointov: [spec-kit/docs/architecture.md](spec-kit/docs/architecture.md).

## Funkcie

### Registrácia, prihlásenie a Google

- Registrácia e-mailom a heslom na `/sign-up`, prihlásenie na `/sign-in`.
- Overenie e-mailu odkazom (`/verify-email`) s možnosťou poslať odkaz znova.
- Obnova zabudnutého hesla (`/recover-account`, `/reset-password`).
- **Prihlásenie cez Google** (OAuth 2.0 authorization code + PKCE, nonce, jednorazový state, overenie podpisu ID tokenu). Pri prihlásení sa vždy zobrazí výber Google účtu. Existujúci účet sa s Google prepojí v nastaveniach (`/link-google`).
- Relácie a CSRF ochranu rieši gateway; služby nikdy nedôverujú hlavičkám z prehliadača.

Kód: `backend/identity/kapo/accounts.py`, `google.py`, `frontend/src/app/AuthPage.tsx`.

### E-maily a SMTP

Služba Notifications posiela tieto e-maily v slovenčine alebo angličtine:

- overenie e-mailovej adresy,
- obnova hesla,
- správy k objednávkam,
- nové inzeráty zodpovedajúce uloženému vyhľadávaniu.

Predvolene (`LIVE_EMAIL_ENABLED=false`) končia všetky e-maily v lokálnom **Mailpite** na http://localhost:8025. Pri `LIVE_EMAIL_ENABLED=true` sa posielajú cez **Gmail SMTP** (`smtp.gmail.com:587`, STARTTLS) s heslom aplikácie Google. Každý pokus o doručenie sa zapíše pred kontaktovaním servera, takže opakovanie nepošle e-mail dvakrát.

Kód: `backend/notifications/kapo/email.py`, `mailpit.py`, `account_mail.py`.

### Katalóg, kategórie a filtrovanie

- Domovská stránka `/` s katalógom a vyhľadávaním podľa názvu alebo lokality na serveri.
- Stránka kategórií `/categories` a detail inzerátu `/listings/:id` s galériou a panelom ceny a kontaktu.
- Zoradenie katalógu: relevancia, najnovšie, najviac zobrazení, „pre vás" (odporúčania podľa súhlasu používateľa).
- Stránkovanie cez podpísaný kurzor, takže aj hlboká stránka je rýchla.
- AI vyhľadávanie pridáva typové filtre: kategória, cenové rozpätie v EUR, stav tovaru, doprava, osobný odber, farba, značka, lokalita a vek inzerátu (`published_within_days`). Filtre sa zachovávajú medzi otázkami v rozhovore a aktívne filtre sa dajú zrušiť.
- Zobrazenia inzerátov sa počítajú a predávajúci ich vidí vo svojom prehľade.

Kód: `backend/marketplace/kapo/urls.py`, `supply_catalog.py`, `frontend/src/app/CatalogPage.tsx`, `CategoriesPage.tsx`.

### AI vyhľadávanie (asistent KAPO)

Pole asistenta na domovskej stránke funguje ako rozhovor. Kupujúci môže napísať presný názov („iphone 16 pro") aj potrebu vlastnými slovami („chcem začať s hudbou", „niečo do nového auta").

Ako to funguje (`backend/ai-search/kapo/understanding.py`, `search.py`, `judging.py`):

1. **Porozumenie.** Lokálny model prečíta požiadavku spolu s predchádzajúcimi správami a určí druhy vecí, rozpočet, vylúčenia alebo jednu doplňujúcu otázku. Bez modelu funguje offline SK/EN parser.
2. **Hybridné vyhľadávanie.** Fulltext v PostgreSQL + vektory BGE-M3 v pgvector, výsledky sa spoja podľa poradia. Tvrdé filtre (cena, lokalita, stav…) sa uplatnia vždy.
3. **Posúdenie relevancie.** Model prečíta najlepších kandidátov a vyberie tie, ktoré naozaj pomôžu, s krátkym dôvodom na karte. Stránka najprv hneď ukáže výsledok z indexu a posúdenie modelu ho potom nahradí. Model nikdy nerozšíri filtre a nevidí nič mimo verejného katalógu.
4. **Obohatenie inzerátov.** Na pozadí model pripíše k inzerátom ďalšie názvy, použitia a typických kupujúcich v angličtine, slovenčine a ukrajinčine, aby sa našli aj inými slovami.

Ďalej:

- História rozhovorov (`/saved-searches`): filtrovanie, premenovanie, znovuotvorenie, mazanie.
- Porovnanie vybraných inzerátov vedľa seba.
- Asistent odpovedá aj na otázky o používaní stránky (napr. „ako predať vec"), aj po ukrajinsky (`site_assistant.py`).
- Limit pre hostí (predvolene 10 úspešných otázok denne) a pre prihlásených (100).
- Keď je model zaneprázdnený alebo nedostupný, vyhľadávanie vždy odpovie z indexu.

### Vyhľadávanie podľa obrázka

Tlačidlo prílohy v poli asistenta pridá až **3 fotky** (JPEG, PNG, WebP). AI/Search ich dekóduje, zmenší a očistí od metadát a pošle lokálnemu vision modelu:

- režim `caption` (SmolVLM na CPU) popíše predmet a popis sa použije na podobnosť,
- režim `structured` vyžaduje čitateľnú značku a model, ktoré musia sedieť s katalógom, kým sa ukáže presná zhoda.

Fotku možno skombinovať s textom („takú istú, ale do 50 €"). Kód: `backend/ai-search/kapo/visual_search.py`, `frontend/src/features/search/SearchComposer.tsx`.

### Uložené vyhľadávania a upozornenia

- Prihlásený používateľ uloží vyhľadávanie z výsledkov (`SaveSearchButton`).
- Na `/saved-searches/alerts` môže upozornenie pozastaviť, obnoviť, zmazať alebo upraviť cenový strop.
- Nové schválené inzeráty sa porovnajú s kritériami a zhoda príde do pripnutého **chatu KAPO**, do schránky upozornení a voliteľne e-mailom.
- Frekvencia: okamžite, vo vlastnom intervale alebo raz denne.

Kód: `backend/ai-search/kapo/monitoring.py`, `backend/notifications/kapo/matches.py`, `frontend/src/features/searches/`.

### Predaj a AI pomocník pri inzeráte

- Predať predmet (`/sell`): koncept s fotkami, uloženie konceptu tlačidlom, potvrdenie a odoslanie na kontrolu.
- Moje inzeráty (`/my-listings`): koncepty, stav kontroly, zobrazenia, zmena stavu, stiahnutie a mazanie.
- Kategória „Darujem zadarmo" drží cenu na 0 €.
- **Pomôcť predať:** AI navrhne atribúty z textu predajcu (s doslovnou citáciou), odporučí cenu podľa schválených inzerátov a pri zapnutom vision modeli navrhne viditeľné vlastnosti z fotiek. Návrhy nikdy nemenia inzerát bez potvrdenia (`listing_assistant.py`, `providers/vision.py`).
- Fotky sa nahrávajú priamo do S3 podpísanou požiadavkou a Marketplace ich pred zverejnením overí a znova zakóduje.

### Moderovanie

- Každá potvrdená verzia inzerátu prejde kontrolou. Najprv deterministické pravidlá zakázaného tovaru (drogy, zbrane a strelivo, výbušniny a ďalšie, s odkazom na zákon alebo pravidlo KAPO), potom lokálny model Qwen3 0.6B.
- Jasné schválenie inzerát zverejní, nejasné prípady idú do fronty moderátora `/review-queue`. Zakázaný inzerát sa nezverejní a predávajúci uvidí dôvod.
- Kým sa kontroluje úprava, zostáva viditeľná predchádzajúca schválená verzia.
- **Správy v chate** sa kontrolujú rovnakými pravidlami ešte pred doručením (`backend/moderation/kapo/api/messages.py`).

### Chat medzi kupujúcim a predávajúcim

- Kupujúci začne konverzáciu priamo z inzerátu, chat je na `/messages`.
- Text, fotky, dokumenty a nálepky. Fotky sa prekódujú (zmiznú GPS a iné metadáta), dokumenty sa overujú podľa obsahu a Office súbory nesmú obsahovať makrá.
- Neprečítané správy, automatická výška poľa na písanie, posun na najnovšiu správu.
- Karta profilu predávajúceho v chate s hodnotením, **pripnutím, stlmením a blokovaním**.
- Pripnutý systémový **chat KAPO** so zhodami uložených vyhľadávaní a kartami objednávok.
- Opakované odoslanie nevytvorí duplicitnú správu; cudzí používateľ nezistí, že konverzácia existuje.

Kód: `backend/messaging/kapo/`, `frontend/src/features/messaging/`.

### Objednávky, Packeta a GLS

- Objednávka jedného kusu z detailu inzerátu (`/checkout/:id`). Cena a doprava sa vždy prepočítajú na serveri.
- Predávajúci objednávku prijme alebo odmietne; prijatie rezervuje kus v Marketplace.
- Doprava: **Packeta** (výdajné miesto, Z-BOX, doručenie na adresu) a **GLS** (MyGLS API). Výber výdajného miesta, vytvorenie zásielky, štítok, odovzdanie a sledovanie.
- Platby: iba označený **testovací poskytovateľ**, skutočné peniaze sa nepohybujú.
- Ochrana kupujúceho: po potvrdení prevzatia beží 24-hodinová kontrola, počas nej sa dá otvoriť spor, ktorý rieši personál (`/operations/disputes`).
- Nákupy a predaje na `/purchases`, detail na `/orders/:id`. Košík bol nahradený obľúbenými.

Bez vyplnených prístupových údajov dopravcov sa doprava neponúka. Packeta nemá sandbox: so skutočnými údajmi vytvára skutočné zásielky (bez poplatku, kým zásielka nevstúpi do siete). Kód: `backend/commerce/kapo/orders.py`, `carriers/`, `inspection.py`.

### Hodnotenia predávajúcich

- Hodnotiť môže iba kupujúci dokončenej objednávky, raz za objednávku.
- Pri osobnom odbere môže kupujúci ohodnotiť predávajúceho raz za chat, ak si obaja písali a kupujúci potvrdí odber.
- Hodnotenia a reputácia sú na verejnom profile predávajúceho `/sellers/:id`.

Kód: `backend/commerce/kapo/reviews.py`, `frontend/src/features/orders/Reviews.tsx`.

### Profil, obľúbené a nastavenia

- Súkromný profil s avatarom (`/profile`), verejný profil predávajúceho a overenie profilu dokladom.
- Obľúbené inzeráty (`/favorites`) pre prihlásených.
- Nastavenia účtu (`/account/settings`): súkromie a súhlas s odporúčaniami, vymazanie histórie odporúčaní, jazyk, téma, e-mailové upozornenia, prepojenie Google.

### Jazyky a témy

- Celé rozhranie je v **slovenčine a angličtine**. AI vyhľadávanie rozumie aj ukrajinčine.
- **Svetlá a tmavá téma.** Voľba sa uloží v prehliadači a pri prihlásení aj v účte.
- Animácie a okamžitá spätná väzba pri vyhľadávaní, téme a jazyku.

Texty: `frontend/src/app/messages.ts`, výber jazyka a témy: `frontend/src/locales/index.ts`.

## Použitie AI

Všetky modely bežia lokálne cez **Ollama** v kontajneri `ollama` (Compose profil `ollama`). Žiadne údaje používateľov neodchádzajú do cloudu. Bez modelov KAPO stále funguje s offline parserom a lexikálnym vyhľadávaním.

| Úloha | Model | Premenná v `.env` |
| --- | --- | --- |
| Porozumenie požiadavke a posúdenie relevancie | `qwen3.5:9b` (alebo `qwen3.5:4b`) | `AI_SEARCH_OLLAMA_MODEL` |
| Embeddingy pre sémantické vyhľadávanie | `bge-m3` | `AI_SEARCH_EMBEDDING_MODEL` |
| Vyhľadávanie fotkou a návrhy z fotiek | SmolVLM 256M | `AI_SEARCH_VISION_MODEL`, `AI_SEARCH_VISION_MODE` |
| Moderovanie inzerátov a správ | `qwen3:0.6b` | `MODERATION_OLLAMA_MODEL` |
| Pomocník pri predaji | `rules` / `ollama` | `AI_MODEL`, `AI_SEARCH_LISTING_MODEL` |

Odporúčané nastavenie a stiahnutie modelov:

```dotenv
AI_MODEL=rules
AI_SEARCH_OLLAMA_URL=http://ollama:11434
AI_SEARCH_OLLAMA_MODEL=qwen3.5:9b
AI_SEARCH_EMBEDDING_MODEL=bge-m3
AI_SEARCH_VISION_MODEL=hf.co/ggml-org/SmolVLM-256M-Instruct-GGUF:Q8_0
AI_SEARCH_VISION_MODE=caption
MODERATION_OLLAMA_URL=http://ollama:11434
MODERATION_OLLAMA_MODEL=qwen3:0.6b
KAPO_OLLAMA_THREADS=4
KAPO_OLLAMA_KEEP_RESIDENT=1
```

```powershell
docker exec kapo-local-ollama-1 ollama pull bge-m3
docker exec kapo-local-ollama-1 ollama pull qwen3:0.6b
docker exec kapo-local-ollama-1 ollama pull qwen3.5:9b
docker exec kapo-local-ollama-1 ollama pull hf.co/ggml-org/SmolVLM-256M-Instruct-GGUF:Q8_0
docker exec kapo-local-ai-search-1 python -m django index_embeddings
```

Na CPU trvá prvá odpoveď na opísanú potrebu približne 25–35 s a posúdenie modelom ďalších zhruba 60 s. Podrobnosti: [lokálna príručka](spec-kit/docs/local-development.md#run-local-semantic-search).

## Spustenie lokálne

Potrebné: Windows s **Docker Desktop** (Linux engine), **PowerShell 7**, **Node.js 24** (`frontend/.node-version`), **Python 3.13** a **uv**.

```powershell
git clone https://github.com/SabsdoUA/KAPO.git
cd KAPO
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply
.\.venv\Scripts\python.exe scripts/test/alpha_smoke.py
```

Bootstrap vytvorí `.env` s vygenerovanými kľúčmi, overí schválený frontend, spustí migrácie a všetky služby. Existujúce údaje, kľúče a zväzky zachováva.

| Adresa | Čo |
| --- | --- |
| http://localhost:8080 | KAPO Alpha (gateway + všetky `/api`) |
| http://localhost:8025 | Mailpit (lokálne e-maily) |
| http://localhost:5173 | Vite dev server so živým obnovením (`npm --prefix frontend run test:serve`) |
| http://localhost:18080 | Izolovaný testovací stack (`-TestStack`) |
| 127.0.0.1:11434 | Ollama (ak je zapnutá) |

Prihlásenie, nahrávanie fotiek a Google používajte vždy cez `http://localhost:8080`, nie cez `127.0.0.1` ani port Vite.

### Voliteľné nastavenia v `.env`

| Funkcia | Premenné |
| --- | --- |
| Google prihlásenie | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`; v Google Cloud zaregistrujte návratovú adresu `http://localhost:8080/api/v1/auth/google/callback` |
| Skutočné e-maily (Gmail) | `LIVE_EMAIL_ENABLED=true`, `SMTP_USERNAME`, `SMTP_PASSWORD` (heslo aplikácie Google, vyžaduje dvojstupňové overenie) |
| Packeta | `PACKETA_API_KEY`, `PACKETA_API_PASSWORD`, `PACKETA_ESHOP`, `PACKETA_SK_HOME_CARRIER_ID` |
| GLS | `GLS_API_URL`, `GLS_USERNAME`, `GLS_PASSWORD`, `GLS_CLIENT_NUMBER` |
| AI modely | pozri [Použitie AI](#použitie-ai) |

Údaje dopravcov sa dajú vyplniť skriptom `pwsh -File scripts/dev/configure-carriers.ps1`. Po zmene `.env` spustite bootstrap znova.

### Ďalšie profily

- `-Profile infra` spustí iba PostgreSQL, Kafka, Redis, S3 a Mailpit.
- Vyhľadávanie pre hostí bez Dockeru (SQLite): `scripts/dev/alpha_search.py`, pozri [lokálnu príručku](spec-kit/docs/local-development.md#native-guest-discovery).
- Prihlasovacie údaje syntetických účtov sú v ignorovanom súbore `artifacts/identity-fixture-credentials.json`.

## Nasadenie zmien na localhost:8080

Port 8080 **nezostavuje frontend zo zdrojov**. Gateway kopíruje schválenú kópiu `artifacts/frontend-active/`, ktorej súbory a SHA-256 sú v [frontend/approved-build.sha256](frontend/approved-build.sha256). Nový checkout preto potrebuje lokálnu kópiu schváleného zostavenia.

- Frontend: zostaviť do dočasného priečinka, presunúť do `artifacts/frontend-active/`, prepísať manifest (na Windows, kvôli koncom riadkov CRLF), overiť `npm --prefix frontend run build` a znova zostaviť iba `gateway`. Lokálny skript `artifacts/deploy-main.ps1` to robí naraz (spúšťať cez `pwsh` 7).
- Backend: kontajnery sa samy neobnovujú. Po zmene Pythonu spustite bootstrap znova (zostaví obrazy a spustí migrácie).

## Testy a kontroly

```powershell
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run api:check
npm --prefix frontend test
pwsh -File scripts/test/check.ps1 -Suite static       # iba Node 24
pwsh -File scripts/test/check.ps1 -Suite unit
pwsh -File scripts/test/check.ps1 -Suite contract
pwsh -File scripts/test/check.ps1 -Suite integration  # potrebuje Docker stack + Mailpit
```

End-to-end testy (Playwright) bežia na oddelenom stacku s vlastnými databázami:

```powershell
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply -TestStack
$env:KAPO_E2E_LIVE_IDENTITY = '1'
$env:KAPO_E2E_LIVE_SUPPLY = '1'
pwsh -File scripts/test/check.ps1 -Suite e2e
```

Kvalita AI vyhľadávania offline: `scripts/test/evaluate_search.py`. Výsledky testov sa zapisujú do `artifacts/<suite>/`. CI (GitHub Actions, `.github/workflows/ci.yml`) spúšťa static, unit a contract.

## Štruktúra repozitára

| Priečinok | Obsah |
| --- | --- |
| `frontend/` | React aplikácia: `src/app/` (stránky, smerovanie v `Alpha.tsx`), `src/features/` (search, searches, messaging, orders, moderation, operations, privacy), `src/styles/`, `src/locales/` |
| `backend/` | Gateway a sedem Django služieb, každá je samostatný projekt `kapo` |
| `packages/contracts/` | HTTP a event kontrakty; z nich sa generujú TypeScript typy (`npm --prefix frontend run api:generate`) |
| `packages/service-support/` | Spoločný kód služieb: podpisy, outbox/inbox, HTTP chyby, spracovanie obrázkov, Ollama |
| `infrastructure/` | Docker Compose overlaye a Dockerfile |
| `scripts/` | `dev/` (bootstrap, seed, nastavenia), `test/` (sady testov, smoke, hodnotenie vyhľadávania), `release/` |
| `tests/` | `unit`, `contract`, `integration` (pytest), `e2e` (Playwright) |
| `spec-kit/` | Špecifikácia, plán, úlohy, rozhodnutia a dokumentácia |
| `artifacts/` | Lokálne kľúče, zálohy, schválený frontend a výsledky testov; nie je v Gite |

## Dokumentácia

- [Architektúra a endpointy](spec-kit/docs/architecture.md)
- [Lokálny vývoj, nastavenia a overovanie](spec-kit/docs/local-development.md)
- [Špecifikácia KAPO marketplace](spec-kit/specs/001-kapo-marketplace/spec.md)
- [Spec Kit](spec-kit/README.md)
- [Pokyny pre AI agentov](AGENTS.md)

## Bezpečnosť a tajné údaje

- `.env`, `artifacts/`, databázy, nahrané súbory a výstupy zostavenia nepatria do Gitu. `.env.example` obsahuje iba vzor bez tajných údajov.
- Nemažte Docker zväzky (`down -v`, prune) ani databázy ako opravu štartu. `scripts/dev/seed.ps1 -ResetSyntheticData` a `scripts/dev/clear-alpha-catalog.ps1 -Apply` sú deštruktívne.
- Platby sú iba testovacie; živé platby a produkčný štart sú zablokované kontrolou prostredia.
