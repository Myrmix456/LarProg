# LarProg · 0.5.0

Нативный компилятор larc на C17 для x86-64. Входной файл и его модули → типизированное дерево → собственный MIR → LLVM IR → объектный код и линковка через Zig cc или Clang. Без VM и GC.

```text
task main() -> i64 {
    vary sum = 0;
    vary n = read();
    cycle n > 0 {
        sum <- sum + n;
        n <- n - 1;
    }
    show sum;
    give 0;
}
```

## Этот компьютер, PowerShell из корня

```powershell
$env:ZIG_GLOBAL_CACHE_DIR = "$PWD\build\zig-cache"
$larc = ".\build\local\compiler\larc.exe"
& $larc run examples/main.larp -O2
"12" | & $larc run examples/input.lar
& $larc test
```

Ожидается LarProg и 37, затем 144. Первая сборка Zig для нового режима может занять несколько минут. Для пересборки с локальным CMake используйте `./scripts/build.ps1`.

## Чистая сборка

Нужны CMake ≥ 3.20, Python ≥ 3.9 для тестов, компилятор C17 и Zig с поддержкой LLVM IR или Clang ≥ 16 с системным линкером и CRT. Вариант для Ninja и Zig (проверен с 0.17.1 на Windows):

```sh
cmake -S . -B build/native -G Ninja "-DCMAKE_C_COMPILER=zig;cc" -DCMAKE_BUILD_TYPE=Release
cmake --build build/native
ctest --test-dir build/native --output-on-failure
build/native/compiler/larc run examples/main.larp
```

Linux с Clang и санитайзерами:

```sh
cmake -S . -B build/check -DCMAKE_C_COMPILER=clang -DLP_CC="$(command -v clang)" -DSANITIZE=ON -DCMAKE_BUILD_TYPE=Debug
cmake --build build/check
ctest --test-dir build/check --output-on-failure
```

Пути к backend, исходникам runtime и CTest фиксируются при конфигурации. После переноса каталога пересоберите компилятор. Готовые программы от дерева проекта не зависят.

## Команды

```sh
larc --help
larc --version
larc check examples/main.larp
larc fmt examples/main.larp
larc run examples/input.lar
larc run examples/source.larp -- examples/main.larp
larc build examples/main.larp -O3 --emit-ir --emit-asm
larc build examples/main.larp --target x86_64-linux
larc build examples/main.larp --target x86_64-windows
larc test
```

build заменяет одноимённый исполняемый файл в текущей папке, дополнительные .ll и .s содержат LLVM IR до проходов LLVM и итоговый ассемблер. Используйте отдельную папку вывода, если имена совпадают с существующими файлами. run запускает временный бинарник для своей ОС. Кросс-сборка требует Zig. Уровни -O0 по умолчанию, -O1, -O2, -O3, -Os. fmt нормализует отступы и конечные пробелы, результат идёт в stdout. test запускает CTest этого проекта.

## Чтение исходного файла

[source.larp](examples/source.larp) получает путь через `os::arg(0)`, читает файл с помощью `fs::read_text` и выводит содержимое. При запуске через `larc run` ставьте параметры компилятора до `--`, а аргументы программы после него. Готовому исполняемому файлу передавайте путь напрямую.

## Парсер и загрузчик на LarProg

```powershell
& $larc run bootstrap/parse.larp -O2 -- examples/main.larp --ast
& $larc run bootstrap/load.larp -O2 -- examples/modules/main.larp
```

Первая команда выводит дерево одного файла. Вторая загружает три модуля и выводит зависимости перед главным файлом. [Формат вывода и устройство AST](bootstrap/README.md).

## Потоки и TCP

```powershell
& $larc run examples/threads.larp
& $larc run examples/sync.larp -O3
& $larc run examples/network.larp -O2
```

