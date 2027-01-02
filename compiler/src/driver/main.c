#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#include "lp.h"
#ifdef _WIN32
#include <direct.h>
#include <process.h>
#include <windows.h>
#define MKDIR(d) _mkdir(d)
#define PID _getpid
#define RMDIR _rmdir
#define HOST "x86_64-windows"
#define EXT ".exe"
#else
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#define MKDIR(d) mkdir(d, 0700)
#define PID getpid
#define RMDIR rmdir
#if defined(__linux__) && defined(__aarch64__)
#define HOST "aarch64-linux"
#else
#define HOST "x86_64-linux"
#endif
#define EXT ""
#endif
#define IS(a, b) (strcmp(a, b) == 0)
#include "process.h"

typedef struct {
  bool threads, sync, net, http, sqlite, stream, aio, gui, gpu;
} Imports;

static int compile_larprog(FILE *out, const char *file, bool object,
                            bool freestanding, Imports *libs) {
  const char *args[] = {LP_COMPILER, file, "--std", ROOT_PATH "/std", "--diagnostics", "--llvm",
                        object ? "--object" : freestanding ? "--freestanding" : NULL, NULL};
  int result = compile_to(out, args);
  if (fseek(out, 0, SEEK_SET))
    return 1;
  if (result) {
    report_error(out);
    return 1;
  }
  char header[128];
  if (!fgets(header, sizeof header, out) || strncmp(header, "; LarProg ", 10)) {
    fputs("invalid bootstrap compiler output\n", stderr);
    return 1;
  }
  if (freestanding != (strstr(header, " freestanding") != NULL)) {
    fputs("bootstrap compiler target mismatch\n", stderr);
    return 1;
  }
  libs->threads = strstr(header, " thread") != NULL;
  libs->sync = strstr(header, " sync") != NULL;
  libs->net = strstr(header, " net") != NULL;
  libs->http = strstr(header, " http") != NULL;
  libs->sqlite = strstr(header, " sqlite") != NULL;
  libs->aio = strstr(header, " aio") != NULL;
  libs->stream = strstr(header, " stream") != NULL;
  libs->gui = strstr(header, " gui") != NULL;
  libs->gpu = strstr(header, " gpu") != NULL;
  return 0;
}

static void format(size_t len) {
  int indent = 0;
  size_t i = 0;
  Token *t = tokens;
  while (i < len) {
    size_t start = i;
    while (i < len && source[i] != '\n')
      i++;
    size_t end = i;
    if (i < len)
      i++;
    while (start < end && strchr(" \t\r", source[start]))
      start++;
    while (end > start && strchr(" \t\r", source[end - 1]))
      end--;
    int spaces = indent - (start < end && source[start] == '}');
    if (start < end)
      printf("%*s%.*s", spaces * 4, "", (int)(end - start), source + start);
    putchar('\n');
    while (t->k != END && (size_t)t->pos < i) {
      indent += (t->k == '{') - (t->k == '}');
      t++;
    }
  }
}
static bool link_input(const char *path) {
  const char *ext = strrchr(path, '.');
  if (!ext || path[0] == '-' || path[0] == '@')
    return false;
  return IS(ext, ".c") || IS(ext, ".obj") || IS(ext, ".o") || IS(ext, ".lib") ||
         IS(ext, ".a") || IS(ext, ".so");
}
static void check_freestanding(void) {
  Token task = tokens[0];
  for (int i = 1; i < length; ++i) {
    Inst s = ir[i];
    int k = s.op;
    if (k == TASK)
      task = s.symbol;
    if (s.abi == LP_EXTERN)
      FAIL(task, 387, "freestanding: external import", "remove extern tasks or build without --freestanding");
    if (k == NEW_BUF || k == NEW_POOL || k == NEW_ARENA || k == CARVE || k == CLAIM)
      FAIL(task, 388, "freestanding: dynamic allocation", "use fixed arrays and slices");
    if (k == LP_INPUT || (k == CALL && s.x < 0))
      FAIL(task, 389, "freestanding: input unavailable", "remove read and input");
    if (k == CONCAT || k == SUB)
      FAIL(task, 390, "freestanding: dynamic text allocation", "use constant text expressions");
  }
}

