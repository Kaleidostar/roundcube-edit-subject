# Mitwirken

Fehlerberichte, Vorschläge und Pull Requests sind willkommen. Diese Datei
beschreibt, wie das Projekt aufgebaut ist, wie man es testet und wie ein
Release entsteht.

## Grundregel

Mails sind für Nutzer nicht wiederbeschaffbar. Jede Änderung folgt deshalb der
Regel des Plugins: lieber abbrechen oder ein Duplikat hinterlassen, als eine
Mail zu verlieren oder eine Mail zu verändern, die nicht bearbeitet werden
sollte. Die Reihenfolge der Schritte in `lib/edit_subject_engine.php` trägt
diese Sicherheit. Wer sie ändert, belegt mit einem Test, dass auch der
Fehlerfall sicher bleibt.

## Aufbau

Das Repository ist zugleich das Plugin-Verzeichnis. `release.sh` packt nur die
Dateien des Plugins in das Release-ZIP.

| Pfad | Inhalt |
|---|---|
| `edit_subject.php`, `edit_subject.js` | Plugin-Klasse und Code im Browser |
| `lib/edit_subject_header.php` | Kopf der Mail neu schreiben, reine Funktionen |
| `lib/edit_subject_engine.php` | Ablauf auf dem Server |
| `lib/edit_subject_storage.php` | Anbindung an `rcube_imap` |
| `localization/` | Texte auf Deutsch und Englisch |
| `skins/elastic/` | Symbol im Mehr-Menü, Platz der Meldungen auf Handybreite |
| `tests/` | Unit-, Integrations- und Browsertests mit Docker-Umgebung |
| `docs/` | Showcase und Screenshots |

## Tests

Auf dem Rechner werden nur Docker und Docker Compose gebraucht.

```bash
make test         # Roundcube 1.7.7
make test-16      # Roundcube 1.6.22
make test-14      # Roundcube 1.4.15 (PHP 7.4)
make test-cache   # Roundcube 1.7.7 mit messages_cache
make test-all     # alle vier Läufe
./run-tests.sh -k quota   # weitere Argumente gehen an pytest
make test-load       # Lasttests: 100 gleichzeitige Nutzer, Roundcube 1.7.7
make test-load-all   # Lasttests gegen 1.7.7, 1.6.22 und 1.4.15
LOAD=1 LOAD_USERS=20 ./run-tests.sh   # Lasttests mit weniger Nutzern
```

`run-tests.sh` baut die Images, startet die Dienste und wartet per Healthcheck
auf sie. Danach führt es alle Tests aus und räumt mit `docker compose down -v`
auf. Bei Fehlern endet es mit einem Exit-Code ungleich 0. Beim ersten Lauf lädt
Docker die Basis-Images und baut vier Test-Images: Roundcube, Dovecot, PHPUnit und den
Runner mit Chromium. Das dauert je nach Leitung einige Minuten.

| Stufe | Werkzeug | Inhalt |
|---|---|---|
| Syntax und Unit-Tests | PHPUnit unter PHP 8.4, 8.1 und 7.4 | Header-Funktion, Ablauf gegen simulierten Speicher, Auswertung der FETCH-Antworten, Vorlage der Konfiguration |
| Integration | pytest, requests, imaplib | Ablauf über Roundcubes HTTP-Schnittstelle gegen Dovecot 2.4.5 |
| Browser | Playwright, Chromium | Menü, Dialog, Liste, Mailansicht, eigenes Fenster, Suche, Threads |
| Last | pytest, requests, imaplib, je Nutzer ein Thread | 100 Konten gleichzeitig über Roundcubes HTTP-Schnittstelle; eigener Lauf, siehe „Lasttests“ |

Die Testumgebung besteht aus drei Dovecot-Instanzen: dem Hauptserver mit
ACL-Ordnern, einem Server ohne UIDPLUS und einem mit 256 KiB Quota. Dazu kommt
Roundcube mit einem Testkit-Plugin, das Speicherfehler simuliert. Den Zustand
auf dem Server prüfen die Tests nie über Roundcube, sondern über eine eigene
IMAP-Verbindung. Das Mailverzeichnis des Hauptservers sieht auch der Runner:
Fall 66 benennt dort die Datei einer Mail um oder kürzt sie. Die Volltextsuche,
die das Dovecot-Image mitbringt, ist in allen drei Instanzen abgeschaltet;
`run-tests.sh` prüft das nach dem Start (siehe „Volltextsuche und geteilte
Ordner“).

Derselbe Roundcube-Container ist unter mehreren Hostnamen erreichbar, jeder
wählt ein Szenario (`tests/docker/roundcube/config/edit_subject_tests.php`):
`rc` ist der Normalfall, `rc-sim` der simulierte Speicher, `rc-noacl` ohne
ACL-Fähigkeit, `rc-nouidplus` und `rc-quota` die beiden anderen Server,
`rc-keep` mit `edit_subject_keep_original`, `rc-small` mit der Grenze `'1K'`,
`rc-badsize` mit einer Grenze, die keine Größe ist (`'1.5M'`), `rc-forcecaps` mit
`imap_force_caps`, `rc-nolit` ohne LITERAL+ (Roundcube wartet beim APPEND auf
das `+` des Servers), `rc-secureurls` mit `use_secure_urls`. `rc-pluginfile`
bekommt seine Größengrenze aus der Datei des Plugins
(`tests/docker/roundcube/plugin-config.inc.php`). Diese Datei liest Roundcube
nur, wenn im Plugin-Verzeichnis keine `config.inc.php` liegt; eine eigene im
Arbeitsbaum lässt Fall 69 und die Prüfung der Szenarien in
`test_00_environment.py` scheitern, setzt sie Optionen, auch weitere Fälle.

Das Testkit tut nichts, solange die Umgebungsvariable
`EDIT_SUBJECT_TESTKIT=1` fehlt: Das Plugin registriert dann nichts, und der
Speichertreiber `estest` liest keine Steuerdatei und verhält sich wie
`rcube_imap`. Die Container hängen an einem internen Netz; sie erreichen nur
einander.

Auf GitHub laufen dieselben vier Läufe bei jedem Push auf `main` und bei jedem
Pull Request (Workflow `Tests`).

### Testfälle

