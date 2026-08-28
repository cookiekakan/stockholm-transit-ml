# team1 — Backlog / GitHub Projects-kort

Förslag på issues, grupperade efter kursens närmaste milstolpar.

---

## Milstolpe 1 — Laddbar basmodell + historisk data i repot (4/9)

1. **Läs senaste raw-fil automatiskt**
   Implementera `glob` + `max(..., key=st_mtime)` i `transform_realtime.py` så transformeringen alltid hittar senaste snapshoten. *(Fas 2.2, pågår)*

2. **Skriv Silver-data till Parquet**
   Byt output i transformationen från utskrift/CSV till Parquet-filer under `data/processed/realtime/`. *(Fas 3)*

3. **Samla in fler raw-snapshots**
   Låt `run_realtime_collector.py` gå kontinuerligt några dagar så det finns tillräckligt med historik att bygga dataset av.

4. **Bygg historiskt dataset av flera snapshots**
   Kombinera flera Silver-filer till ett dataset, hantera dubbletter (samma `trip_id` observerad flera gånger). *(Fas 4)*

5. **Enkel datavalidering innan träning**
   Kontrollera att `delay` är numeriskt, `scheduled` går att tolka som datetime, `trip_id` finns. Räcker med enkla asserts än så länge. *(förenklad Fas 5)*

6. **Enkla features för baseline**
   Tid på dagen, veckodag, station, linje, tidigare observerad delay. *(förenklad Fas 6)*

7. **Träna baseline-modell**
   Enkel modell (t.ex. linjär regression eller medelvärdesbaserad) som predikterar delay. *(förenklad Fas 7)*

8. **Spara modellartefakt i repot**
   Spara modellen (pickle/joblib) + metadata: träningsdatum, features, ev. metrics. *(förenklad Fas 8)*

9. **README: hur man laddar modellen**
   Kort instruktion så "laddbar" faktiskt går att verifiera, t.ex. ett litet script `load_model.py`.

---

## Milstolpe 2 — Data governance-uppgiften, avsnitt 5 (11/9)

> Innehållet i "avsnitt 5" fanns inte i det underlag jag fick — kolla mot kursens standarduppgiftsdokument och justera nedan efter det.

10. **Läs igenom kursens standarduppgift, avsnitt 5 (data governance)**
    Sammanställ vad som ska ingå i dokumentet.

11. **Skriv data governance-dokument**
    Utkast baserat på hur ni faktiskt hanterar `.env`, hemligheter och rådata i `data/raw/` — referera gärna till hur ni rutinmässigt roterar API-nycklar efter tidigare incident.

---

## Milstolpe 3 — Redovisning i grupp (17/9)

Sprint 2: driftsättning av inferenstjänsten.

12. **Bygg FastAPI-endpoint `/predict`**
    Ta emot avgång/station/tid som input, returnera predikterad delay som JSON. *(Fas 9)*

13. **Health-endpoint**
    Enkel `/health` som visar att tjänsten lever — bra att kunna visa på redovisningen.

14. **Testa API:t lokalt end-to-end**
    Från raw-data → modell → API-svar, så ni har ett fungerande flöde att demonstrera.

15. **Förbered demo till redovisningen**
    Bestäm vem som visar vad under de 15 minuterna, ha ett kört exempel redo.

16. **Förbered svar på förväntade frågor**
    T.ex. varför Trafiklab Realtime API valdes före GTFS Sweden 3, hur ni hanterar dubbletter/canceled trips.

---

## Milstolpe 4 — Publik URL fungerar + sprintgranskning (24/9)

Sprint 2 forts.: spårbarhet, loggning, monitorering.

17. **Dockerisera API:t**
    Skriv `Dockerfile`, testa att bygga och köra containern lokalt. *(Fas 10)*

18. **Sätt environment variables/secrets korrekt i containern**
    Se till att `.env`-hemligheter (Trafiklab-nycklar, Neon-connection string) hanteras säkert och inte hamnar i imagen.

19. **Deploya till publik URL**
    Välj plattform (t.ex. Fly.io, Railway, Render) — stäm av med Balder vad som passar kursen/budget.

20. **Lägg till strukturerad loggning i API:t**
    Så att requests, fel och predictions går att spåra. *(del av Fas 13)*

21. **Verifiera publik URL fungerar end-to-end**
    Testa `/predict` från utsidan, inte bara lokalt, innan sprintgranskningen.

22. **Förbered inför sprintgranskning 24/9**
    Sammanfatta vad som är klart, vad som återstår, ev. blockerare att lyfta.

---

## Att flagga med Balder

- Docker + publik deployment till 24/9 är ett stort hopp från var projektet står nu (Fas 2 i Balders plan). Värt att stämma av om en enklare lokal demo räcker, eller om läraren kräver full produktionsdeploy redan då.
- Innehållet för milstolpe 2 (avsnitt 5, data governance) är en gissning — dubbelkolla mot kursens egna instruktioner.
