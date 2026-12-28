add_library(front OBJECT src/semantic/constants.c src/driver/modules.c src/types/layout.c src/lexer/scan.c src/diagnostics/source.c)
target_include_directories(front PUBLIC include)
target_compile_definitions(front PRIVATE ROOT_PATH="${PROJECT_SOURCE_DIR}")
add_executable(unit ../tests/unit/front.c)
target_link_libraries(unit PRIVATE front)
add_test(NAME front COMMAND unit)
add_executable(runtime_unit ../tests/unit/runtime.c ../std/mem.c ../std/string.c)
add_test(NAME runtime COMMAND runtime_unit)
find_package(Python3 3.9 REQUIRED COMPONENTS Interpreter)
foreach(suite integration/run integration/concurrency fuzz/smoke)
 add_test(NAME ${suite} COMMAND "${Python3_EXECUTABLE}" "${PROJECT_SOURCE_DIR}/tests/${suite}.py" $<TARGET_FILE:larc>)
endforeach()
add_executable(larc src/driver/main.c)
target_link_libraries(larc PRIVATE front)
add_executable(lexer_reference ../tests/unit/lexer_reference.c)
target_link_libraries(lexer_reference PRIVATE front)
add_test(NAME bootstrap/analysis COMMAND "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/analysis.py" $<TARGET_FILE:larc>)
add_test(NAME bootstrap/mir COMMAND "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/mir.py" $<TARGET_FILE:larc>)
add_test(NAME bootstrap/modules COMMAND "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/modules.py" $<TARGET_FILE:larc>)
add_test(NAME bootstrap/parser COMMAND "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/parser.py" $<TARGET_FILE:larc>)
add_test(NAME bootstrap/lexer COMMAND "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/lexer.py"
         $<TARGET_FILE:larc> $<TARGET_FILE:lexer_reference>)
find_program(LP_CC NAMES zig clang REQUIRED)
add_test(NAME bootstrap/llvm COMMAND "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/llvm.py" $<TARGET_FILE:larc> "${LP_CC}")
get_filename_component(cc_name "${LP_CC}" NAME_WE)
if(cc_name STREQUAL "zig")
 target_compile_definitions(larc PRIVATE USE_ZIG)
 set(freestanding_cross --cross)
endif()
add_test(NAME integration/freestanding COMMAND "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/freestanding.py"
         $<TARGET_FILE:larc> ${freestanding_cross})
target_compile_definitions(larc PRIVATE CC_PATH="${LP_CC}" ROOT_PATH="${PROJECT_SOURCE_DIR}" BUILD_PATH="${PROJECT_BINARY_DIR}" CONFIG_NAME="$<CONFIG>" CTEST_PATH="${CMAKE_CTEST_COMMAND}")
target_sources(front PRIVATE src/backend/llvm.c)
target_sources(front PRIVATE src/ir/lower.c src/optimizer/fold.c)
target_sources(front PRIVATE src/types/check.c src/semantic/check.c src/memory/check.c)
target_sources(front PRIVATE src/ast/tree.c src/parser/parse.c)

# Ninja can miss localized MSVC /showIncludes output. Make ABI changes to
# shared compiler types invalidate every consumer even on those installations.
if(MSVC AND CMAKE_GENERATOR MATCHES "Ninja")
 get_target_property(front_sources front SOURCES)
 set_property(SOURCE ${front_sources} src/driver/main.c ../tests/unit/front.c
              APPEND PROPERTY OBJECT_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/include/lp.h")
 set_property(SOURCE src/lexer/scan.c ../std/string.c
              APPEND PROPERTY OBJECT_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/include/utf8.h")
endif()
