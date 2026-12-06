// Prueba del motor sin Ponyta: abre una ventana y muestra la capturadora o el patron.
//   pg_selftest --list                 capturadoras detectadas (JSON)
//   pg_selftest --pattern [segundos]   patron de prueba 1080p60 (sirve sin hardware, en CI)
//   pg_selftest --auto [segundos]      la capturadora que elija la deteccion automatica
// Kimera Studio - Licencia GPL-3.0
#include <windows.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

extern "C" {
__declspec(dllimport) int pg_version();
__declspec(dllimport) int pg_enumerate(char*, int, int);
__declspec(dllimport) int pg_start(HWND, const char*, int, int);
__declspec(dllimport) void pg_stop();
__declspec(dllimport) void pg_resize(int, int);
__declspec(dllimport) void pg_set_option(const char*, double);
__declspec(dllimport) int pg_stats(char*, int);
__declspec(dllimport) int pg_last_error(char*, int);
__declspec(dllimport) int pg_log_text(char*, int);
}

static LRESULT CALLBACK wndproc(HWND h, UINT m, WPARAM w, LPARAM l) {
    if (m == WM_SIZE) pg_resize(LOWORD(l), HIWORD(l));
    if (m == WM_DESTROY) PostQuitMessage(0);
    return DefWindowProcW(h, m, w, l);
}

static std::string stats() {
    static char buf[8192];
    pg_stats(buf, sizeof(buf));
    return buf;
}

int main(int argc, char** argv) {
    SetConsoleOutputCP(CP_UTF8);
    std::string mode = argc > 1 ? argv[1] : "--pattern";
    double seconds = argc > 2 ? atof(argv[2]) : 4.0;
    if (mode == "--list") {
        static char buf[65536];
        pg_enumerate(buf, sizeof(buf), 1);
        printf("%s\n", buf);
        return 0;
    }
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    WNDCLASSW wc = {};
    wc.lpfnWndProc = wndproc;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = L"PonytaGamingTest";
    wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    RegisterClassW(&wc);
    // PG_WIN=ANCHOxALTO: ventana de ese tamano (sin el cambio de tamano a mitad de prueba)
    int win_w = 1280, win_h = 760;
    const char* win = getenv("PG_WIN");
    bool fixed = win && sscanf_s(win, "%dx%d", &win_w, &win_h) == 2;
    HWND hwnd = CreateWindowW(wc.lpszClassName, L"Ponyta Gaming Mode - prueba", (fixed ? WS_POPUP : WS_OVERLAPPEDWINDOW) | WS_VISIBLE,
                              fixed ? 0 : CW_USEDEFAULT, fixed ? 0 : CW_USEDEFAULT, win_w, win_h, nullptr, nullptr,
                              wc.hInstance, nullptr);
    const char* dev = mode == "--auto" ? "" : "test:pattern";
    const char* mh = getenv("PG_MAX_HEIGHT");
    int r = pg_start(hwnd, dev, mh ? atoi(mh) : 2160, 1);
    if (argc > 3 && strcmp(argv[3], "--novsync") == 0) pg_set_option("vsync", 0);
    if (const char* sc = getenv("PG_SCALING")) pg_set_option("scaling", atof(sc));
    if (const char* fg = getenv("PG_FRAMEGEN")) pg_set_option("framegen", atof(fg));
    if (const char* fe = getenv("PG_FG_ENGINE")) pg_set_option("fg_engine", atof(fe));
    if (const char* sm = getenv("PG_SMOOTH")) pg_set_option("smooth", atof(sm));
    if (r != 0) {
        char err[512];
        pg_last_error(err, sizeof(err));
        printf("pg_start fallo (%d): %s\n", r, err);
        return 2;
    }
    ULONGLONG end = GetTickCount64() + (ULONGLONG)(seconds * 1000);
    ULONGLONG resize_at = GetTickCount64() + (ULONGLONG)(seconds * 500);
    bool resized = fixed;
    MSG msg;
    while (GetTickCount64() < end) {
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        if (!resized && GetTickCount64() > resize_at) {   // a mitad de prueba: cambiar tamano
            SetWindowPos(hwnd, nullptr, 0, 0, 960, 600, SWP_NOMOVE | SWP_NOZORDER);
            resized = true;
        }
        Sleep(5);
    }
    std::string s = stats();
    printf("%s\n", s.c_str());
    static char log[32768];
    pg_log_text(log, sizeof(log));
    printf("--- registro\n%s", log);
    pg_stop();
    DestroyWindow(hwnd);
    // Exito si se presentaron fotogramas a ritmo razonable
    const char* p = strstr(s.c_str(), "\"presented\":");
    unsigned long long presented = p ? strtoull(p + 12, nullptr, 10) : 0;
    printf("presentados: %llu en %.1f s\n", presented, seconds);
    return presented >= (unsigned long long)(seconds * 20) ? 0 : 1;
}
