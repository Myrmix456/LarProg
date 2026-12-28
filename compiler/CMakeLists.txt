add_library(front OBJECT src/semantic/constants.c src/driver/modules.c src/types/layout.c src/lexer/scan.c src/diagnostics/source.c)
target_include_directories(front PUBLIC include)
target_compile_definitions(front PRIVATE ROOT_PATH="${PROJECT_SOURCE_DIR}")
add_executable(unit ../tests/unit/front.c)
target_link_libraries(unit PRIVATE front)
add_test(NAME front COMMAND unit)
add_executable(runtime_unit ../tests/unit/runtime.c ../std/mem.c ../std/string.c)
add_test(NAME runtime COMMAND runtime_unit)
find_package(Python3 3.9 REQUIRED COMPONENTS Interpreter)
foreach(suite integration/run integration/concurrency integration/differential fuzz/smoke)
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
# The seed can build stage 1 with C and stage 2 with the resulting compiler.
# Keep both binaries separate from user outputs and from other configurations.
add_executable(larc_seed src/driver/main.c)
target_link_libraries(larc_seed PRIVATE front)
get_target_property(driver_flags larc COMPILE_DEFINITIONS)
target_compile_definitions(larc_seed PRIVATE ${driver_flags})
set(stages "${CMAKE_CURRENT_BINARY_DIR}/stages/$<CONFIG>")
set(stage1 "${stages}/one/check${CMAKE_EXECUTABLE_SUFFIX}")
set(stage2 "${stages}/two/check${CMAKE_EXECUTABLE_SUFFIX}")
target_compile_definitions(larc_seed PRIVATE LP_COMPILER="${stage1}")
target_compile_definitions(larc PRIVATE LP_COMPILER="${stage2}")
file(GLOB bootstrap_sources CONFIGURE_DEPENDS
     "${PROJECT_SOURCE_DIR}/bootstrap/*.larp" "${PROJECT_SOURCE_DIR}/std/*.larp"
     "${PROJECT_SOURCE_DIR}/std/*.c" "${PROJECT_SOURCE_DIR}/runtime/*.c"
     "${PROJECT_SOURCE_DIR}/compiler/include/*.h")
set(check_source "${PROJECT_SOURCE_DIR}/bootstrap/check.larp")
add_custom_command(OUTPUT "${stage1}"
    COMMAND "${CMAKE_COMMAND}" -E make_directory "${stages}/one"
    COMMAND "${CMAKE_COMMAND}" -E chdir "${stages}/one" $<TARGET_FILE:larc_seed>
            build "${check_source}" --compiler=c -O2
    DEPENDS larc_seed ${bootstrap_sources} VERBATIM)
add_custom_command(OUTPUT "${stage2}"
    COMMAND "${CMAKE_COMMAND}" -E make_directory "${stages}/two"
    COMMAND "${CMAKE_COMMAND}" -E chdir "${stages}/two" $<TARGET_FILE:larc_seed>
            build "${check_source}" --compiler=larprog -O2
    DEPENDS larc_seed "${stage1}" VERBATIM)
add_custom_target(bootstrap_compiler DEPENDS "${stage2}")
add_dependencies(larc bootstrap_compiler)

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