Die Tests tragen Nummern aus dieser Liste, etwa `test case 18` im Kommentar.
Dazu kommen Tests ohne Nummer, zum Beispiel für die Rechteprüfung vorab, vom
Server verworfene Flags und die Temp-Datei. Die Fälle 28 bis 40 stammen aus
dem Sicherheitsaudit vom 22.11.2026: Jeder davon scheiterte gegen Version
1.0.0. Die Fälle 41 bis 48 stammen aus dem zweiten Audit vom 22./23.11.2026:
Jeder davon scheiterte gegen Version 1.0.1. Die Fälle 49 bis 52 gehören zu den
Änderungen nach 1.0.2 und zum dritten Audit vom 23.11.2026; ihre Tests
scheiterten gegen den Arbeitsstand vor dessen Korrekturen. Die zugehörigen
Unit-Tests stehen in `StorageTest.php`, `EngineTest.php` und `HeaderTest.php`
unter `tests/unit/`. Fall 53 stammt aus der Prüfung mit Roundcube 1.4.15 vom
29.11.2026; er hält ein Verhalten fest, an dem das Plugin nichts ändern
musste. Die Fälle 54 bis 60 sind die Lasttests; sie laufen nicht mit
`make test-all`, sondern mit `make test-load`. Die Fälle 61 bis 72 stammen aus
dem vierten Audit vom 25.12.2026. 61 bis 69 gehören zu dessen Korrekturen: Zu
jedem scheitert mindestens ein Test, wenn man die Korrektur zurücknimmt. 70 bis
72 gehören zu Prüfungen, die das Plugin schon hatte, deren Fehlen aber kein
Test bemerkt hätte.

