import json
import logging
import os
from io import StringIO
from statistics import median
from time import perf_counter

import allure
import pytest
from click.testing import CliRunner
from dotenv import dotenv_values, find_dotenv, get_key, load_dotenv, set_key, unset_key
from dotenv.cli import cli


def parse(text):
    return dotenv_values(stream=StringIO(text))


@allure.feature("Чтение .env")
class TestParser:
    @allure.title("TC-01 / R-01 [{param_id}] Синтаксис значения")
    @pytest.mark.positive
    @pytest.mark.parametrize("text, expected", [
        ("  export KT9_MODE = stage  # stand\n", "stage"),
        ('KT9_MODE="два слова # внутри"\n', "два слова # внутри"),
        ('KT9_MODE="a\\nb"\n', "a\nb"), ("KT9_MODE='a\nb'\n", "a\nb"),
    ], ids=["export", "comment-in-quotes", "escape", "multiline"])
    def test_tc01_format(self, text, expected):
        assert parse(text) == {"KT9_MODE": expected}

    @allure.title("TC-02 / R-01 Пустое и отсутствующее значения")
    @pytest.mark.positive
    def test_tc02_empty_and_bare(self):
        assert parse("KT9_MODE\nKT9_URL=\n") == {
            "KT9_MODE": None, "KT9_URL": "",
        }

    @allure.title("TC-03 / R-02 Неверная строка между корректными")
    @pytest.mark.negative
    def test_tc03_bad_line(self, caplog):
        with caplog.at_level(logging.WARNING, logger="dotenv.main"):
            values = parse("A=1\nBAD KEY=x\nB=2\n")
        assert values == {"A": "1", "B": "2"}
        assert any(record.levelno == logging.WARNING and "line 2" in record.getMessage()
                   for record in caplog.records)


@allure.feature("Подстановка и окружение")
class TestEnvironment:
    @allure.title("TC-04 / R-03 [{param_id}] Подстановка в строку")
    @pytest.mark.positive
    @pytest.mark.parametrize("expression, expected", [
        ("${KT9_MODE}/api", "dev/api"), ("$KT9_MODE", "$KT9_MODE"),
        ("${KT9_MISSING:-local}", "local"), ("${KT9_MISSING}", ""),
    ], ids=["braced", "literal", "fallback", "missing"])
    def test_tc04_expansion(self, expression, expected):
        values = parse(f"KT9_MODE=dev\nKT9_URL={expression}\n")
        assert values["KT9_URL"] == expected

    @allure.title("TC-05 / R-03 [{param_id}] Источник значения для подстановки")
    @pytest.mark.positive
    @pytest.mark.parametrize("override, expected", [(False, "ci"), (True, "file")],
                             ids=["environment", "file"])
    def test_tc05_expansion_priority(self, override, expected):
        os.environ["KT9_MODE"] = "ci"
        load_dotenv(stream=StringIO("KT9_MODE=file\nKT9_URL=${KT9_MODE}\n"), override=override)
        assert os.environ["KT9_URL"] == expected

    @allure.title("TC-06 / R-04 [{param_id}] Запись при совпадении имени")
    @pytest.mark.positive
    @pytest.mark.parametrize("options, expected", [({}, "ci"), ({"override": True}, "file")],
                             ids=["default", "replace"])
    def test_tc06_override(self, options, expected):
        os.environ["KT9_MODE"] = "ci"
        load_dotenv(stream=StringIO("KT9_MODE=file"), **options)
        assert os.environ["KT9_MODE"] == expected

    @allure.title("TC-07 / R-04 Отключение загрузки")
    @pytest.mark.negative
    def test_tc07_disabled(self):
        os.environ["PYTHON_DOTENV_DISABLED"] = "1"
        assert load_dotenv(stream=StringIO("KT9_MODE=file")) is False
        assert "KT9_MODE" not in os.environ

    @allure.title("TC-08 / R-05 [{param_id}] Флаг установки переменной")
    @pytest.mark.parametrize("text, before, after, expected", [
        pytest.param("KT9_MODE=file", None, "file", True, marks=pytest.mark.positive, id="write"),
        pytest.param("", None, None, False, marks=pytest.mark.negative, id="empty"),
        pytest.param("KT9_MODE", None, None, False, marks=pytest.mark.negative, id="bare"),
        pytest.param("KT9_MODE=file", "ci", "ci", False, marks=pytest.mark.negative, id="occupied"),
    ])
    def test_tc08_write_status(self, text, before, after, expected):
        if before is not None:
            os.environ["KT9_MODE"] = before
        actual = load_dotenv(stream=StringIO(text))
        assert os.environ.get("KT9_MODE") == after
        assert actual is expected

    @allure.title("TC-16 / R-11 Чтение словаря сохраняет окружение процесса")
    @pytest.mark.positive
    def test_tc16_read_only(self):
        os.environ["KT9_MODE"] = "ci"
        values = parse("KT9_MODE=file\nKT9_URL=/api")
        assert values == {"KT9_MODE": "file", "KT9_URL": "/api"}
        assert os.environ["KT9_MODE"] == "ci"
        assert "KT9_URL" not in os.environ


