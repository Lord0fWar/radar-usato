# Radar Usato (versione Windows)

Programma per **Windows 10/11 a 64 bit** che controlla in automatico **Subito.it, eBay, Vinted, Wallapop, Bakeca** (e, in modo sperimentale, **Facebook Marketplace**) e ti avvisa appena esce un annuncio che corrisponde a una tua ricerca, indicando lo sconto rispetto al prezzo di mercato stimato. Notifiche: **Telegram, email, notifiche di Windows (toast), browser**. Si avvia con un doppio clic: nessuna installazione di Python o altro.

---

## Installazione su Windows (per chi non è tecnico)

1. **Scarica** `RadarUsato.exe` dall'ultima release del progetto (pagina *Releases* su GitHub). Mettilo in una cartella a tua scelta, ad esempio `C:\Programmi\RadarUsato` o sul Desktop. Non spostarlo dopo averlo configurato per l'avvio automatico (se lo sposti, riapri il programma: aggiorna da solo il percorso).
2. **Doppio clic** su `RadarUsato.exe`.
   - Se compare **«Windows ha protetto il PC»** (SmartScreen): il programma non ha una firma digitale a pagamento. Premi **Ulteriori informazioni → Esegui comunque**. Se vuoi, confronta prima l'impronta del file (`RadarUsato.exe.sha256` nella release) con `Get-FileHash RadarUsato.exe` in PowerShell.
   - Il primo avvio richiede qualche secondo (il file si prepara da solo).
3. **Primo avvio**: il programma crea da solo la cartella dei dati (`%APPDATA%\RadarUsato`, cioè `C:\Users\<tuo nome>\AppData\Roaming\RadarUsato`) con il database e il file `config.env` di default, **apre la dashboard** nel browser su <http://localhost:8080> e mette un'icona (radar blu) vicino all'orologio. Se non la vedi, clicca la freccina «^» nella barra delle applicazioni.
4. **Configurazione iniziale** (nella dashboard, scheda **Impostazioni**):
   - **Telegram** (consigliato): crea il bot e incolla il token (vedi sotto), poi *Invia notifica di prova*.
   - **Notifica Windows**: non serve configurare nulla; spunta «Notifica Windows» in una ricerca. Prova con *Invia notifica di prova* nel pannello Email/Telegram non serve: usa una ricerca o `RadarUsato.exe --selftest`.
   - **eBay** (facoltativo): chiavi gratuite (vedi sotto).
   - **Avvia con Windows**: spunta la casella nel pannello *Sistema*.
5. **Ricerche → Nuova ricerca**: parola chiave, parole da escludere, budget, regola occasione, piattaforme, canali di avviso. La prima scansione serve solo a conoscere i prezzi di mercato; da lì in poi ricevi i nuovi annunci.

### L'icona nella tray
Clic destro: **Apri dashboard** · **Metti in pausa / Riprendi il monitoraggio** · **Apri cartella dati** · **Esci**. Doppio clic: apre la dashboard. Chiudere la scheda del browser **non** ferma il programma: per fermarlo usa *Esci*.

### Disinstallare
Togli la spunta «Avvia con Windows», scegli *Esci* dalla tray, cancella `RadarUsato.exe` e (se vuoi perdere i dati) la cartella `%APPDATA%\RadarUsato`.

---

## Bot Telegram
1. Su Telegram apri **@BotFather** → `/newbot` → scegli nome e username → ottieni il **token**.
2. Scrivi un messaggio qualsiasi al tuo bot.
3. In **Impostazioni → Telegram** incolla il token, **Salva**, premi **Trova il mio Chat ID**, **Salva** di nuovo e **Invia notifica di prova**.

## Chiavi API di eBay
1. Registrati su <https://developer.ebay.com> → **Application Keys** → keyset **Production** (la Sandbox non ha annunci reali).
2. eBay richiede di gestire le *Marketplace Account Deletion notifications*: puoi chiedere l'**esenzione** (l'app non conserva dati personali di utenti eBay) o fornire un endpoint. Segui le istruzioni del portale, che possono cambiare.
3. Copia **App ID (Client ID)** e **Cert ID (Client Secret)** in **Impostazioni → eBay**. Il token si rinnova da solo. Controlla nel portale il limite giornaliero di chiamate.
Di default si cercano oggetti **a prezzo fisso, usati, in Italia** (le aste falserebbero le mediane).

## Email (SMTP)
**Impostazioni → Email**: server, porta (`starttls` su 587, `ssl` su 465), utente, password, mittente, destinatario. Gmail richiede una *password per app*.

---