| Nr. | Stufe | Geprüft wird |
|---|---|---|
| 1 | Unit | ASCII-Betreff durch ASCII-Betreff ersetzen |
| 2 | Unit | Umlaute, Emoji und 200 Zeichen: dekodiert gleich der Eingabe, Kodierregeln eingehalten |
| 3 | Unit | Original mit gefaltetem, mehrzeiligem, kodiertem Betreff |
| 4 | Unit | Original ohne `Subject`-Feld |
| 5 | Unit | Original mit zwei `Subject`-Feldern |
| 6 | Unit | Eingabe mit CR/LF und angehängtem `Bcc:` ergibt keine zusätzliche Kopfzeile |
| 7 | Unit | Leerer Betreff; Betreff über der Längengrenze |
| 8 | Unit | `X-Original-Subject` wird einmal gesetzt und bleibt bei weiteren Bearbeitungen stehen |
| 9 | Integration | Mail mit Anhängen: Körper bytegenau, übrige Kopfzeilen gleich und in derselben Reihenfolge |
| 10 | Integration | Signierte Mail (`multipart/signed`): Körper bytegenau, Signatur weiter gültig |
| 11 | Integration | Flags und Schlüsselwörter bleiben (`\Seen`, `\Flagged`, `\Answered`, `$Forwarded`, `$label1`); Ungelesenes bleibt ungelesen |
| 12 | Integration | INTERNALDATE bleibt (Mail aus dem Jahr 2019) |
| 13 | Integration | Nachbarn mit `\Deleted` bleiben, die Zahl der Mails stimmt, die alte UID ist weg |
| 14 | Integration | Mail mit 25 MB im `memory_limit` des Images |
| 15 | Integration | Ordner mit Umlaut im Namen und Unterordner |
| 16 | Integration | Dieselbe Mail zweimal hintereinander |
| 17 | Integration | Unveränderter Betreff: die UID bleibt |
| 18 | Integration | APPEND scheitert (Quota): Meldung, Original unverändert, keine Reste im Ordner, keine Temp-Dateien |
| 19 | Integration | Server ohne UIDPLUS: Abbruch mit Meldung, nichts verändert |
| 20 | Integration | Löschen des Originals scheitert: die Kopie wird zurückgenommen (simulierter Speicher); scheitert auch das, bleiben beide Fassungen (echte ACL) |
| 21 | Integration | Anfrage ohne gültiges Token abgelehnt, GET ändert nichts, ungültige UID und fremder Ordner ergeben saubere Meldungen |
| 22 | Browser | Menüeintrag sichtbar und nur bei genau einer ausgewählten Mail aktiv |
| 23 | Browser | Aus der Liste: Dialog vorbelegt, neuer Betreff in Liste und Vorschau, die Mail bleibt ausgewählt |
| 24 | Browser | Aus der geöffneten Mail und im eigenen Fenster: die Ansicht zeigt die neue Fassung |
| 25 | Browser | Aktive Suche, ordnerübergreifende Suche und Thread-Ansicht, auch die beiden letzten zusammen |
| 26 | Browser | Beschriftungen auf Deutsch und Englisch |
| 27 | Browser | Keine Fehler in der Browser-Konsole, kein 404 für Dateien des Plugins, keine neuen Einträge im Fehlerlog |
| 28 | Integration | `imap_force_caps`: Nachbarn mit `\Deleted` bleiben auch bei der zweiten Bearbeitung einer Sitzung; eine Mail, die selbst `\Deleted` trägt, wird ersetzt und geht nicht verloren |
| 29 | Integration | UIDPLUS fällt während einer Sitzung weg: Abbruch mit Meldung, nichts verändert |
| 30 | Integration | Schlüsselwörter, die wie FETCH-Felder heißen (`RFC822.SIZE`, `UID`, `FLAGS`, `NIL`): Mail bleibt bearbeitbar, Schlüsselwörter bleiben |
| 31 | Integration | Betreff aus dem Dialog passt nicht mehr, fehlt oder gehört zu einer Mail mit gleicher UID in einem anderen Ordner: Abbruch, nichts verändert |
| 32 | Integration | Cookie `_uid`: Anfrage abgelehnt, weder die genannte noch die per Cookie gemeinte Mail verändert |
| 33 | Integration | POST ohne AJAX-Kennung mit gültigem Token ändert nichts (HTTP 400); POST ohne Token ergibt 403; UID mit angehängtem Leerraum ist ungültig |
| 34 | Integration | Kopfbereich mit 150 000 Zeilen oder über 4 MiB: saubere Meldung beim Laden und beim Speichern statt HTTP 500 |
| 35 | Integration | Neuer Betreff mit sehr langem Leerraum in der Mitte: saubere Meldung statt HTTP 500 |
| 36 | Integration | Zwei gleichzeitige Speicheranfragen für dieselbe Mail: eine gewinnt, es bleibt genau eine Fassung |
| 37 | Integration | Antwort auf APPEND bleibt aus: eigene Meldung, Original unverändert, nichts gelöscht |
| 38 | Integration | Zwei `Subject`-Felder: Der Dialog bekommt das letzte, das auch die Liste zeigt; `X-Original-Subject` hält dieses fest |
| 39 | Browser | Antwort auf die Ladeanfrage kommt nach einem Ordnerwechsel: kein Dialog, keine Mail verändert; nach einem Wechsel der Auswahl bleibt der Dialog an seine Mail gebunden |
| 40 | Browser | Gefälschte Nachrichten im Kanal zwischen den Fenstern bleiben ohne Wirkung; die Längenprüfung blockiert die Seite nicht |
| 41 | Unit, Integration | Rückbau nach gescheitertem Löschen: Räumt ein anderes Programm das markierte Original weg, bleibt die Kopie als einzige Fassung; bleibt die Löschmarkierung stehen, bleiben beide |
| 42 | Unit, Integration | Sehr langer Betreff der gespeicherten Mail: Laden und Speichern ohne HTTP 500, dekodiert werden höchstens 8192 Byte, `X-Original-Subject` bleibt vollständig |
| 43 | Unit, Integration | Roher 8-Bit-Betreff: Der Dialog zeigt, was die Liste zeigt; ASCII wird kodiert, wo roher Text anders gelesen würde (UTF-7, UTF-16) |
| 44 | Browser | Antwort auf das Speichern kommt nach einem Ordnerwechsel: Liste des anderen Ordners unverändert, dort keine Mail ausgewählt oder als gelesen markiert |
| 45 | Unit | Sperrdatei: Link, Link ins Leere und FIFO an ihrem Namen verändern nichts und halten nichts an; Rechte 0600; eine liegen gebliebene Datei stört nicht; eine ausgetauschte Temp-Datei wird nicht gesendet |
| 46 | Unit, Integration | UID ohne bestätigte UIDVALIDITY (Hook eines anderen Plugins spricht IMAP): Der Rückbau löscht nur, was den geschriebenen Kopf trägt; eine nie gesehene Kopie gilt nicht als entfernt |
| 47 | Unit | Kopie verschwindet vor dem Löschen des Originals: Das Original bleibt |
| 48 | Unit | Antworten des Servers: Literal und nicht verstandene Zeile ergeben „unbekannt“; Flags nur als Atome; `BAD` beim APPEND lässt den Ausgang offen; Kopf nach Verbindungsabriss; Entmarkieren nur im selben Ordner |
| 49 | Unit, Integration | Gesamtgröße der Mail: Grenze vor jedem Abruf, Angabe mit Einheit (`'1K'`, `'64M'`); was keine Größe ist, ergibt den Standard und einen Logeintrag |
| 50 | Unit, Integration | Ein anderes Programm löscht oder verschiebt das Original nach dem APPEND, oder eine zweite Bearbeitung ersetzt es zuerst: Dessen Änderung bleibt, die Kopie wird zurückgenommen, keine Erfolgsmeldung, kein Duplikat |
| 51 | Unit | Kopie mit fremden Flags (`\Deleted`) oder falschem Körper (SHA-256): zurückgenommen; die Meldung passt zum Zustand des Originals; ist das Original fort und die Kopie unbekannt, heißt es „unbekannt“ |
| 52 | Unit | Server sendet mehr Körper als angekündigt: höchstens ein Byte mehr in der Temp-Datei, Abbruch, auch wenn Roundcube den Körper zeilenweise schreibt (1.4); `flock` ohne Wirkung ergibt ein Problem mit der Temp-Datei samt Logeintrag, keine Meldung über eine laufende Bearbeitung |
| 53 | Integration | Körper endet mit einer Zeile wie eine IMAP-Antwort (`* BYE`, `* BAD`, `* n FETCH`, Befehlskennzeichen), mit und ohne LITERAL+: Die Mail wird bearbeitet oder bleibt unverändert, nie verloren oder doppelt, Nachbarn mit `\Deleted` bleiben; unter Roundcube 1.4 lehnt das Plugin bei `* BYE` ab, ohne LITERAL+ auch bei `* BAD` und beim Kennzeichen des Abrufs |
| 54 | Last | Alle Nutzer speichern im selben Augenblick, dreimal, je eine andere Mail: alle erfolgreich, mindestens 80 % laufen auf dem Server gleichzeitig |
| 55 | Last | Alle Bearbeitungen stehen gleichzeitig mitten im Ablauf (Kopie abgelegt, Original noch da) und gehen gemeinsam weiter: alle erfolgreich |
| 56 | Last | Dauerbetrieb: jeder Nutzer listet, lädt und speichert achtmal mit Pausen auf vier Mails, sodass Mails mehrfach bearbeitet werden: alle erfolgreich |
| 57 | Last | Drei Tabs je Konto speichern gleichzeitig verschiedene Mails: genau eine Bearbeitung je Konto läuft, die anderen bekommen die Meldung über eine laufende Bearbeitung, ändern nichts und gelingen beim zweiten Versuch |
| 58 | Last | Alle Nutzer in einem geteilten Ordner, jeder an eigenen Mails, erst im selben Augenblick, dann gleichzeitig mitten im Ablauf: alle erfolgreich, jedes Löschen trifft genau eine UID |
| 59 | Last | Alle Nutzer speichern dieselbe Mail im selben Augenblick: nie verloren; es bleibt eine Fassung oder es bleiben zwei, und was die Nutzer gemeldet bekommen, liegt im Ordner; eine Fassung ohne zusätzliches `\Deleted` bleibt |
| 60 | Last | Im geteilten Ordner kommt bei jedem vierten Nutzer die Kopie beschädigt an (Testkit), und alle stehen gleichzeitig mitten im Ablauf: Diese Bearbeitungen werden abgelehnt, nehmen ihre Kopie zurück und lassen ihre Mail unverändert, die übrigen gelingen; jedes Löschen und jeder Rückbau trifft genau eine UID |
| 61 | Browser | Der Dialog bleibt nach „Speichern“ gesperrt offen, bis die Antwort da ist: Kein Klick erreicht Liste, Ordner oder Suche, mehrfaches Enter sendet eine einzige Anfrage; Esc und „Abbrechen“ schließen ihn trotzdem, auch auf Handybreite; nach einem Fehler, oder wenn ein anderes Plugin die Anfrage anhält oder bei der Antwort selbst scheitert, schließt er sich von selbst, und zwar nur zur eigenen Antwort; der Fokus geht auf die neue Zeile über; „Alle“ und Löschen nach einer neuen Suche trifft nur deren Treffer |
| 62 | Browser | Auswahl nach dem Speichern: Öffnet der Nutzer eine andere Mail, während die Liste neu lädt (Threads; zweites Fenster, wenn dort die bearbeitete ausgewählt war) oder nach dem Schließen des Dialogs schon vor der Antwort (Threads), bleibt diese ausgewählt, und Löschen trifft sie statt der bearbeiteten; ist in der Thread-Ansicht nichts ausgewählt, wird es die bearbeitete (nicht hinter einem zweiten Fenster); ein Klick auf deren alte Zeile meint die neue Fassung; bei der obersten Mail eines aufgeklappten Threads trifft Löschen nur sie; eine geöffnete Mail ist danach in der neuen Fassung offen, auch wenn Roundcube die Liste wegen neuer Mails oder beim Packen des Ordners neu gezeichnet hat; eine nur angehakte, auch über das Menü „Auswahl“, wird nicht geöffnet und bleibt ungelesen, auch wenn ein anderes Programm die zweite angehakte gelöscht hat; nicht geöffnet wird sie auch, wenn sie offen war, bevor der Nutzer Häkchen geändert hat; in der flachen Liste bleibt sie samt den anderen Häkchen angehakt; in der Thread-Ansicht klappt die Liste den Thread der Mail auf und rollt zu ihr, ob geöffnet oder nur angehakt; die Liste hinter einem zweiten Fenster öffnet die bearbeitete Mail nicht, wenn dort eine andere oder keine ausgewählt war; das Kontextmenü eines fremden Plugins (`contextmenu`, nachgestellt) gilt nicht als Auswahl, auch wenn es vor der Antwort oder während des Neuladens aufgeht; zeigt die Liste keine Vorschau (Skins Larry und Classic von Roundcube 1.4, nachgestellt), bleibt die bearbeitete Mail in der Thread-Ansicht ausgewählt, auch wenn sie nur angehakt war |
| 63 | Unit, Integration | Der Server liefert eine Mail noch einmal und nennt ihr Entfernen in derselben Antwort: Ist die Kopie weg, bleibt das Original; ist das Original weg, wird die Kopie zurückgenommen; nennt jede Antwort das Entfernen anderer Mails, gelingt die Bearbeitung trotzdem |
| 64 | Browser | Kodierter Zeilenumbruch im alten Betreff: Das Feld zeigt ein Leerzeichen; Enter ohne Änderung sendet nichts, mit Änderung wird gespeichert, was im Feld steht. Leerzeichen am Rand sind zu sehen und lassen sich entfernen |
| 65 | Browser | Antwort auf die Ladeanfrage kommt, während der Nutzer schon in einem anderen Feld tippt: kein Dialog, der Text bleibt dort; ebenso in einer Auswahlliste, einem mehrzeiligen und einem frei bearbeitbaren Feld; war er schon vorher in diesem Feld oder ist er in die Mailliste, auf ein Kästchen oder in gar kein Feld gewechselt, öffnet sich der Dialog |
| 66 | Unit, Integration | Der Server nennt eine zu kleine Größe oder verweigert die Abfrage, die das aufdeckt: Abbruch statt gekürzter Kopie. Fehlt der Datei auf dem Server der Körper, endet die Anfrage mit einer Meldung statt in einer Endlosschleife. Mails mit leerem oder sehr kurzem Körper, ohne Leerzeile oder ohne Kopf bleiben bearbeitbar |
| 67 | Unit, Integration | Kopf oder Körper kommt nicht vollständig an, auch weil das Temp-Verzeichnis voll ist: Die Verbindung wird nicht weiter benutzt (nur Unit), das Original bleibt, keine Erfolgsmeldung. Hat ein anderes Programm die Kopie gerade entfernt, ist das keine Unterbrechung: Das Plugin stellt es fest, und das Original bleibt |
| 68 | Unit, Integration | PHP bricht mitten im Speichern ab (Speichergrenze): Das Original bleibt; was an Dateien liegen bleibt, räumt die nächste Bearbeitung desselben Kontos weg, Dateien anderer Konten nicht |
| 69 | Unit, Integration | Die Vorlage der Konfiguration setzt nichts; eine Option aus der Datei des Plugins geht der Hauptkonfiguration vor |
| 70 | Unit | Vergleich des Körpers ohne Temp-Datei; kein Abruf des Körpers ohne den Schreibfilter; Antwort mit einem Text ohne schließendes Anführungszeichen; Rechte, die sich nicht lesen lassen; Größe kleiner als der Kopf; vom Server abgelehntes Löschen; Link am Namen der Temp-Datei; entfernte, alte und fremde Sperrdatei; unlesbares Eingangsdatum; andere Mail unter der UID des Originals; Kopfzeilen bis 998 Byte; kein zweites `X-Original-Subject` |
| 71 | Integration | `use_secure_urls`: Das Token in der Adresse ersetzt das Request-Token nicht, ein falsches oder fehlendes wird abgelehnt; Felder statt Texte in der Anfrage (`_uid[]`) ergeben eine saubere Meldung |
| 72 | Browser | Bleiben beide Fassungen, zeigt die Liste beide; die vorgemerkte Auswahl gilt nur in ihrem Ordner und ihrer Ansicht; Ordnernamen mit Sonderzeichen öffnen keinen Dialog für die Mail eines anderen Ordners |