@allure.feature("Запись и командная строка")
class TestFileAndCli:
    @allure.title("TC-09 / R-06 [{param_id}] Создание, обновление и чтение ключа")
    @pytest.mark.positive
    @pytest.mark.parametrize("value", ["тест", "O'Brien", "C:\\qa\\path\\"],
                             ids=["unicode", "quote", "backslash"])
    def test_tc09_set(self, tmp_path, value):
        file = tmp_path / ".env"
        assert set_key(file, "NEIGHBOR", "keep") == (True, "NEIGHBOR", "keep")
        set_key(file, "KT9_MODE", "old")
        assert set_key(file, "KT9_MODE", value) == (True, "KT9_MODE", value)
        assert get_key(file, "KT9_MODE") == value
        assert dotenv_values(file) == {"NEIGHBOR": "keep", "KT9_MODE": value}
        assert file.read_text(encoding="utf-8").count("KT9_MODE=") == 1

    @allure.title("TC-10 / R-06 [{param_id}] Удаление ключа")
    @pytest.mark.parametrize("key, status, remaining", [
        pytest.param("KT9_MODE", True, {"B": "2"}, marks=pytest.mark.positive, id="exists"),
        pytest.param("X", None, {"KT9_MODE": "a", "B": "2"}, marks=pytest.mark.negative, id="absent"),
    ])
    def test_tc10_unset(self, env_file, key, status, remaining):
        file = env_file("KT9_MODE=a\nB=2\n")
        assert unset_key(file, key) == (status, key)
        assert dotenv_values(file) == remaining

    @allure.title("TC-11 / R-06 Неизвестный режим кавычек")
    @pytest.mark.negative
    def test_tc11_unknown_mode(self, env_file):
        file = env_file("KT9_MODE=old\n")
        before = file.read_bytes()
        with pytest.raises(ValueError):
            set_key(file, "KT9_MODE", "new", quote_mode="unknown")
        assert file.read_bytes() == before

    @allure.title("TC-12 / R-07 [{param_id}] Команды чтения конфигурации")
    @pytest.mark.parametrize("args, code, output", [
        pytest.param(["list", "--format=json"], 0, {"A": "1"}, marks=pytest.mark.positive, id="json"),
        pytest.param(["get", "A"], 0, "1", marks=pytest.mark.positive, id="get"),
        pytest.param(["get", "X"], 1, "", marks=pytest.mark.negative, id="missing"),
    ])
    def test_tc12_cli(self, env_file, args, code, output):
        result = CliRunner().invoke(cli, ["-f", str(env_file("A=1\n")), *args])
        assert result.exit_code == code
        actual = json.loads(result.output) if args[0] == "list" else result.output.strip()
        assert actual == output


@allure.feature("Объём данных, кодировка и поиск")
@pytest.mark.positive
class TestRuntime:
    @allure.title("TC-13 / R-08 Чтение тысячи настроек")
    @pytest.mark.performance
    def test_tc13_thousand_keys(self):
        expected = {f"K{i}": str(i) for i in range(1000)}
        text = "".join(f"{key}={value}\n" for key, value in expected.items())
        samples = []
        for _ in range(3):
            stream = StringIO(text)
            start = perf_counter()
            result = dotenv_values(stream=stream, interpolate=False)
            samples.append(perf_counter() - start)
            assert result == expected
        allure.attach(json.dumps(samples), "seconds", allure.attachment_type.JSON)
        assert median(samples) <= 1.0

    @allure.title("TC-14 / R-09 [{param_id}] Первая настройка в файле UTF-8")
    @pytest.mark.parametrize("encoding, newline", [("utf-8", "\n"), ("utf-8-sig", "\r\n")],
                             ids=["lf", "bom-crlf"])
    def test_tc14_encoding(self, tmp_path, encoding, newline):
        file = tmp_path / "настройки.env"
        file.write_bytes(f"KT9_MODE=тест{newline}B=2{newline}".encode(encoding))
        assert dotenv_values(file) == {"KT9_MODE": "тест", "B": "2"}

    @allure.title("TC-15 / R-10 Ближайший конфигурационный файл")
    def test_tc15_find_nearest(self, tmp_path, monkeypatch):
        inner = tmp_path / "project" / "tests"
        inner.mkdir(parents=True)
        name = "kt9-settings.env"
        (tmp_path / name).write_text("A=root", encoding="utf-8")
        nearest = inner.parent / name
        nearest.write_text("A=project", encoding="utf-8")
        monkeypatch.chdir(inner)
        assert find_dotenv(name, usecwd=True) == str(nearest)
