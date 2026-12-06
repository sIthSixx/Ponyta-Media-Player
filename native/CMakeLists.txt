# Motor nativo del Gaming Mode de Ponyta Media Player (Kimera Studio, GPL-3.0).
# Compilar:
#   cmake -S native -B native/build -A x64
#   cmake --build native/build --config Release
# Resultado: native/build/Release/ponyta_gaming.dll
cmake_minimum_required(VERSION 3.20)
project(ponyta_gaming LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")  # sin depender del runtime de VC

# Shaders de AMD FSR 1 precompilados con fxc (del Windows SDK): sin coste de compilacion al arrancar
set(PG_SDK_VER "${CMAKE_VS_WINDOWS_TARGET_PLATFORM_VERSION}")
find_program(PG_FXC fxc REQUIRED
    HINTS "$ENV{WindowsSdkVerBinPath}/x64"
          "C:/Program Files (x86)/Windows Kits/10/bin/${PG_SDK_VER}/x64")
set(PG_GEN "${CMAKE_CURRENT_BINARY_DIR}/generated")
file(MAKE_DIRECTORY "${PG_GEN}")
set(PG_FSR_SRC "${CMAKE_CURRENT_SOURCE_DIR}/shaders/pg_fsr.hlsl")
set(PG_FSR_DEPS "${CMAKE_CURRENT_SOURCE_DIR}/third_party/fsr1/ffx_a.h" "${CMAKE_CURRENT_SOURCE_DIR}/third_party/fsr1/ffx_fsr1.h")
foreach(entry easu rcas)
    add_custom_command(
        OUTPUT "${PG_GEN}/pg_fsr_${entry}.h"
        COMMAND "${PG_FXC}" /nologo /T ps_5_0 /E ps_${entry} /O3 /Qstrip_reflect /Qstrip_debug
                /I "${CMAKE_CURRENT_SOURCE_DIR}/third_party/fsr1"
                /Vn g_fsr_${entry} /Fh "${PG_GEN}/pg_fsr_${entry}.h" "${PG_FSR_SRC}"
        DEPENDS "${PG_FSR_SRC}" ${PG_FSR_DEPS}
        COMMENT "Compilando FSR 1 (${entry})")
    list(APPEND PG_FSR_HEADERS "${PG_GEN}/pg_fsr_${entry}.h")
endforeach()

# Generacion de fotogramas (flujo optico propio), tambien precompilada
set(PG_FG_SRC "${CMAKE_CURRENT_SOURCE_DIR}/shaders/pg_fg.hlsl")
foreach(entry luma down flow smooth interp mv)
    add_custom_command(
        OUTPUT "${PG_GEN}/pg_fg_${entry}.h"
        COMMAND "${PG_FXC}" /nologo /T ps_5_0 /E ps_${entry} /O3 /Qstrip_reflect /Qstrip_debug
                /Vn g_fg_${entry} /Fh "${PG_GEN}/pg_fg_${entry}.h" "${PG_FG_SRC}"
        DEPENDS "${PG_FG_SRC}"
        COMMENT "Compilando generacion de fotogramas (${entry})")
    list(APPEND PG_FSR_HEADERS "${PG_GEN}/pg_fg_${entry}.h")
endforeach()

add_library(ponyta_gaming SHARED
    src/pg_api.cpp
    src/pg_devices.cpp
    src/pg_capture.cpp
    src/pg_render.cpp
    src/pg_audio.cpp
    src/pg_shaders.cpp
    src/pg_framegen.cpp
    src/pg_dlss.cpp
    src/pg_fsr3fg.cpp
    src/pg_perf.cpp
    ${PG_FSR_HEADERS})
target_include_directories(ponyta_gaming PRIVATE "${PG_GEN}")

# DLSS (opcional): el kit de NVIDIA tiene licencia propia y no va en el repositorio. Si esta en
# third_party/dlss-sdk (include/, lib/nvsdk_ngx_s.lib, lib/nvngx_dlss.dll) se compila con DLSS.
set(PG_DLSS_SDK "${CMAKE_CURRENT_SOURCE_DIR}/third_party/dlss-sdk" CACHE PATH "Kit DLSS de NVIDIA")
if(EXISTS "${PG_DLSS_SDK}/lib/nvsdk_ngx_s.lib" AND EXISTS "${PG_DLSS_SDK}/lib/nvngx_dlss.dll")
    message(STATUS "Gaming Mode: con DLSS (${PG_DLSS_SDK})")
    target_compile_definitions(ponyta_gaming PRIVATE PG_HAVE_DLSS)
    target_include_directories(ponyta_gaming PRIVATE "${PG_DLSS_SDK}/include")
    target_link_libraries(ponyta_gaming PRIVATE "${PG_DLSS_SDK}/lib/nvsdk_ngx_s.lib")
    add_custom_command(TARGET ponyta_gaming POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different "${PG_DLSS_SDK}/lib/nvngx_dlss.dll" "$<TARGET_FILE_DIR:ponyta_gaming>")
else()
    message(STATUS "Gaming Mode: sin DLSS (no se encontro el kit de NVIDIA)")
endif()

# AMD FSR 3 Frame Generation (opcional, experimental): binarios de AMD fuera del repositorio
set(PG_FFX_SDK "${CMAKE_CURRENT_SOURCE_DIR}/third_party/fidelityfx-sdk" CACHE PATH "Kit AMD FidelityFX")
if(EXISTS "${PG_FFX_SDK}/lib/amd_fidelityfx_loader_dx12.dll" AND EXISTS "${PG_FFX_SDK}/lib/amd_fidelityfx_framegeneration_dx12.dll")
    message(STATUS "Gaming Mode: con AMD FSR 3 FG (${PG_FFX_SDK})")
    target_compile_definitions(ponyta_gaming PRIVATE PG_HAVE_FSR3)
    target_link_libraries(ponyta_gaming PRIVATE d3d12)
    foreach(f amd_fidelityfx_loader_dx12.dll amd_fidelityfx_framegeneration_dx12.dll)
        add_custom_command(TARGET ponyta_gaming POST_BUILD
            COMMAND ${CMAKE_COMMAND} -E copy_if_different "${PG_FFX_SDK}/lib/${f}" "$<TARGET_FILE_DIR:ponyta_gaming>")
    endforeach()
else()
    message(STATUS "Gaming Mode: sin AMD FSR 3 FG (no se encontro el kit de AMD)")
endif()
target_compile_definitions(ponyta_gaming PRIVATE PG_BUILD UNICODE _UNICODE NOMINMAX WIN32_LEAN_AND_MEAN)
target_compile_options(ponyta_gaming PRIVATE /W4 /permissive- /utf-8)
target_link_libraries(ponyta_gaming PRIVATE
    d3d11 dxgi d3dcompiler mfplat mf mfreadwrite mfuuid ole32 oleaut32 cfgmgr32 avrt winmm dwmapi pdh psapi)

add_executable(pg_selftest src/pg_selftest.cpp)
target_compile_definitions(pg_selftest PRIVATE UNICODE _UNICODE NOMINMAX WIN32_LEAN_AND_MEAN)
target_link_libraries(pg_selftest PRIVATE ponyta_gaming user32)