### Lasttests

`make test-load` (oder `LOAD=1 ./run-tests.sh`) startet die Umgebung zusätzlich
mit `tests/docker/compose.load.yml` und führt `tests/load` aus. 100 Konten
arbeiten gleichzeitig über Roundcubes HTTP-Schnittstelle, so wie der Dialog es
tut: Betreff laden, speichern. Die Zahl stellt `LOAD_USERS` ein. Jedes Konto
hat eine eigene Roundcube-Sitzung und eine eigene IMAP-Verbindung für die
Prüfungen. Browser laufen dabei keine.

Die Umgebung weicht an drei Stellen von der der übrigen Tests ab, und nur in
diesen Läufen:

- PostgreSQL 17.12 statt SQLite für Roundcubes Datenbank, in der auch die
  Sitzungen liegen. Mit SQLite antwortete Roundcube 1.4.15 bei 100
  gleichzeitigen Anfragen mit `database is locked` (396 Einträge im
  Fehlerlog, keiner vom Plugin). Roundcube 1.6.21 und 1.7.6 schalten SQLite in
  den WAL-Modus und kamen damit durch.
- Apache hält 120 Prozesse vor (`tests/docker/roundcube/load/mpm_prefork.conf`).
  Die Images starten mit 5, und Apache legt nur schrittweise nach; eine Welle
  von 100 Anfragen stand sonst großteils in der Warteschlange (unter 1.4.15
  höchstens 18 gleichzeitig auf dem Server).
- Dovecot bekommt einen Namensraum `Public/`, in dem jedes Konto Ordner
  anlegen und alles tun darf, was das Plugin braucht
  (`tests/docker/dovecot/public.conf`).

Der Test-Client öffnet für jede Anfrage eine neue Verbindung. Apache schließt
eine ungenutzte Verbindung nach 5 s; eine Anfrage, die in genau diesem
Augenblick gesendet wird, bleibt ohne Antwort, und `requests` wiederholt ein
POST nicht von selbst. Im ersten Probelauf ging so eine von 200 Anfragen
verloren, ohne Apache zu erreichen.

