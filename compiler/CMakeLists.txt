add_library(front OBJECT src/semantic/constants.c src/driver/modules.c src/types/layout.c src/lexer/scan.c src/diagnostics/source.c)
target_include_directories(front PUBLIC include)
target_compile_definitions(front PRIVATE ROOT_PATH="${PROJECT_SOURCE_DIR}")
add_executable(unit ../tests/unit/front.c)
target_link_libraries(unit PRIVATE front)
# Record the same argv for CTest and Stage 4. A blank line separates
# suites, and one argument per line preserves paths containing spaces.
function(larprog_test name)
 add_test(NAME "${name}" COMMAND ${ARGN})
 string(JOIN "\n" command ${ARGN})
 set(stage4_plan "${stage4_plan}${name}\n${command}\n\n" PARENT_SCOPE)
endfunction()

larprog_test(front "$<TARGET_FILE:unit>")
add_executable(runtime_unit ../tests/unit/runtime.c ../std/mem.c ../std/string.c)
target_compile_definitions(runtime_unit PRIVATE LP_TEST_STORAGE)
larprog_test(runtime "$<TARGET_FILE:runtime_unit>")
find_package(Python3 3.9 REQUIRED COMPONENTS Interpreter)
set(bin_dir "${CMAKE_CURRENT_BINARY_DIR}")
if(CMAKE_CONFIGURATION_TYPES)
 set(bin_dir "${bin_dir}/$<CONFIG>")
endif()
set(driver "${bin_dir}/larc${CMAKE_EXECUTABLE_SUFFIX}")
set(checker "${bin_dir}/larc-check${CMAKE_EXECUTABLE_SUFFIX}")
foreach(suite integration/profiling integration/benchmarks integration/vectors integration/autovec
        integration/sparse integration/adaptive integration/abi_bridge integration/numeric_abi
        integration/containers integration/web_client integration/http_bodies integration/packages integration/registry integration/regex
        integration/stream integration/sqlite integration/gui integration/run integration/concurrency
        integration/futures integration/interfaces integration/record_abi
        integration/growth integration/closures integration/aio integration/loop_control integration/incremental
        integration/scheduling integration/contracts integration/targets integration/publish
        integration/devtools integration/gpu integration/differential integration/reborrows
        integration/bitwise integration/regions integration/compatibility integration/workload
        integration/utf8 integration/tasklog integration/defer integration/inference integration/resources fuzz/smoke)
 larprog_test(${suite} "${Python3_EXECUTABLE}" "${PROJECT_SOURCE_DIR}/tests/${suite}.py" "${driver}")
endforeach()
add_executable(larc_seed src/driver/main.c)
target_link_libraries(larc_seed PRIVATE front)
add_executable(lexer_reference ../tests/unit/lexer_reference.c)
target_link_libraries(lexer_reference PRIVATE front)
larprog_test(bootstrap/analysis "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/analysis.py" "${driver}")
larprog_test(bootstrap/mir "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/mir.py" "${driver}")
larprog_test(bootstrap/modules "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/modules.py" "${driver}")
larprog_test(bootstrap/parser "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/parser.py" "${driver}")
larprog_test(bootstrap/lexer "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/lexer.py"
         "${driver}" $<TARGET_FILE:lexer_reference>)
find_program(LP_CC NAMES zig clang REQUIRED)
larprog_test(bootstrap/llvm "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/llvm.py" "${driver}" "${LP_CC}")
get_filename_component(cc_name "${LP_CC}" NAME_WE)
set(tool "${LP_CC}")
set(zig 0)
if(cc_name STREQUAL "zig")
 list(APPEND tool cc)
 set(zig 1)
 target_compile_definitions(larc_seed PRIVATE USE_ZIG)
 set(freestanding_cross --cross)
endif()
larprog_test(integration/freestanding "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/freestanding.py"
         "${driver}" ${freestanding_cross})
target_compile_definitions(larc_seed PRIVATE CC_PATH="${LP_CC}" ROOT_PATH="${PROJECT_SOURCE_DIR}" BUILD_PATH="${PROJECT_BINARY_DIR}" CONFIG_NAME="$<CONFIG>" CTEST_PATH="${CMAKE_CTEST_COMMAND}")
# Stage 1 is the last stage built by the C frontend.
# Keep both binaries separate from user outputs and from other configurations.
set(stages "${CMAKE_CURRENT_BINARY_DIR}/stages/$<CONFIG>")
set(stage1 "${stages}/one/check${CMAKE_EXECUTABLE_SUFFIX}")
set(stage2 "${stages}/two/check${CMAKE_EXECUTABLE_SUFFIX}")
target_compile_definitions(larc_seed PRIVATE LP_COMPILER="${stage1}")

