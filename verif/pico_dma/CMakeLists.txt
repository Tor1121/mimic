cmake_minimum_required(VERSION 3.16)
set(PICO_BOARD pico_w)
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)
project(pico_dma C CXX ASM)
pico_sdk_init()
find_package(Python3 REQUIRED COMPONENTS Interpreter)
add_custom_command(OUTPUT vectors.h
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/vectors.py vectors.h
    DEPENDS vectors.py ../../sw/no_host/demo.py ../../sw/board/eth_ping.py
            ../../sw/mimic/peers_can.py ../../sw/mimic/peers_usb.py)
add_executable(pico_dma main.c vectors.h)
target_include_directories(pico_dma PRIVATE ${CMAKE_CURRENT_BINARY_DIR})
pico_generate_pio_header(pico_dma ${CMAKE_CURRENT_SOURCE_DIR}/bench.pio)
target_link_libraries(pico_dma pico_stdlib pico_multicore hardware_dma hardware_pio)
pico_enable_stdio_usb(pico_dma 1)
pico_enable_stdio_uart(pico_dma 0)
pico_add_extra_outputs(pico_dma)
set_property(TARGET pico_dma PROPERTY LINKER_LANGUAGE C)
set_source_files_properties(main.c PROPERTIES COMPILE_OPTIONS "-Wall;-Wextra;-Werror")