## Notifiche toast di Windows
Il canale **Notifica Windows** mostra un toast nativo (titolo, prezzo, sconto, località, miniatura e pulsante «Apri annuncio») sul PC dove gira il programma.
**Come è implementato**: il programma registra il nome «Radar Usato» per il tuo utente (chiave `HKCU\Software\Classes\AppUserModelId\RadarUsato.App`) e invia il toast tramite **Windows PowerShell 5.1** (presente in ogni Windows 10/11) usando le API WinRT, senza finestre visibili e senza librerie esterne. L'anteprima viene scaricata in locale. Se non vedi i toast controlla *Impostazioni di Windows → Sistema → Notifiche* (che non sia attivo «Non disturbare» / Assistente alla concentrazione) e che «Radar Usato» non sia disattivato.

## Avvia con Windows
La casella in **Impostazioni → Sistema** scrive un valore nella chiave di registro **`HKCU\Software\Microsoft\Windows\CurrentVersion\Run`** (nome `RadarUsato`, valore `"<percorso>\RadarUsato.exe" --minimized`). Scelta rispetto all'Utilità di pianificazione: non richiede privilegi di amministratore, vale solo per il tuo utente, è visibile e disattivabile anche da *Task Manager → App di avvio*, ed è la più semplice da rimuovere. L'Utilità di pianificazione offrirebbe ritardi e riavvii automatici dopo un crash, ma serve più configurazione. Con `--minimized` il programma parte in silenzio (solo icona nella tray, nessuna finestra del browser). A ogni avvio, se l'exe è stato spostato, il percorso viene aggiornato.

---

## Accesso dagli altri dispositivi della rete
Di default la dashboard è raggiungibile **solo da questo PC** (`localhost`): è la scelta più sicura, perché la dashboard conserva i tuoi token. Per usarla da telefono o tablet:

1. **Abilita l'accesso di rete**: *Impostazioni → Sistema → «Consenti l'accesso dagli altri dispositivi…»*, poi **Esci** dalla tray e riapri il programma.
2. **Imposta una password** (consigliato): apri `config.env` (tray → *Apri cartella dati*), togli il `#` davanti a `APP_USER` e `APP_PASSWORD`, scegli i valori, salva e riavvia.
3. **Apri la porta nel firewall di Windows.** Con **PowerShell come amministratore** (tasto destro su Start → *Terminale (Admin)*):
   ```powershell
   New-NetFirewallRule -DisplayName "Radar Usato" -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow -Profile Private
   ```
   Oppure da interfaccia: *Sicurezza di Windows → Firewall e protezione della rete → Impostazioni avanzate → Regole connessioni in entrata → Nuova regola → Porta → TCP 8080 → Consenti → solo profilo «Privato»*. Per rimuoverla: `Remove-NetFirewallRule -DisplayName "Radar Usato"`.
   Al primo avvio con accesso di rete Windows può mostrare un avviso del firewall: scegli «Reti private».
4. **Trova l'indirizzo del PC**: la dashboard lo mostra in *Impostazioni → Sistema*; oppure `ipconfig` e leggi «Indirizzo IPv4» (es. `192.168.1.20`). Dal telefono (stessa rete Wi-Fi) apri **`http://192.168.1.20:8080`**.
5. Il PC deve essere **acceso e non in sospensione**, e la rete impostata come **Privata** (non «Pubblica»). Per un indirizzo che non cambia, assegna un IP fisso al PC dal router.
6. Se cambi la porta (`RADAR_PORT` in `config.env`), usa lo stesso numero nel comando del firewall.

Non esporre mai questa porta su Internet (niente port forwarding sul router).

---

## Piattaforme: cosa funziona davvero

| Piattaforma | Metodo | Stato | Area / raggio |
|---|---|---|---|
| **eBay** | API ufficiale Browse | Affidabile | Solo paese dell'oggetto |
| **Subito** | Lettura pagina (non ufficiale) | Funziona finché non cambia layout | Città = provincia, regione, `regione/provincia` |
| **Vinted** | API del sito (non ufficiale) | Fragile (anti-bot) | Nessuno |
| **Wallapop** | API del sito (non ufficiale) | Non verificata dal vivo | Città o `lat,lon` + **raggio km** |
| **Bakeca** | Dati strutturati JSON-LD delle pagine | Non verificata dal vivo | Città (sottodominio) o regione |
| **Facebook Marketplace** | Edge pilotato da Playwright | **Sperimentale, a rischio** | Impostata nell'account |
| **Kijiji** | — | **Non esiste più in Italia** | — |

