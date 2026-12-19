pico_sdk_init()

include_directories(${CMAKE_CURRENT_LIST_DIR})
add_compile_options(-Wall -Werror -Wfatal-errors -O3)
link_libraries(pico_multicore pico_stdlib hardware_i2c hardware_spi
               hardware_pio hardware_adc hardware_flash hardware_watchdog
               tinyusb_device tinyusb_board)

function(make_firmware board)
    cmake_parse_arguments(FW "TOUCH_PAD;NATIVE" "" "" ${ARGN})
    add_executable(${board}
        main.c slider.c air.c rgb.c save.c config.c commands.c
        cli.c lzfx.c mpr121.c usb_descriptors.c)
    target_compile_definitions(${board} PUBLIC BOARD_CHU_PICO)
    if(FW_TOUCH_PAD)
        target_compile_definitions(${board} PRIVATE BOARD_TOUCH_PAD)
    else()
        target_sources(${board} PRIVATE vl53l0x.c)
    endif()
    pico_enable_stdio_usb(${board} 1)
    pico_generate_pio_header(${board} ${CMAKE_CURRENT_LIST_DIR}/ws2812.pio)
    target_link_libraries(${board} PRIVATE aic)
    if(FW_NATIVE)
        if(FW_TOUCH_PAD)
            # Avoid shared XIP cache misses during concurrent USB and LED work.
            pico_set_binary_type(${board} copy_to_ram)
        endif()
        target_compile_definitions(${board} PRIVATE CHU_NATIVE)
        target_link_libraries(${board} PRIVATE hardware_dma)
        target_sources(${board} PRIVATE protocol/sega_codec.c
            protocol/sega_slider.c protocol/sega_transport.c)
    endif()
    pico_add_extra_outputs(${board})
endfunction()

make_firmware(chu_pico)
make_firmware(chu_pico_touch_pad TOUCH_PAD)

option(CHU_BUILD_NATIVE "Build experimental Slider CDC variants" OFF)
if(CHU_BUILD_NATIVE)
    make_firmware(chu_pico_native NATIVE)
    make_firmware(chu_pico_touch_pad_native TOUCH_PAD NATIVE)
endif()
