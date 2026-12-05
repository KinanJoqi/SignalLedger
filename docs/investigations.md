# Vom Treffer zur Fallakte

```bash
python3 ledger.py --db demo.sqlite ingest examples/auth.jsonl
python3 -m triage --db demo.sqlite sync
python3 -m triage --db demo.sqlite queue --state open
```

Der Eintrag unter `id` ist die Fall-ID. Ein Review benutzt immer die zuletzt gelesene Revision.

```bash
python3 -m triage --db demo.sqlite move "$FALL_ID" reviewing --revision 0 --operator demo --note "Zeitfenster wird geprüft"
python3 -m triage --db demo.sqlite move "$FALL_ID" closed --revision 1 --operator demo --note "Mit fiktivem Wartungsfenster abgeglichen"
python3 -m triage --db demo.sqlite show "$FALL_ID"
```

Für den Beispielaufruf setzt man `FALL_ID` auf die vollständige ID aus der Queue. `show` gibt die beteiligten Rohereignisse, die beiden Detektorparameter und jede Zustandsänderung aus. Ein Fall durchläuft open → reviewing → closed. Ein geschlossener Fall kann zur erneuten Prüfung auf reviewing gesetzt werden.

Die Identität enthält die Beleg-IDs in zeitlicher Reihenfolge, die Konto-Kennung und die Parameter. Derselbe Detektorlauf erzeugt beim Wiederholen keinen weiteren Eintrag. Verspätete Daten können eine andere Belegkette ergeben. Vorherige Akten bleiben als historische Beobachtungen abrufbar. Die Datenbank prüft Revision und Zustandswechsel innerhalb derselben Schreibtransaktion. Das Bedienerlabel wird lokal angegeben und ist kein Identitätsnachweis.