static int usage(int rc) {
  puts("larc build|run|check|fmt FILE.larp [-O0|-O1|-O2|-O3|-Os]\n"
       "  [--compiler=larprog|c] [--freestanding] [--emit-obj] [--link FILE] [--emit-ir] [--emit-asm] [--target "
       "x86_64-linux|x86_64-windows|aarch64-linux]\n"
       "larc run FILE.larp [options] -- [arguments...]\n"
       "larc check FILE.larp [--lib | --freestanding] [--compiler=larprog|c]\nlarc test | --version | "
       "--help\nfmt writes to stdout. build writes to "
       "the current directory.");
  return rc;
}
int main(int argc, char **argv) {
  if (argc < 2 || IS(argv[1], "--help"))
    return usage(0);
  if (IS(argv[1], "--version")) {
    puts("larc 0.5.0");
    return 0;
  }
  if (IS(argv[1], "test")) {
    const char *args[] = {CTEST_PATH,  "--test-dir",          BUILD_PATH, "-C",
                          CONFIG_NAME, "--output-on-failure", NULL};
    return execute(args);
  }
  bool run = IS(argv[1], "run"), check = IS(argv[1], "check"),
       fmt = IS(argv[1], "fmt");
  if (argc < 3 || (!run && !check && !fmt && !IS(argv[1], "build")))
    return usage(1);
  const char *file = argv[2], *opt = "-O0", *target = HOST;
  const char *links[8];
  int linked = 0, first_arg = argc;
  bool native = true;
  bool object = false, freestanding = false;
  bool keep = false, assembly = false, library = false;
  for (int i = 3; i < argc; i++) {
    const char *a = argv[i];
    if (run && IS(a, "--")) {
      first_arg = i + 1;
      break;
    }
    if (IS(a, "--compiler=c"))
      native = false;
    else if (IS(a, "--compiler=larprog"))
      native = true;
    else if (IS(a, "--freestanding") && !fmt)
      freestanding = true;
    else if (IS(a, "--emit-obj") && IS(argv[1], "build"))
      object = true;
    else if (IS(a, "--link") && !check && !fmt && i + 1 < argc && linked < 8 &&
             link_input(argv[i + 1]))
      links[linked++] = argv[++i];
    else if (check && IS(a, "--lib"))
      library = true;
    else if (IS(a, "--emit-ir"))
      keep = true;
    else if (IS(a, "--emit-asm"))
      assembly = true;
    else if (IS(a, "--target") && i + 1 < argc)
      target = argv[++i];
    else if (strlen(a) == 3 && !strncmp(a, "-O", 2) && strchr("0123s", a[2]))
      opt = a;
    else
      return usage(1);
  }
  if (freestanding && (object || linked || library || first_arg < argc)) {
    fputs("--freestanding requires a standalone program without arguments or link inputs\n", stderr);
    return 1;
  }
  if (object && linked)
    return usage(1);
  bool win = IS(target, "x86_64-windows");
  bool arm = IS(target, "aarch64-linux");
  if ((!win && !arm && !IS(target, "x86_64-linux")) || (run && !IS(target, HOST)))
    return usage(1);
  const char *base = file;
  for (const char *p = file; *p; p++)
    if (*p == '/' || *p == '\\')
      base = p + 1;
  const char *dot = strrchr(base, '.');
  if (!dot || dot == base || dot - base > 200 ||
      (!IS(dot, ".lar") && !IS(dot, ".larp")))
    return usage(1);
  if (native && fmt) {
    const char *args[] = {LP_COMPILER, file, "--std", ROOT_PATH "/std",
                          "--diagnostics", "--fmt", NULL};
    return execute(args);
  }
  // A check only needs diagnostics. Route stdout directly to stderr so
  // checking never needs a writable directory or a temporary LLVM file.
  if (native && check) {
    const char *args[] = {LP_COMPILER, file, "--std", ROOT_PATH "/std",
                          "--diagnostics",
                          library ? "--lib" : freestanding ? "--freestanding" : NULL,
                          NULL};
    return compile_to(stderr, args);
  }
  Node *entry = NULL;
  if (!native) {
    FILE *in = fopen(file, "rb");
    if (!in) {
      perror(file);
      return 1;
    }
    size_t len = fread(source, 1, sizeof source, in);
    if (ferror(in)) {
      perror(file);
      fclose(in);
      return 1;
    }
    fclose(in);
    modules(file, len);
    Node *tree = parse();
    if (fmt) {
      scan(file, len);
      format(len);
      return ferror(stdout) != 0;
    }
    entry = analyze_unit(tree, library || object);
    if (object) {
      Node *pub = tree;
      while (pub && pub->abi != LP_EXPORT)
        pub = pub->next;
      if (!pub)
        FAIL(tokens[0], 386, "no C exports",
             "add export task to the object module");
    }
    if (check && !freestanding)
      return 0;
    lower(tree);
    if (freestanding)
      check_freestanding();
    if (check)
      return 0;
    if (opt[2] != '0')
      fold();
  }
  char dir[64], ll[128], bin[128], output[256], asmpath[256], irpath[256];
  snprintf(dir, sizeof dir, ".larc-%ld", (long)PID());
  if (MKDIR(dir)) {
    perror(dir);
    return 1;
  }
  snprintf(ll, sizeof ll, "%s/unit.ll", dir);
  const char *suffix = object ? (win ? ".obj" : ".o") : (win ? ".exe" : "");
  snprintf(bin, sizeof bin, "%s/program%s", dir, suffix);
  snprintf(output, sizeof output, "./%.*s%s", (int)(dot - base), base, suffix);
  snprintf(asmpath, sizeof asmpath, "./%.*s.s", (int)(dot - base), base);
  snprintf(irpath, sizeof irpath, "./%.*s.ll", (int)(dot - base), base);
  int rc = 1;
  Imports libs = {0};
  FILE *out = fopen(ll, "w+b");
  if (!out) {
    perror(ll);
    goto cleanup;
  }
  if (native) {
    if (compile_larprog(out, file, object, freestanding, &libs)) {
      fclose(out);
      goto cleanup;
    }
  } else
    llvm(out, object ? -1 : entry->id, freestanding);
  int failed = ferror(out);
  if (fclose(out) || failed) {
    perror(ll);
    goto cleanup;
  }
  const char *args[48];
  int n = 0;
  args[n++] = CC_PATH;
#ifdef USE_ZIG
  args[n++] = "cc";
  args[n++] = "-target";
  args[n++] = win ? "x86_64-windows-gnu" : arm ? "aarch64-linux-gnu" : "x86_64-linux-gnu";
#else
  if (!IS(target, HOST)) {
    fputs("cross compilation requires Zig\n", stderr);
    goto cleanup;
  }
#endif
  args[n++] = opt;
  args[n++] = "-Wno-override-module";
  args[n++] = ll;
  if (assembly) {
    args[n] = "-S";
    args[n + 1] = "-o";
    args[n + 2] = asmpath;
    args[n + 3] = NULL;
    if (execute(args))
      goto cleanup;
  }
  bool threads = libs.threads, sync = libs.sync, net = libs.net;
  bool platform = native, memory = native, text = native, io = native,
       fault = native;
  for (int i = 1; i < length; i++) {
    int k = ir[i].op;
    Token name = ir[i].symbol;
    if (ir[i].abi == LP_EXTERN && !strncmp(files[name.unit], ROOT_PATH "/std/",
                                           sizeof(ROOT_PATH "/std/") - 1)) {
      const char *path = files[name.unit];
      if (IS(path, ROOT_PATH "/std/thread.larp"))
        threads = true;
      else if (IS(path, ROOT_PATH "/std/sync.larp"))
        sync = true;
      else if (IS(path, ROOT_PATH "/std/net.larp"))
        net = true;
      else if (IS(path, ROOT_PATH "/std/http.larp"))
        libs.http = true;
      else if (IS(path, ROOT_PATH "/std/sqlite.larp"))
        libs.sqlite = true;
      else if (IS(path, ROOT_PATH "/std/aio.larp"))
        libs.aio = true;
      else if (IS(path, ROOT_PATH "/std/stream.larp"))
        libs.stream = true;
      else if (IS(path, ROOT_PATH "/std/gpu.larp"))
        libs.gpu = true;
      else if (IS(path, ROOT_PATH "/std/gui.larp"))
        libs.gui = true;
      else
        platform = true;
    }
    if (k == NEW_BUF || k == NEW_ARENA || k == CARVE || k == RELEASE)
      memory = true;
    if ((k >= CONCAT && k <= SUB) ||
        (ir[i].abi == LP_EXTERN && ir[i].type == LP_TEXT))
      text = true;
    if (k == STR || k == SHOW || (k == CALL && ir[i].x < 0))
      io = true;
    if (k == VIEW || k == VIEW_PTR || k == INDEX_PTR || k == '/' || k == '%')
      fault = true;
  }
  if (object)
    args[n++] = "-c";
  else if (freestanding) {
    args[n++] = "-ffreestanding";
    // Zig debug mode otherwise inserts dependencies on the UBSan runtime.
    args[n++] = "-fno-sanitize=all";
#ifdef USE_ZIG
    args[n++] = "-Wno-unused-command-line-argument";
#endif
    args[n++] = "-fno-stack-protector";
    args[n++] = "-nostdlib";
    args[n++] = ROOT_PATH "/runtime/freestanding.c";
    if (win) {
#ifdef USE_ZIG
      args[n++] = "-Wl,-e,mainCRTStartup";
      args[n++] = "-Wl,--subsystem,console";
      args[n++] = "-lkernel32";
#else
      args[n++] = "-Wl,/entry:mainCRTStartup,/subsystem:console";
      args[n++] = "-Wl,kernel32.lib";
#endif
    } else {
      args[n++] = "-static";
    }
  } else {
    for (int j = 0; j < linked; j++)
      args[n++] = links[j];
    if (threads) {
      args[n++] = ROOT_PATH "/std/thread.c";
      text = true;
    }
    if (sync)
      args[n++] = ROOT_PATH "/std/sync.c";
    if (net) {
      args[n++] = ROOT_PATH "/std/net.c";
      if (win) {
#ifdef USE_ZIG
        args[n++] = "-lws2_32";
#else
        args[n++] = "-Wl,ws2_32.lib";
#endif
      }
    }
    if (libs.http) {
      args[n++] = ROOT_PATH "/std/http.c";
      if (win) {
#ifdef USE_ZIG
        args[n++] = "-lwinhttp";
#else
        args[n++] = "-Wl,winhttp.lib";
#endif
      } else
        args[n++] = "-ldl";
    }
    if (libs.aio) args[n++] = ROOT_PATH "/std/aio.c";
    if (libs.stream) args[n++] = ROOT_PATH "/std/stream.c";
    if (libs.sqlite) args[n++] = ROOT_PATH "/std/sqlite.c";
    if (libs.gui) {
      args[n++] = ROOT_PATH "/std/gui.c";
      if (win) {
#ifdef USE_ZIG
        args[n++] = "-luser32";
        args[n++] = "-lgdi32";
#else
        args[n++] = "-Wl,user32.lib,gdi32.lib";
#endif
      }
    }
    if (libs.gpu) args[n++] = ROOT_PATH "/std/gpu.c";
    if ((libs.sqlite || libs.gui || libs.gpu) && !win) args[n++] = "-ldl";
    if ((threads || sync || net || libs.stream || libs.sqlite) && !win)
      args[n++] = "-pthread";
#if defined(_WIN32) && !defined(USE_ZIG)
    // Match the MSVC bootstrap flags for the portable CRT calls in std.
    if (platform || text)
      args[n++] = "-D_CRT_SECURE_NO_WARNINGS";
#endif
    if (threads || libs.aio) platform = true;
    if (platform || text || sync || net || libs.aio || libs.http || libs.gui ||
        libs.stream || libs.gpu) memory = true;
    if (platform)
      args[n++] = ROOT_PATH "/std/platform.c";
    if (memory)
      args[n++] = ROOT_PATH "/std/mem.c";
    if (text)
      args[n++] = ROOT_PATH "/std/string.c";
    if (io)
      args[n++] = ROOT_PATH "/std/io.c";
    if (fault)
      args[n++] = ROOT_PATH "/runtime/fault.c";
  }
  args[n++] = "-o";
  args[n++] = bin;
  args[n] = NULL;
  if (execute(args))
    goto cleanup;
  if (keep) {
#ifdef _WIN32
    if (!MoveFileExA(ll, irpath, MOVEFILE_REPLACE_EXISTING)) {
      fputs("cannot save IR\n", stderr);
      goto cleanup;
    }
#else
    if (rename(ll, irpath)) {
      perror(irpath);
      goto cleanup;
    }
#endif
  }
  if (run) {
    argv[first_arg - 1] = bin;
    rc = execute((const char **)(argv + first_arg - 1));
  } else {
#ifdef _WIN32
    if (!MoveFileExA(bin, output, MOVEFILE_REPLACE_EXISTING)) {
      fputs("cannot save executable\n", stderr);
      goto cleanup;
    }
#else
    if (rename(bin, output)) {
      perror(output);
      goto cleanup;
    }
#endif
    rc = 0;
  }
cleanup:
  remove(ll);
  remove(bin);
  char pdb[128];
  snprintf(pdb, sizeof pdb, "%s/program.pdb", dir);
  remove(pdb);
  if (RMDIR(dir))
    perror(dir);
  return rc;
}