Was „gleichzeitig“ heißt, liest die Suite nicht am Client ab. Das Testkit
schreibt für jede Anfrage des Plugins Beginn und Ende mit
(`<konto>.timeline.jsonl`), und die Tests zählen daraus, wie viele Anfragen
auf dem Server zur selben Zeit liefen. Wo es darauf ankommt, hält ein Tor jede
Anfrage direkt nach ihrem APPEND an (Testkit-Option `wait_at_gate`), bis alle
da sind: Kopie abgelegt, Original noch nicht gelöscht, Temp-Datei und Sperre
vorhanden. Erst dann gehen alle weiter.

Nach jedem Szenario wird jedes Postfach über IMAP geprüft: jede Mail genau
einmal, mit dem Betreff ihrer letzten Bearbeitung, Körper, übrige Kopfzeilen,
Flags und INTERNALDATE wie vorher, jeder Nachbar mit `\Deleted` noch da, sonst
nichts. Der Bestand wird auch dann geprüft, wenn Bearbeitungen scheitern oder
ohne Antwort bleiben. Ein roter Lauf sagt deshalb beides: welche
Bearbeitungen scheiterten und ob jede Mail noch da ist; eine fehlende UID
heißt verlorene Mail, eine unerwartete heißt liegengebliebene Kopie. Dazu gilt
wie bei allen Tests: kein Eintrag im Fehlerlog von Roundcube, keine Temp- und
keine Sperrdatei übrig. `run-tests.sh` durchsucht danach die Ausgabe von
Dovecot, Apache und PostgreSQL nach Fehlern, Warnungen, Abstürzen,
erschöpften Grenzen und vollem Datenträger; ein gesunder Lauf schreibt dort
nichts davon.

Fall 60 lässt Bearbeitungen absichtlich scheitern, mitten unter denen, die
gelingen: Für jeden vierten Nutzer hängt das Testkit der Kopie ein Byte an
(Host `rc-sim`). Das Plugin findet die Kopie falsch, nimmt sie zurück und
behält das Original, während die anderen im selben Ordner ihr Original
löschen.

Gemessen am 29.11.2026 mit 100 Nutzern, alle Container auf einem
Arbeitsplatzrechner (12 Kerne, 62 GB RAM), auf dem zur selben Zeit anderes
lief; die Zeiten sind Anhaltswerte. Alle drei Läufe grün, je 9 Tests in 85 bis
87 s:

| | Roundcube 1.7.6 | 1.6.21 | 1.4.15 |
|---|---|---|---|
| 100 Konten anlegen und anmelden | 2,9 s | 3,0 s | 2,8 s |
| Fall 54: von 100 Bearbeitungen einer Welle gleichzeitig auf dem Server | 100 | 100 | 100 |
| Fall 54: Dauer einer Bearbeitung, Median / 95 % / längste | 0,65 / 1,02 / 1,07 s | 0,67 / 1,02 / 1,10 s | 0,60 / 0,98 / 1,07 s |
| Fall 56: 800 Bearbeitungen in | 21,7 s | 22,0 s | 21,3 s |
| Fall 56: höchstens gleichzeitig auf dem Server | 80 | 80 | 74 |
| Fall 56: Median / 95 % / längste | 0,87 / 0,93 / 0,98 s | 0,87 / 0,94 / 1,01 s | 0,85 / 0,92 / 1,01 s |
| Fall 57: je Konto durchgelassen / abgelehnt und im zweiten Versuch gelungen | 100 / 200 | 100 / 200 | 100 / 200 |
| Fall 58, geteilter Ordner: Median / 95 % / längste | 2,59 / 3,14 / 3,15 s | 3,03 / 3,49 / 3,54 s | 2,45 / 3,11 / 3,15 s |
| Fall 59, dieselbe Mail, fünf Durchgänge: eine Fassung / zwei Fassungen | 4 / 1 | 5 / 0 | 5 / 0 |
| Fall 60: abgelehnt und zurückgenommen / gelungen | 25 / 75 | 25 / 75 | 25 / 75 |

Im geteilten Ordner dauert eine Bearbeitung etwa viermal so lang wie im
eigenen Postfach: 100 Verbindungen schreiben in denselben Ordner und warten
auf dessen Sperre. Im Fall 59 gewinnt die Bearbeitung, die das Original
zuerst ersetzt; von den übrigen 99 finden fast alle die Mail nicht mehr vor
(`errornotfound`), einzelne nehmen ihre Kopie zurück (`errorchanged`) oder
können das Original nicht mehr lesen (`errorfetch`). Über alle
protokollierten Läufe dieses Tages blieben in 10 von 95 Durchgängen zwei
Fassungen, in den übrigen eine; verloren ging die Mail in keinem.

Gegenproben vom 29.11.2026, je auf einer Kopie des Arbeitsbaums mit einem
absichtlichen Fehler; die Suite erkannte alle:

- Sperre je Konto ohne Wirkung: Fall 57 scheitert, mehr als eine Bearbeitung
  je Konto kommt durch.
- Löschen ohne UID (ein `EXPUNGE` für den ganzen Ordner): In 100 von 100
  Postfächern fehlt der Nachbar mit `\Deleted`.
- Eine Temp-Datei für alle Anfragen: Körper weichen ab.
- Ergebnis der Kopieprüfung ignoriert: Fall 60 scheitert, die beschädigte
  Kopie hat das Original ersetzt (Körper weicht ab), und der erwartete
  Logeintrag fehlt.
- Rückbau der Kopie ausgelassen: Fall 60 scheitert an den liegengebliebenen
  Kopien (unerwartete UIDs, keine fehlende).
- Ein Nutzer, dessen drei Bearbeitungen im Fall 54 scheitern: Der Lauf meldet
  „3 of 300 edits failed“ und dazu, dass der Bestand vollständig ist.

#### Volltextsuche und geteilte Ordner

Das Dovecot-Image bringt eine Volltextsuche mit (`fts-flatcurve`,
`fts_autoindex = yes`). Jede abgelegte Mail wird sofort indexiert, und was
gelöscht wird, trägt die IMAP-Verbindung, die den Ordner gerade abgleicht,
selbst aus dem Index aus. In einem Ordner, den sich Konten teilen, ist das ein
Index mit einer Schreibsperre für alle.

`tests/docker/dovecot/common.conf` schaltet die Volltextsuche ab; sie gehört
nicht zum Prüfling. Bis zum 29.11.2026 wirkte das nicht: Dovecot liest die
Dateien in `conf.d` in der Reihenfolge ihrer Namen, die Datei war als `90-…`
eingehängt und wurde vor der `fts.conf` des Images gelesen. Alle Tests liefen
bis dahin mit Volltextsuche. Seitdem sind die Dateien der Tests als `zz-…`
eingehängt, und `run-tests.sh` bricht ab, wenn `doveconf -n` in einer der drei
Instanzen nicht `fts = no` und `fts_flatcurve = no` zeigt. Vorher und nachher
verglichen, unterscheidet sich die wirksame Konfiguration nur in diesen beiden
Zeilen.

