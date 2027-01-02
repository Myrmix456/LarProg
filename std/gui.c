// One main-thread software canvas. Keep native handles private and
// window creation separate from presentation for off-screen tests.
#include <stdint.h>
#include <stdlib.h>
#include "budget.h"

static _Thread_local uint32_t *pixels;
static _Thread_local int width, height, closing;

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
static _Thread_local HWND window;

static LRESULT CALLBACK canvas_proc(HWND hwnd, UINT msg, WPARAM w, LPARAM l) {
  if (msg == WM_CLOSE || (msg == WM_KEYDOWN && w == VK_ESCAPE)) {
    closing = 1;
    return 0;
  }
  if (msg == WM_PAINT && pixels) {
    PAINTSTRUCT paint;
    HDC dc = BeginPaint(hwnd, &paint);
    BITMAPINFO info = {0};
    info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    info.bmiHeader.biWidth = width;
    info.bmiHeader.biHeight = -height;
    info.bmiHeader.biPlanes = 1;
    info.bmiHeader.biBitCount = 32;
    info.bmiHeader.biCompression = BI_RGB;
    SetDIBitsToDevice(dc, 0, 0, width, height, 0, 0, 0, height, pixels, &info, DIB_RGB_COLORS);
    EndPaint(hwnd, &paint);
    return 0;
  }
  return DefWindowProcW(hwnd, msg, w, l);
}

static int create_window(const char *title) {
  wchar_t caption[1024];
  if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, title, -1, caption, 1024))
    return 0;
  WNDCLASSW cls = {0};
  cls.lpfnWndProc = canvas_proc;
  cls.hInstance = GetModuleHandleW(NULL);
  cls.hCursor = LoadCursorW(NULL, MAKEINTRESOURCEW(32512));
  cls.lpszClassName = L"LarProgCanvas";
  if (!RegisterClassW(&cls) && GetLastError() != ERROR_CLASS_ALREADY_EXISTS)
    return 0;
  DWORD style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
  RECT rect = {0, 0, width, height};
  if (!AdjustWindowRect(&rect, style, FALSE))
    return 0;
  window = CreateWindowExW(0, cls.lpszClassName, caption, style, CW_USEDEFAULT,
      CW_USEDEFAULT, rect.right - rect.left, rect.bottom - rect.top,
      NULL, NULL, cls.hInstance, NULL);
  return window != NULL;
}

static void destroy_window(void) {
  if (window) DestroyWindow(window);
  window = NULL;
}

static int draw(void) {
  if (!IsWindowVisible(window)) ShowWindow(window, SW_SHOWNORMAL);
  return InvalidateRect(window, NULL, FALSE) && UpdateWindow(window);
}

static void process(int ms) {
  MSG event;
  if (ms) MsgWaitForMultipleObjects(0, NULL, FALSE, (DWORD)ms, QS_ALLINPUT);
  while (PeekMessageW(&event, window, 0, 0, PM_REMOVE)) {
    if (event.message == WM_QUIT) closing = 1;
    TranslateMessage(&event);
    DispatchMessageW(&event);
  }
}
#else
#include <dlfcn.h>
#include <string.h>

// SDL2 is optional. Only public, stable functions are loaded and surfaces
// remain opaque. SDL_Event uses 56 bytes on supported 64-bit targets.
typedef union {
  uint64_t alignment;
  uint32_t type;
  unsigned char data[64];
} Event;
typedef struct {
  void *lib, *window, *surface;
  int initialized;
  int (*InitSubSystem)(uint32_t);
  void (*QuitSubSystem)(uint32_t);
  void *(*CreateWindow)(const char *, int, int, int, int, uint32_t);
  void (*DestroyWindow)(void *);
  void (*ShowWindow)(void *);
  void *(*CreateRGBSurfaceFrom)(void *, int, int, int, int,
                               uint32_t, uint32_t, uint32_t, uint32_t);
  void (*FreeSurface)(void *);
  void *(*GetWindowSurface)(void *);
  int (*UpperBlit)(void *, const void *, void *, void *);
  int (*UpdateWindowSurface)(void *);
  int (*PollEvent)(Event *);
  void (*Delay)(uint32_t);
} SDL;
static _Thread_local SDL api;
enum { VIDEO = 0x20, HIDDEN = 8, CENTER = 0x2fff0000,
       QUIT = 0x100, WINDOW_EVENT = 0x200, CLOSE = 14 };