- **Kijiji.it ha chiuso nel 2022** (assorbito da Subito). Resta solo Kijiji.ca (Canada), inutile per l'Italia: nessun adapter.
- **Bakeca**: struttura (JSON-LD e formato degli URL) osservata su pagine reali; la sezione verificata è «telefonia». Bakeca è dietro Cloudflare: da un IP domestico di norma risponde, da server cloud no. Include anche i negozi.
- **Wallapop**: l'API non è documentata; i nomi dei parametri sono quelli usati dal sito e potrebbero richiedere un ritocco al primo collaudo.
- **Tutti i parser non ufficiali sono stati testati solo con dati di prova**, non contro i siti live. Al primo avvio controlla l'esito (Ricerche → stato per piattaforma). Con `DEBUG_DUMP=1` in `config.env` l'ultima risposta grezza viene salvata in `%APPDATA%\RadarUsato\debug\`.
- Altri marketplace (Back Market, Mercatopoli, Depop…) non sono inclusi: senza poterne verificare la struttura avrei consegnato adapter «alla cieca». Aggiungerli è semplice (sezione sotto).

### Facebook Marketplace: onestà tecnica
Non esiste un'API pubblica (quella di Meta è riservata a partner) né un feed RSS. L'unico modo è leggere la pagina di ricerca **con un account loggato**. La soluzione più solida è una **sessione browser automatizzata con profilo persistente**: Playwright avvia il **Microsoft Edge già presente in Windows** (niente browser da scaricare) con un profilo dedicato nella cartella dei dati.
- **Disattivata di default.** Per usarla: *Impostazioni → Piattaforme →* spunta Facebook → **Accedi (si apre Edge)** → accedi (anche con 2FA) con un **account dedicato**, imposta posizione e raggio in Marketplace, chiudi la finestra → salva. Poi aggiungi Facebook alle ricerche.
- Le scansioni usano Edge in modalità invisibile, al massimo ogni **15 minuti** (default 30) e con pause casuali.
- **Rischi reali**: l'automazione viola i Termini di Servizio di Meta; l'account può essere limitato o bloccato; Facebook può chiedere verifiche di sicurezza («checkpoint»), nel qual caso il programma si ferma e va risolto a mano. Non usare il tuo account personale.
- L'estrazione legge le schede dalla pagina (prezzo, titolo, località): un cambio grafico di Facebook può romperla. Se la sessione scade, la piattaforma si ferma e ti chiede di rifare l'accesso.
- Nella versione `-Lite` dell'exe (senza Playwright) Facebook non è disponibile.

---

## Analisi prezzi
Prezzo di mercato = **mediana** dei prezzi degli annunci della stessa ricerca (tutte le piattaforme) degli ultimi *N* giorni, escluso l'annuncio. Servono almeno 5 annunci simili. Sconto = (mediana − prezzo) / mediana. Con «sconto minimo» impostato ricevi solo gli annunci che lo raggiungono; senza, ogni nuovo annuncio che rispetta budget e filtri. Anche i ribassi di annunci già visti che diventano occasioni vengono notificati. Usa «Il titolo deve contenere» ed «Escludi parole» per tenere fuori accessori e ricambi.

## Frequenza delle richieste

| Piattaforma | Default | Minimo | Distanza tra richieste |
|---|---|---|---|
| eBay | 10 min | 2 min | 1 s |
| Subito | 15 min | 5 min | 6 s |
| Vinted | 20 min | 10 min | 8 s |
| Wallapop | 20 min | 10 min | 8 s |
| Bakeca | 20 min | 10 min | 8 s |
| Facebook | 30 min | 15 min | 20 s |

Una ricerca = 1 richiesta per piattaforma a ogni controllo (prima pagina, più recenti). Intervalli modificabili per piattaforma e per ricerca, mai sotto il minimo. Errori: ritentativi con backoff esponenziale, poi **pausa** della sola piattaforma (2, 4, 8… min, max 6 h; 15 min iniziali se il sito ci blocca). Un errore di una singola ricerca (es. categoria inesistente) non ferma la piattaforma.

## Rischi legali e Termini di Servizio
*Non è consulenza legale.* eBay: uso conforme alla licenza API. **Subito, Vinted, Wallapop, Bakeca, Facebook**: i loro termini vietano in genere l'accesso automatizzato; possibili blocchi di IP/account e contestazioni contrattuali; contenuti e database possono essere tutelati da diritto d'autore e dal diritto del costruttore di banche dati. Il programma è pensato per **uso personale e non commerciale**, a frequenza bassa, senza aggirare login o captcha (l'accesso a Facebook è fatto da te), senza salvare dati personali dei venditori, senza ripubblicare contenuti. Da evitare: abbassare gli intervalli, usare proxy per aggirare i blocchi, condividere i dati. Se vieni bloccato non insistere: allunga gli intervalli o disattiva la piattaforma.

---

## Compilare l'.exe da soli

**Strumento: PyInstaller** (modalità un solo file, senza console). Il backend resta Python, quindi PyInstaller impacchetta tutto senza riscritture. Nuitka produce exe più veloci ma richiede un compilatore C e build molto più lunghe; Tauri/Electron obbligherebbero a riscrivere o a incapsulare comunque il backend Python.

1. Installa **Python 3.12 a 64 bit** da <https://www.python.org> (spunta *Add python.exe to PATH*).
2. Scarica il progetto (**`radar-usato-v2-completo.zip`**, non quello «solo modifiche»), **estrai tutto** in una cartella (tasto destro → *Estrai tutto*: non lanciare `build.bat` da dentro lo zip) e fai doppio clic su **`build.bat`**. È autonomo (non usa PowerShell), mostra ogni passo a schermo e non si chiude da solo: in caso di errore spiega cosa manca. In alternativa, in PowerShell: `.\build.ps1`.
3. Risultato: **`dist\RadarUsato.exe`** (circa 90 MB con Playwright).

Opzioni: `.\build.ps1 -Lite` (senza Playwright/Facebook: exe molto più piccolo) · `.\build.ps1 -OneDir` (cartella invece di un file: avvio più rapido e meno falsi positivi antivirus; distribuisci la cartella `dist\RadarUsato` in zip).

**Collaudo consigliato** dopo ogni build: `dist\RadarUsato.exe --selftest` mostra e salva (`%APPDATA%\RadarUsato\selftest.txt`) l'esito di cartella dati, database, porta, registro, PowerShell, toast di prova, tray, Edge/Playwright.

Note: l'exe non firmato può attivare SmartScreen e, con PyInstaller *onefile*, qualche antivirus lo segnala come sospetto (falso positivo noto). Rimedi: firma del codice, modalità `-OneDir`, o far compilare ogni utente da sé.

## Organizzare una release su GitHub
1. Metti il progetto in un repository (`.gitignore` già pronto).
2. Il file `.github/workflows/release.yml` compila **su un server Windows** a ogni tag: `git tag v2.0.0 && git push --tags`. Esegue i test, lancia `build.ps1` e pubblica nella *Release* `RadarUsato.exe` + `RadarUsato.exe.sha256`.
3. Nelle note della release scrivi: requisiti (Windows 10/11 64 bit), il link a questa sezione «Installazione», l'avviso SmartScreen e l'impronta SHA-256. Valuta di pubblicare anche la variante `-OneDir` zippata.
4. Incrementa `app/version.py` a ogni release.

## Aggiungere una piattaforma
Crea `app/adapters/nuova.py` con una sottoclasse di `BaseAdapter` decorata con `@register` (vedi `wallapop.py`: ~70 righe). Eccezioni da usare: `AdapterError` (errore generico), `BlockedError` (403/captcha → pausa lunga), `SearchError` (problema della singola ricerca, non ferma la piattaforma), `AuthRequiredError` (serve un nuovo accesso). Per includerla **nell'exe** aggiungi il nome all'elenco di import in `app/adapters/__init__.py` (da sorgente si carica da sola). Per mappare le categorie usa `app/categories.py`; per le città `app/geo.py`.

## Struttura del progetto
```
radar-usato/
├── launcher.py            avvio: server + tray + browser, --selftest
├── build.ps1  build.bat   build dell'exe (PyInstaller)
├── tools/make_icon.py     genera l'icona dell'exe
├── .github/workflows/release.yml
├── app/
│   ├── main.py api.py scheduler.py pipeline.py db.py config.py models.py http.py ...
│   ├── paths.py windows.py tray.py icon.py sysinfo.py geo.py version.py
│   ├── adapters/   ebay subito vinted wallapop bakeca facebook (+ base)
│   └── notifiers/  telegram email toast
├── web/                   dashboard
└── tests/                 pytest
```
Da sorgente (sviluppo): `pip install -r requirements-dev.txt`, `python launcher.py`, `pytest`.

## Risoluzione dei problemi
| Sintomo | Cosa fare |
|---|---|
| `build.bat` non fa nulla / si chiude | Estrai prima lo zip; installa Python 3.12 a 64 bit con «Add to PATH»; disattiva gli alias `python.exe`/`python3.exe` del Microsoft Store (Impostazioni → App → Impostazioni app avanzate → Alias di esecuzione app) |
| Non si apre nulla | Guarda la tray; esegui `RadarUsato.exe --selftest`; leggi `%APPDATA%\RadarUsato\logs\radar.log` |
| «Porta occupata» | Cambia `RADAR_PORT` in `config.env` |
| Nessun toast | Assistente alla concentrazione attivo o notifiche di «Radar Usato» disattivate nelle impostazioni di Windows |
| Piattaforma «in pausa dopo errori» | Leggi l'errore in Impostazioni; se è un blocco allunga l'intervallo |
| Subito/Bakeca «layout cambiato» | `DEBUG_DUMP=1` in `config.env`, guarda `%APPDATA%\RadarUsato\debug\` |
| Nessuno sconto | Servono ≥ 5 annunci simili: attendi o allarga la parola chiave |
| Il telefono non si collega | Sezione «Accesso dagli altri dispositivi»: opzione attiva + riavvio, regola firewall, rete Privata, PC acceso |