Gemessen am 29.11.2026 mit Roundcube 1.7.6 und 100 Nutzern, jeweils mit
eingeschalteter Volltextsuche:

- Eigene Postfächer: unauffällig. Die Fälle 54 bis 57 waren in allen Läufen
  grün. Auch mit Mails von 156 KiB brauchten 100 gleichzeitige Bearbeitungen
  nach der Freigabe des Tors 0,4 bis 1,5 s, und Dovecot meldete nichts.
- Geteilter Ordner, Mails der Suite (bis 40 KiB): Fall 58 brauchte im Median
  6,0 bis 15,1 s statt 2,6 s. Fall 60 scheiterte in einem von fünf Läufen: 62
  von 100 Bearbeitungen konnten ihren letzten Schritt nicht bestätigen.
- Geteilter Ordner, Mails von 156 KiB (eigenes Probeskript, Ablauf wie Fall
  60): 90 von 100 Bearbeitungen konnten ihren letzten Schritt nicht
  bestätigen; fertig waren die Anfragen im Median 182 s nach der Freigabe,
  die letzte nach 306 s. Mit 485 KiB: 93 von 100, im Median nach 60 s; dabei
  ging zusätzlich dem Indexer der Speicher aus.

Dovecot meldete dabei `fts-flatcurve: DB (RW, current.…) was locked for over
60 seconds`, `Locking transaction log file … took 61 seconds` und `Timeout
(180s) while waiting for lock for transaction log file`. Roundcube wartet in
der Voreinstellung 60 s auf eine Antwort des Servers (`imap_timeout = 0`, PHP
`default_socket_timeout = 60`). Das Plugin meldete dann `erroruncertain` (das
Löschen des Originals ließ sich nicht bestätigen, die neue Fassung bleibt)
oder `errorbothexist` (die beschädigte Kopie ließ sich nicht bestätigt
entfernen). In den beiden Messungen mit größeren Mails wurde der Ordner
danach vollständig gelesen: Keine Mail fehlte, alle 100 Nachbarn mit
`\Deleted` waren da. Bei 47 und bei 70 von 100 Nutzern lag neben der neuen
Fassung noch das Original, zum Löschen markiert.

Ohne Volltextsuche dieselbe Welle mit Mails von 485 KiB: 0,1 bis 0,7 s, keine
Meldung von Dovecot.

Ein längeres `imap_timeout` in Roundcube hilft nicht. Gemessen am 29.11.2026
mit Mails von 156 KiB, sonst wie oben, je in frischer Umgebung:

| `imap_timeout` | gelungen | fertig nach der Freigabe (Median / längste) |
|---|---|---|
| 0 (also 60 s) | 0 von 100 | 60 s / 182 s |
| 120 s | 0 von 100 | 487 s / 490 s |
| 300 s | 3 von 100 | 67 Anfragen ohne Antwort nach 600 s |

Mit 0 und 120 s meldete das Plugin 75-mal `erroruncertain` und 25-mal
`errorbothexist` (die 25 beschädigten Kopien). Mit 300 s wartete Roundcube,
bis Dovecot selbst aufgab (`Timeout (180s) while waiting for lock for
transaction log file`); das Plugin konnte dann das Original nicht löschen
und die Löschmarkierung nicht zurücknehmen (je 71 Einträge im Fehlerlog). Die
600 s sind die Grenze des Testclients; Roundcube hat die Anfragen danach zu
Ende geführt, der Bestand ist danach gelesen. In allen drei Läufen fehlte
keine Mail, alle 100 Nachbarn waren da. Neben der neuen Fassung lag das
Original, zum Löschen markiert, bei 73 und 71 Nutzern, im Lauf mit 300 s bei
mindestens 68. Die erste Messung mit 156 KiB oben (Median 182 s) und die
Wiederholung mit dem Standardwert (Median 60 s) zeigen, wie stark die Zeiten
von Lauf zu Lauf schwanken; das Ergebnis, kaum eine Bearbeitung gelingt, war
dasselbe.

#### Ordner anlegen im geteilten Namensraum

Die Fälle 58 bis 60 legen ihren Ordner unter `Public/` an, bevor die 100
Konten dort Mails einliefern. Am 29.11.2026 scheiterte Fall 60 einmal schon
dabei: 36 der 100 Einlieferungen des Tests lehnte Dovecot ab, und es meldete
`Corrupted mailbox list index /srv/vmail/_public/dovecot.list.index:
duplicate GUID …`. Roundcube und das Plugin waren nicht beteiligt.

Nachgestellt mit einem eigenen Probeskript (Ordner anlegen, dann 100 Konten
gleichzeitig `APPEND`, je 60 Runden, Dovecot 2.4.5): Der Fehler entsteht,
wenn sich ein anderer Prozess frisch anmeldet und `LIST` schickt, während der
Ordner angelegt wird. Er findet den neuen Ordner im Dateisystem, aber noch
nicht im gemeinsamen Ordnerindex, trägt ihn ein, und der Index hält den
Ordner danach zweimal. Dovecot baut den Index neu auf; in der Zwischenzeit
scheitern Befehle, unter dichter Last stürzten auch IMAP-Prozesse ab
(`Panic`). Genau das tat der Healthcheck der Dovecot-Container alle 2 s. Er
öffnet seitdem nur noch die INBOX (`SELECT INBOX`, `NOOP`).

| Gleichzeitig zum Anlegen | Ergebnis |
|---|---|
| frische Anmeldungen mit `LIST` (wie der alte Healthcheck) | Fehler in Runde 3 |
| frische Anmeldungen mit `SELECT INBOX` (7302 in 60 Runden) | keine Meldung von Dovecot |
| eine offene Verbindung mit `LIST` (5977 in 60 Runden) | keine Meldung |
| nichts, neuer Healthcheck | keine Meldung |

Das Plugin legt keine Ordner an. Wer auf einem Server mit geteiltem
Maildir-Namensraum Ordner anlegen lässt, während sich andere anmelden, kann
diesen Fehler von Dovecot aber auch im Betrieb sehen.

Was die Suite nicht zeigt: mehrere Webserver ohne gemeinsames
Temp-Verzeichnis, andere IMAP-Server als Dovecot 2.4.5, Server mit
Volltextsuche (dazu nur die Messungen oben), andere Datenbanken als
PostgreSQL, echte Browser. Sie läuft weder mit `make test-all` noch im
Workflow `Tests`.

### Mit laufender Umgebung entwickeln

Die Umgebung kann laufen bleiben, während man am Plugin arbeitet. Das
Repository ist per Bind-Mount eingehängt, Änderungen wirken sofort.

