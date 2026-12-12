"""Самопроверка без интернета. Вместо сетевых ответов подставляем JSON из примеров."""

import io
import json
import os
import socket
import ssl
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import task1_posts
import task2_weather


def response(data):
    return io.BytesIO(json.dumps(data, ensure_ascii=False).encode("utf-8"))


class PostsTests(unittest.TestCase):
    @patch("task1_posts.urlopen")
    def test_first_five_posts(self, urlopen):
        posts = [{"title": f"Заголовок {i}", "body": f"Текст {i}"} for i in range(1, 7)]
        urlopen.return_value = response(posts)
        with redirect_stdout(io.StringIO()) as output:
            task1_posts.main()

        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.full_url, "https://jsonplaceholder.typicode.com/posts")
        expected = "".join(
            f"Пост №{i}\nЗаголовок: Заголовок {i}\nТекст: Текст {i}\n\n"
            for i in range(1, 6)
        )
        self.assertEqual(output.getvalue(), expected)


@patch.dict(os.environ, {"OPENWEATHER_API_KEY": ""})
class ApiKeyTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.env_file = Path(folder.name) / ".env"
        env_patch = patch.object(task2_weather, "ENV_FILE", self.env_file)
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def test_key_from_file(self):
        self.env_file.write_text(
            '# Пример\nOPENWEATHER_API_KEY = "test-from-file"\n', encoding="utf-8-sig"
        )
        with patch("builtins.input", return_value="Москва") as user_input:
            with patch("task2_weather.get_weather", return_value=(0, "ясно")) as weather:
                with redirect_stdout(io.StringIO()) as output:
                    task2_weather.main()
        user_input.assert_called_once()
        weather.assert_called_once_with("Москва", "test-from-file")
        self.assertNotIn("test-from-file", output.getvalue())

    def test_environment_has_priority(self):
        self.env_file.write_text("OPENWEATHER_API_KEY=file-key", encoding="utf-8")
        os.environ["OPENWEATHER_API_KEY"] = "env-key"
        self.assertEqual(task2_weather.load_api_key(), "env-key")

    def test_missing_or_empty_file(self):
        self.assertEqual(task2_weather.load_api_key(), "")
        self.env_file.write_text("OPENWEATHER_API_KEY=\n", encoding="utf-8")
        with patch("builtins.input", return_value="Москва"), patch("task2_weather.urlopen") as urlopen:
            with self.assertRaisesRegex(SystemExit, r"\.env"):
                task2_weather.main()
        urlopen.assert_not_called()


@patch.dict(os.environ, {"OPENWEATHER_API_KEY": "test-key"})
class WeatherTests(unittest.TestCase):
    @patch("builtins.input", return_value="  Нижний Новгород, RU  ")
    @patch("task2_weather.urlopen")
    def test_weather_by_city(self, urlopen, city_input):
        urlopen.side_effect = [
            response([{"lat": 56.32, "lon": 44.0}]),
            response({"main": {"temp": -2.5}, "weather": [{"description": "снег"}]}),
        ]
        with redirect_stdout(io.StringIO()) as output:
            task2_weather.main()

        city_input.assert_called_once()
        geo, weather = [call.args[0] for call in urlopen.call_args_list]
        self.assertEqual([geo.get_method(), weather.get_method()], ["GET", "GET"])
        self.assertEqual(
            geo.full_url.split("?")[0], "https://api.openweathermap.org/geo/1.0/direct"
        )
        self.assertEqual(
            weather.full_url.split("?")[0],
            "https://api.openweathermap.org/data/2.5/weather",
        )
        self.assertEqual(
            parse_qs(urlsplit(geo.full_url).query),
            {"q": ["Нижний Новгород, RU"], "limit": ["1"], "appid": ["test-key"]},
        )
        self.assertEqual(
            parse_qs(urlsplit(weather.full_url).query),
            {
                "lat": ["56.32"],
                "lon": ["44.0"],
                "units": ["metric"],
                "lang": ["ru"],
                "appid": ["test-key"],
            },
        )
        self.assertIn("Температура: -2.5 °C", output.getvalue())
        self.assertIn("Погода: снег", output.getvalue())

    @patch("task2_weather.urlopen")
    def test_blank_city(self, urlopen):
        with patch("builtins.input", return_value="  "):
            with self.assertRaisesRegex(SystemExit, "пустым"):
                task2_weather.main()
        urlopen.assert_not_called()

    @patch("task2_weather.urlopen")
    def test_unknown_city(self, urlopen):
        urlopen.return_value = response([])
        with patch("builtins.input", return_value="Несуществующий город"):
            with self.assertRaisesRegex(SystemExit, "Город не найден"):
                task2_weather.main()
        urlopen.assert_called_once()

    @patch("task2_weather.urlopen")
    def test_invalid_key(self, urlopen):
        urlopen.side_effect = HTTPError("https://example.org", 401, "Unauthorized", {}, None)
        with patch("builtins.input", return_value="Москва"):
            with self.assertRaisesRegex(SystemExit, "Проверьте ключ"):
                task2_weather.main()
        urlopen.assert_called_once()

    @patch("task2_weather.sleep")
    @patch("task2_weather.urlopen")
    def test_retry_only_failed_request(self, urlopen, sleep):
        urlopen.side_effect = [
            response([{"lat": 55.75, "lon": 37.62}]),
            URLError(TimeoutError()),
            response({"main": {"temp": -1}, "weather": [{"description": "снег"}]}),
        ]
        self.assertEqual(task2_weather.get_weather("Москва", "test-key"), (-1, "снег"))
        paths = [urlsplit(call.args[0].full_url).path for call in urlopen.call_args_list]
        self.assertEqual(paths, ["/geo/1.0/direct", "/data/2.5/weather", "/data/2.5/weather"])
        sleep.assert_called_once_with(1)

    @patch("task2_weather.sleep")
    @patch("task2_weather.urlopen")
    def test_dns_error_without_key(self, urlopen, sleep):
        urlopen.side_effect = URLError(socket.gaierror(11001, "appid=test-key"))
        with patch("builtins.input", return_value="Москва"):
            with self.assertRaisesRegex(SystemExit, "координат.*DNS.*11001") as error:
                task2_weather.main()
        self.assertNotIn("test-key", str(error.exception))
        self.assertEqual(urlopen.call_count, 2)
        sleep.assert_called_once_with(1)

    @patch("task2_weather.urlopen")
    def test_certificate_error_is_not_retried(self, urlopen):
        urlopen.side_effect = URLError(ssl.SSLCertVerificationError())
        with patch("builtins.input", return_value="Москва"):
            with self.assertRaisesRegex(SystemExit, "сертификат"):
                task2_weather.main()
        urlopen.assert_called_once()

    @patch("task2_weather.sleep")
    @patch("task2_weather.urlopen")
    def test_weather_timeout(self, urlopen, sleep):
        urlopen.side_effect = [
            response([{"lat": 55.75, "lon": 37.62}]),
            TimeoutError(),
            TimeoutError(),
        ]
        with patch("builtins.input", return_value="Москва"):
            with self.assertRaisesRegex(SystemExit, "Запрос погоды.*время ожидания"):
                task2_weather.main()
        sleep.assert_called_once_with(1)


if __name__ == "__main__":
    unittest.main()
