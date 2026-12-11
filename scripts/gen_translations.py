"""Write custom_components/in_flight/translations/*.json from the texts below.

Run it as: python scripts/gen_translations.py
Then run scripts/check_translations.py, which CI runs too.

Every text has four versions: English, Dutch, Brazilian Portuguese and Swedish. The idea of keeping all versions
of a text next to each other is from the Flight Watch integration (MIT, see NOTICE).
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "custom_components" / "in_flight" / "translations"
LANGS = ("en", "nl", "pt-BR", "sv")

# key: (en, nl, pt-BR, sv)
S: dict[str, tuple[str, str, str, str]] = {
    "persons": ("People to follow", "Te volgen personen", "Pessoas a acompanhar", "Personer att följa"),
    "persons_help": (
        "Each person gets a device with a tracker and flight sensors.",
        "Elke persoon krijgt een apparaat met een tracker en vluchtsensoren.",
        "Cada pessoa recebe um dispositivo com rastreador e sensores de voo.",
        "Varje person får en enhet med en spårare och flygsensorer.",
    ),
    "user_title": ("Choose the people", "Kies de personen", "Escolha as pessoas", "Välj personer"),
    "user_desc": (
        "Choose the people who travel by plane. In Flight follows their flights with the Flightradar24 integration.",
        "Kies de personen die met het vliegtuig reizen. In Flight volgt hun vluchten met de Flightradar24-integratie.",
        "Escolha as pessoas que viajam de avião. O In Flight acompanha os voos delas com a integração Flightradar24.",
        "Välj de personer som reser med flyg. In Flight följer deras flyg med Flightradar24-integrationen.",
    ),
    "options_title": ("Change the people", "Wijzig de personen", "Altere as pessoas", "Ändra personerna"),
    "no_persons": (
        "Choose at least one person.",
        "Kies minstens één persoon.",
        "Escolha pelo menos uma pessoa.",
        "Välj minst en person.",
    ),
    "fr24_missing": (
        "The Flightradar24 integration is not installed. Install it with HACS and add it first.",
        "De Flightradar24-integratie is niet geïnstalleerd. Installeer die eerst met HACS en voeg hem toe.",
        "A integração Flightradar24 não está instalada. Instale-a com o HACS e adicione-a primeiro.",
        "Flightradar24-integrationen är inte installerad. Installera den med HACS och lägg till den först.",
    ),
    "single": (
        "In Flight is already set up. Only one entry is possible.",
        "In Flight is al ingesteld. Er is maar één item mogelijk.",
        "O In Flight já está configurado. Só é possível uma entrada.",
        "In Flight är redan konfigurerat. Bara en post är möjlig.",
    ),
    "device": ("{name} current flight", "Huidige vlucht van {name}", "Voo atual de {name}", "{name}s aktuella flyg"),
    "flights": ("Flights", "Vluchten", "Voos", "Flyg"),
    "flight_number": ("Flight number", "Vluchtnummer", "Número do voo", "Flygnummer"),
    "status": ("Status", "Status", "Status", "Status"),
    "origin": ("Origin", "Vertrekplaats", "Origem", "Avgång från"),
    "destination": ("Destination", "Bestemming", "Destino", "Destination"),
    "departure": ("Departure", "Vertrek", "Partida", "Avgång"),
    "arrival": ("Arrival", "Aankomst", "Chegada", "Ankomst"),
    "delay": ("Delay", "Vertraging", "Atraso", "Försening"),
    "progress": ("Progress", "Voortgang", "Progresso", "Framsteg"),
    "terminal": ("Terminal", "Terminal", "Terminal", "Terminal"),
    "gate": ("Gate", "Gate", "Portão", "Gate"),
    "baggage_belt": ("Baggage belt", "Bagageband", "Esteira de bagagem", "Bagageband"),
    "st_scheduled": ("Scheduled", "Gepland", "Programado", "Planerad"),
    "st_left_gate": ("Left the gate", "Van de gate vertrokken", "Saiu do portão", "Har lämnat gaten"),
    "st_in_air": ("In the air", "In de lucht", "No ar", "I luften"),
    "st_landed": ("Landed", "Geland", "Pousou", "Landat"),
    "st_arrived": ("At the gate", "Bij de gate", "No portão", "Vid gaten"),
    "st_cancelled": ("Cancelled", "Geannuleerd", "Cancelado", "Inställt"),
    # Actions
    "add_name": ("Add flight", "Vlucht toevoegen", "Adicionar voo", "Lägg till flyg"),
    "add_desc": (
        "Adds a flight for a person. It is tracked from three hours before departure.",
        "Voegt een vlucht toe voor een persoon. Hij wordt gevolgd vanaf drie uur voor vertrek.",
        "Adiciona um voo para uma pessoa. Ele é acompanhado a partir de três horas antes da partida.",
        "Lägger till ett flyg för en person. Det följs från tre timmar före avgång.",
    ),
    "remove_name": ("Remove flight", "Vlucht verwijderen", "Remover voo", "Ta bort flyg"),
    "remove_desc": (
        "Removes a flight of a person.",
        "Verwijdert een vlucht van een persoon.",
        "Remove um voo de uma pessoa.",
        "Tar bort ett flyg för en person.",
    ),
    "set_name": ("Set current flight", "Huidige vlucht instellen", "Definir voo atual", "Ställ in aktuellt flyg"),
    "set_desc": (
        "Follows a flight now. It replaces the current flight of the person.",
        "Volgt nu een vlucht. Die vervangt de huidige vlucht van de persoon.",
        "Acompanha um voo agora. Ele substitui o voo atual da pessoa.",
        "Följer ett flyg nu. Det ersätter personens aktuella flyg.",
    ),
    "clear_name": ("Clear current flight", "Huidige vlucht wissen", "Limpar voo atual", "Rensa aktuellt flyg"),
    "clear_desc": (
        "Stops following the current flight of a person. Other people on the flight keep it.",
        "Stopt met het volgen van de huidige vlucht van een persoon. Andere personen op de vlucht houden hem.",
        "Para de acompanhar o voo atual de uma pessoa. As outras pessoas no voo o mantêm.",
        "Slutar följa en persons aktuella flyg. Andra personer på flyget behåller det.",
    ),
    "f_person": ("Person", "Persoon", "Pessoa", "Person"),
    "f_person_desc": (
        "The person on the flight. It must be one of the followed people.",
        "De persoon op de vlucht. Dit moet een van de gevolgde personen zijn.",
        "A pessoa no voo. Deve ser uma das pessoas acompanhadas.",
        "Personen på flyget. Det måste vara en av de följda personerna.",
    ),
    "f_flight": ("Flight", "Vlucht", "Voo", "Flyg"),
    "f_flight_desc": (
        "The flight number, for example QR168.",
        "Het vluchtnummer, bijvoorbeeld QR168.",
        "O número do voo, por exemplo QR168.",
        "Flygnumret, till exempel QR168.",
    ),
    "f_date": ("Date", "Datum", "Data", "Datum"),
    "f_date_add": (
        "The date of the departure. Leave it empty to use the next flight that Flightradar24 knows within 36 hours.",
        "De datum van vertrek. Laat leeg voor de eerstvolgende vlucht die Flightradar24 kent binnen 36 uur.",
        "A data da partida. Deixe vazio para usar o próximo voo que o Flightradar24 conhece em 36 horas.",
        "Avgångsdatum. Lämna tomt för nästa flyg som Flightradar24 känner till inom 36 timmar.",
    ),
    "f_date_remove": (
        "The date of the departure. Needed only when the person has the flight on more than one date.",
        "De datum van vertrek. Alleen nodig als de persoon de vlucht op meer dan één datum heeft.",
        "A data da partida. Só é necessária se a pessoa tiver o voo em mais de uma data.",
        "Avgångsdatum. Behövs bara om personen har flyget på fler än ett datum.",
    ),
    # Errors of the actions
    "e_not_a_traveler": (
        "{person} is not followed by In Flight. Add the person in the options of the integration.",
        "{person} wordt niet gevolgd door In Flight. Voeg de persoon toe in de opties van de integratie.",
        "{person} não é acompanhada pelo In Flight. Adicione a pessoa nas opções da integração.",
        "{person} följs inte av In Flight. Lägg till personen i integrationens alternativ.",
    ),
    "e_invalid_flight": (
        "“{flight}” is not a flight number like QR168.",
        "“{flight}” is geen vluchtnummer zoals QR168.",
        "“{flight}” não é um número de voo como QR168.",
        "“{flight}” är inte ett flygnummer som QR168.",
    ),
    "e_date_in_past": (
        "The date {date} is in the past.",
        "De datum {date} ligt in het verleden.",
        "A data {date} está no passado.",
        "Datumet {date} ligger i det förflutna.",
    ),
    "e_flightradar24_not_ready": (
        "The Flightradar24 integration is not available.",
        "De Flightradar24-integratie is niet beschikbaar.",
        "A integração Flightradar24 não está disponível.",
        "Flightradar24-integrationen är inte tillgänglig.",
    ),
    "e_flightradar24_refused": (
        "Flightradar24 did not accept the flight {flight}.",
        "Flightradar24 heeft de vlucht {flight} niet geaccepteerd.",
        "O Flightradar24 não aceitou o voo {flight}.",
        "Flightradar24 godtog inte flyget {flight}.",
    ),
    "e_flight_not_found": (
        "Flightradar24 does not know the flight {flight}.",
        "Flightradar24 kent de vlucht {flight} niet.",
        "O Flightradar24 não conhece o voo {flight}.",
        "Flightradar24 känner inte till flyget {flight}.",
    ),
    "e_flight_too_far": (
        "Flightradar24 shows no flight {flight} that is under way or leaves within 36 hours. Give a date.",
        "Flightradar24 toont geen vlucht {flight} die onderweg is of binnen 36 uur vertrekt. Geef een datum op.",
        "O Flightradar24 não mostra nenhum voo {flight} em andamento ou que parta em 36 horas. Informe uma data.",
        "Flightradar24 visar inget flyg {flight} som är på väg eller avgår inom 36 timmar. Ange ett datum.",
    ),
    "e_leg_not_found": (
        "{person} has no flight {flight}.",
        "{person} heeft geen vlucht {flight}.",
        "{person} não tem o voo {flight}.",
        "{person} har inget flyg {flight}.",
    ),
    "e_several_dates": (
        "The flight {flight} is on several dates ({dates}). Give a date.",
        "De vlucht {flight} staat op meerdere datums ({dates}). Geef een datum op.",
        "O voo {flight} está em várias datas ({dates}). Informe uma data.",
        "Flyget {flight} finns på flera datum ({dates}). Ange ett datum.",
    ),
    "e_no_flight_number": (
        "“{title}” has no flight number. Write the flight number in the title, for example KL705.",
        "“{title}” bevat geen vluchtnummer. Schrijf het vluchtnummer in de titel, bijvoorbeeld KL705.",
        "“{title}” não tem número de voo. Escreva o número do voo no título, por exemplo KL705.",
        "“{title}” har inget flygnummer. Skriv flygnumret i titeln, till exempel KL705.",
    ),
    "e_no_person": (
        "Write who is on the flight in the description, for example “Anna” or “both”. The people are: {people}.",
        "Schrijf in de beschrijving wie er meevliegt, bijvoorbeeld “Anna” of “both”. De personen zijn: {people}.",
        "Escreva na descrição quem está no voo, por exemplo “Anna” ou “both”. As pessoas são: {people}.",
        "Skriv i beskrivningen vem som är på flyget, till exempel “Anna” eller “both”. Personerna är: {people}.",
    ),
    "e_unknown_person": (
        "“{name}” is not one of the people that In Flight follows. The people are: {people}.",
        "“{name}” is geen van de personen die In Flight volgt. De personen zijn: {people}.",
        "“{name}” não é uma das pessoas que o In Flight acompanha. As pessoas são: {people}.",
        "“{name}” är inte en av de personer som In Flight följer. Personerna är: {people}.",
    ),
    "e_ambiguous_person": (
        "“{name}” fits more than one person. Use the full name. The people are: {people}.",
        "“{name}” past bij meer dan één persoon. Gebruik de volledige naam. De personen zijn: {people}.",
        "“{name}” corresponde a mais de uma pessoa. Use o nome completo. As pessoas são: {people}.",
        "“{name}” passar på mer än en person. Använd hela namnet. Personerna är: {people}.",
    ),
    "e_event_not_found": (
        "The flight {uid} is not in the calendar any more. Reload the calendar.",
        "De vlucht {uid} staat niet meer in de agenda. Laad de agenda opnieuw.",
        "O voo {uid} não está mais no calendário. Recarregue o calendário.",
        "Flyget {uid} finns inte längre i kalendern. Ladda om kalendern.",
    ),
    "e_repeat_not_supported": (
        "A flight cannot repeat. Add each flight on its own day.",
        "Een vlucht kan zich niet herhalen. Voeg elke vlucht op de eigen dag toe.",
        "Um voo não pode se repetir. Adicione cada voo no seu próprio dia.",
        "Ett flyg kan inte upprepas. Lägg till varje flyg på sin egen dag.",
    ),
    "e_not_loaded": (
        "In Flight is not set up.",
        "In Flight is niet ingesteld.",
        "O In Flight não está configurado.",
        "In Flight är inte konfigurerat.",
    ),
}


def build(index: int) -> dict:
    def t(key: str) -> str:
        return S[key][index]

    def field(name: str, desc: str) -> dict:
        return {"name": t(name), "description": t(desc)}

    def action(name: str, desc: str, fields: dict) -> dict:
        return {"name": t(name), "description": t(desc), "fields": fields}

    person = field("f_person", "f_person_desc")
    flight = field("f_flight", "f_flight_desc")
    return {
        "config": {
            "step": {
                "user": {
                    "title": t("user_title"),
                    "description": t("user_desc"),
                    "data": {"persons": t("persons")},
                    "data_description": {"persons": t("persons_help")},
                }
            },
            "error": {"no_persons": t("no_persons")},
            "abort": {"flightradar24_missing": t("fr24_missing"), "single_instance_allowed": t("single")},
        },
        "options": {
            "step": {
                "init": {
                    "title": t("options_title"),
                    "data": {"persons": t("persons")},
                    "data_description": {"persons": t("persons_help")},
                }
            },
            "error": {"no_persons": t("no_persons")},
        },
        "device": {"traveler": {"name": t("device")}},
        "entity": {
            "calendar": {"flights": {"name": t("flights")}},
            "sensor": {
                **{
                    key: {"name": t(key)}
                    for key in (
                        "flight_number",
                        "origin",
                        "destination",
                        "departure",
                        "arrival",
                        "delay",
                        "progress",
                        "terminal",
                        "gate",
                        "baggage_belt",
                    )
                },
                "status": {
                    "name": t("status"),
                    "state": {
                        name: t(f"st_{name}")
                        for name in ("scheduled", "left_gate", "in_air", "landed", "arrived", "cancelled")
                    },
                },
            },
        },
        "services": {
            "add_flight": action(
                "add_name", "add_desc", {"person": person, "flight": flight, "date": field("f_date", "f_date_add")}
            ),
            "remove_flight": action(
                "remove_name",
                "remove_desc",
                {"person": person, "flight": flight, "date": field("f_date", "f_date_remove")},
            ),
            "set_current_flight": action("set_name", "set_desc", {"person": person, "flight": flight}),
            "clear_current_flight": action("clear_name", "clear_desc", {"person": person}),
        },
        "exceptions": {key[2:]: {"message": t(key)} for key in S if key.startswith("e_")},
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for index, lang in enumerate(LANGS):
        text = json.dumps(build(index), indent=2, ensure_ascii=False) + "\n"
        (OUT / f"{lang}.json").write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
