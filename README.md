# LarProg

**Статически типизированный язык для нативных программ на Windows и Linux x86‑64.** Компилятор `larc` проверяет типы и владение памятью, строит собственное промежуточное представление MIR и выпускает машинный код через LLVM. Готовым программам не нужны виртуальная машина и сборщик мусора.

[Быстрый старт](#быстрый-старт) · [Примеры](#примеры) · [Спецификация](docs/specification/README.md) · [Библиотека](std/README.md) · [План разработки](ROADMAP.md) · [MIT](LICENSE)

```text
use std.collections as seq;

task main() -> i64 {
    vary data = [12, 20, 10];
    bind count = seq::reverse[i64](edit(data));
    show "LarProg";
    show seq::sum(data[:count]);
    give 0;
}
```

[Эта программа](examples/freestanding.larp) печатает `LarProg` и `42`. Функция `reverse` получает исключительный доступ к массиву через `edit`. После вызова `sum` читает срез того же массива. Копировать элементы для передачи в функцию не нужно.

> **Статус проекта** · Экспериментальная версия 0.5.0. Основной компилятор написан на C17. Отдельный [анализатор на LarProg](bootstrap/check.larp) уже проверяет собственные исходники. Генерация исполняемых файлов по-прежнему требует компилятора на C.

## Быстрый старт

Для сборки нужны CMake 3.20+, Ninja, Python 3.9+ для тестов и Zig с поддержкой LLVM IR. С Zig можно собирать программы для обеих целевых ОС. Для нативной сборки также подходит Clang 16+ с системным линкером и CRT.

Все команды выполняются из корня репозитория.

### Windows · PowerShell

```powershell
.\scripts\build.ps1
$larc = ".\build\local\compiler\larc.exe"
& $larc --version
& $larc run examples/freestanding.larp -O2
```

Скрипт настраивает CMake, собирает компилятор и запускает CTest. При первой сборке Zig создаёт кеш в `build/zig-cache`.

### Linux · Bash

```bash
cmake -S . -B build/native -G Ninja "-DCMAKE_C_COMPILER=zig;cc" -DCMAKE_BUILD_TYPE=Release
cmake --build build/native
ctest --test-dir build/native --output-on-failure
larc=./build/native/compiler/larc
"$larc" run examples/freestanding.larp -O2
```

<details>
<summary>Linux с Clang, AddressSanitizer и UndefinedBehaviorSanitizer</summary>

```bash
cmake -S . -B build/check -DCMAKE_C_COMPILER=clang \
  -DLP_CC="$(command -v clang)" -DSANITIZE=ON -DCMAKE_BUILD_TYPE=Debug
cmake --build build/check
ctest --test-dir build/check --output-on-failure
```

Санитайзеры применяются к целям CMake. Отдельные программы, которые `larc` компилирует во время тестов, используют собственные параметры сборки.

</details>

## Примеры

Начните с [многомодульной программы](examples/modules/main.larp). Она читает число, вызывает функцию из соседнего файла и обрабатывает результат через `match`. Оператор `?` передаёт ошибку из вложенного вызова.

```powershell
"2" | & $larc run examples/modules/main.larp
"0" | & $larc run examples/modules/main.larp
```

В первом случае программа выводит `score` и `43`, во втором — `zero denominator`. В Linux замените `& $larc` на `"$larc"` и используйте `echo 2 |` или `echo 0 |` для подачи ввода.

| Что попробовать | Исходники | На что обратить внимание |
|---|---|---|
| Значения и типы | [Константы](examples/constants.larp) · [Обобщения](examples/generics.larp) | Вычисление размеров массивов, параметрические записи и функции |
| Варианты и ошибки | [choice](examples/choice.larp) · [match](examples/match.larp) · [Result](examples/result.larp) | Полезная нагрузка варианта, полнота разбора и ранний возврат |
| Память | [Срезы](examples/edit.larp) · [Владение](examples/branches.larp) · [Арены и пулы](examples/typed_memory.larp) | Изменяемый доступ, перенос владельца между ветвями, время жизни блоков |
| Текст и файлы | [UTF-8](examples/text.larp) · [Чтение файла](examples/source.larp) | Разница между `len` и `bytes`, передача пути после `--` |
| Системное программирование | [C FFI](examples/ffi.larp) · [Код на C](examples/ffi.c) | Импорт, экспорт и вызовы внутри `unsafe` |
| Параллельность и сеть | [Потоки](examples/threads.larp) · [Мьютекс](examples/sync.larp) · [TCP](examples/network.larp) | Результат потока, общий счётчик и обмен байтами через loopback |

### Как выглядит ошибка владения

В [тесте E411](tests/memory/E411.larp) буфер освобождается только в одной ветви. После объединения ветвей компилятор не может гарантировать, что чтение безопасно.

```text
bind b = heap(1);
when read() == 1 { free(b); }
give b[0];
```

Чтобы исправить пример, завершите ветвь с `free(b)` через `give 0`. Тогда до чтения дойдёт только путь, на котором буфер жив. Сравните с [рабочим примером](examples/branches.larp).

## Команды larc

В таблице `larc` обозначает путь к собранному компилятору. Поддерживаются файлы `.larp` и `.lar`.

| Команда | Результат |
|---|---|
| `larc check examples/main.larp` | Проверка программы без генерации кода |
| `larc check examples/modules/ratio.larp --lib` | Проверка модуля без точки входа |
| `larc run examples/source.larp -- examples/main.larp` | Запуск с аргументом программы |
| `larc run examples/ffi.larp --link examples/ffi.c` | Компиляция и линковка с C |
| `larc build examples/main.larp -O3 --emit-ir --emit-asm` | Исполняемый файл, LLVM IR и ассемблер |
| `larc build examples/freestanding.larp --freestanding --target x86_64-linux` | Программа без CRT для Linux |
| `larc fmt examples/main.larp` | Форматированный исходник в stdout |
| `larc test` | Запуск тестов текущей сборки |

Уровни оптимизации — `-O0` по умолчанию, `-O1`, `-O2`, `-O3` и `-Os`. Целевые платформы — `x86_64-windows` и `x86_64-linux`. Для экспорта функций C доступен `build --emit-obj`. Подробности в [спецификации](docs/specification/README.md).

**Файлы сборки.** Команда `build` заменяет одноимённый исполняемый файл в текущем каталоге. Команда `run` использует временный файл. Пути к инструментам и исходникам стандартной библиотеки фиксируются при конфигурации CMake. После переноса каталога проекта пересоберите компилятор.

## Компилятор на LarProg

Код в [bootstrap/](bootstrap/README.md) реализует первые этапы компиляции на самом языке. Для проверки одного файла, графа зависимостей или всего анализатора выполните соответствующую команду.

```powershell
& $larc run bootstrap/parse.larp -O2 -- examples/main.larp --ast
& $larc run bootstrap/load.larp -O2 -- examples/modules/main.larp
& $larc run bootstrap/check.larp -O2 -- examples/main.larp --symbols
& $larc run bootstrap/check.larp -O2 -- bootstrap/check.larp
```

Последняя команда проверяет собственный граф модулей анализатора и выводит количество объявлений. Тест [bootstrap/analysis](tests/integration/analysis.py) сравнивает его диагностику с `larc check`. Следующая цель — построение MIR из проверенного дерева.

## Границы текущей реализации

- Граф программы ограничен 128 файлами, 1 МиБ исходных данных и 32 768 токенами. Смещения в диагностике считаются в байтах.
- [Режим без CRT](docs/specification/README.md#freestanding) требует ОС и поддерживает статические данные, вычисления и вывод. Динамическая память, ввод и внешние вызовы требуют обычной сборки.
- [Сетевой модуль](std/README.md#tcp) поддерживает блокирующий TCP/IPv4. Сокеты и мьютексы закрываются явно. Потоки требуют `join`.

## Документация и разработка

[Грамматика EBNF](docs/grammar/0.5.ebnf) · [Архитектура](docs/architecture/README.md) · [Тесты](tests/) · [Бенчмарки](benchmarks/README.md) · [История изменений](CHANGELOG.md) · [GitHub Actions](https://github.com/Myrmix456/LarProg/actions/workflows/test.yml)

## Лицензия

[MIT](LICENSE) © 2026 Myrmix456.
