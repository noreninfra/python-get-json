"""Задание 1. Вывод заголовков и текста первых пяти постов."""

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


POSTS_URL = "https://jsonplaceholder.typicode.com/posts"


def main():
    request = Request(POSTS_URL, method="GET")
    try:
        with urlopen(request, timeout=10) as response:
            posts = json.load(response)
    except HTTPError as error:
        raise SystemExit(f"JSONPlaceholder вернул ошибку HTTP {error.code}.") from None
    except (URLError, TimeoutError):
        raise SystemExit("Не удалось подключиться к JSONPlaceholder.") from None
    except ValueError:
        raise SystemExit("Не удалось прочитать JSON с постами.") from None

    if not isinstance(posts, list) or not posts:
        raise SystemExit("Сервис не вернул список постов.")

    # Срез [:5] сохраняет порядок записей в ответе API.
    for number, post in enumerate(posts[:5], start=1):
        if not isinstance(post, dict) or "title" not in post or "body" not in post:
            raise SystemExit(f"В посте №{number} нет заголовка или текста.")
        print(f"Пост №{number}")
        print(f"Заголовок: {post['title']}")
        print(f"Текст: {post['body']}\n")


if __name__ == "__main__":
    main()
