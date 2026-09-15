# Etikövning tisdag 15/9, c:a 11:30–12:00

## Fråga 1 — Vilka data har ni idag, kommer nya data att tillkomma, och rör data specifika personer?

Starta med systemet ni har idag:

- [ ] Träningsdata: vad finns där, och är något av det om specifika personer?
    Vår träningsdata består uteslutande av GTFS-data (General Transit Feed Specification) för Stockholms kollektivtrafik. Detta är öppna, publika data som tillhandahålls av Trafiklab AB och innehåller ingen personinformation.
    Eventuell expansion i form av ny data som diskuterats i grupparbetet är främst fler tunnelbanestationer, och kommer alltså också endast bestå av GTFS-data. 

- [ ] Databas: vad lagras i Neon, vem är ansvarig för det, och när kommer det att raderas efter kursen?
    I Neon lagrar vi just nu historisk data om trafikläget och resan (rese-ID, riktning, perronginformation).
    Ansvarig för Neon är Mathias.
    Vi har tillstånd att använda databasen under kursens gång, och därefter behöver vi be om vidare tillstånd att lagra datan, om vi vill fortsätta utveckla produkten. 

- [ ] Ert eget repo och secrets: är något personligt committat någonstans?
    Vi har inte commitat några tokens eller liknande av misstag. Vi har kontrollerat att .env och övriga 'hemliga' filer listas i Gitignore. Det har dock skett läckor av nycklar/tokens till LLM:s, dessa har blivit revoked/renewed.

- [ ] Framtida API: när ni publicerar prediktionstjänsten, vad kommer ni att logga om varje anrop? Vem behöver tillgång till den informationen och hur länge kommer den att sparas?
    Vi är i nuläget endast intresserade av eventuella felmeddelanden som användaren stöter på. IP-address osv kan maskas helt och hållet.
    Om vi beslutar längre fram att logga något, kommer det lagras lika länge som databasen (projektets tid).       

## Fråga 2 — Vad får ni göra med de data ni hämtat?

Datakällor:
https://www.trafiklab.se/sv/api/
https://www.trafiklab.se/sv/api/our-apis/sl/licence/#term-and-termination
Licens: Creative Commons Attribution-license

Samtliga kontrollerade 15/9 2026. 

Våra personliga API-nycklar har en begränsning på antal anrop (100.000 st). Därefter måste 
man ansöka om uppgradering. 

Licensen CC BY säger att vi får kopiera, distribuera och processa datan,
med krav på att datan attribueras Samtrafiken i Sverige AB. Datan får användas i 
maskininlärningssyfte. 

Vi får återpublicera realtidsdatan - inte KoDa historisk data. Datan får inte sparas permanent i egen databas utan tillstånd. 
Vi har fått utökat tillstånd att spara datan (länk nedan), och hävdar dessutom att vi inte kopierar databasen
i befintligt skick eftersom vi endast använder oss av historisk data för en station (Rågsved).

Godkännande för vår databashantering i projektet finns öppet i supportforumet:
https://support.trafiklab.se/org/trafiklabse/d/machine-learningprediction/?subscription=kkho7xclo8r0ltxo14s176o61h8pwb5k#c5040771

Lyder er nuvarande lösning villkoren? 
    Ja

---

## Fråga 3 — Vem blir påverkad av era prediktioner?

Beskriv en specifik person och hur den kan påverkas.
    En person som skyndar sig för att hinna med tunnelbanan i Rågsved kan få en prediktion på eventuell försening som gör att den kan räkna med mer tid att hinna.
    En felprediktion kan göra att personen missar en tunnelbanan som faktiskt kommer i tid eller har mindre försening än prediktionen sagt. 

- Vem tjänar på att en prognos är korrekt? Vad kan de göra som andra inte kan?
    En användare av tjänsten kan med en korrekt prediktion få mer tid på sig att ta sig till tunnelbanan, 
    samt få en bättre utgångspunkt för att förutse ankomsttid, hinna med byten i kollektivtrafiken, mm. 

- Vem kan inte agera på prediktionen alls och varför?
    Vår prediktion gäller bara personer som startar sin resa i Rågsved, övriga användare av kollektivtrafiken kan inte använda vår tjänst. Smartphone/dator krävs. 

- Är ett fel på t ex 30% ett lika stort problem för båda grupperna?
    Nej. Ett fel på 30% påverkar bara de som anpassar sin resa från Rågsved efter vad prediktionen säger. 

- Hur stort ansvar har ni att berätta om modellens begränsningar?
    Vi behöver tydliggöra för användaren att modellens output bör tolkas med sunt omdöme, snarare än tas för given som absolut sanning.
    AI kan alltid ha fel och prediktionen är en (kvalificerad) gissning. 

---

## Fråga 4 — Förändras något om systemet skalas upp, säljs, eller automatiseras?

Välj en av dessa tre förändringar (**uppskalning**, försäljning, automatisering).

Vi väljer uppskalning i form av:
Fler stationer (ger fler användare)
Addera trafikläge, väder

Endast fler användare kommer att ha ett 'tak' eftersom modellen just nu endast kan användas av passagerare från Rågsved. 

**Om systemet skalades upp rejält** Vad händer då med prediktionerna? 
    Att skala upp modellen så att den inkluderar väder och trafikläge tror vi kan ge en mer träffsäker prediktion. 

    Målet med modellen är att göra det enklare att åka tunnelbana, eftersom den skall ge en bättre bild av
    när tåget faktiskt kommer. Det kan i sin tur förändra passagerarflöden och belastning på dessa turer. 
       

---

## Innan ni går på lunch

- [ ] Arbetsbladet är ifyllt och committat.
- [ ] **En** av de fyra frågorna är utvald till den fråga ni ska presentera på torsdag under 2-3 minuter.
- [ ] Alla i gruppen har läst alla svar: vem som helst av er kan få frågan på torsdag.