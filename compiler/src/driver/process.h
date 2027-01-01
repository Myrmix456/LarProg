#pragma once
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#ifdef _WIN32
#include <direct.h>
#include <process.h>
#include <windows.h>
#else
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#endif

static int execute(const char **args) {
#ifdef _WIN32
  // _spawnvp joins its arguments. Quote for the child CRT, doubling
  // backslashes before literal quotes and the closing delimiter.
  size_t count = 0, size = 0;
  while (args[count])
    size += 2 * strlen(args[count++]) + 3;
  const char **q = malloc((count + 1) * sizeof *q);
  char *buf = malloc(size);
  if (!q || !buf) {
    free(q);
    free(buf);
    return 1;
  }
  char *out = buf;
  for (size_t i = 0; i < count; i++) {
    q[i] = out;
    *out++ = '"';
    size_t slashes = 0;
    for (const char *p = args[i]; ; p++) {
      if (*p == '"' || !*p) {
        memset(out, '\\', slashes);
        out += slashes;
        if (!*p)
          break;
        *out++ = '\\';
      }
      *out++ = *p;
      slashes = *p == '\\' ? slashes + 1 : 0;
    }
    *out++ = '"';
    *out++ = 0;
  }
  q[count] = NULL;
#ifdef LP_UTF8_DRIVER
  // The self-hosted driver constructs UTF-8 arguments. The seed retains
  // its original CRT argv convention.
  wchar_t *program = lp_wide(args[0]);
  wchar_t **wide = calloc(count + 1, sizeof *wide);
  size_t converted = 0;
  if (program && wide) {
    while (converted < count && (wide[converted] = lp_wide(q[converted])) != NULL)
      ++converted;
  }
  intptr_t status = converted == count
      ? _wspawnvp(_P_WAIT, program, (const wchar_t *const *)wide) : -1;
  while (converted) free(wide[--converted]);
  free(wide);
  free(program);
#else
  intptr_t status = _spawnvp(_P_WAIT, args[0], q);
#endif
  free(buf);
  free(q);
  if (status == -1) {
    perror(args[0]);
    return 1;
  }
  return (int)status;
#else
  pid_t pid = fork();
  if (pid < 0) {
    perror("fork");
    return 1;
  }
  if (pid == 0) {
    execvp(args[0], (char *const *)args);
    perror(args[0]);
    _exit(127);
  }
  int status;
  if (waitpid(pid, &status, 0) < 0 || !WIFEXITED(status))
    return 1;
  return WEXITSTATUS(status);
#endif
}
// The compiler writes LLVM to stdout. Only redirect it during the compiler
// invocation so a program launched by run inherits the original streams.
#ifdef _WIN32
#include <io.h>
#define DUP _dup
#define DUP2 _dup2
#define CLOSE _close
#define FD _fileno
#else
#define DUP dup
#define DUP2 dup2
#define CLOSE close
#define FD fileno
#endif

static int compile_to(FILE *out, const char **args) {
  if (fflush(stdout))
    return 1;
  int saved = DUP(FD(stdout));
  if (saved < 0)
    return 1;
  if (DUP2(FD(out), FD(stdout)) < 0) {
    CLOSE(saved);
    return 1;
  }
  int result = execute(args);
  if (DUP2(saved, FD(stdout)) < 0)
    result = 1;
  CLOSE(saved);
  return result;
}

// The LarProg compiler formats diagnostics against the loaded source graph.
// Forward its output without interpreting the path, code or source text.
static void report_error(FILE *stream) {
  int c = fgetc(stream);
  if (c == EOF)
    fputs("LarProg compiler failed without a diagnostic\n", stderr);
  for (; c != EOF; c = fgetc(stream)) {
#ifdef _WIN32
    if (c == '\r')
      continue; // stderr translates LF to CRLF.
#endif
    fputc(c, stderr);
  }
}
