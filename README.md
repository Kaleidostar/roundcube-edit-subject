# edit_subject – Betreff bearbeiten für Roundcube

[![Tests](https://github.com/Kaleidostar/roundcube-edit-subject/actions/workflows/tests.yml/badge.svg)](https://github.com/Kaleidostar/roundcube-edit-subject/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/Kaleidostar/roundcube-edit-subject?label=Release&sort=semver)](https://github.com/Kaleidostar/roundcube-edit-subject/releases)
[![Lizenz: GPL-3.0-or-later](https://img.shields.io/badge/Lizenz-GPL--3.0--or--later-blue)](LICENSE)
[![Roundcube 1.4, 1.6 und 1.7](https://img.shields.io/badge/Roundcube-1.4%20%7C%201.6%20%7C%201.7-37beff)](https://roundcube.net/)
[![PHP ab 7.4](https://img.shields.io/badge/PHP-%E2%89%A5%207.4-777bb4)](https://www.php.net/)

Mit diesem Plugin lässt sich der Betreff einer vorhandenen Mail ändern. Die
Änderung steht in der Mail selbst und ist deshalb in jedem Mailprogramm
sichtbar, nicht nur in Roundcube.

![Dialog „Betreff bearbeiten“ in Roundcube 1.7.6 mit dem Skin Elastic](docs/images/dialog.png)

IMAP-Nachrichten sind unveränderlich. „Bearbeiten“ heißt deshalb: Das Plugin
legt eine geänderte Fassung im selben Ordner ab, prüft sie und entfernt erst
danach das Original. Für den Nutzer sieht es aus wie Bearbeiten: Die Mail
steht an derselben Stelle der Liste, mit denselben Markierungen und demselben
Datum, ohne Duplikat.

## Funktionen

- Eintrag „Betreff bearbeiten“ im Mehr-Menü der Mailliste, der geöffneten Mail
  und einer Mail im eigenen Fenster
- Nur das Feld `Subject` ändert sich. Alle anderen Kopfzeilen und der Körper
  bleiben bytegenau, Flags, Schlüsselwörter und Eingangsdatum bleiben erhalten.
  Einzige Ausnahme sind NUL-Bytes (siehe „Nebenwirkungen“).
- Die neue Fassung wird geprüft, bevor das Original gelöscht wird. Scheitert
  das Löschen, wird die Änderung zurückgenommen.
- Fehlen UIDPLUS oder die nötigen Rechte, bricht das Plugin ab, bevor es etwas
  schreibt.
- Geändert wird nur die Mail, deren Betreff im Dialog stand. Wurde sie
  inzwischen geändert, verschoben oder gelöscht, passiert nichts.
- Liste, Suche, ordnerübergreifende Suche, Thread-Ansicht und offene Fenster
  werden nachgeführt.
- Auf Wunsch bleibt der ursprüngliche Betreff als `X-Original-Subject` erhalten.
- Oberfläche auf Deutsch und Englisch

## Voraussetzungen

- Roundcube 1.7 (getestet mit 1.7.7), 1.6 (getestet mit 1.6.22) oder 1.4
  (getestet mit 1.4.15), Skin Elastic. Roundcube 1.5 liegt dazwischen und ist
  nicht getestet. Für die Reihe 1.4 ist seit 1.4.15 vom 16.10.2023 kein
  Release von Roundcube mehr erschienen; die Sicherheitsupdates des Projekts
  seither galten den Reihen 1.5 bis 1.7 (Stand 29.11.2026).
- PHP ab 7.4; keine zusätzlichen PHP-Abhängigkeiten. Getestet ist Roundcube
  1.4.15 mit PHP 7.4, Roundcube 1.6.22 und 1.7.7 mit PHP 8.4. Roundcube 1.4
  läuft nach eigener Angabe nicht unter PHP 8 (`INSTALL` von 1.4.15).
- Roundcube 1.4 und PHP unter 8.1 unterstützt das Plugin ab Version 1.0.4.
  Version 1.0.3 verlangt Roundcube 1.6 oder 1.7 und PHP ab 8.1.
- IMAP-Server mit der Erweiterung **UIDPLUS** (RFC 4315), zum Beispiel Dovecot.
  Ohne UIDPLUS verweigert das Plugin die Arbeit. Roundcube würde zum Löschen
  sonst `CLOSE` oder ein einfaches `EXPUNGE` verwenden, und beides entfernt
  alle als gelöscht markierten Mails des Ordners, nicht nur das Original.
  Gefragt wird die Verbindung der laufenden Anfrage, nicht nur Roundcubes
  Sitzungspuffer; das gilt auch mit der Option `imap_force_caps`.
- **Nicht mit Citadel verwenden.** Citadel meldet UIDPLUS, führt
  `UID EXPUNGE` aber wie ein einfaches `EXPUNGE` aus: Jede Bearbeitung würde
  alle als gelöscht markierten Mails des Ordners entfernen. Das Plugin kann
  das nicht erkennen, weil es nur die gemeldeten Fähigkeiten sieht. Gelesen im
  Quelltext von Citadel (`citadel/server/modules/imap/serv_imap.c`, Stand
  v17957181 vom 26.11.2026: `UID EXPUNGE` ist dort auf dieselbe Funktion
  registriert wie `EXPUNGE`, und die wertet keine UIDs aus), nicht an einem
  laufenden Server gemessen. Getestet ist das Plugin nur mit Dovecot.
- Meldet der Server Zugriffsrechte (ACL, RFC 4314), prüft das Plugin sie vorher.
  Gebraucht werden `i`, `t` und `e`, dazu `s` und `w`, wenn die Mail Markierungen
  trägt.
- Roundcubes Temp-Verzeichnis (`temp_dir`) gehört dem Webserver allein, wie es
  Roundcube selbst voraussetzt. Dort liegen während einer Bearbeitung die Mail
  und eine Sperrdatei mit vorhersagbarem Namen. Liegt an diesem Namen etwas
  anderes als eine gewöhnliche Datei, etwa ein symbolischer Link, benutzt das
  Plugin es nicht und bearbeitet die Mail nicht; geschrieben wird nur in
  Dateien, die es selbst angelegt hat. Wer in dem Verzeichnis schreiben darf,
  kann Bearbeitungen also blockieren, und weil die Sperre je Konto gilt, alle
  Bearbeitungen dieses Kontos. Kann das Dateisystem gar nicht sperren
  (`flock`), bearbeitet das Plugin nichts, meldet ein Problem mit einer
  temporären Datei und nennt den Grund im Fehlerlog.

## Installation

Ein Datenbankschema ist nicht nötig. Nach der Installation die Seite in
Roundcube neu laden.

### Release-ZIP

1. `edit_subject-<version>.zip` von der
   [Release-Seite](https://github.com/Kaleidostar/roundcube-edit-subject/releases)
   laden und so nach `plugins/` der Roundcube-Installation entpacken, dass
   `plugins/edit_subject/` entsteht. Die Prüfsumme steht in der
   `.sha256`-Datei daneben.

   ```bash
   sha256sum -c edit_subject-1.0.5.zip.sha256
   cd /pfad/zu/roundcube/plugins
   unzip /pfad/zu/edit_subject-1.0.5.zip
   ```

   Die Prüfsumme deckt Übertragungsfehler auf. Sie liegt im selben Release
   wie das ZIP und belegt allein deshalb nicht, woher es stammt. Releases,
   die mit dem aktuellen Workflow erzeugt wurden, besitzen zusätzlich eine
   SLSA-Build-Provenance. Sie lässt sich mit der GitHub CLI prüfen:

   ```bash
   gh attestation verify edit_subject-X.Y.Z.zip \
     --repo Kaleidostar/roundcube-edit-subject \
     --signer-workflow Kaleidostar/roundcube-edit-subject/.github/workflows/release.yml \
     --source-ref refs/tags/X.Y.Z
   ```

   Die beiden letzten Angaben binden die Prüfung an den Workflow `Release`
   und an genau diesen Tag. Mit `--repo` allein gilt jede Attestierung aus
   irgendeinem Workflow des Repos, von jedem Zweig.

   Wer den Inhalt zusätzlich selbst nachbauen will, verwendet
   `./release.sh <version>` am getaggten Commit: Das ZIP hängt nur vom Commit
   ab und muss dieselbe Prüfsumme tragen.

2. Das Plugin in `config/config.inc.php` aktivieren:

   ```php
   $config['plugins'] = ['edit_subject' /* , weitere Plugins */];
   ```

### Composer

Im Verzeichnis der Roundcube-Installation:

```bash
composer config repositories.edit_subject vcs https://github.com/Kaleidostar/roundcube-edit-subject
composer require --update-no-dev kaleidostar/edit_subject:^1.0
```

Der Roundcube-Plugin-Installer legt das Plugin unter `plugins/edit_subject/`
ab, prüft die Roundcube-Version und fragt, ob er es aktivieren soll. Beide
Befehle gehören zusammen: Das Paket liegt nicht auf Packagist, ohne den
ersten sucht Composer den Namen dort. Ohne `--update-no-dev` lädt Composer unter
Roundcube 1.4, je nach Einrichtung auch unter 1.6, PHPUnit auf den Server.

Unter Roundcube 1.6 und 1.7 dafür nicht Composer 2.11.3 benutzen: Sobald dort
ein Roundcube-Plugin über Composer installiert ist, bricht diese Version fast
jeden Aufruf mit einem `TypeError` aus Roundcubes Plugin-Installer ab, auch für
andere Pakete (gemessen am 26.12.2026 mit 1.6.22 und 1.7.7; mit Composer 2.11.2
und unter 1.4.15 nicht). Laut
[Composer](https://github.com/composer/composer/releases/tag/2.11.4) ist der
Fehler in 2.11.4 vom 09.12.2026 behoben. `composer self-update` ist von dem
Abbruch nicht betroffen.

### Git (nur zum Entwickeln)

```bash
git clone https://github.com/Kaleidostar/roundcube-edit-subject.git /pfad/zu/roundcube/plugins/edit_subject
```

Danach wie beim Release-ZIP in `config/config.inc.php` aktivieren.

Nicht für Server: Ein Klon legt außer dem Plugin auch Tests, Skripte und das
Verzeichnis `.git` ins Plugin-Verzeichnis. Roundcube 1.6 und 1.4 liefern solche
Dateien ohne Anmeldung aus (gemessen mit 1.6.21 und 1.4.15, darunter
`.git/config` und `tests/`), Roundcube 1.7 einen Teil davon (gemessen mit 1.7.6:
`docs/showcase.html`). Das Release-ZIP enthält nur das Plugin, ebenso eine
Composer-Installation aus dem Archiv einer Version, wie sie der Befehl oben
ergibt. Mit `--prefer-source` legt auch Composer einen Klon ab.

### Docker-Image `roundcube/roundcubemail`

Das entpackte Release-ZIP (nicht einen Klon, siehe oben) nach
`/var/www/html/plugins/edit_subject` einhängen und `edit_subject` in
`ROUNDCUBEMAIL_PLUGINS` aufnehmen. Optionen des Plugins gehören in eine eigene
PHP-Datei unter `/var/roundcube/config/`; das Image bindet sie beim Start des
Containers in die Hauptkonfiguration ein.

### Aktualisieren

Das neue Release-ZIP über die alte Version entpacken:

```bash
cd /pfad/zu/roundcube/plugins
unzip -o /pfad/zu/edit_subject-1.0.5.zip
```

Ohne `-o` fragt `unzip` vor dem Ersetzen nach, und in einem Skript ohne Eingabe
bleibt die alte Version liegen. Eine eigene `config.inc.php` im
Plugin-Verzeichnis bleibt erhalten; zu Kopien aus 1.0.3 und 1.0.4 siehe
„Konfiguration“. Wer Roundcubes `bin/jsshrink.sh` oder `bin/cssshrink.sh`
benutzt, ruft sie danach wieder auf, sonst lädt Roundcube weiter die
verkleinerten Dateien der alten Version.

Mit Composer: `composer update --no-dev kaleidostar/edit_subject`. Was dabei mit
der `config.inc.php` geschieht, steht unter „Konfiguration“. Composer 2.11.3
bricht den Befehl unter Roundcube 1.6 und 1.7 ab (siehe oben unter „Composer“),
und die alte Version bleibt liegen. Dann zuerst Composer aktualisieren oder das
Release-ZIP wie oben über die alte Version entpacken. `--no-plugins` hilft
nicht: Composer meldet damit die neue Version, ersetzt das Plugin aber nicht.

Zum Schluss offene Roundcube-Fenster neu laden. Bis dahin arbeiten sie mit dem
alten Skript, und Korrekturen am Dialog und an der Auswahl wirken dort noch
nicht.

## Konfiguration

Die Optionen stehen entweder in Roundcubes Hauptkonfiguration
(`config/config.inc.php`) oder in einer `config.inc.php` im Plugin-Verzeichnis.
Die Vorlage dafür ist `config.inc.php.dist`: kopieren und vor der gewünschten
Option das `//` entfernen. Steht eine Option an beiden Stellen, gilt die im
Plugin-Verzeichnis. Eine `config/edit_subject.inc.php` liest Roundcube nur,
wenn im Plugin-Verzeichnis keine `config.inc.php` liegt.

Composer legt diese Kopie bei der Installation von selbst an. In der Vorlage
ist nichts gesetzt, die Hauptkonfiguration gilt also weiter. In den Versionen
1.0.3 und 1.0.4 setzte die Vorlage beide Optionen auf den Standardwert, und
eine Kopie von damals überstimmt die Hauptkonfiguration. Eigene Werte daraus
zuerst übernehmen, dann die ganze Datei durch die neue Vorlage ersetzen oder
löschen. Nur die beiden Zeilen zu entfernen genügt nicht: Ohne `$config = [];`
schreibt Roundcube bei jeder Anfrage einen Fehler ins Log.

Unter Roundcube 1.4 entfernt Composer die Kopie bei der nächsten Aktualisierung
des Plugins (gemessen mit 1.4.15, Installation aus dem Archiv). Eigene Werte
gehören dort in die Hauptkonfiguration.

| Option | Standard | Bedeutung |
|---|---|---|
| `edit_subject_keep_original` | `false` | Schreibt den ursprünglichen Betreff unverändert als `X-Original-Subject` in die Mail. Existiert das Feld schon, bleibt es stehen. Nach mehreren Bearbeitungen enthält es also den allerersten Betreff. |
| `edit_subject_max_message_size` | `67108864` | Maximale Gesamtgröße der Mail, Kopf und Körper zusammen: Byte als Zahl oder mit Einheit K, M oder G wie bei Roundcubes eigenen Größenangaben (`'64M'`). Größere Mails werden vor dem Abruf von Kopf oder Körper abgelehnt. Alles andere (0, negative Zahlen, Brüche wie `'1.5M'`, `true`) ist keine Größe: Es gilt der Standard von 64 MiB, und das Fehlerlog sagt das. |

`X-Original-Subject` ist eine Gedächtnisstütze, kein Nachweis: Bringt eine
Mail das Feld schon mit, etwa weil der Absender es gesetzt hat, bleibt auch
dieses stehen, und der tatsächliche erste Betreff wird nicht aufgezeichnet.

## Bedienung

Im Mehr-Menü der Mailliste, der geöffneten Mail und einer Mail im eigenen
Fenster steht „Betreff bearbeiten“. Der Eintrag ist nur aktiv, wenn genau eine
Mail ausgewählt oder geöffnet ist. Der Dialog ist mit dem aktuellen Betreff
vorbelegt. Enter speichert, Esc bricht ab. Ein unveränderter Betreff löst keine
Aktion auf dem Server aus. Ein leerer Betreff ist erlaubt, höchstens 500 Zeichen
sind möglich.

Nach dem Speichern bleibt der Dialog gesperrt stehen, bis der Server
geantwortet hat. So lange sind Liste, Suche und Ordner dahinter nicht
erreichbar. Wer in dieser Zeit neu sucht oder den Ordner wechselt, könnte danach
mit „Alle auswählen“ und Löschen Mails treffen, die nicht zu sehen sind (siehe
„Zweites Fenster während des Speicherns“ unter „Nebenwirkungen“). Bei kleinen
Mails dauert das rund 0,1 s, bei 60 MB rund 1 s, unter Roundcube 1.4.15 bei
45 MB 5 bis 6 s (gemessen am 25.12.2026, alles auf einem Rechner). Esc, das
Kreuz und „Abbrechen“ schließen den Dialog auch dann. Das Speichern läuft
weiter, und bis es fertig ist, fehlt dieser Schutz.

Lässt der Dialog beim Öffnen auf sich warten und steht der Cursor inzwischen in
einem anderen Feld, etwa in der Suche, öffnet er sich nicht mehr. Sonst landete
im Betreff, was für die Suche gedacht war.

<p>
  <img src="docs/images/menue.png" width="49%" alt="Mehr-Menü in Roundcube mit dem Eintrag „Betreff bearbeiten“ an letzter Stelle">
  <img src="docs/images/ergebnis.png" width="49%" alt="Mailliste nach dem Speichern: neuer Betreff an derselben Stelle, die Mail bleibt ausgewählt, Meldung „Betreff geändert.“">
</p>

Eine interaktive Demo des Ablaufs liegt in [`docs/showcase.html`](docs/showcase.html):
eine einzelne HTML-Datei ohne externe Abhängigkeiten, zum Herunterladen und
Öffnen im Browser.

## Ablauf und Datensicherheit

Grundregel: lieber abbrechen oder ein Duplikat hinterlassen, als eine Mail zu
verlieren oder zu verändern, die nicht bearbeitet werden sollte. Was ein
anderes Programm während der Bearbeitung mit der Mail tut, Löschen und
Verschieben eingeschlossen, macht das Plugin nicht rückgängig.

1. Angenommen werden nur POST-Anfragen des eigenen Client-Codes mit gültigem
   Request-Token; UID und Ordner werden geprüft. Roundcubes eigene Prüfung
   ließe GET-Anfragen durch und liest die UID auch aus einem Cookie; eine
   Anfrage mit einem Cookie `_uid` wird deshalb abgelehnt. Je Konto und Host
   läuft nur eine Bearbeitung gleichzeitig. Das begrenzt zugleich den
   Temp-Verbrauch auf eine Mail pro Konto; was eine abgebrochene Anfrage des
   Kontos liegen ließ, wird vorher gelöscht. Ein Fehler beim Setzen der Sperre
   bricht ab, statt ungeschützt weiterzuarbeiten.
2. Ohne UIDPLUS auf der Verbindung dieser Anfrage: Abbruch.
3. Wo der Server ACL meldet: Abbruch, wenn Rechte fehlen. Ebenso bei einem
   nur zum Lesen geöffneten Ordner.
4. Die konfigurierte Gesamtgrößengrenze (standardmäßig 64 MiB) wird vor dem
   Abruf geprüft. Flags, Schlüsselwörter (ohne `\Recent`), INTERNALDATE, Größe
   und Kopf des Originals lesen. Der Kopf darf höchstens 4 MiB groß sein und
   20 000 Zeilen
   haben. Steht dort nicht mehr der Betreff, mit dem der Dialog geöffnet
   wurde: Abbruch. So trifft die Änderung keine andere Mail mit derselben UID
   und keine, die inzwischen ersetzt wurde. Der alte Betreff wird gelesen, wie
   Roundcube ihn anzeigt: das letzte `Subject`-Feld, roher 8-Bit-Text mit dem
   Zeichensatz der Mail. Dekodiert werden höchstens die ersten 8192 Byte.
5. Header-Block und Mailkörper gestreamt in eine Datei mit Rechten 0600 im
   Roundcube-Temp-Verzeichnis schreiben. Die Datei wird am Ende wieder gelöscht,
   auch nach einem Fehler. Nur wenn PHP die Anfrage am Speicher- oder Zeitlimit
   abbricht oder der Prozess hart beendet wird, kann sie liegen bleiben (siehe
   „Abbruch durch PHP“ unter Nebenwirkungen). Die Mail liegt dabei nie
   vollständig im Arbeitsspeicher; bei 25 MB lag die Spitze in den Tests bei 6
   MiB, unter Roundcube 1.4.15 bei 2 MiB. Eine Ausnahme unter Roundcube 1.4 ist
   eine einzelne sehr lange Zeile: Sie liegt dort ganz im Arbeitsspeicher (siehe
   Nebenwirkungen). Vom Original gelangt höchstens ein Byte mehr in die Datei,
   als der Server mit RFC822.SIZE angekündigt hat, auch wenn er mehr sendet.
   Passt der Körper nicht zu dieser Größe, bricht das Plugin ab. Damit das auch
   bei einer zu kleinen Größe auffällt, fragt es vorher ein Byte des ersten
   MIME-Teils ab: Dovecot liest dafür die ganze Mail und liefert den Körper
   danach vollständig, statt ihn an der falschen Größe abzuschneiden. Bleibt die
   Antwort auf diese Frage aus, bricht das Plugin ebenfalls ab. Hört das Lesen
   mitten in Kopf oder Körper auf, weil der Server länger schweigt, als
   Roundcube wartet, oder weil das Temp-Verzeichnis voll ist, schließt das
   Plugin die Verbindung und bricht ab: Der Rest der Mail darf nicht als Antwort
   auf den nächsten Befehl gelten.
6. Nur das Feld `Subject` wird ersetzt, alle anderen Kopfzeilen und der Körper
   bleiben bytegenau so, wie der Server sie liefert (siehe „NUL-Bytes“ unter
   Nebenwirkungen). Reines ASCII steht unkodiert im Feld, alles andere als
   UTF-8-Encoded-Words; ASCII ebenfalls, wenn die Mail einen Zeichensatz
   nennt, mit dem Roundcube rohen Text anders läse (UTF-16, UTF-7).
7. Die Kopie mit denselben Flags und demselben INTERNALDATE ablegen (APPEND).
   Bleibt die Antwort des Servers aus, wird nichts gelöscht; das Plugin
   meldet, dass die Kopie möglicherweise angelegt wurde.
8. Die Kopie prüfen: Größe, Header-Block, dekodierter Betreff, vollständige
   Flag-Menge und INTERNALDATE. Der Körper wird mit SHA-256 bytegenau mit dem
   zuvor gesendeten Körper verglichen. Ist etwas falsch, wird die Kopie
   entfernt. Kam sie beim Prüfen nur unvollständig an, ist die Verbindung schon
   geschlossen (Schritt 5); dann bleiben beide Fassungen, und das Plugin meldet
   das. Hat ein anderes Programm das Original inzwischen geändert oder
   entfernt, sagt die Meldung das, statt es „unverändert“ zu nennen.
9. Das Original noch einmal lesen. Hat ein anderes Programm es inzwischen
   geändert, verschoben oder gelöscht, gilt dessen Änderung: Die Kopie wird
   zurückgenommen, auch wenn sie danach die einzige Fassung wäre, und das
   Plugin meldet, dass die Mail nicht mehr die aus dem Dialog ist. Sonst
   Vorhandensein und Flags der Kopie erneut prüfen: Hat sie inzwischen jemand
   entfernt, verschoben oder mit anderen Flags versehen, bleibt das Original
   stehen, und eine noch vorhandene Kopie wird zurückgenommen. Sonst wird das
   Original gelöscht, genau diese eine UID, und nachgeprüft, dass es wirklich
   weg und die Kopie noch da ist. Zeigt der Server eine Mail noch und meldet
   in derselben Antwort, dass sie entfernt wurde, gilt sie als entfernt.
10. Ist das Original noch da, nimmt das Plugin zuerst seine Löschmarkierung
    zurück und liest das Original danach erneut. Die Kopie wird erst entfernt,
    wenn es unverändert und ohne Löschmarkierung wiedergefunden ist. Hat ein
    anderes Programm das markierte Original in der Zwischenzeit aus dem Ordner
    geräumt, bleibt die Kopie als einzige Fassung, und die Bearbeitung gilt
    als gelungen. Gelingt der Rückbau nicht, bleiben beide Fassungen, und das
    Plugin meldet das. Eine davon kann noch zum Löschen markiert sein; sie
    verschwindet, sobald jemand den Ordner packt (`EXPUNGE`). Auch das steht
    in der Meldung.
11. Zurückgenommen wird nur, was als die eigene Kopie erkannt ist: Der Server
    hat ihre UID für genau diesen Ordner genannt, oder sie trägt den Kopf, der
    geschrieben wurde. Eine UID allein genügt nicht.

Fehler auf dem Server stehen im Roundcube-Fehlerlog: fehlendes UIDPLUS,
fehlende Rechte, gescheitertes Ablegen, fehlgeschlagene Prüfung,
gescheitertes Löschen. Ein erfolgreicher Lauf schreibt dort nichts, außer er
ist erst im Rückbau gelungen (Schritt 10). Jeder Fehler erscheint als Meldung
in der Sprache des Nutzers (Deutsch und Englisch).

## Nebenwirkungen

- **Neue UID.** Die Mail ist für den Server eine neue Nachricht. Andere
  IMAP-Programme sehen beim nächsten Abgleich, dass die alte Nachricht
  entfernt wurde und eine neue hinzugekommen ist. POP3-Abrufe, die Mails auf
  dem Server lassen, laden sie unter Umständen erneut herunter. Verweise auf
  die alte UID werden ungültig.
- **DKIM-Signaturen** über das Feld `Subject` werden ungültig. Das betrifft
  praktisch jede DKIM-Signatur. Signaturen über den Mailkörper (S/MIME,
  PGP/MIME) bleiben gültig, weil der Körper bis auf NUL-Bytes (siehe unten)
  bytegenau erhalten bleibt. Für S/MIME prüfen das die Tests.
- **Position nach dem Neuladen.** Direkt nach dem Speichern steht die Mail an
  der alten Stelle. Beim nächsten Neuladen ordnet Roundcube sie nach der
  gewählten Sortierung ein:
  - Nach Datum, Ankunft, Absender oder Größe bleibt sie an ihrer Stelle; bei
    gleichen Werten kann sich die Reihenfolge untereinander ändern.
  - Nach Betreff gilt der neue Betreff.
  - Bei Roundcubes Voreinstellung „keine Sortierung“ gilt die
    UID-Reihenfolge. Die bearbeitete Mail steht dann oben (absteigend) bzw.
    unten (aufsteigend).
- **Thread-Ansicht:** Die Liste wird nach dem Speichern neu geladen. Die Mail
  bleibt ausgewählt, ihr Thread wird aufgeklappt. Hat der Nutzer inzwischen
  eine andere Mail geöffnet, bleibt diese ausgewählt. War die Mail nur
  angehakt, ist danach nichts ausgewählt: Auswählen würde sie öffnen und als
  gelesen markieren.
- **Bearbeiten in einem eigenen Fenster:** Zeigt die Liste dahinter die Mail,
  wird sie in jeder Ansicht neu geladen. War dort die bearbeitete Mail
  ausgewählt, ist es danach ihre neue Fassung, sonst ist nichts ausgewählt.
  Aus einem Suchergebnis fällt die Mail dabei heraus und ist spätestens nach
  einer neuen Suche wieder da, es sei denn, das Fenster wurde per Doppelklick
  geöffnet.
- **Aktive Suche:** Passt der neue Betreff nicht mehr zur Suche, bleibt die Mail
  bis zum nächsten Neuladen sichtbar und fällt dann heraus.
- **Quota:** Während des Vorgangs liegt die Mail kurz doppelt im Postfach. Ist
  das Postfach voll, scheitert das Ablegen der Kopie, und das Original bleibt
  unverändert.
- **Mehrere `Subject`-Felder:** Trägt eine Mail mehrere, zeigt Roundcube das
  letzte. Dieses bearbeitet das Plugin; die früheren entfallen.
- **Gleichzeitige Bearbeitung:** Von zwei Anfragen desselben Kontos wird eine
  ausgeführt, die andere bekommt eine Meldung – auch wenn sie verschiedene
  Mails betreffen. Die Sperre dafür liegt im Temp-Verzeichnis und gilt je
  Konto und Host. Teilen sich mehrere Webserver kein Temp-Verzeichnis oder
  bearbeiten zwei Konten dieselbe Mail in einem freigegebenen Ordner, gilt
  die Bearbeitung, die das Original zuerst ersetzt; die andere findet die
  Mail nicht mehr vor oder nimmt ihre Kopie zurück und meldet das. Nur wenn
  beide in denselben Millisekunden löschen, bleiben zwei Fassungen, und beide
  Nutzer bekommen die Erfolgsmeldung. Die zweite Fassung kann dabei die
  Löschmarkierung tragen, die die erste Bearbeitung dem Original gerade
  gesetzt hatte. In den Lasttests speicherten 100 Konten dieselbe Mail im
  selben Augenblick: In 10 von 95 Durchgängen blieben zwei Fassungen, sonst
  eine; verloren ging die Mail nie (29.11.2026).
- **Andere Programme am selben Ordner:** Zwischen der letzten Prüfung und dem
  Löschen des Originals liegt der Löschbefehl selbst. Entfernt ein anderes
  Programm die Kopie genau dann, ist die Mail weg; das Plugin meldet, dass sie
  fehlt oder dass sich das Ergebnis nicht prüfen ließ. Verschiebt es das
  Original genau dann, liegt die Mail danach zweimal vor, die neue Fassung im
  Ordner, die alte im Ziel, und das Plugin meldet Erfolg. Dieses Fenster ist so
  lang wie das Verschieben selbst; in der Testumgebung mit Dovecot 2.4.5 waren
  das in drei gemessenen Durchgängen 22 bis 30 ms. Schließen lässt es sich mit
  IMAP nicht.
- **Zweites Fenster während des Speicherns:** Der offene Dialog hält nur das
  eigene Fenster fest, und nur, solange ihn niemand schließt. Roundcube
  schreibt am Ende einer Anfrage die Sitzungswerte zurück, die es am Anfang
  gelesen hat, und überschreibt damit, was ein anderes Fenster derselben
  Anmeldung in der Zwischenzeit geändert hat. Das tut jede länger dauernde
  Anfrage von Roundcube, auch ohne dieses Plugin.
  Gemessen am 25.12.2026 mit Mails von 45 und 60 MB: Hatte die Sitzung schon
  einmal gesucht und begann im zweiten Fenster währenddessen eine neue Suche,
  trafen „Alle auswählen“ und Löschen dort unter 1.6.22 und 1.4.15 den ganzen
  Ordner statt der Treffer; unter 1.7.7 wurde nichts gelöscht, und Roundcube
  meldete, dass das Suchergebnis nicht mehr vorliegt. Lief die Suche des ersten
  Fensters über alle Ordner und wechselte das zweite nur den Ordner, trafen sie
  auch unter 1.7.7 Mails eines anderen Ordners. Ein Anhang, der in dieser Zeit
  in einem Verfassen-Fenster hochgeladen wurde, fehlte unter 1.6.22 und 1.4.15
  im gespeicherten Entwurf.
- **Freigegebene Ordner:** Für alle anderen Nutzer des Ordners ist die neue
  Fassung eine neue Mail. Was der Server je Nutzer führt, bei manchen Servern
  den Gelesen-Status, beginnt für sie neu. Regeln und Benachrichtigungen des
  Servers, die auf neu abgelegte Mails reagieren, können auslösen. Arbeiten
  viele Nutzer zur selben Zeit im selben Ordner, dauert jede Bearbeitung
  länger: Speicherten in der Testumgebung 100 Nutzer im selben Augenblick,
  brauchte eine Bearbeitung im eigenen Postfach im Median 0,6 bis 0,7 s, im
  gemeinsamen Ordner 2,5 bis 3,0 s (29.11.2026).
- **Volltextsuche des Servers in freigegebenen Ordnern:** Führt der Server
  zu einem Ordner einen Volltextindex, den er mit jeder abgelegten und
  gelöschten Mail fortschreibt, schreiben alle Nutzer des Ordners in
  denselben Index. Gemessen mit Dovecot 2.4.5, `fts-flatcurve` und
  `fts_autoindex` (29.11.2026): Bearbeiteten 100 Nutzer zur selben Zeit Mails
  im selben Ordner, wartete Dovecot 60 s und länger auf die Sperren des
  Ordners und seines Index: in einem von fünf Läufen mit kleinen Mails und in
  beiden Messungen mit größeren (156 und 485 KiB). Roundcube wartet in der
  Voreinstellung 60 s auf den Server. Das Plugin
  erfährt dann nicht, ob sein letzter Schritt angekommen ist, meldet einen
  unsicheren Ausgang oder zwei vorhandene Fassungen und entfernt nichts
  weiter. Verloren ging dabei keine Mail; bei bis zu 70 von 100 Nutzern lag
  danach neben der neuen Fassung noch das Original, zum Löschen markiert.
  Eigene Postfächer waren auch mit Volltextsuche unauffällig, ebenso der
  gemeinsame Ordner ohne sie. Ein längeres `imap_timeout` in Roundcube hilft
  nicht: Mit dem Standardwert und mit 120 s scheiterten im selben Vergleich
  alle 100 Bearbeitungen, mit 120 s nur später (im Median nach 8 statt nach
  1 min); mit 300 s gelangen 3, und 67 Anfragen waren nach 10 min noch ohne
  Antwort.
- **Sehr große Kopfbereiche** (über 4 MiB oder über 20 000 Zeilen) bearbeitet
  das Plugin nicht. Dasselbe gilt für Mails oberhalb der konfigurierten
  Gesamtgrößengrenze von standardmäßig 64 MiB.
- **NUL-Bytes:** In einer gewöhnlichen Antwort darf ein IMAP-Server keine
  NUL-Bytes senden. Dovecot sendet an ihrer Stelle 0x80, und so stehen sie
  danach in der neuen Fassung, ohne Fehlermeldung. Betroffen sind nur Mails,
  die NUL-Bytes unkodiert enthalten, etwa Text in rohem UTF-16 oder einen
  Anhang mit `Content-Transfer-Encoding: binary`; Anhänge in Base64 sind es
  nicht. In Roundcube sahen Text und Anhänge vorher und nachher gleich aus,
  weil es schon das Original so bekommt. Programme, die die Mail auf anderem
  Weg lesen (IMAP-Erweiterung `BINARY`, Dateien des Mailspeichers), sehen den
  Unterschied. Gemessen mit Dovecot 2.4.5 am 25.12.2026.
- **Abbruch durch PHP:** Erreicht eine Bearbeitung das Speicher- oder Zeitlimit
  von PHP, endet die Anfrage mit HTTP 500 und ohne Meldung des Plugins. Im
  Ordner liegt danach die alte Fassung, die neue, oder es liegen beide dort, die
  alte dann unter Umständen zum Löschen markiert; verloren ging in den Messungen
  keine Mail. Im Temp-Verzeichnis können unter Roundcube 1.6 und 1.7 die Datei
  mit der Mail (Rechte 0600) und eine leere Sperrdatei liegen bleiben, weil
  Roundcubes Fehlerbehandlung die Anfrage beendet, bevor das Plugin aufräumen
  kann; unter 1.4 nur, wenn PHP am Ende der Anfrage ein zweites Mal abbricht.
  Die nächste Bearbeitung im selben Konto löscht beide. Sonst löscht Roundcube
  sie nach `temp_dir_ttl` (Standard 48 Stunden), sobald es seine alten Sitzungen
  aufräumt; so auch die Reste von 1.0.4 und älter, deren Dateiname das Konto
  nicht nennt. Mit `session_storage = 'php'` geschieht das nie von selbst; dort
  muss `bin/gc.sh` regelmäßig laufen, zum Beispiel als Cronjob. Gemessen am
  25.12.2026 mit 1.7.7, 1.6.22 und 1.4.15.
- **`messages_cache` mit SQLite:** Nach dem Bearbeiten aus der geöffneten
  Mail kann Roundcube einen Eintrag ins Fehlerlog schreiben:
  `DB Error: [19] UNIQUE constraint failed: cache_messages…`. Die Seite der
  neuen Fassung und zwei Folgeanfragen von Roundcube legen denselben
  Cache-Eintrag an, und Roundcubes Schreibweg dafür ist mit SQLite nicht
  atomar. Gemessen mit 1.7.6 in einem von 34 Durchgängen. Der Cache-Eintrag
  ist danach vorhanden, weitere Folgen hat das nicht.
- **Roundcube 1.4, sehr lange Zeilen:** Roundcube 1.4 liest den Mailkörper
  zeilenweise vom Server, 1.6 und 1.7 lesen ihn in Stücken von 1 MB. Eine
  einzelne Zeile liegt unter 1.4 deshalb ganz im Arbeitsspeicher. Gemessen
  mit 1.4.15 und `memory_limit` 64M: Bis 16 MiB in einer Zeile gelingt die
  Bearbeitung, bei 30 MiB bricht PHP mit einem Speicherfehler ab (HTTP 500
  statt einer Meldung), die Mail bleibt unverändert. Bei 48 MiB bricht PHP
  auch beim Abmelden vom IMAP-Server ab; dann bleiben Temp-Datei und
  Sperrdatei liegen (siehe „Abbruch durch PHP“). Die nächste Bearbeitung im
  selben Konto gelingt trotzdem. Unter 1.7.6 wurden dieselben Mails bearbeitet.
  Mails mit üblichen Zeilenlängen betrifft das nicht.
- **Roundcube 1.4, letzte Zeile des Körpers:** Roundcube 1.4 prüft die letzte
  Zeile eines gelesenen Mailkörpers wie eine Zeile der Serverantwort. Beginnt
  sie mit `* BYE `, schließt Roundcube seine Verbindung zum Server; das
  Plugin meldet dann, dass die neue Fassung nicht abgelegt werden konnte, und
  die Mail bleibt unverändert. Spricht Roundcube ohne LITERAL+ mit dem
  Server, gilt dasselbe für eine letzte Zeile, die mit `* BAD ` oder mit dem
  Kennzeichen des laufenden Befehls beginnt (etwa `A0006 `); das Plugin
  meldet dann, dass der Server das Ablegen nicht bestätigt hat, eine Kopie
  entsteht dabei nicht. Gemessen mit 1.4.15 an 87 solchen Mails, mit und
  ohne LITERAL+: keine verloren, keine doppelt. Unter 1.7.6 wurden alle 87
  bearbeitet.
- **Lange Betreffzeilen:** Roundcube liest einen Betreff nur bis 2048 Byte
  Rohlänge ein. Sehr lange, kodierte Betreffs, etwa 500 Emoji, zeigt Roundcube
  daher gekürzt an. Andere Mailprogramme zeigen sie vollständig. Der Dialog
  zeigt vom alten Betreff bis zu 8192 Byte Rohlänge, also alles, was das
  Plugin selbst schreiben kann; was eine Mail darüber hinaus mitbringt, wird
  abgeschnitten.
- **Text im Dialog:** Der Dialog entfaltet den alten Betreff nach RFC 5322.
  Roundcubes Liste setzt an einer Faltstelle immer genau ein Leerzeichen und
  kennt `Subject :` mit Leerzeichen vor dem Doppelpunkt nicht als Betreff. In
  diesen Fällen kann der Dialog etwas anderes zeigen als die Liste; gespeichert
  wird, was im Dialog steht. Hat der Absender Zeilenumbrüche im Betreff
  kodiert, zeigt der Dialog an ihrer Stelle ein Leerzeichen. Solange niemand
  etwas ändert, bleibt die Mail auch dann, wie sie ist.

## Tests

Alle Tests laufen in Docker-Containern gegen echte Server: Roundcube 1.7.7,
1.6.22 und 1.4.15 mit Dovecot 2.4.5. Den Zustand auf dem Server prüfen sie über
eine eigene IMAP-Verbindung, nicht über Roundcube. Vor und nach jeder
Bearbeitung vergleichen sie den SHA-256 des Körpers, jede Kopfzeile, die Flags,
INTERNALDATE und die Zahl der Mails im Ordner. Auch das Plugin selbst vergleicht
den gespeicherten Körper vor dem Löschen des Originals per SHA-256.

Die Basis-Images sind per Digest festgelegt. Python- und Composer-Pakete stehen
in Sperrdateien, Python zusätzlich mit SHA-256-Hashes; die Systempakete des
Runners kommen aus einem festen Debian-Snapshot, auch die Browserarchive werden
per SHA-256 geprüft. Für Roundcube 1.4.15 gibt es kein offizielles Image: Die
Teststufe setzt das Release-Archiv, per SHA-256 festgelegt, auf das Image
1.4.13 (PHP 7.4).

```bash
make test-all    # Roundcube 1.7.7, 1.6.22, 1.4.15 und 1.7.7 mit messages_cache
```

Dazu kommen Lasttests mit 100 gleichzeitigen Nutzern. Alle speichern im selben
Augenblick, arbeiten über längere Zeit nebeneinander, öffnen mehrere Tabs je
Konto und teilen sich einen Ordner; nach jedem Szenario wird jedes Postfach
über IMAP geprüft. Ergebnis vom 26.12.2026 unter Roundcube 1.7.7, 1.6.22 und
1.4.15: Jede Bearbeitung, die gelingen musste, gelang; jede, die die Tests
absichtlich scheitern ließen, ließ ihre Mail unverändert; keine Mail ging
verloren. Zwei Fassungen blieben nur, wo alle 100 Nutzer dieselbe Mail im
selben Augenblick speicherten (siehe „Gleichzeitige Bearbeitung“). Die
Lastumgebung nutzt PostgreSQL für Roundcubes Datenbank: Mit SQLite antwortete
Roundcube 1.4.15 bei dieser Last mit Datenbankfehlern. Die Volltextsuche des
Dovecot-Images ist in der Testumgebung aus; was sie in einem gemeinsamen
Ordner bewirkt, steht unter „Nebenwirkungen“.

```bash
make test-load-all    # Lasttests gegen Roundcube 1.7.7, 1.6.22 und 1.4.15
```

Auf dem Rechner werden nur Docker und Docker Compose gebraucht. Einzelne Läufe,
die Teststufen, die Liste der Testfälle und die Arbeit mit laufender Umgebung
beschreibt [CONTRIBUTING.md](CONTRIBUTING.md).

## Mitwirken

Fehler und Vorschläge bitte als
[Issue](https://github.com/Kaleidostar/roundcube-edit-subject/issues)
melden, Sicherheitslücken vertraulich wie in [SECURITY.md](SECURITY.md)
beschrieben. Wie man entwickelt, testet und ein Release baut und welche Fälle
die Tests abdecken, steht in [CONTRIBUTING.md](CONTRIBUTING.md), die
Änderungen je Version in [CHANGELOG.md](CHANGELOG.md).

## Lizenz

GPL-3.0-or-later, siehe [LICENSE](LICENSE).
Copyright (C) 2026 Kaleidostar.
