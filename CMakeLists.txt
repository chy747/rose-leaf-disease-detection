cmake_minimum_required(VERSION 3.16)
project(rose_engine C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

option(ROSE_SANITIZE "Enable AddressSanitizer + UndefinedBehaviorSanitizer" OFF)

set(ROSE_CORE_SOURCES
    c/src/rose_label_map.c
    c/src/rose_confusion.c
    c/src/rose_platform.c
    c/src/rose_seqlist.c
    c/src/rose_hash.c
    c/src/rose_scaler.c
    c/src/rose_heap.c
    c/src/rose_balltree.c
    c/src/rose_graph.c
    c/src/rose_bank.c
    c/src/rose_engine.c
    c/src/rose_tests.c
    c/src/rose_ae.c
    c/src/rose_cm_csv.c
)

add_library(rosecore STATIC ${ROSE_CORE_SOURCES})
target_include_directories(rosecore PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/c/include)

if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(rosecore PRIVATE
        -O2 -Wall -Wextra -Wpedantic -Wvla -Werror
        -finput-charset=UTF-8 -fexec-charset=UTF-8)
    if(MINGW)
        target_compile_options(rosecore PRIVATE -D__USE_MINGW_ANSI_STDIO=1)
    endif()
endif()

if(ROSE_SANITIZE)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(rosecore PUBLIC -fsanitize=address,undefined -fno-omit-frame-pointer -g)
        target_link_options(rosecore PUBLIC -fsanitize=address,undefined)
    endif()
endif()

add_executable(rose_engine c/cli/rose_engine_main.c)
target_link_libraries(rose_engine PRIVATE rosecore)
if(UNIX AND NOT APPLE)
    target_link_libraries(rose_engine PRIVATE m)
endif()
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(rose_engine PRIVATE
        -O2 -Wall -Wextra -Wpedantic -Wvla -Werror
        -finput-charset=UTF-8 -fexec-charset=UTF-8)
    if(MINGW)
        target_compile_options(rose_engine PRIVATE -D__USE_MINGW_ANSI_STDIO=1)
    endif()
endif()
if(ROSE_SANITIZE AND CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(rose_engine PRIVATE -fsanitize=address,undefined -fno-omit-frame-pointer -g)
    target_link_options(rose_engine PRIVATE -fsanitize=address,undefined)
endif()

include(CTest)
if(BUILD_TESTING)
    # CTest targets mirror the engine self-tests (34 data-structure tests + A-E examples).
    add_test(NAME rose_engine_version COMMAND rose_engine version)
    add_test(NAME rose_engine_test_ds COMMAND rose_engine test-ds)
    add_test(NAME rose_engine_test_ae COMMAND rose_engine test-ae)
    add_executable(test_rose_cm_csv c/tests/test_rose_cm_csv.c)
    target_link_libraries(test_rose_cm_csv PRIVATE rosecore)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(test_rose_cm_csv PRIVATE -O2 -Wall -Wextra -Wpedantic -Wvla -Werror)
    endif()
    add_test(NAME rose_cm_csv COMMAND test_rose_cm_csv)
    set_tests_properties(rose_engine_version PROPERTIES PASS_REGULAR_EXPRESSION "\"ok\":true")
    set_tests_properties(rose_engine_test_ds PROPERTIES PASS_REGULAR_EXPRESSION "\"failed\":0")
    set_tests_properties(rose_engine_test_ae PROPERTIES PASS_REGULAR_EXPRESSION "\"ok\":true")
endif()
