# KAPO marketplace

Trhovisko s frontendom v Reacte a backendom v Djangu. Hlavná lokálna verzia je dostupná na **http://localhost:8080**.

## Rýchle spustenie vo Windowse

Potrebujete Node.js 24 LTS (npm), Python 3.13 a uv.

```powershell
powershell.exe -NoProfile -File .\scripts\dev\alpha.ps1
```

Príkaz nainštaluje chýbajúce závislosti, zostaví frontend, aplikuje databázové migrácie a spustí aplikáciu. Zastavenie: Ctrl+C. Lokálna databáza a fotografie sa ukladajú do `artifacts/alpha/catalog.sqlite3` a zachovajú sa aj pri opätovnom spustení.

Overenie spustenej aplikácie:

```powershell
powershell.exe -NoProfile -File .\scripts\dev\alpha.ps1 -Check
```

## Štruktúra

| Priečinok | Účel |
| --- | --- |
| `frontend/` | React, smerovanie, komponenty, štýly a verejné súbory |
| `backend/` | Gateway a samostatné služby Django; služba Marketplace spravuje katalóg a údaje inzerátov |
| `packages/` | Kontrakty API a udalostí, spoločné infraštruktúrne nástroje |
| `spec-kit/` | Špecifikácie, plány, úlohy, šablóny, príkazy a dokumentácia |
| `infrastructure/` | Docker, Compose a konfigurácie prostredí |
| `scripts/` | Spúšťanie, nastavenie a overovanie |
| `tests/` | Jednotkové, kontraktové a integračné testy |
| `.github/` | Priebežná integrácia cez GitHub Actions |
| `artifacts/` | Lokálne databázy, vyrovnávacie pamäte, protokoly a zálohy; vylúčené z Gitu |

Súbory `pyproject.toml` a `uv.lock` v koreňovom priečinku spravujú pracovný priestor Pythonu. Každá služba v `backend/` má vlastný balík a spravuje vlastné údaje. `.venv/` a `frontend/node_modules/` obsahujú lokálne závislosti a sú vylúčené z Gitu.

## Vývoj a overovanie

```powershell
npm --prefix frontend run build
npm --prefix frontend run lint
npm --prefix frontend run api:check
pwsh -File scripts/test/check.ps1 -Suite unit
pwsh -File scripts/test/check.ps1 -Suite contract
```

Pri úpravách rozhrania nechajte Alpha bežať na porte 8080 a v druhom termináli spustite `npm --prefix frontend run dev`. Vite používa samostatný vývojový port a požiadavky API presmerúva na port 8080. Premenná `KAPO_DEV_API_ORIGIN` umožňuje nastaviť inú adresu backendu.

Úplný profil Docker spustíte príkazom `pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake`. Aj tento profil používa port 8080, preto pred jeho spustením zastavte Alpha.

## Spec Kit

Všetky materiály sú uložené v [spec-kit/](spec-kit/README.md). Aktuálna špecifikácia: [KAPO marketplace](spec-kit/specs/001-kapo-marketplace/spec.md). Architektonické rozhodnutia a história overovania: [dokumentácia](spec-kit/docs/).

## Funkcie aktuálnej verzie Alpha

Katalóg, kategórie, vyhľadávanie, triedenie, detaily inzerátov, lokálne uložené obľúbené inzeráty, slovenčina a angličtina, farebné témy a zverejňovanie inzerátov s fotografiami. Obrázky sa spracujú a zbavia metadát, potom sa uložia spolu s inzerátom. Prihlasovanie, chat, platby a ďalšie plánované integrácie sú opísané v Spec Kite; prihlasovacie obrazovky sú zatiaľ ukážkové.

## Nahratie na GitHub

Pridajte zdrojové súbory do repozitára. `.gitignore` vylučuje `.env`, databázy, používateľské fotografie uložené v databáze, zálohy, vyrovnávacie pamäte, závislosti a výstupy zostavenia. `.env.example` obsahuje vzor nastavení bez lokálnych tajných údajov. Pri nahrávaní celého lokálneho priečinka cez webové rozhranie sa nespoliehajte na `.gitignore`; použite Git alebo pripravený archív zdrojových súborov.

```powershell
git init
git add .
git status
# Skontrolujte zoznam súborov, potom vytvorte commit a pridajte vzdialený repozitár.
```

Archív zdrojových súborov môžete znova vytvoriť príkazom `python scripts/release/package-source.py`. Výsledok: `artifacts/github/kapo-source.zip`.