static int create_window(const char *title) {
  api.lib = dlopen("libSDL2-2.0.so.0", RTLD_NOW | RTLD_LOCAL);
  if (!api.lib) return 0;
#define LOAD(name) if (!(api.name = dlsym(api.lib, "SDL_" #name))) return 0
  LOAD(InitSubSystem);
  LOAD(QuitSubSystem);
  LOAD(CreateWindow);
  LOAD(DestroyWindow);
  LOAD(ShowWindow);
  LOAD(CreateRGBSurfaceFrom);
  LOAD(FreeSurface);
  LOAD(GetWindowSurface);
  LOAD(UpperBlit);
  LOAD(UpdateWindowSurface);
  LOAD(PollEvent);
  LOAD(Delay);
#undef LOAD
  if (api.InitSubSystem(VIDEO)) return 0;
  api.initialized = 1;
  api.window = api.CreateWindow(title, CENTER, CENTER, width, height, HIDDEN);
  if (!api.window) return 0;
  api.surface = api.CreateRGBSurfaceFrom(pixels, width, height, 32, width * 4,
                                         0xff0000, 0xff00, 0xff, 0);
  return api.surface != NULL;
}

static void destroy_window(void) {
  if (api.surface) api.FreeSurface(api.surface);
  if (api.window) api.DestroyWindow(api.window);
  if (api.initialized) api.QuitSubSystem(VIDEO);
  if (api.lib) dlclose(api.lib);
  memset(&api, 0, sizeof api);
}

static int draw(void) {
  api.ShowWindow(api.window);
  void *dst = api.GetWindowSurface(api.window);
  return dst && !api.UpperBlit(api.surface, NULL, dst, NULL) &&
         !api.UpdateWindowSurface(api.window);
}

static void process(int ms) {
  if (ms) api.Delay((uint32_t)ms);
  Event event;
  while (api.PollEvent(&event)) {
    if (event.type == QUIT || (event.type == WINDOW_EVENT && event.data[12] == CLOSE))
      closing = 1;
  }
}
#endif

int64_t larstd_gui_close(void) {
  if (!pixels) return 0;
  destroy_window();
  lp_free(pixels);
  pixels = NULL;
  return 1;
}

int64_t larstd_gui_open(const char *title, int64_t w, int64_t h) {
  if (pixels || w < 1 || h < 1 || w > 4096 || h > 4096) return 0;
  pixels = lp_calloc((size_t)w * (size_t)h, sizeof *pixels);
  if (!pixels) return 0;
  width = (int)w;
  height = (int)h;
  closing = 0;
  if (create_window(title)) return 1;
  larstd_gui_close();
  return 0;
}

int64_t larstd_gui_rect(int64_t x, int64_t y, int64_t w, int64_t h, int64_t rgb) {
  if (!pixels || x < 0 || y < 0 || x >= width || y >= height ||
      w < 1 || h < 1 || w > width - x || h > height - y || rgb < 0 || rgb > 0xffffff)
    return 0;
  for (int i = (int)y; i < y + h; ++i)
    for (int j = (int)x; j < x + w; ++j)
      pixels[i * width + j] = (uint32_t)rgb;
  return 1;
}

int64_t larstd_gui_pixel(int64_t x, int64_t y) {
  if (!pixels || x < 0 || y < 0 || x >= width || y >= height) return -1;
  return pixels[y * width + x];
}

int64_t larstd_gui_present(void) { return pixels && !closing && draw(); }

int64_t larstd_gui_poll(int64_t ms) {
  if (!pixels || closing || ms < 0 || ms > 1000) return 0;
  process((int)ms);
  return !closing;
}