[Два потока](examples/threads.larp) возвращают в сумме 42. [Общий счётчик](examples/sync.larp) достигает 4000. [TCP-клиент](examples/network.larp) обменивается байтами с локальным сервером и получает 255. Все три примера требуют обычной сборки. [Справочник](std/README.md#потоки-и-синхронизация) описывает управление ресурсами.

## Сборка без CRT

```powershell
& $larc check examples/freestanding.larp --freestanding
& $larc run examples/freestanding.larp --freestanding -O3
& $larc build examples/freestanding.larp --freestanding --target x86_64-linux
```

[Пример](examples/freestanding.larp) разворачивает массив через изменяемый срез и выводит `LarProg` и `42`. Для кросс-сборки нужен Zig. Программа использует системные вызовы Linux или Kernel32 в Windows. [Ограничения режима](docs/specification/README.md#freestanding) проверяются и в команде check.

## Возможности 0.5.0

```powershell
& $larc run examples/constants.larp -O0 --emit-ir
& $larc run examples/ffi.larp --link examples/ffi.c -O2
"40" | & $larc run examples/stdlib.larp -O2
```

[Константы](examples/constants.larp) задают размер массива и собирают строку LarProg при компиляции. [Программа FFI](examples/ffi.larp) передаёт адрес в [C](examples/ffi.c) и принимает обратный вызов. Она выводит 7, −42 и 42. [Пример библиотеки](examples/stdlib.larp) разбирает ввод, изменяет срез и возвращает сумму 42. [Справочник по модулям](std/README.md).

## Возможности 0.4.0

В [примере из нескольких модулей](examples/modules/main.larp) функции возвращают Result. Оператор `?` передаёт ошибку вызывающему коду, а match разбирает оба возможных исхода.

```powershell
$larc = ".\build\local\compiler\larc.exe"
& $larc check examples/modules/ratio.larp --lib
"2" | & $larc run examples/modules/main.larp -O3
"0" | & $larc run examples/modules/main.larp -O3
```

При вводе 2 программа выводит `score` и `43`, при вводе 0 выводит `zero denominator`. Отдельные примеры показывают [choice](examples/choice.larp), [match](examples/match.larp) и [Result](examples/result.larp). Импорты `use core.model;` разрешаются относительно каталога входного файла. Экспортируемые имена отмечаются pub.

## Возможности 0.3.0

[Склад](examples/warehouse.larp) объединяет обобщённые структуры, типизированный буфер, исключительный доступ, пользовательское размещение и передачу владения в ветвях.

```powershell
& $larc run examples/warehouse.larp -O3
```

Ожидаются четыре строки `empty`, `LP`, `42` и `0`. Отдельные примеры показывают [обобщения](examples/generics.larp), [аллокатор](examples/allocator.larp), [изменяемые срезы](examples/edit.larp) и [ветвления](examples/branches.larp).

## Совместимость с 0.2.0

[Общий пример](examples/catalog.larp) объединяет структуры, массивы, срезы, UTF-8 и владение буфером.

```powershell
& $larc run examples/catalog.larp -O3
& $larc run examples/memory.larp
"LP" | & $larc run examples/text.larp
```

[Структуры](examples/records.larp) и [массивы](examples/arrays.larp) копируются по значению. [Срезы](examples/slices.larp) по умолчанию доступны для чтения. Для записи используйте edit. Для буферов `heap[T]`, арен `arena[T]` и пулов `allocator[T]` можно указать тип элемента. [Пример](examples/typed_memory.larp) хранит в арене записи, а в пуле пары чисел. Жизненный цикл владельцев и регионов строк описан в спецификации.

## Лексер на LarProg

[Лексер](bootstrap/lexer.larp) уже может разобрать собственный исходный файл. Запустите его из корня проекта, чтобы получить число токенов без завершающего End.

```powershell
& $larc run bootstrap/lex.larp -O2 -- bootstrap/lexer.larp
```

Сам компилятор larc пока использует лексер на C. [Инструкция по запуску и сравнению](bootstrap/README.md) описывает формат вывода и ограничения.

## Ограничения

Скалярные типы, локальные привязки, вызовы, рекурсия, условия, циклы, адреса локальных i64, числовой ввод и строковый или числовой вывод. Ввод read ограничен 127 байтами до перевода строки. До 128 файлов, 1 МиБ исходников и 32768 токенов на весь граф, глубина разбора 128, дерева выражения 192. Столбцы в байтах. Синтаксические и семантические ошибки останавливают обработку на первой диагностике. Экспорт в C ограничен функциями с поддерживаемой сигнатурой.

[Спецификация](docs/specification/README.md) · [EBNF](docs/grammar/0.5.ebnf) · [Архитектура и Goose](docs/architecture/README.md) · [Измерения](benchmarks/README.md) · [Этапы](ROADMAP.md)