```bash
export RC_TAG=1.7.7-apache MESSAGES_CACHE=0
docker compose -p es-dev -f tests/docker/compose.yml up -d --wait dovecot dovecot-nouidplus dovecot-quota roundcube
docker compose -p es-dev -f tests/docker/compose.yml run --rm --no-deps runner python3 -m pytest integration/test_20_failures.py -q
docker compose -p es-dev -f tests/docker/compose.yml --profile unit --profile runner down -v
```

Für eine andere Roundcube-Version gehört zu `RC_TAG` die passende Stufe des
Dockerfiles: `RC_TAG=1.6.22-apache RC_STAGE=rc1622` oder
`RC_TAG=1.4.15-apache RC_STAGE=rc1415`. `run-tests.sh` setzt beides selbst.
Ohne `RC_STAGE` baut Compose ein fehlendes Image aus der Stufe für 1.7.7 und
benennt es nach `RC_TAG`; `test_00_environment.py` scheitert dann an der
laufenden Version.

### IMAP-Verkehr mitschneiden

In der laufenden Umgebung schaltet dieser Befehl das IMAP-Protokoll von
Roundcube ein:

```bash
docker compose -p es-dev -f tests/docker/compose.yml exec -T roundcube \
  sh -c 'printf "%s\n" "\$config[\"imap_debug\"] = true;" >> /var/www/html/config/config.inc.php'
```

Das Protokoll landet in `/var/roundcube/logs/imap.log`. Eigene Dateien in
diesem Verzeichnis nur als `www-data` anlegen (`exec -u www-data`). Gehört eine
Logdatei root, kann Roundcube nicht hineinschreiben. Die PHP-Warnungen im
`errors.log` lassen dann die Tests scheitern.

### Versionen und Fallen

Die Basis-Images werden per Digest bezogen. `tests/docker/phpunit/composer.lock`
fixiert die PHPUnit-Abhängigkeiten über die Commit-Referenz jedes Pakets; eine
Inhalts-Prüfsumme (`shasum`) trägt Composer für Archive von GitHub nicht ein,
das Feld ist bei allen Paketen leer. Dasselbe gilt für
`tests/docker/phpunit/php74/composer.lock` mit PHPUnit 9.6 für die Stufe
unter PHP 7.4. `tests/docker/runner/requirements.txt`
fixiert Python einschließlich aller Paket-Hashes. Die Datei wird bei Bedarf mit
`pip-compile --generate-hashes` aus `requirements.in` erneuert. Auch die Archive
von Chromium und FFmpeg werden beim Download per SHA-256 geprüft. APT verwendet
den Debian-Snapshot vom 23.11.2026 (`debian.sources`). Dependabot überwacht die
Docker-, Composer-, Python- und GitHub-Actions-Manifeste; für das
Roundcube-Image nur Patch-Updates, weil die drei Stufen bewusst die Reihen
1.4, 1.6 und 1.7 testen. Auch ein Patch-Update bleibt rot, bis `RC_TAG` in
`Makefile`, `run-tests.sh` und `.github/workflows/tests.yml` nachgezogen ist.
Für das PostgreSQL-Image der Lasttests schlägt es keine neue Hauptversion vor.
Für die PHP-Images der Unit-Tests schlägt Dependabot keinen Wechsel der Reihe
vor, weil die Stufen bewusst PHP 8.4, 8.1 und 7.4 testen; kein Test prüft dort
die laufende PHP-Version, `tests/unit/run.sh` gibt sie nur aus. Auch für
Playwright schlägt Dependabot keinen Wechsel der Reihe vor: Das Dockerfile des
Runners legt Chromium und FFmpeg von Hand in der Revision ab, die zur
Playwright-Version gehört (Adresse, Prüfsumme, Verzeichnis), und diese Zeilen
zieht Dependabot nicht mit. Wer Playwright hebt, liest die Revision aus
`browsers.json` des mitgelieferten Treibers und zieht das Dockerfile nach;
1.65.2 braucht zusätzlich `libatomic1`. Auch ein Patch-Update kann eine neue
Revision bringen, dann bleibt der Vorschlag rot.
`test_00_environment.py` prüft die laufende Roundcube-Version, PHP nur auf die
Reihe: 7.4 unter Roundcube 1.4, sonst die Hauptversion 8. Gemessen am
23.11.2026, die Zeilen zu Roundcube 1.4.15 und PHP 7.4, zu den Images
1.7.7 und 1.6.22 und zum Runner am 29.11.2026:

| Teil | Versionen |
|---|---|
| Roundcube-Images `1.7.7-apache` und `1.6.22-apache` | PHP 8.4.28, PCRE 10.44, `pcre.jit=1` |
| Roundcube-Stufe `1.4.15-apache` (Image `1.4.13-apache` mit dem Archiv von 1.4.15) | PHP 7.4.27, PCRE 10.35, `pcre.jit=1`, Debian 11 |
| PHPUnit-Images | PHP 8.4.28 mit PCRE 10.44 und PHP 8.1.34 mit PCRE 10.39, beide PHPUnit 10.5.67; PHP 7.4.33 mit PCRE 10.35 und PHPUnit 9.6.39 |
| IMAP-Server | Dovecot 2.4.5 |
| Datenbank der Lasttests (`postgres:17-alpine`, gemessen am 29.11.2026) | PostgreSQL 17.12 |
| Runner | Python 3.15.2, pytest 9.2.0, requests 2.34.2, Playwright 1.64.1 mit Chromium 156.0.8078.4 |

Für Roundcube 1.4.15 gibt es kein offizielles Docker-Image; das letzte der
Reihe ist `1.4.13-apache` vom 06.02.2022. Die Stufe `rc1415` in
`tests/docker/roundcube/Dockerfile` ersetzt dessen Roundcube durch das Archiv
`roundcubemail-1.4.15-complete.tar.gz` von der Release-Seite des Projekts und
entpackt es, wie es das offizielle Dockerfile tut. Der SHA-256 im Dockerfile
ist der des Archivs, dessen Signatur am 29.11.2026 geprüft wurde: gültig,
vom 16.10.2023, Schlüssel der Roundcube-Entwickler mit dem Fingerabdruck
`F3E4 C04B B3DB 5D42 15C4 5F7F 5AB2 BAA1 41C4 F7D5` (von
`roundcube.net/download/pubkey.asc`). Das Image 1.4.13 und sein Debian 11
bekommen keine Updates mehr; die Stufe läuft wie alle anderen nur im
internen Netz der Tests.

Was unter Roundcube 1.4 anders ist und die Tests berücksichtigen:

- AJAX-Antworten kommen als `text/plain`, ab 1.6 als `application/json`
  (`tests/pylib/esrc.py`).
