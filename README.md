# Nedbetalingskalkulator

Interaktive TUI-verktøy for å analysere bustadlån, ekstra innbetalingar, og fondssparing som alternativ.

## Føresetnader

- Python 3 (brukar berre standardbiblioteket)

## Filer

| Fil | Skildring |
|---|---|
| `nedbetaling.py` | Kalkulator for ekstra innbetalingar og samanlikning mot fondssparing |
| `fondssparing_breakeven.py` | Finn tidspunktet der fondssparing (netto etter skatt) dekkjer restlånet |
| `nedbetalingsplan.json` | Din faktiske nedbetalingsplan (ikkje i versjonskontroll) |
| `nedbetalingsplan-sample.json` | Eksempel med fiktivt lån på 4 mill. kr |

## Bruk

### Nedbetalingskalkulator

```bash
python3 nedbetaling.py
```

Viser korleis ekstra månadlege innbetalingar påverkar lånet ditt:

- Kor mykje tid og renter du sparar
- Samanlikning av tre strategiar:
  - **Alt A** – Spar i fond i staden for ekstra nedbetaling
  - **Alt B** – Nedbetal lånet først, så investér frigjort betaling + ekstra i fond
  - **Alt C** – Nedbetal lånet først, så investér berre den frigjorte lånebetalinga i fond

### Fondssparing breakeven

```bash
python3 fondssparing_breakeven.py
```

Finn tidspunktet der fondsverdien (netto etter skatt) er lik restlånet, slik at du i teorien kan innfri lånet med fondet. Viser milepålar (25/50/75/100 %) og årleg utvikling.

### Navigering i TUI

| Tast | Handling |
|---|---|
| `Tab` / pil ned | Neste felt |
| Pil opp | Førre felt |
| `PgUp` / `PgDn` | Scrolle |
| `q` | Avslutt |

## Generere din eigen `nedbetalingsplan.json`

Begge programma les låneinformasjonen frå `nedbetalingsplan.json` i same katalog. Fila må følge formatet i `nedbetalingsplan-sample.json`.

### Format

```json
{
  "nedbetalingsplan": {
    "månedlig": [
      {
        "dato": "25.04.26",
        "aBetale": 23410,
        "renter": 16633,
        "avdrag": 6727,
        "omkostninger": 50,
        "restgjeld": 3993273
      }
    ],
    "årssummer": [
      {
        "år": 2026,
        "aBetale": 210693,
        "renter": 148683,
        "avdrag": 61560,
        "omkostninger": 450,
        "restgjeld": 3938440
      }
    ],
    "totalt": {
      "aBetale": 7023091,
      "renter": 3008091,
      "avdrag": 4000000,
      "omkostninger": 15000,
      "restgjeld": 0
    }
  }
}
```

### Felt-skildring

| Felt | Skildring |
|---|---|
| `dato` | Betalingsdato (dd.mm.åå) |
| `aBetale` | Totalbeløp å betale (renter + avdrag + omkostningar) |
| `renter` | Rentedelen av betalinga |
| `avdrag` | Avdragsdelen av betalinga |
| `omkostningar` | Gebyr/termingebyr |
| `restgjeld` | Attståande gjeld etter betalinga |

### Generere med AI-agent

Du kan bruke ein AI-agent (t.d. OpenCode, ChatGPT, Claude) til å lage fila basert på dine lånetal. Gi agenten denne prompten:

> Lag ei fil `nedbetalingsplan.json` basert på formatet i `nedbetalingsplan-sample.json`.
>
> Mitt lån:
> - Lånebeløp: [ditt beløp] kr
> - Nominell rente: [din rente] %
> - Løpetid: [tal] år
> - Månedleg termingebyr: [beløp] kr
>
> Generer månadslinjer for dei første 5 åra, årssummar for heile løpetida, og korrekte totalar. Bruk annuitetsmodell.

### Generere manuelt

Du kan òg hente nedbetalingsplanen frå nettbanken din. Dei fleste norske bankar viser nedbetalingsplan med same informasjon. Konverter tala til JSON-formatet over.

### Prøvekøyring med eksempelfila

For å teste utan eigne lånetal, kopier eksempelfila:

```bash
cp nedbetalingsplan-sample.json nedbetalingsplan.json
python3 nedbetaling.py
```
