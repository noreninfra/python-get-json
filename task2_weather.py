"""Задание 2. Текущая погода в городе по данным OpenWeather."""

import json
import os
import socket
import ssl
from http.client import IncompleteRead
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


GEO_URL = "https://api.openweathermap.org/geo/1.0/direct"
WEATHER_URL = "https://api.openweathermap.org/data/2.5/weather"
ENV_FILE = Path(__file__).resolve().with_name(".env")


def load_api_key():
    """Сначала проверяем переменную окружения, затем файл рядом со скриптом."""
    api_key = os.getenv("OPENWEATHER_API_KEY", "").strip()
    if api_key:
        return api_key

    try:
        lines = ENV_FILE.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeError):
        raise SystemExit("Проверьте доступ к файлу .env и его кодировку UTF-8.") from None

    for line in lines:
        name, separator, value = line.partition("=")
        if separator and name.strip() == "OPENWEATHER_API_KEY":
            return value.strip().strip("\"'").strip()
    return ""


def network_message(reason):
    """Не выводим полный адрес запроса, так как в нём есть ключ."""
    if isinstance(reason, socket.gaierror):
        message = "DNS не смог определить адрес api.openweathermap.org"
    elif isinstance(reason, ssl.SSLCertVerificationError):
        message = "Не удалось проверить сертификат OpenWeather"
    elif isinstance(reason, ssl.SSLError):
        message = "Ошибка защищённого соединения с OpenWeather (TLS)"
    elif isinstance(reason, (TimeoutError, socket.timeout)):
        message = "Истекло время ожидания ответа OpenWeather"
    elif isinstance(reason, ConnectionRefusedError):
        message = "В подключении к OpenWeather отказано"
    elif isinstance(reason, (ConnectionError, IncompleteRead)):
        message = "Соединение с OpenWeather прервалось"
    else:
        message = "Не удалось подключиться к OpenWeather"
    code = getattr(reason, "winerror", None) or getattr(reason, "errno", None)
    return f"{message} (код {code})." if code else f"{message}."


def get_json(url, params):
    """Кодируем параметры, в том числе пробелы и кириллицу в названии города."""
    query = urlencode(params)
    request = Request(f"{url}?{query}", method="GET")
    for attempt in range(2):
        try:
            with urlopen(request, timeout=10) as response:
                return json.load(response)
        except HTTPError:
            # Сервер уже прислал ответ. Его код обрабатывается в main().
            raise
        except (OSError, IncompleteRead) as error:
            reason = error.reason if isinstance(error, URLError) else error
            if attempt == 0 and not isinstance(reason, ssl.SSLCertVerificationError):
                sleep(1)
                continue
            step = "Поиск координат города" if url == GEO_URL else "Запрос погоды"
            raise ConnectionError(f"{step}. {network_message(reason)}") from None


def get_weather(city, api_key):
    # Сначала находим координаты первого города с таким названием.
    locations = get_json(GEO_URL, {"q": city, "limit": 1, "appid": api_key})
    if locations == []:
        return None

    location = locations[0]
    # Запрашиваем текущую погоду в градусах Цельсия с описанием на русском.
    params = {
        "lat": location["lat"],
        "lon": location["lon"],
        "units": "metric",
        "lang": "ru",
        "appid": api_key,
    }
    data = get_json(WEATHER_URL, params)
    return data["main"]["temp"], data["weather"][0]["description"]


def main():
    city = input("Введите название города: ").strip()
    if not city:
        raise SystemExit("Название города не может быть пустым.")

    api_key = load_api_key()
    if not api_key:
        raise SystemExit(
            "В файле .env рядом со скриптом укажите ключ после OPENWEATHER_API_KEY=."
        )

    try:
        weather = get_weather(city, api_key)
    except HTTPError as error:
        messages = {
            401: "Проверьте ключ OpenWeather и его активацию.",
            404: "Нет данных о погоде для этого города.",
            429: "Лимит запросов исчерпан. Попробуйте позже.",
        }
        message = messages.get(error.code, f"Ошибка OpenWeather HTTP {error.code}.")
        raise SystemExit(message) from None
    except ConnectionError as error:
        raise SystemExit(str(error)) from None
    except (ValueError, KeyError, IndexError, TypeError):
        raise SystemExit("Не удалось прочитать ответ OpenWeather.") from None

    if weather is None:
        raise SystemExit("Город не найден. Проверьте название или добавьте код страны.")

    temperature, description = weather
    print(f"Город: {city}")
    print(f"Температура: {temperature} °C")
    print(f"Погода: {description}")


if __name__ == "__main__":
    main()
