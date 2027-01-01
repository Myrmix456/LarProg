#ifndef LP_PATHS_H
#define LP_PATHS_H

#include <stdio.h>
#include <stdlib.h>

#ifdef _WIN32
#include <windows.h>

// Language strings and LarProgPaths1 are UTF-8 regardless of the ANSI
// code page. Reject malformed paths instead of opening a substitute name.
static inline wchar_t *lp_wide(const char *s) {
  int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s, -1, NULL, 0);
  if (!n) return NULL;
  wchar_t *buf = malloc((size_t)n * sizeof *buf);
  if (buf && !MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s, -1, buf, n)) {
    free(buf);
    return NULL;
  }
  return buf;
}

static inline FILE *lp_fopen(const char *path, const char *mode) {
  wchar_t *name = lp_wide(path);
  if (!name) return NULL;
  wchar_t flags[8];
  FILE *fp = NULL;
  if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, mode, -1, flags, 8))
    fp = _wfopen(name, flags);
  free(name);
  return fp;
}
#else
#define lp_fopen fopen
#endif
#endif
