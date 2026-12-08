# KAPO marketplace

Trhovisko s frontendom v Reacte a backendom v Djangu. Hlavná lokálna verzia je dostupná na **http://localhost:8080**.

## Rýchle spustenie vo Windowse

Potrebujete Docker Desktop s Linux engine, PowerShell 7, Node.js 24 LTS (npm), Python 3.13 a uv. Spustite Docker Desktop a z koreňa repozitára zadajte:

```powershell
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply
```

Pri bezacom lokalnom profile Supply mozes skontrolovat ciel cistenia katalogu prikazom
`pwsh -File scripts/dev/clear-alpha-catalog.ps1`. Parameter `-Apply` vytvori overeny
ZIP zalohy v `artifacts/catalog-backups/`, odstrani ponuky vratane konceptov a demo
ponuk a overi prazdny katalog aj oba druhy vyhladavania. Zachovava kategorie, ucty,
ulozene vyhladavania a historiu rozhovorov. Ak sa prerusi cistenie fotiek alebo
indexu po vymazani ponuk, pouzi `-ResumeMediaBackup <nazov-zalohy.zip>` pred
pridavanim novych ponuk. Pri dalsom spusteni Alpha sa demo ponuky nevytvoria.

Bootstrap overí schválený frontend, aplikuje migrácie a spustí služby na [localhost:8080](http://localhost:8080). Účty, profily a relácie spravuje Identity. Inzeráty a obľúbené položky spravuje Marketplace. PostgreSQL a objektové úložisko používajú zväzky Docker.

Overenie spustenej aplikácie:

```powershell
.\.venv\Scripts\python.exe scripts/test/alpha_smoke.py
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

Aktuálnu mapu služieb, databáz, udalostí a pripojených API nájdete v [architektúre](spec-kit/docs/architecture.md). Presné profily, porty, premenné a pravidlá zachovania údajov sú v [lokálnej príručke](spec-kit/docs/local-development.md). Messaging a Commerce sú pripravené základy budúcich služieb; úplný lokálny profil ich zatiaľ nespúšťa.

## Vývoj a overovanie

```powershell
npm --prefix frontend run build
npm --prefix frontend run lint
npm --prefix frontend run api:check
npm --prefix frontend test
pwsh -File scripts/test/check.ps1 -Suite static
pwsh -File scripts/test/check.ps1 -Suite unit
pwsh -File scripts/test/check.ps1 -Suite contract
pwsh -File scripts/test/check.ps1 -Suite integration
```

Statická kontrola vyžaduje Node 24, aj keď je v systéme nainštalovaná novšia verzia. Pre integračné a prehliadačové overenie so syntetickými dátami spusti oddelený testovací profil:

```powershell
node frontend/node_modules/@playwright/test/cli.js install chromium
pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply -TestStack
$env:KAPO_E2E_LIVE_IDENTITY = '1'
$env:KAPO_E2E_LIVE_SUPPLY = '1'
pwsh -File scripts/test/check.ps1 -Suite e2e
```

Živé testy používajú `http://localhost:18080`, osobitný Docker projekt `kapo-test` a vlastné zväzky, databázy a kľúče. Syntetické účty a inzeráty vznikajú v tomto profile. Bežná Alpha na porte 8080 pri spustení dopĺňa iba kategórie katalógu. Výsledky testov sa zapisujú do `artifacts/<suite>/`.

### Schválený frontend

Jediný frontend pre lokálne nasadenie je v `artifacts/frontend-active/`. Presnú sadu súborov a ich SHA-256 určuje [schválený manifest](frontend/approved-build.sha256). Príkaz `npm --prefix frontend run build` overí túto sadu. Docker a natívny launcher pri chýbajúcich, zmenených alebo pridaných súboroch zastavia štart. Nový checkout potrebuje lokálnu kópiu schváleného zostavenia, pretože výstupy zostavenia do Gitu nepatria.

`npm --prefix frontend run dev` aj `preview` zobrazia schválený frontend a cez Vite presmerujú API na port 8080. Premenná `KAPO_DEV_API_ORIGIN` umožňuje nastaviť inú adresu API. Playwright používa `test:serve` pre izolované testy zdrojov. `check:bundle` overuje zostavenie zdrojov v pamäti.

Predávajúci otvorí `/sell` cez Predať predmet, Moje inzeráty alebo Pomôcť predať. Moderátor s oprávnením otvorí `/review-queue`. Prihlasovacie údaje syntetických účtov sú v ignorovanom súbore `artifacts/identity-fixture-credentials.json`. Použite v prehliadači `http://localhost:8080`, aby mutácie účtu, nahrávanie fotografií a návrat z Google používali rovnaký pôvod.

## Spec Kit

Autoritatívne materiály sú uložené v [spec-kit/](spec-kit/README.md). Aktuálna špecifikácia je v [KAPO marketplace](spec-kit/specs/001-kapo-marketplace/spec.md). Stav implementácie, výsledky kontrol a hranice overenia sú v [prehľade pripravenosti](spec-kit/docs/release-evidence/spec-kit-readiness.md). [Technický audit](spec-kit/docs/release-evidence/technical-audit-2026-11-21.md) a [samostatný zoznam rozdielov oproti požiadavkám](spec-kit/docs/release-evidence/implementation-discrepancies-2026-11-21.md) nemenia schválené špecifikácie ani označenia úloh.

## Funkcie aktuálnej verzie Alpha

Alpha obsahuje katalóg, vyhľadávanie podľa názvu alebo lokality na backende, obľúbené položky, súkromné profily, koncepty s fotografiami a moderované publikovanie. Prihlásenie heslom aj cez Google je na `/sign-in`. Profil a avatar sa upravujú na `/profile`, predvoľby a odkaz na prepojenie Google sú na `/account/settings`. Pre Google nastavte `GOOGLE_CLIENT_ID` a `GOOGLE_CLIENT_SECRET` v ignorovanom `.env` a zaregistrujte presnú návratovú adresu `http://localhost:8080/api/v1/auth/google/callback`.

Konverzačné vyhľadávanie v slovenčine a angličtine používa schválené ponuky, zachováva kritériá medzi otázkami a uplatňuje limit pre hostí. Prihlásený používateľ môže uložiť vyhľadávanie a dostávať zhody do schránky alebo voliteľne do Mailpitu. Asistent pri predaji má voliteľný lokálny adaptér Ollama. Predvolený profil používa syntetické cenové údaje na testovanie predaja. Správy, ponuky, platby a doprava zostávajú v pláne MVP.

Vyhľadávanie sa dá spustiť aj bez Dockeru s dvoma samostatnými databázami SQLite. Príkazy pre tento profil, lokálne modely a overenie sú v [lokálnej príručke](spec-kit/docs/local-development.md). Výsledky meraní sú v [prehľade vyhľadávania](spec-kit/docs/release-evidence/search.md).

## Zdrojové súbory a odovzdanie

Pridajte zdrojové súbory do repozitára. `.gitignore` vylučuje `.env`, databázy, používateľské fotografie uložené v databáze, zálohy, vyrovnávacie pamäte, závislosti a výstupy zostavenia. `.env.example` obsahuje vzor nastavení bez lokálnych tajných údajov. Pri nahrávaní celého lokálneho priečinka cez webové rozhranie sa nespoliehajte na `.gitignore`; použite Git alebo pripravený archív zdrojových súborov.

Archív zdrojových súborov môžete znova vytvoriť príkazom `python scripts/release/package-source.py`. Výsledok: `artifacts/github/kapo-source.zip`.

Pred commitom skontrolujte `git status` a konkrétne zdrojové zmeny. Nepoužívajte odstránenie zväzkov Docker ani obnovenie databáz ako bežnú opravu štartu. Bootstrap zachováva existujúce prostredie, kľúče, upravené syntetické riadky a trvalé údaje.