file(GLOB bootstrap_sources CONFIGURE_DEPENDS
     "${PROJECT_SOURCE_DIR}/bootstrap/*.larp" "${PROJECT_SOURCE_DIR}/std/*.larp"
     "${PROJECT_SOURCE_DIR}/std/*.c" "${PROJECT_SOURCE_DIR}/runtime/*.c"
     "${PROJECT_SOURCE_DIR}/compiler/include/*.h")
set(check_source "${PROJECT_SOURCE_DIR}/bootstrap/check.larp")
# The installed CLI is a LarProg program. Only process and filesystem
# primitives and the initial tool paths come from the host object.
set(support "${stages}/support")
# Keep installation-specific data outside the linked program. Slot order
# matches bootstrap/host.larp. Even a single-config build may have an empty config.
set(paths "${support}/larc.paths")
file(GENERATE OUTPUT "${paths}" CONTENT
"LarProgPaths1
${PROJECT_SOURCE_DIR}
${LP_CC}
$<TARGET_FILE:larc_seed>
${CMAKE_CTEST_COMMAND}
${PROJECT_BINARY_DIR}
$<CONFIG>
${support}
${Python3_EXECUTABLE}
" NEWLINE_STYLE UNIX)
# Zig emits a temporary absolute object path in Windows CodeView records
# even with -g0. Give Clang a stable logical object name at compile time.
# Prebuilt COFF objects also need a deterministic timestamp instead
# of the wall clock value used by incremental Microsoft linkers.
set(object_flags "")
if(WIN32)
 set(object_flags -mno-incremental-linker-compatible -Xclang "-object-file-name=larprog-host")
endif()
set(host_object "${support}/host.o")
add_custom_command(OUTPUT "${host_object}"
    COMMAND ${tool} -O2 -g0 ${object_flags} -DHAS_ZIG=${zig} -c "${CMAKE_CURRENT_SOURCE_DIR}/src/driver/host.c" -o "${host_object}"
    DEPENDS src/driver/host.c src/driver/process.h include/lp_paths.h VERBATIM)
# Compile the native ABI once. Subsequent host builds consume objects,
# including both parts of the self-hosted compiler.
set(runtime_objects "")
foreach(unit std/platform std/mem std/string std/io std/thread std/sync std/net std/http
        std/stream std/aio std/sqlite std/gui std/gpu runtime/fault runtime/debug runtime/freestanding)
 get_filename_component(name "${unit}" NAME)
 set(obj "${support}/${name}.o")
 set(flags "")
 if(WIN32)
  list(APPEND flags -mno-incremental-linker-compatible -Xclang "-object-file-name=larprog-${name}")
 endif()
 if(name STREQUAL "freestanding")
  list(APPEND flags -ffreestanding -fno-sanitize=all -fno-stack-protector)
 endif()
 add_custom_command(OUTPUT "${obj}"
    COMMAND ${tool} -O2 -g0 ${flags} -c "${PROJECT_SOURCE_DIR}/${unit}.c" -o "${obj}"
    DEPENDS "${PROJECT_SOURCE_DIR}/${unit}.c" include/utf8.h include/lp_paths.h ../std/locks.h ../std/aio.h ../std/http.h ../std/budget.h VERBATIM)
 list(APPEND runtime_objects "${obj}")
endforeach()
# Derive the preview inventory from the same targets used in this build.
set(sdk_inventory "larc ${PROJECT_VERSION}\n")
foreach(obj IN LISTS runtime_objects host_object)
 get_filename_component(filename "${obj}" NAME)
 string(APPEND sdk_inventory "${filename}\n")
endforeach()
file(GENERATE OUTPUT "${stages}/sdk-objects.txt" CONTENT "${sdk_inventory}" NEWLINE_STYLE UNIX)
set(driver_source "${PROJECT_SOURCE_DIR}/bootstrap/larc.larp")
set(first_driver "${stages}/one/larc${CMAKE_EXECUTABLE_SUFFIX}")
set(first_checker "${stages}/one/larc-check${CMAKE_EXECUTABLE_SUFFIX}")
add_custom_command(OUTPUT "${stage1}" "${first_driver}" "${first_checker}" "${stages}/one/larc.paths"
    COMMAND "${CMAKE_COMMAND}" -E make_directory "${stages}/one"
    COMMAND "${CMAKE_COMMAND}" -E chdir "${stages}/one" $<TARGET_FILE:larc_seed>
            build "${check_source}" --compiler=c -O2
    COMMAND "${CMAKE_COMMAND}" -E copy "${stage1}" "${first_checker}"
    COMMAND "${CMAKE_COMMAND}" -E chdir "${stages}/one" $<TARGET_FILE:larc_seed>
            build "${driver_source}" --compiler=c --link "${host_object}" -O2
    COMMAND "${CMAKE_COMMAND}" -E copy "${paths}" "${stages}/one/larc.paths"
    DEPENDS larc_seed "${paths}" ${bootstrap_sources} "${host_object}" VERBATIM)
add_custom_command(OUTPUT "${stage2}" "${driver}" "${checker}" "${bin_dir}/larc.paths"
    COMMAND "${CMAKE_COMMAND}" -E make_directory "${stages}/two"
    COMMAND "${CMAKE_COMMAND}" -E chdir "${stages}/two" "${first_driver}"
            build "${check_source}" -O2
    COMMAND "${CMAKE_COMMAND}" -E chdir "${stages}/two" "${first_driver}"
            build "${driver_source}" --link "${host_object}" -O2
    COMMAND "${CMAKE_COMMAND}" -E copy "${stage2}" "${checker}"
    COMMAND "${CMAKE_COMMAND}" -E copy "${stages}/two/larc${CMAKE_EXECUTABLE_SUFFIX}" "${driver}"
    COMMAND "${CMAKE_COMMAND}" -E copy "${paths}" "${bin_dir}/larc.paths"
    DEPENDS "${first_driver}" "${first_checker}" "${stages}/one/larc.paths" ${runtime_objects} "${host_object}" VERBATIM)
larprog_test(bootstrap/selfhost "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/selfhost.py" "${driver}")
# Keep the verifier itself out of its replay plan.
file(GENERATE OUTPUT "${stages}/tests.txt" CONTENT "${stage4_plan}")
# Configure the independent tree with the same host toolchain. Do not copy
# CMakeCache.txt: it contains absolute paths into the first build.
set(rebuild_options -G "${CMAKE_GENERATOR}" "-DLP_CC:FILEPATH=${LP_CC}"
    "-DCMAKE_BUILD_TYPE:STRING=$<CONFIG>" "-DSANITIZE:BOOL=$<BOOL:${SANITIZE}>"
    "-DPython3_EXECUTABLE:FILEPATH=${Python3_EXECUTABLE}")
if(CMAKE_GENERATOR_PLATFORM)
 list(APPEND rebuild_options -A "${CMAKE_GENERATOR_PLATFORM}")
endif()
if(CMAKE_GENERATOR_TOOLSET)
 list(APPEND rebuild_options -T "${CMAKE_GENERATOR_TOOLSET}")
endif()
if(NOT CMAKE_GENERATOR MATCHES "Visual Studio")
 list(APPEND rebuild_options "-DCMAKE_C_COMPILER:FILEPATH=${CMAKE_C_COMPILER}"
      "-DCMAKE_C_COMPILER_ARG1:STRING=${CMAKE_C_COMPILER_ARG1}"
      "-DCMAKE_MAKE_PROGRAM:FILEPATH=${CMAKE_MAKE_PROGRAM}")
endif()
add_test(NAME bootstrap/stage4 COMMAND "${Python3_EXECUTABLE}"
         "${PROJECT_SOURCE_DIR}/tests/integration/stage4.py"
         "${driver}" "${stages}/tests.txt" "${CMAKE_COMMAND}" "$<CONFIG>" ${rebuild_options})
set_tests_properties(bootstrap/stage4 PROPERTIES RUN_SERIAL TRUE)
add_custom_target(stage4
    COMMAND "${CMAKE_CTEST_COMMAND}" -C "$<CONFIG>" -R "^bootstrap/stage4$" -V
    DEPENDS larprog_driver unit runtime_unit lexer_reference
    WORKING_DIRECTORY "${PROJECT_BINARY_DIR}" USES_TERMINAL VERBATIM)
add_custom_target(bootstrap_compiler DEPENDS "${stage2}")
add_custom_target(larprog_driver DEPENDS "${driver}" "${checker}" "${bin_dir}/larc.paths")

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
