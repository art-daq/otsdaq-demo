cet_make_exec(NAME ots_udp_sw_emulator SOURCE ots_udp_sw_emulator.cpp)
cet_make_exec(NAME ots_udp_hw_emulator SOURCE ots_udp_hw_emulator.cpp)
cet_make_exec(NAME udp_data_emulator SOURCE udp_data_emulator.cpp)

find_package(Python3 REQUIRED COMPONENTS Interpreter)
include(CetTest)

cet_test(ots_wiz_startup_t HANDBUILT
    TEST_EXEC ${Python3_EXECUTABLE}
    TEST_ARGS ${CMAKE_CURRENT_SOURCE_DIR}/ots_wiz_startup_test.py
)
set_tests_properties(ots_wiz_startup_t PROPERTIES
    RUN_SERIAL TRUE
    TIMEOUT 150
)

install_headers()
install_source()
