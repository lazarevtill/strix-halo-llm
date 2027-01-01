cmake_minimum_required(VERSION 3.20)
project(pool_integration LANGUAGES C CXX)

if(NOT IS_ABSOLUTE "${UPSTREAM}" OR NOT EXISTS "${UPSTREAM}/src/llama-memory-hybrid-idx.cpp")
    message(FATAL_ERROR "Set UPSTREAM to the absolute path of the pinned checkout")
endif()
if(NOT IS_ABSOLUTE "${UNITS}" OR NOT EXISTS "${UNITS}/host.cpp")
    message(FATAL_ERROR "Set UNITS to the absolute output directory from generate.py")
endif()

set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(GGML_VULKAN OFF CACHE BOOL "" FORCE)
set(GGML_BACKEND_DL OFF CACHE BOOL "" FORCE)
set(GGML_CCACHE OFF CACHE BOOL "" FORCE)
add_subdirectory("${UPSTREAM}" upstream EXCLUDE_FROM_ALL)
# Link one copy of the input writer per executable. All other objects come from the same library.
set_source_files_properties("${UPSTREAM}/src/llama-memory-hybrid-idx.cpp"
    DIRECTORY "${UPSTREAM}/src" PROPERTIES HEADER_FILE_ONLY TRUE)

foreach(arm a b trace-a trace-b)
    add_executable(probe-${arm} "${UNITS}/host.cpp" "${UNITS}/${arm}.cpp")
    target_include_directories(probe-${arm} PRIVATE "${UPSTREAM}/src" "${CMAKE_CURRENT_BINARY_DIR}/upstream/src")
    target_compile_features(probe-${arm} PRIVATE cxx_std_17)
    target_link_libraries(probe-${arm} PRIVATE llama)
endforeach()
