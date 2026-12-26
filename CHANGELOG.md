# Changelog

Alle nennenswerten Änderungen an diesem Projekt stehen in dieser Datei.
Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
die Versionsnummern folgen [Semantic Versioning](https://semver.org/lang/de/).

## [Unveröffentlicht]

## [1.0.5] – 2026-12-26

Korrekturen aus dem vierten Sicherheitsaudit vom 25.12.2026, dazu Lasttests und
neuere Versionen in der Testumgebung.

Nach der Aktualisierung offene Roundcube-Fenster neu laden. Bis dahin arbeiten
sie mit dem alten Skript, und die ersten vier Punkte unter „Sicherheit“ wirken
dort nicht.

Wer mit Composer aktualisiert: Composer 2.11.3 bricht dabei unter Roundcube 1.6
und 1.7 ab, und die alte Version bleibt liegen. Laut Composer ist der Fehler in
2.11.4 behoben. Mehr dazu steht im README unter „Composer“ und „Aktualisieren“.

### Sicherheit

- Der Dialog bleibt offen, bis gespeichert ist. Bisher schloss er sich sofort.
  Wer neu suchte oder den Ordner wechselte, während eine große Mail noch
  gespeichert wurde, konnte danach mit „Alle auswählen“ und Löschen auch Mails
  treffen, die nicht zu sehen waren: Roundcube schreibt am Ende der Anfrage die
  Sitzung zurück und damit die Trefferliste der alten Suche. Der Schutz, den
  der Eintrag zu 1.0.3 nennt (späte Antworten sind auch an die Suche gebunden),
  griff bei einer neuen Suche nur, solange die Anmeldung noch nie gesucht
  hatte, und galt nie für die Sitzung auf dem Server. Ein zweites Fenster
  schützt auch der offene Dialog nicht, und wer ihn mit Esc oder „Abbrechen“
  schließt, solange gespeichert wird, hat den Schutz ebenfalls nicht; das steht
  im README unter „Bedienung“ und „Nebenwirkungen“.
- Öffnet der Nutzer nach dem Speichern eine andere Mail, während die Liste neu
  lädt (Thread-Ansicht; beim Bearbeiten in einem zweiten Fenster, wenn in der
  Liste die bearbeitete Mail ausgewählt war), bleibt diese ausgewählt. Bisher
  sprang die Auswahl auf die bearbeitete Mail zurück, und „Entf“ löschte die.
- Wer in der Thread-Ansicht die oberste Mail eines aufgeklappten Threads öffnet
  und bearbeitet, hat danach wieder nur diese Mail ausgewählt. Bisher war der
  Thread nach dem Neuladen zugeklappt; Löschen, Verschieben und Markieren trafen
  dann alle seine Mails, im Papierkorb endgültig und ohne Rückfrage.
- Wer in ein anderes Feld geht, etwa in die Suche, bevor der Dialog geladen
  ist, bekommt ihn nicht mehr. Bisher landete der getippte Text im Dialog, und
  Enter speicherte ihn als Betreff.
- Zeigt der Server eine Mail noch und meldet in derselben Antwort, dass sie
  entfernt wurde, gilt sie als entfernt. Bisher überging das Plugin die Meldung:
  Hatte ein anderes Programm das Original gerade verschoben, lagen danach zwei
  Fassungen vor; hatte es die neue Fassung gerade entfernt, löschte das Plugin
  trotzdem das Original, und die Mail war weg. Gemessen mit Dovecot 2.4.5 und
  Roundcube 1.7.7: Verschob ein anderes Programm eine Mail von 10 MiB zu einem
  zufälligen Zeitpunkt der Bearbeitung, blieben in 39 von 200 Durchgängen zwei
  Fassungen, jetzt in 13 von 200. Den Rest erklärt die Dauer des Verschiebens
  selbst, siehe README. Entfernt das andere Programm die neue Fassung genau
  dann, wenn das Plugin das Original löscht, ist die Mail weiterhin weg; das
  Plugin meldet, dass sie fehlt oder dass sich das Ergebnis nicht prüfen ließ.
- Nennt der Server eine zu kleine Größe, fehlte der neuen Fassung das Ende, und
  das Plugin meldete Erfolg. Bei Dovecot steht die Größe im Dateinamen des
  Maildir und kann nach einer fehlerhaften Migration falsch sein. Das Plugin
  lässt den Server die Mail jetzt vorher ganz lesen und bricht ab, wenn der
  Körper nicht zur Größe passt.
- Hört das Lesen mitten in Kopf oder Körper einer Mail auf, schließt das Plugin
  die Verbindung. Bisher konnte der Rest der Mail als Antwort auf den nächsten
  Befehl gelten. Dazu kommt es, wenn der Server länger schweigt, als Roundcube
  wartet (Roundcube 1.6 und 1.7), oder wenn das Temp-Verzeichnis voll ist.
  Geschieht das beim Prüfen der neuen Fassung, bleiben jetzt beide Fassungen im
  Ordner, und das Plugin meldet das.
- Bricht PHP eine Bearbeitung am Speicher- oder Zeitlimit ab, löscht die nächste
  Bearbeitung im selben Konto, was im Temp-Verzeichnis liegen blieb. Die
  Einträge zu 1.0.2 und 1.0.3 im CHANGELOG sagen dazu mehr zu, als diese
  Versionen halten:
  Unter Roundcube 1.6 und 1.7 konnten Temp-Datei und Sperrdatei nach einem
  solchen Abbruch liegen bleiben, und über wiederholte Abbrüche ließ sich das
  Temp-Verzeichnis weiter füllen. Temp-Dateien von 1.0.4 und älter löscht
  weiterhin erst Roundcube nach `temp_dir_ttl`; ihr Name nennt das Konto nicht.

### Hinzugefügt

- Testfälle 61 bis 72 zu diesen Korrekturen und zu 20 Prüfungen des Plugins,
  deren Fehlen bis dahin kein Test bemerkt hätte.
- Lasttests mit 100 gleichzeitigen Nutzern (`make test-load`, Testfälle 54
  bis 60): Speichern im selben Augenblick, Dauerbetrieb, mehrere Tabs je
  Konto, ein geteilter Ordner, dieselbe Mail für alle, gescheiterte
  Bearbeitungen mitten unter gelungenen. Wie viele Anfragen auf dem Server
  gleichzeitig liefen, schreibt das Testkit mit; ein Tor hält alle
  Bearbeitungen mitten im Ablauf an. Der Bestand der Postfächer wird auch
  nach gescheiterten Bearbeitungen geprüft. Die Lastumgebung nutzt
  PostgreSQL, hält 120 Apache-Prozesse vor und hat einen Namensraum, den sich
  alle Konten teilen.

### Geändert

- Tests: Die Läufe für die Reihen 1.7 und 1.6, auch die Lasttests, nutzen
  Roundcube 1.7.7 und 1.6.22 statt 1.7.6 und 1.6.21, beide am 23.11.2026 als
  Sicherheitsupdates erschienen. Die Stufen im Dockerfile heißen jetzt `rc177` und `rc1622`, die
  Images sind per Digest festgelegt. Am Plugin ändert sich nichts.
- Tests: Der Runner nutzt Python 3.15 statt 3.12, pytest 9.2.0 statt 9.0.3
  und requests 2.34.2 statt 2.33.0; das PHP-8.4-Image der Unit-Tests ist auf
  einen neueren Build desselben Releases festgelegt (weiter PHP 8.4.28).
  Das Composer-Image, mit dem PHPUnit installiert wird, ist auf Composer
  2.11.3 statt 2.11.2 festgelegt; die installierten Pakete sind unverändert.
  Übernommen aus den Vorschlägen von Dependabot.
- README: Bei gleichzeitiger Bearbeitung derselben Mail in einem geteilten
  Ordner kann die zweite von zwei verbleibenden Fassungen die Löschmarkierung
  tragen, die die erste Bearbeitung dem Original gesetzt hatte. Gefunden mit
  den Lasttests.
- README: Führt der Server zu einem freigegebenen Ordner einen Volltextindex,
  können gleichzeitige Bearbeitungen vieler Nutzer dort länger auf den Server
  warten als Roundcube; das Plugin meldet dann einen unsicheren Ausgang und
  entfernt nichts weiter. Gemessen mit Dovecot 2.4.5 und `fts-flatcurve`,
  gefunden mit den Lasttests.
- README: Warnung vor Citadel. Der Server meldet UIDPLUS, `UID EXPUNGE`
  entfernt dort aber alle als gelöscht markierten Mails des Ordners. Gelesen
  im Quelltext von Citadel, nicht gemessen.
- Bleiben beide Fassungen oder lässt sich am Ende nicht prüfen, ob das Original
  weg ist, sagt die Meldung jetzt dazu, dass eine Fassung zum Löschen markiert
  sein kann und verschwindet, sobald der Ordner gepackt wird. Wer dann die
  andere löscht, verliert beide; bisher stand davon nichts in der Meldung.
- README: neuer Abschnitt „Aktualisieren“. Der Befehl zur Installation mit
  Composer enthält jetzt `--update-no-dev`. Ohne das lädt Composer unter
  Roundcube 1.4, je nach Einrichtung auch unter 1.6, PHPUnit auf den Server.
- README: NUL-Bytes in einer Mail werden durch die Bearbeitung zu 0x80, weil
  Dovecot sie so ausliefert. „Bytegenau“ galt für sie nicht. Dazu neue
  Abschnitte über ein zweites Fenster während des Speicherns und über einen
  Abbruch durch PHP.

### Behoben

- Enthielt der alte Betreff einen kodierten Zeilenumbruch, ersetzte Enter die
  Mail auch ohne Änderung und zog die Wörter zusammen: Aus „Rechnung=0A2026“
  wurde „Rechnung2026“. Der Dialog zeigt an der Stelle jetzt ein Leerzeichen
  und vergleicht mit dem, was im Feld stand.
- Nach dem Speichern in einer Suche über mehrere Ordner war die Mail in der
  Thread-Ansicht nicht mehr ausgewählt.
- War die Mail nur angehakt und nicht geöffnet, öffnete das Plugin sie nach dem
  Speichern. Eine ungelesene Mail galt danach als gelesen, und bei Mails mit
  Bitte um Lesebestätigung fragte Roundcube danach.
- Auf Handybreite verdeckten Roundcubes Meldungen die Knöpfe des Dialogs.
- `config.inc.php.dist` setzt keine Option mehr. Composer legt bei der
  Installation eine Kopie davon an, und die überstimmte mit den Standardwerten
  die Hauptkonfiguration. Eine Kopie aus 1.0.3 oder 1.0.4 bleibt wirksam, bis
  sie ersetzt oder gelöscht wird; was dabei zu beachten ist, steht im README
  unter „Konfiguration“.
- Testumgebung: Die Volltextsuche des Dovecot-Images war entgegen
  `tests/docker/dovecot/common.conf` eingeschaltet, weil die Datei vor der
  `fts.conf` des Images geladen wurde. Sie ist jetzt aus; `run-tests.sh`
  prüft das nach dem Start mit `doveconf -n`.
- Testumgebung: Der Healthcheck der Dovecot-Container schickte bei jeder
  Anmeldung `LIST`. Fiel das mit dem Anlegen eines Ordners im geteilten
  Namensraum zusammen, beschädigte Dovecot 2.4.5 seinen Ordnerindex, und
  Lastfall 60 scheiterte schon in der Vorbereitung. Der Healthcheck öffnet
  jetzt nur die INBOX.
- Testumgebung: In einem neuen Postfach meldete Dovecot 2.4.5 beim ersten
  Öffnen selten kurz 0 Mails, wenn zwei Verbindungen zugleich darauf
  zugriffen. Roundcube zeigte dann eine leere Liste, und der Browsertest
  scheiterte. Die Tests öffnen den Ordner jetzt selbst, bevor Roundcube es tut.

## [1.0.4] – 2026-11-29

Roundcube 1.4.15 und PHP 7.4 kommen als unterstützte Umgebung hinzu. Am Ablauf
auf dem Server ändert sich nichts.

### Hinzugefügt

- Roundcube 1.4 wird unterstützt, getestet mit 1.4.15 unter PHP 7.4. Zwei
  Schnittstellen, die es dort nicht gibt, benutzt das Plugin nicht mehr oder
  nur noch, wo sie vorhanden sind (`rcube_utils::get_input_string()` und die
  Klasse `rcmail_action_mail_index`).
- Testlauf gegen Roundcube 1.4.15 (`make test-14`, vierter Lauf in
  `make test-all` und im Workflow `Tests`) und Unit-Tests unter PHP 7.4 mit
  PHPUnit 9.6. Für 1.4.15 gibt es kein offizielles Docker-Image; die Teststufe
  setzt das Release-Archiv auf das Image 1.4.13.
- Testfall 53: Mails, deren Körper mit einer Zeile wie eine IMAP-Antwort
  endet, mit und ohne LITERAL+. Roundcube 1.4 wertet eine solche Zeile aus;
  das Plugin bearbeitet die Mail dann oder lehnt ab, verloren geht nichts.
  Die Grenzen unter Roundcube 1.4 stehen im README unter „Nebenwirkungen“.

### Geändert

- PHP ab 7.4 statt ab 8.1. Roundcube 1.4 läuft nach eigener Angabe nicht unter
  PHP 8. Der Schreibfilter für die Temp-Datei hatte eine Signatur, vor der
  PHP 7.4 bei jeder Anfrage warnte.
- Enter im Dialog speichert jetzt durch das Plugin selbst. Bisher erledigte
  das Roundcube über das Attribut `data-submit`, das Roundcube 1.4 nicht
  kennt.
- `composer.json`: Roundcube ab 1.4.15, Plugin-Installer `~0.2.0` oder
  `~0.3.1`. Roundcube 1.4.15 bringt den Installer 0.2.0 mit.
- Tests: Den Logeintrag von Roundcubes eigenem Wettlauf beim Schreiben des
  Nachrichten-Cache (`UNIQUE constraint failed: cache_messages…`, mit SQLite)
  wertet der Lauf mit `messages_cache` nicht mehr als Fehler. Er trat am
  29.11.2026 in einem von 34 Durchgängen auf; das README nennt ihn unter
  „Nebenwirkungen“.
- Dependabot schlägt für das Roundcube-Test-Image nur noch Patch-Updates vor.
  Vorher wollte es die Stufe für 1.6.21 auf 1.7.5 heben, womit der Lauf für
  die Reihe 1.6 still eine 1.7 getestet hätte.
- Für die PHP-Images der Unit-Tests schlägt Dependabot keinen Wechsel der
  Reihe mehr vor. Vorher wollte es die Stufen für PHP 8.4 und 8.1 beide auf
  8.6 heben.
- Für Playwright im Test-Runner schlägt Dependabot keinen Wechsel der Reihe
  mehr vor. Vorher wollte es 1.64.1 auf 1.65.2 heben; damit baute der Runner
  nicht mehr, weil der Treiber von 1.65.2 `libatomic1` braucht und das
  Dockerfile Chromium in der Revision für 1.64 ablegt.

## [1.0.3] – 2026-11-24

Härtung nach 1.0.2 und Korrekturen aus dem dritten Sicherheitsaudit vom
23.11.2026. Das ist die erste veröffentlichte Version; 1.0.0 bis 1.0.2 waren
interne Stände und wurden nie veröffentlicht.

### Sicherheit

- Die Kopie wird mit exakt denselben Flags verifiziert, zusätzliche Flags –
  insbesondere `\Deleted` – führen zum Abbruch. Die Flag-Menge wird unmittelbar
  vor dem Löschen des Originals noch einmal geprüft; hat ein anderes Programm
  sie geändert, wird die Kopie zurückgenommen, mit eigener Meldung.
- Nach einer fehlgeschlagenen Prüfung der Kopie wird das Original erneut
  gelesen. Hat ein anderes Programm es inzwischen geändert, verschoben oder
  gelöscht, sagt die Meldung das, statt die Mail „unverändert“ zu nennen. Was
  das andere Programm getan hat, bleibt wie bisher bestehen: Die Kopie wird
  zurückgenommen, auch wenn sie danach die einzige Fassung wäre.
- Ist das Original fort und lässt sich die Kopie weder finden noch als
  entfernt bestätigen, meldet das Plugin einen unbekannten Ausgang, statt zu
  behaupten, die geänderte Fassung sei behalten.
- Ein Fehler von `flock()` führt nicht mehr zu ungeschütztem Weiterarbeiten.
  Das Plugin meldet dann ein Problem mit einer temporären Datei und nennt den
  Grund im Fehlerlog. Die Sperre gilt jetzt je Konto und Host für alle
  gleichzeitigen Bearbeitungen, wodurch auch der Temp-Verbrauch auf einen
  Vorgang begrenzt ist.
- Sendet der Server mehr Körper, als RFC822.SIZE ankündigt, gelangt höchstens
  ein Byte mehr in die Temp-Datei, und die Bearbeitung bricht ab. Bisher
  konnte ein IMAP-Server, den ein Nutzer bei freier Serverwahl am Login
  angibt, das Temp-Verzeichnis beliebig füllen.
- Der gespeicherte Körper wird per SHA-256 mit dem gesendeten Körper verglichen,
  nicht mehr nur über seine Länge. Die Prüfung verwendet weiterhin konstanten
  Speicher und dieselbe Temp-Datei.
- Mit `edit_subject_keep_original` konnte ein sehr langer Originalbetreff das
  PHP-Speicherlimit erreichen. Die Faltung arbeitet jetzt ohne Kandidatenarray
  mit konstantem Zusatzspeicher.
- Neue konfigurierbare Grenze `edit_subject_max_message_size` für die komplette
  Mail (Kopf und Körper), standardmäßig 64 MiB. Größere Mails werden vor dem
  Abruf abgelehnt. Angaben wie `'64M'` werden verstanden; was keine Größe ist,
  etwa `'1.5M'` oder `true`, ergibt den Standard und einen Logeintrag.
- Späte Speicherantworten werden auch an Suche, Ansicht und geöffneter Nachricht
  gebunden, nicht nur an den Ordner. Bei einem Kontextwechsel lädt der Client
  ohne vorgemerkte Auswahl neu, statt eine veraltete Zeilenoperation auszuführen.
- Die Testabhängigkeiten `requests` und `pytest` wurden auf 2.33.0 beziehungsweise
  9.0.3 aktualisiert. `requests` 2.33.0 enthält die Korrekturen zu
  CVE-2024-47081 (seit 2.32.4) und CVE-2026-25645. Für CVE-2025-71176 führt
  OSV `pytest` bis 9.0.2 als betroffen, eine behobene Version nennt es nicht.
  `requests` ignoriert Proxy-/Netrc-Umgebung in den internen Tests.
- Release-ZIP und Prüfsumme erhalten eine SLSA-Build-Provenance über Sigstore.
  Die README zeigt die Prüfung, gebunden an den Workflow `Release` und den Tag.

### Geändert

- Basis-Images sind per Digest festgelegt; Composer besitzt ein Lockfile,
  Python vollständige Versions- und Hash-Sperren, APT einen festen
  Debian-Snapshot. Dependabot überwacht alle diese Manifeste.
- Die Teststeuerung wertet Fehler beim Aufräumen und bei den Endabfragen als
  fehlgeschlagenen Lauf aus. Fehlerlogs und Browserfehler werden strenger
  kontrolliert; zusätzliche nicht deklarierte Fehler lassen Tests scheitern.
- Die deutsche Quota-Meldung, das separate Fenster und späte Antworten nach
  einer neuen Suche haben zusätzliche Server- beziehungsweise Browserprüfungen.

## [1.0.2] – 2026-11-23

Korrekturen aus dem zweiten Sicherheitsaudit vom 22./23.11.2026. Interner
Stand, nicht veröffentlicht.

### Sicherheit

- Scheiterte das Löschen des Originals und räumte ein anderes Programm den
  Ordner auf, bevor das Plugin seine Löschmarkierung zurückgenommen hatte,
  entfernte der Rückbau auch die Kopie; gemeldet wurde „Die Mail ist
  unverändert“. Das Plugin nimmt die Markierung jetzt zuerst zurück und prüft
  das Original danach. Ist es inzwischen verschwunden, bleibt die Kopie, und
  die Bearbeitung gilt als gelungen; trägt es die Markierung weiter, bleiben
  beide Fassungen.
- Der Betreff der gespeicherten Mail ging ungekürzt an Roundcubes Dekodierer,
  beim Öffnen des Dialogs wie beim Speichern. Ein präparierter Betreff belegte
  ohne PCRE-JIT einen PHP-Prozess bis zur Zeitgrenze (bei 500 KB keine Antwort
  nach 122 Sekunden) und endete mit JIT ab 512 KiB am Speicherlimit mit HTTP
  500. Dekodiert werden jetzt höchstens 8192 Byte.
- Der Rückbau entfernt die Kopie nur noch, wenn sie als die eigene erkannt
  ist: Der Server hat ihre UID für genau diesen Ordner genannt, oder sie
  trägt den geschriebenen Kopf. Vorher genügte die UID. War die Antwort auf
  APPEND nicht mehr lesbar, weil ein anderes Plugin im Hook `message_saved`
  mit dem Server gesprochen hatte, entfiel der Vergleich der UIDVALIDITY.
  Eine Kopie, die die Verbindung nie gesehen hat, gilt nicht mehr als
  entfernt, nur weil sie nicht gefunden wird.
- Unmittelbar vor dem Löschen des Originals wird die Kopie noch einmal
  gesucht. Hat sie inzwischen jemand entfernt oder verschoben, bleibt das
  Original stehen. Vorher lagen zwischen ihrer Prüfung und dem Löschen drei
  Befehle.
- Die Sperrdatei wird nicht mehr über einen symbolischen Link geöffnet und
  ihre Rechte nicht mehr über den Namen gesetzt. Wer im Temp-Verzeichnis
  schreiben durfte, konnte über einen Link an ihrem vorhersagbaren Namen die
  Rechte einer Datei des Webservers auf 0600 setzen, eine leere Datei anlegen
  lassen oder die Anfrage mit einem FIFO anhalten. Auch die Temp-Datei der
  Mail wird nur noch gesendet, wenn unter ihrem Namen noch die geschriebene
  Datei liegt.
- Im Browser: Kam die Antwort auf das Speichern, nachdem der Nutzer den
  Ordner gewechselt hatte, traf sie die Liste des anderen Ordners. Dort
  verschwand die Zeile der Mail mit der alten UID-Nummer aus der Anzeige,
  oder die Mail mit der neuen UID-Nummer wurde ausgewählt und dadurch als
  gelesen markiert. Die Liste wird jetzt nur angefasst, wenn sie den Ordner
  der bearbeiteten Mail zeigt.
- Antworten des Servers: Eine Antwort mit Literal wird nicht mehr zeilenweise
  gelesen. Eine nicht verstandene FETCH-Zeile heißt „unbekannt“, nicht mehr
  „Mail ist weg“. Flags werden nur als Atome nach RFC 3501 übernommen;
  Roundcube schreibt sie unmaskiert in den APPEND-Befehl. Ein `BAD` während
  APPEND gilt nicht mehr als „nicht gespeichert“. Ein Kopf, der nach einem
  Verbindungsabriss unvollständig ankam, wird verworfen. Das Zurücknehmen der
  Löschmarkierung prüft wie das Löschen, ob der Ordner noch derselbe ist.

### Geändert

- Neue Meldung: Die geänderte Fassung wurde von anderer Seite entfernt, bevor
  sie das Original ersetzen konnte.
- Reines ASCII wird als Encoded-Word geschrieben, wenn die Mail einen
  Zeichensatz nennt, mit dem Roundcube rohen Kopftext anders läse (UTF-7,
  UTF-16).
- Nach einem harten Abbruch von PHP bleibt keine Sperrdatei mehr liegen; eine
  alte wird beim Benutzen aufgefrischt, damit Roundcube sie nicht währenddessen
  wegräumt.
- `release.sh` lehnt alles außer gewöhnlichen Dateien ab (ein symbolischer
  Link käme als Link ins ZIP), vergleicht den Inhalt jeder Datei im ZIP mit
  dem Commit und arbeitet ohne Ersatz-Objekte (`refs/replace`).
- Testumgebung: Die Container hängen an einem internen Netz ohne Weg nach
  außen. Das Testkit bleibt ohne `EDIT_SUBJECT_TESTKIT=1` auch im
  Speichertreiber wirkungslos.
- README: Temp-Verzeichnis als Voraussetzung, Sperre je Konto und Host,
  freigegebene Ordner, Composer mit `--prefer-source`, Grenze von 8192 Byte.

### Behoben

- Der Dialog las rohen 8-Bit-Text im Betreff ohne den Zeichensatz der Mail.
  Bei einer Mail mit `charset=UTF-8` zeigte Roundcubes Liste „Grüße“, der
  Dialog „GrÃ¼ÃŸe“, und so wurde es gespeichert. Der Dialog liest den Betreff
  jetzt wie Roundcube.
- Ein Kopf, der sich nicht lesen ließ, wurde als „Mail nicht gefunden“
  gemeldet.

## [1.0.1] – 2026-11-22

Korrekturen aus dem Sicherheitsaudit vom 22.11.2026. Interner Stand, nicht
veröffentlicht.

### Sicherheit

- Roundcube sendete statt `UID EXPUNGE` ein einfaches `EXPUNGE`, wenn UIDPLUS
  nur in seinem Sitzungspuffer stand, nicht in der Fähigkeitsliste der
  Verbindung: mit der Option `imap_force_caps` ab der zweiten Bearbeitung
  einer Sitzung, sonst nach einer Änderung am Server. Dabei verschwanden
  alle als gelöscht markierten Mails des Ordners; trug die bearbeitete Mail
  selbst diese Markierung, auch ihre Kopie, bei gemeldetem Erfolg. Das Plugin
  fragt jetzt die Verbindung und meldet Erfolg nur, wenn die Kopie noch da
  ist.
- Geändert wird nur noch die Mail, deren Betreff im Dialog stand: Der Client
  schickt diesen Betreff mit, der Server vergleicht. Vorher konnte nach einem
  Ordnerwechsel während des Ladens die Mail mit derselben UID im anderen
  Ordner geändert werden. Der Dialog ist an seine Mail gebunden und öffnet
  sich nach einem Ordnerwechsel nicht mehr.
- Antworten auf FETCH werden nach ihrer Struktur gelesen statt mit regulären
  Ausdrücken. Schlüsselwörter wie `UID` oder `RFC822.SIZE` galten vorher als
  Felder; bei Servern mit anderer Feldreihenfolge als Dovecot konnte der
  Rückbau dadurch die Kopie entfernen, obwohl das Original schon gelöscht
  war.
- Die Kopie wird nur noch zurückgenommen, nachdem das Original unverändert
  wiedergefunden und seine Löschmarkierung zurückgenommen ist. Eine UID, die
  eine neue Mail nicht haben kann, oder eine andere UIDVALIDITY in der Antwort
  auf APPEND führt zum Abbruch ohne Löschen.
- Der neue Betreff wird vor jeder Verarbeitung auf 16 384 Byte Rohlänge
  begrenzt, der Leerraum in linearer Zeit entfernt. Vorher brauchte eine
  Anfrage ohne PCRE-JIT bis zu 122 Sekunden, mit JIT endete sie ab 1 000 001
  Leerzeichen mit HTTP 500.
- Anfragen mit einem Cookie `_uid` werden abgelehnt. Roundcube liest die UID
  auch aus Cookies und schrieb damit Ziel und Ordner der Anfrage um.
- Anfragen ohne AJAX-Kennung werden abgelehnt, bevor etwas geschieht (HTTP
  400). Eine UID mit angehängtem Zeilenumbruch gilt als ungültig.
- Der Kopfbereich wird mit einer Obergrenze abgerufen und darf höchstens
  20 000 Zeilen haben; die Grenzen gelten auch beim Öffnen des Dialogs.
  Vorher endeten Laden und Speichern bei sehr vielen kurzen Kopfzeilen am
  Speicherlimit (HTTP 500).
- Für eine Mail läuft auf einem Host nur eine Bearbeitung zugleich, und vor
  dem Löschen wird das Original erneut gelesen. Zwei gleichzeitige Anfragen
  hinterließen vorher zwei Fassungen.
- Im Browser: Nachrichten anderer Fenster werden auf ihre Typen geprüft, die
  Längenprüfung läuft in linearer Zeit (ein präparierter Betreff blockierte
  die Seite sekundenlang).

### Geändert

- Bei mehreren `Subject`-Feldern wird das letzte bearbeitet, weil Roundcube
  dieses anzeigt; vorher das erste. `X-Original-Subject` hält entsprechend
  das letzte fest.
- Die Speicheranfrage verlangt den Parameter `_expected` (Betreff beim Öffnen
  des Dialogs).
- Neue Meldungen: Mail inzwischen geändert, Mail wird gerade bearbeitet,
  Ordner nur lesbar, Speichern der Kopie nicht bestätigt, Mail nach dem
  Ersetzen nicht mehr auffindbar. Ein APPEND ohne Antwort des Servers wird
  nicht mehr als „nicht gespeichert“ gemeldet.
- Das Release-ZIP hängt nur noch vom Commit ab (unkomprimiert, feste
  Zeitzone, keine Dateirechte des bauenden Rechners) und lässt sich bytegleich
  nachbauen. `release.sh <version>` verlangt, dass der Tag auf HEAD zeigt.
- README: Installation per Git nur zum Entwickeln; `X-Original-Subject` ist
  kein Nachweis.

### Behoben

- Ordnernamen und Antworten des Servers können im Fehlerlog keine neuen
  Zeilen mehr beginnen.
- Ein POST ohne Token wird mit 403 beantwortet, nicht mehr mit 405.
- `run-tests.sh` nennt nach dem Aufräumen, was übrig geblieben ist.

## [1.0.0] – 2026-11-22

Interner Stand, nicht veröffentlicht.

### Hinzugefügt

- Eintrag „Betreff bearbeiten“ im Mehr-Menü der Mailliste, der geöffneten Mail
  und einer Mail im eigenen Fenster (Skin Elastic).
- Ersetzen auf dem Server in fester Reihenfolge: geänderte Fassung ablegen
  (APPEND), prüfen (Größe, Kopf, Betreff, Flags, Eingangsdatum), erst dann das
  Original per `UID EXPUNGE` löschen und nachprüfen. Scheitert das Löschen,
  wird die Kopie wieder entfernt.
- Abbruch vor jeder Änderung, wenn der Server kein UIDPLUS (RFC 4315) meldet
  oder Rechte (RFC 4314) fehlen.
- Neuer Betreff als UTF-8-Encoded-Words nach RFC 2047, gefaltet. Steuerzeichen
  in der Eingabe werden zu Leerzeichen, höchstens 500 Zeichen.
- Option `edit_subject_keep_original` für den ursprünglichen Betreff als
  `X-Original-Subject`.
- Nachführen von Liste, Suche, ordnerübergreifender Suche, Thread-Ansicht und
  offenen Fenstern.
- Texte auf Deutsch und Englisch.
- Testumgebung in Docker: Unit-Tests unter PHP 8.4 und 8.1, Integrations- und
  Browsertests gegen Roundcube 1.7.6 und 1.6.21 mit Dovecot 2.4.5.
- Release-ZIP über `release.sh`, interaktive Demo in `docs/showcase.html`.

[Unveröffentlicht]: https://github.com/Kaleidostar/roundcube-edit-subject/compare/1.0.5...HEAD
[1.0.5]: https://github.com/Kaleidostar/roundcube-edit-subject/releases/tag/1.0.5
[1.0.4]: https://github.com/Kaleidostar/roundcube-edit-subject/releases/tag/1.0.4
[1.0.3]: https://github.com/Kaleidostar/roundcube-edit-subject/releases/tag/1.0.3
