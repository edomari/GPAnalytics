from typing import Any, Generator

import requests

API_BASE_URL = "https://api.motogp.pulselive.com/motogp/v1"

def get_all_season_years()-> list:
    resp = requests.get(API_BASE_URL + "/results/seasons").json()
    return [(resp[i]['id'], resp[i]['year']) for i in range(len(resp))]

def get_every_race_name(season_uuid: str)-> list[Any]:
    resp = requests.get(API_BASE_URL + f"/results/events?seasonUuid={season_uuid}&isFinished=True").json()
    return [(resp[i]['id'], resp[i]['sponsored_name']) for i in range(len(resp)) if resp[i]['test'] == False]

def get_categoryId_by_eventId(event_id: str):
    resp = requests.get(API_BASE_URL + f"/results/categories?eventUuid={event_id}").json()
    return [(resp[i]['id'], resp[i]['name']) for i in range(len(resp))]

def get_sessions_by_eventId(event_id: str, category_id: str):
    resp = requests.get(API_BASE_URL + f"/results/sessions?eventUuid={event_id}&categoryUuid={category_id}").json()
    return [(f"{resp[i]['type']}{resp[i]['number'] if resp[i]['number'] is not None else ''}", resp[i]["session_files"]) for i in range(len(resp))]



def get_event_id_by_race_name(year: int, race_name: str)-> list[Any]:
    resp = requests.get(API_BASE_URL + f"/events?seasonYear={year}").json()
    return [resp[i]['id'] for i in range(len(resp)) if resp[i]['name'] == race_name]

def get_event_id_by_race_acronym(year: int, acronym: str) -> str | None:
    resp = requests.get(API_BASE_URL + f"/events?seasonYear={year}").json()
    return next((item["id"] for item in resp if item["shortname"] == acronym),None)

def get_every_race_categories(year: int, acronym: str)-> list[Any]:
    event_id = get_event_id_from_race(year, acronym)
    resp = requests.get(API_BASE_URL + f"/results/categories?eventUuid={event_id}").json()
    return [(item['name'],item['id']) for item in resp]

def get_season_id_by_year(year: int) -> str | None:
    resp = requests.get(API_BASE_URL + "/results/seasons").json()
    return next((item["id"] for item in resp if item["year"] == year), None)

def get_category_id(year: int, acronym: str, category: str)-> Any | None:
    event_id = get_event_id_from_race(year, acronym)
    resp = requests.get(API_BASE_URL + f"/results/categories?eventUuid={event_id}").json()
    return next((item['id'] for item in resp if category in item['name']), None)

def get_event_id_from_race(year: int, acronym: str):
    season_id = get_season_id_by_year(year)
    resp = requests.get(API_BASE_URL + f"/results/events?seasonUuid={season_id}&isFinished=True").json()
    return next((item["id"] for item in resp if item["short_name"] == acronym), None)

def get_every_race_category_sessions(year: int, acronym: str, category: str) -> list[Any]:
    event_id = get_event_id_from_race(year, acronym)
    category_id = get_category_id(year, acronym, category)
    print(f"{API_BASE_URL}/results/sessions?eventUuid={event_id}&categoryUuid={category_id}")
    resp = requests.get(f"{API_BASE_URL}/results/sessions?eventUuid={event_id}&categoryUuid={category_id}").json()
    return [(item['type'], item['id']) for item in resp]

def get_session_info(session_uuid: str):
    resp = requests.get(f"{API_BASE_URL}/results/sessions/{session_uuid}").json()
    print(resp)

def get_race_entry_list(year: int, acronym: str, category: str) -> list[Any]:
    event_id = get_event_id_from_race(year, acronym)
    category_id = get_category_id(year, acronym, category)
    url = f"{API_BASE_URL}/results/event/{event_id}/category/{category_id}/grid"
    resp = requests.get(url).json()
    return [item['rider']['full_name'] for item in resp]

def get_grid_positions(year: int, acronym: str, category: str):
    event_id = get_event_id_from_race(year, acronym)
    category_id = get_category_id(year, acronym, category)
    url = f"{API_BASE_URL}/results/event/{event_id}/category/{category_id}/grid"
    print(url)
    resp = requests.get(url).json()
    return [item['rider']['full_name'] for item in resp]

def get_race_acronym_from_name(year: int, name: str):
    resp = requests.get(API_BASE_URL + f"/events?seasonYear={year}").json()
    return [resp[i]['shortname'] for i in range(len(resp)) if resp[i]['name'] == name]

def get_race_session_from_name(year: int, name: str):
    resp = requests.get(API_BASE_URL + f"/events?seasonYear={year}").json()
    return [resp[i]['shortname'] for i in range(len(resp)) if resp[i]['name'] == name]

def get_events_list(year: int, event_type: str, output: str) -> list:
    """
    Get acronym list of every event for given year.
    :param year: integer corresponding to the year.
    :param event_type: type of event [MEDIA, TESTS, GP, ALL]
    :param output
    :return: list of every event acronym, MEDIA events NOT included.
    """
    resp = requests.get(API_BASE_URL + f"/events?seasonYear={year}").json()
    return [resp[i][output] for i in range(len(resp)) if resp[i]["kind"] == event_type or event_type == "ALL"]

if __name__ == "__main__":
    #print(get_every_race_name(2025))
    #print(get_race_entry_list(2026, 'THA', 'MotoGP'))
    #print(get_event_id_from_race(2025, 'SPA'))
    #print(get_all_season_years()) # 2026 uuid e88b4e43-2209-47aa-8e83-0e0b1cedde6e
    #print(get_every_race_name("e88b4e43-2209-47aa-8e83-0e0b1cedde6e")) # 2026 f3fd8ba7-2966-46bd-8687-b92047f5e733 thailand event_id
    #print(get_categoryId_by_eventId('f3fd8ba7-2966-46bd-8687-b92047f5e733'))
    print(get_sessions_by_eventId("f3fd8ba7-2966-46bd-8687-b92047f5e733", "e8c110ad-64aa-4e8e-8a86-f2f152f6a942"))