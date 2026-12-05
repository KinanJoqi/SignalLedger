# SignalLedger

Warum taucht für ein Konto ein Hinweis auf, für ein anderes mit ähnlich vielen Fehlanmeldungen keiner? SignalLedger speichert pseudonyme Anmeldeereignisse lokal in SQLite. Jeder Treffer enthält die IDs der auslösenden Ereignisse. Damit lässt sich das Ergebnis am Rohdatensatz nachvollziehen.

## Ermittlungsfälle mit nachvollziehbarer Historie

Aus einem Treffer lässt sich eine dauerhafte Fallakte erstellen. Sie hält die Detektorparameter, die ursprünglichen Beleg-IDs und alle Bearbeitungsschritte fest. Zwei Personen, die dieselbe ältere Revision bearbeiten, können sich ihre Änderung nicht unbemerkt überschreiben.

```bash
python3 ledger.py --db demo.sqlite ingest examples/auth.jsonl
python3 -m triage --db demo.sqlite sync
python3 -m triage --db demo.sqlite queue --state open
```

Ein erneuter Sync erkennt vorhandene Akten. `move` dokumentiert Prüfung, Abschluss oder Wiederaufnahme. `show` verbindet die Entscheidungen wieder mit den einzelnen Anmeldeereignissen. [Vollständiger Ablauf mit Zustandsmodell](docs/investigations.md)

## Beispiel ausführen

Python 3.10+ genügt. Starte im Projektordner.

```bash
python3 ledger.py --db demo.sqlite ingest examples/auth.jsonl
python3 ledger.py --db demo.sqlite alerts --window 300 --threshold 3
python3 -m unittest discover -s tests
```

Der Import fügt fünf Ereignisse ein. Ein zweiter Lauf meldet fünf Duplikate. Die Auswertung nennt `demo-07` und die Belege `a1`, `a2`, `a3`. Der erste und dritte Fehler liegen genau 300 Sekunden auseinander.

## Vom Datensatz zum Treffer

1. Der Import erwartet je Zeile die vier Felder `id`, `actor`, `outcome` und `at`. Der Zeitstempel braucht einen UTC-Offset und Sekundengenauigkeit. Erlaubte Ergebnisse sind `success` und `failure`.
2. SQLite behandelt jede Datei als eine Transaktion. Dieselbe ID mit identischem Inhalt darf mehrfach vorkommen. Eine abweichende Wiederholung bricht den gesamten Import ab. Ein Index ordnet Ereignisse pro Konto und Zeitpunkt. Gleichstände entscheidet die Ereignis-ID.
3. Das Fenster schließt beide Grenzen ein. Ein Treffer entsteht, sobald die Zahl der Fehler von unterhalb der Schwelle auf die Schwelle steigt. Weitere Fehler lösen erst dann wieder aus, wenn zuvor genügend frühere Fehler abgelaufen sind. Erfolge werden gespeichert und verändern das Fehlerfenster nicht.

Der Bericht verarbeitet den sortierten Bestand in einem Durchlauf. Im Speicher liegen höchstens die jüngsten Belege bis zur gewählten Schwelle und das nächste Ereignis. Verspätete Einträge fließen beim nächsten Bericht in die zeitliche Reihenfolge ein. Ein Treffer allein erlaubt keine Aussage über die Ursache.

## Grenzen

Die Beispieldaten sind erfunden. Das Werkzeug arbeitet mit lokalen Dateien und fragt keine Konten oder Dienste ab. Rohdatenbank und Ausgaben enthalten die übergebenen Benutzerkennungen. Für einen geteilten Bericht eignen sich pseudonyme Kennungen.
