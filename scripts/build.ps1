$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot)
try {
    if (Test-Path build/deps/ziglang/zig.exe) {
        $env:PATH = "$PWD\build\deps\ziglang;$env:PATH"
    }
    if (Test-Path build/deps/bin/ninja.exe) {
        $env:PATH = "$PWD\build\deps\bin;$env:PATH"
    }
    if (Test-Path build/deps/cmake/data/bin/cmake.exe) {
        $env:PATH = "$PWD\build\deps\cmake\data\bin;$env:PATH"
    }
    $env:ZIG_GLOBAL_CACHE_DIR = "$PWD\build\zig-cache"
    cmake -S . -B build/local -G Ninja "-DCMAKE_C_COMPILER=zig;cc" -DCMAKE_BUILD_TYPE=Release
    if ($LASTEXITCODE) { throw "CMake configure failed" }
    cmake --build build/local
    if ($LASTEXITCODE) { throw "Build failed" }
    & .\build\local\compiler\larc.exe test
    if ($LASTEXITCODE) { throw "Tests failed" }
} finally {
    Pop-Location
}
