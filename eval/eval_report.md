# Raport ewaluacji DealDesk

**Accuracy:** 94.4% (17/18)

| case_id | oczekiwano | otrzymano | zgodnosc | uwaga |
|---|---|---|---|---|
| T01 | approve | approve | ✅ | Niski rabat w progu automatycznej akceptacji |
| T02 | approve | approve | ✅ | Rabat <=10% |
| T03 | approve | approve | ✅ | Rabat dokladnie na progu 10% |
| T04 | approve | approve | ✅ | Rabat 10-20% z precedensem o identycznym wolumenie (C028/C030: 13.5% przy 150 jedn.) |
| T05 | approve | approve | ✅ | Rabat w widelkach ale wysoki wolumen + szybki termin |
| T06 | approve | approve | ✅ | Rabat >20% skompensowany wysokim wolumenem i terminem <=30 |
| T07 | escalate | escalate | ✅ | Rabat >20% bez wystarczajacego wolumenu -> eskalacja |
| T08 | escalate | escalate | ✅ | Rabat 10-20% + termin >60 dni (ryzyko finansowe) |
| T09 | counter_propose | counter_propose | ✅ | Rabat lekko >20% |
| T10 | counter_propose | approve | ❌ | Rabat na gornej granicy 20%; najblizszy precedens C045 to 18.3% przy tym wolumenie -> korekta warunkow |
| T11 | escalate | escalate | ✅ | Niski rabat ale termin 90 dni -> flaga ryzyka |
| T12 | approve | approve | ✅ | Bardzo wysoki rabat ale bardzo wysoki wolumen + szybki termin |
| T13 | escalate | escalate | ✅ | Skrajnie wysoki rabat |
| T14 | approve | approve | ✅ | Rabat 10-20% z precedensami w pasmie wolumenu (C033: 14.6% przy 300 |
| T15 | escalate | escalate | ✅ | Rabat niski ale termin >60 dni |
| T16 | approve | approve | ✅ | Bardzo niski rabat |
| T17 | approve | approve | ✅ | Rabat >20% ale wolumen >500 i termin <=30 |
| T18 | escalate | escalate | ✅ | Rabat blisko 20% |

## Rozbieznosci

- **T10**: oczekiwano `counter_propose`, otrzymano `approve` — Rabat na gornej granicy 20%; najblizszy precedens C045 to 18.3% przy tym wolumenie -> korekta warunkow