- Auf die Frage nach dem Foto eines Absenders ohne Foto antwortet 1.4.15 mit
  `404 Photo not found`, 1.6.21 und 1.7.6 mit 204. Chromium meldet den Status
  in der Konsole; genau diese Meldung lassen die Browsertests unter 1.4 zu
  (`tests/pylib/esui.py`).
- Der Server steht in `default_host` und `default_port`, ab 1.6 in `imap_host`
  (`tests/docker/roundcube/config/edit_subject_tests.php`).
- Roundcube 1.4.15 liest einen Mailkörper zeilenweise und prüft nach dem
  Literal dessen letzte Zeile gegen das Kennzeichen seines Befehls und gegen
  `* BYE` und `* BAD` (`rcube_imap_generic::handlePartBody`); 1.6.21 und
  1.7.6 lesen in Stücken von 1 MB und sehen sich die Daten nicht an. Was das
  für eine Bearbeitung heißt, prüft Fall 53.
- Der Einstiegspunkt des Images 1.4.13 führt beim Start `bin/initdb.sh` und
  `bin/updatedb.sh` als root aus, und beide laden unter 1.4.15 die Plugins.
  Schreibt PHP dabei eine Meldung, gehört `errors.log` danach root, und
  Roundcube kann nicht mehr hineinschreiben (gemessen mit einer Warnung zur
  Signatur von `filter()`, die PHP 7.4 bei jedem Laden ausgab).

PHPUnit 10 verlangt PHP 8.1. Unter PHP 7.4 läuft deshalb PHPUnit 9.6 mit
eigener Konfiguration (`tests/unit/phpunit9.xml`). PHPUnit 9 kennt keine
Attribute: Jeder Datenlieferant steht in den Unit-Tests zweimal, als Attribut
für PHPUnit 10 und als Annotation `@dataProvider` für PHPUnit 9. Die
Syntaxprüfung in `tests/unit/run.sh` scheitert auch an Meldungen, die PHP beim
Übersetzen einer Datei ausgibt.

Ohne PCRE-JIT über HTTP messen: Apache liest eine neue Datei unter
`conf.d` mit `apachectl graceful` ein, ohne den Container neu zu starten.
Rückgängig macht es das Löschen der Datei und ein weiteres `graceful`.

```bash
docker compose -p es-dev -f tests/docker/compose.yml exec -T roundcube \
  sh -c 'printf "pcre.jit=0\n" > /usr/local/etc/php/conf.d/zz-pcre-nojit.ini && apachectl graceful'
```

Mit `messages_cache` kann Roundcube 1.7.6 selbst einen Eintrag ins Fehlerlog
schreiben: `DB Error: [19] UNIQUE constraint failed: cache_messages…`. Nach dem
Bearbeiten aus der geöffneten Mail lädt der Browser die Seite der neuen
Fassung, und diese Seite schickt zwei weitere Anfragen für dieselbe Mail
(Vorschaubild eines Anhangs, Seitennavigation). Alle drei legen am Ende den
Cache-Eintrag an; `rcube_db::insert_or_update()` ist mit SQLite ein UPDATE mit
nachfolgendem INSERT, und von zwei Anfragen ohne Treffer scheitert die zweite
am Schlüssel. Gesehen am 29.11.2026 in einem von 34 Durchgängen des Tests
`test_edit_from_the_opened_message`; alle Tests des Laufs waren bestanden.
`tests/conftest.py` wertet genau diesen Eintrag im Lauf mit `messages_cache`
nicht als Fehler, jeden anderen Eintrag weiterhin.

`requests` legt Cookies für einen Hostnamen ohne Punkt wie `rc` unter
`rc.local` ab. Ein von Hand mit `domain="rc"` gesetztes Cookie wird deshalb
nicht gesendet. Wer einen Test mit eigenen Cookies schreibt, prüft den
gesendeten Kopf (`response.request.headers["Cookie"]`).

## Stil

- Code und Kommentare auf Englisch, im Stil der Roundcube-Kern-Plugins
  (`markasjunk`, `archive`, `zipdownload`).
- Texte für Nutzer immer in `localization/de_DE.inc` und `localization/en_US.inc`.
- Dokumentation auf Deutsch.
- Commit-Nachrichten auf Deutsch: kurze Betreffzeile, im Text der Grund.
- Tests nicht abschwächen, um sie grün zu bekommen. Verlangt ein Test etwas
  Falsches, die Änderung im Pull Request begründen.

## Showcase

`docs/showcase.html` baut `edit_subject_header::sanitize()` und
`edit_subject_header::subject_field()` in JavaScript nach und zeigt eine
mitgeschnittene IMAP-Befehlsfolge. Wer etwas in `lib/` oder das Verhalten des
Dialogs in `edit_subject.js` ändert, zieht die Seite nach.

## Pull Requests

- ein Thema pro Pull Request
- `make test-all` grün
- Eintrag in `CHANGELOG.md` unter „Unveröffentlicht“

## Release

1. In `CHANGELOG.md` den Abschnitt „Unveröffentlicht“ in die neue Version
   umbenennen, das Datum setzen und die Links am Ende ergänzen.
2. Committen, einen Tag ohne „v“ setzen und beides pushen:

   ```bash
   git tag -a 1.1.0 -m "edit_subject 1.1.0"
   git push origin main 1.1.0
   ```

3. Der Workflow `Release` führt die Tests aus und baut ZIP und `.sha256` dreimal
   bytegleich aus dem getaggten Commit. Ein separater, nur mit `contents: read`,
   `id-token: write` und `attestations: write` ausgestatteter Job vergleicht den
   SHA-256 und erzeugt mit `actions/attest` die SLSA-Build-Provenance. Erst danach
   veröffentlicht ein letzter Job nach erneutem Bytevergleich genau diese Dateien
   mit dem Abschnitt aus `CHANGELOG.md` als Text. Ein Fehler vor der Attestierung
   oder dabei verhindert die Veröffentlichung.

Lokal baut `./release.sh 1.1.0` dasselbe ZIP nach `dist/`, Byte für Byte:
Es hängt nur vom Commit ab (gemessen am 22.11.2026 mit Git 2.43.0 über vier
Kombinationen aus Zeitzone, umask und Dateisystem). Der Tag muss dafür auf
HEAD zeigen. Die `.sha256`-Datei des Releases lässt sich so nachrechnen.

`release.sh` baut nur aus gewöhnlichen Dateien: Liegt unter der Positivliste
ein symbolischer Link, bricht es ab. Nach dem Bauen vergleicht es jede Datei
im ZIP Byte für Byte mit dem Commit, und es arbeitet ohne Ersatz-Objekte
(`refs/replace`).
